from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.panels.three_x_ui import adapter_from_panel
from app.core.time import utcnow
from app.models.billing import UsageLedger, UserSubscription
from app.models.panel import Inbound, Panel, PanelClient, PanelSyncRun, UsageSnapshot
from app.services.audit import audit


def test_panel(db: Session, panel: Panel) -> dict:
    adapter = adapter_from_panel(panel)
    try:
        health = adapter.health_check()
        return {
            "dns_ok": health.dns_ok,
            "tls_ok": health.tls_ok,
            "auth_ok": health.auth_ok,
            "version": health.version,
            "error": health.error,
        }
    finally:
        adapter.close()


def _parse_epoch(expiry: int | None) -> datetime | None:
    if not expiry or expiry <= 0:
        return None
    try:
        return datetime.fromtimestamp(expiry / 1000 if expiry > 10_000_000_000 else expiry, tz=timezone.utc)
    except (ValueError, OSError, OverflowError):
        return None


def _record_usage(db: Session, panel: Panel, client: PanelClient, snapshot: UsageSnapshot, delta: int) -> None:
    """Write an idempotent ledger delta and, when mapped, update subscription usage."""
    if delta <= 0:
        return
    key = f"{panel.id}:{client.remote_client_id}:{snapshot.id}"
    db.flush()
    exists = db.scalar(select(UsageLedger).where(UsageLedger.idempotency_key == key))
    if exists:
        return
    subscription = None
    if client.user_id:
        subscription = db.scalar(
            select(UserSubscription)
            .where(UserSubscription.user_id == client.user_id, UserSubscription.status == "active")
            .order_by(UserSubscription.expires_at.desc())
        )
    db.add(
        UsageLedger(
            user_subscription_id=subscription.id if subscription else None,
            panel_client_id=client.id,
            delta_bytes=delta,
            source_snapshot_id=snapshot.id,
            idempotency_key=key,
            created_at=utcnow(),
        )
    )
    if subscription:
        subscription.used_bytes = (subscription.used_bytes or 0) + delta


def sync_panel(db: Session, panel_id: str) -> dict:
    panel = db.get(Panel, panel_id)
    if not panel:
        raise RuntimeError("面板不存在")
    run = PanelSyncRun(panel_id=panel.id, sync_type="full", status="running", started_at=utcnow())
    db.add(run)
    db.flush()
    adapter = adapter_from_panel(panel)
    summary = {"inbounds": 0, "clients": 0, "snapshots": 0, "ledger_deltas": 0, "errors": []}
    try:
        health = adapter.health_check()
        if not health.auth_ok:
            raise RuntimeError(health.error or "面板认证失败")
        if health.version:
            panel.version = health.version
        inbounds = adapter.list_inbounds()
        summary["inbounds"] = len(inbounds)
        now = utcnow()
        for item in inbounds:
            inbound = db.scalar(select(Inbound).where(Inbound.panel_id == panel.id, Inbound.remote_id == item.remote_id))
            if not inbound:
                inbound = Inbound(panel_id=panel.id, remote_id=item.remote_id)
                db.add(inbound)
            inbound.protocol = item.protocol
            inbound.port = item.port
            inbound.remark = item.remark
            inbound.raw_snapshot_json = json.dumps(item.raw, ensure_ascii=False, default=str)[:200_000]
            db.flush()
            for client_data in item.clients:
                email = str(client_data.get("email") or client_data.get("id") or "")
                remote_client_id = str(client_data.get("id") or email)
                if not remote_client_id:
                    continue
                pc = db.scalar(
                    select(PanelClient).where(
                        PanelClient.panel_id == panel.id,
                        PanelClient.remote_client_id == remote_client_id,
                    )
                )
                if not pc:
                    pc = PanelClient(panel_id=panel.id, remote_client_id=remote_client_id)
                    db.add(pc)
                pc.inbound_id = inbound.id
                pc.email = email
                pc.enabled = bool(client_data.get("enable", True))
                pc.expiry_at = _parse_epoch(client_data.get("expiryTime"))
                pc.total_bytes = int(client_data.get("totalGB") or 0)
                up = int(client_data.get("up") or 0)
                down = int(client_data.get("down") or 0)
                reset = up < pc.last_seen_up or down < pc.last_seen_down
                if reset:
                    pc.counter_epoch += 1
                delta_up = 0 if reset else up - pc.last_seen_up
                delta_down = 0 if reset else down - pc.last_seen_down
                pc.last_seen_up = up
                pc.last_seen_down = down
                pc.last_synced_at = now
                db.flush()
                snapshot = UsageSnapshot(
                    panel_client_id=pc.id,
                    upload_bytes=up,
                    download_bytes=down,
                    observed_at=now,
                    counter_epoch=pc.counter_epoch,
                )
                db.add(snapshot)
                db.flush()
                delta = max(delta_up, 0) + max(delta_down, 0)
                _record_usage(db, panel, pc, snapshot, delta)
                if delta:
                    summary["ledger_deltas"] += 1
                summary["clients"] += 1
                summary["snapshots"] += 1
        panel.last_sync_at = now
        panel.last_error = None
        run.status = "succeeded"
        run.summary_json = json.dumps(summary, ensure_ascii=False)
        run.finished_at = utcnow()
        audit(db, action="panel.sync", resource_type="panel", resource_id=panel.id, detail=summary)
        db.commit()
        return summary
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        run = db.get(PanelSyncRun, run.id)
        if run:
            run.status = "failed"
            run.error_message = str(exc)[:2000]
            run.finished_at = utcnow()
            panel = db.get(Panel, panel_id)
            if panel:
                panel.last_error = str(exc)[:2000]
            db.commit()
        raise
    finally:
        adapter.close()



