from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.pagination import PageDep, paginated
from app.core.security import encrypt_secret
from app.core.time import utcnow
from app.db.session import get_db
from app.models.billing import Job
from app.models.panel import Inbound, Panel, PanelClient, PanelSyncRun
from app.models.user import User
from app.schemas import PanelClientRead, PanelCreate, PanelRead, PanelUpdate
from app.services.audit import audit
from app.services.fetcher import validate_panel_url
from app.services.jobs import job_runner
from app.services.panels import sync_panel, test_panel

router = APIRouter()


def panel_to_read(panel: Panel) -> PanelRead:
    return PanelRead(
        id=panel.id, name=panel.name, base_url=panel.base_url, auth_mode=panel.auth_mode,
        tls_verify=panel.tls_verify, timeout_seconds=panel.timeout_seconds, version=panel.version,
        enabled=panel.enabled, readonly=panel.readonly, last_sync_at=panel.last_sync_at, last_error=panel.last_error,
    )


@router.get("/panels", tags=["panels"])
def list_panels(params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Panel).where(Panel.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Panel.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([panel_to_read(p) for p in rows], total, params)


@router.post("/panels", response_model=PanelRead, tags=["panels"])
def create_panel(payload: PanelCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        validate_panel_url(payload.base_url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if db.scalar(select(Panel).where(Panel.name == payload.name)):
        raise HTTPException(status_code=409, detail="面板名称已存在")
    panel = Panel(
        name=payload.name,
        base_url=payload.base_url.rstrip("/"),
        auth_mode=payload.auth_mode,
        credential_ciphertext=encrypt_secret(payload.credential) if payload.credential else None,
        tls_verify=payload.tls_verify,
        timeout_seconds=payload.timeout_seconds,
        enabled=True,
        readonly=True,
    )
    db.add(panel)
    audit(db, action="panel.create", actor_id=admin.id, actor_email=admin.email, resource_type="panel", detail={"name": payload.name})
    db.commit()
    db.refresh(panel)
    return panel_to_read(panel)


@router.patch("/panels/{panel_id}", response_model=PanelRead, tags=["panels"])
def update_panel(panel_id: str, payload: PanelUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    panel = db.get(Panel, panel_id)
    if not panel or panel.deleted_at:
        raise HTTPException(status_code=404, detail="面板不存在")
    for field in ("name", "base_url", "tls_verify", "enabled", "timeout_seconds"):
        value = getattr(payload, field)
        if value is not None:
            setattr(panel, field, value)
    if payload.credential is not None:
        panel.credential_ciphertext = encrypt_secret(payload.credential)
    audit(db, action="panel.update", actor_id=admin.id, actor_email=admin.email, resource_type="panel", resource_id=panel.id)
    db.commit()
    db.refresh(panel)
    return panel_to_read(panel)


@router.delete("/panels/{panel_id}", tags=["panels"])
def delete_panel(panel_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    panel = db.get(Panel, panel_id)
    if not panel:
        raise HTTPException(status_code=404, detail="面板不存在")
    panel.deleted_at = utcnow()
    panel.enabled = False
    audit(db, action="panel.delete", actor_id=admin.id, actor_email=admin.email, resource_type="panel", resource_id=panel.id)
    db.commit()
    return {"status": "ok"}


@router.post("/panels/{panel_id}/test", tags=["panels"])
def check_panel(panel_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    panel = db.get(Panel, panel_id)
    if not panel:
        raise HTTPException(status_code=404, detail="面板不存在")
    return test_panel(db, panel)


@router.post("/panels/{panel_id}/sync", status_code=202, tags=["panels"])
def start_sync(panel_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    panel = db.get(Panel, panel_id)
    if not panel:
        raise HTTPException(status_code=404, detail="面板不存在")
    job = Job(job_type="panel.sync", status="queued", payload_json=json.dumps({"panel_id": panel_id}), created_at=utcnow())
    db.add(job)
    db.flush()

    def task(session: Session) -> dict:
        return sync_panel(session, panel_id)

    db.commit()
    job_runner.submit(job.id, task)
    audit(db, action="panel.sync.request", actor_id=admin.id, actor_email=admin.email, resource_type="panel", resource_id=panel_id, detail={"job_id": job.id})
    db.commit()
    return {"job_id": job.id}


@router.get("/panels/{panel_id}/inbounds", tags=["panels"])
def list_inbounds(panel_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Inbound).where(Inbound.panel_id == panel_id).order_by(Inbound.port)).all()
    return [
        {"id": i.id, "remote_id": i.remote_id, "protocol": i.protocol, "port": i.port, "remark": i.remark}
        for i in rows
    ]


@router.get("/panels/{panel_id}/clients", tags=["panels"])
def list_clients(
    panel_id: str,
    params: PageDep,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(PanelClient).where(PanelClient.panel_id == panel_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(PanelClient.email).offset(params.offset).limit(params.page_size)).all()
    return paginated([PanelClientRead.model_validate(r) for r in rows], total, params)


@router.patch("/panel-clients/{client_id}/map-user", tags=["panels"])
def map_client_user(client_id: str, user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    client = db.get(PanelClient, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="面板客户端不存在")
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    client.user_id = user.id
    audit(db, action="panel_client.map_user", actor_id=admin.id, actor_email=admin.email, resource_type="panel_client", resource_id=client.id, detail={"user_id": user.id})
    db.commit()
    return {"status": "ok"}


@router.get("/panels/{panel_id}/runs", tags=["panels"])
def panel_runs(panel_id: str, params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(PanelSyncRun).where(PanelSyncRun.panel_id == panel_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(PanelSyncRun.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated(
        [
            {"id": r.id, "status": r.status, "sync_type": r.sync_type, "started_at": r.started_at,
             "finished_at": r.finished_at, "summary": json.loads(r.summary_json) if r.summary_json else None,
             "error_message": r.error_message}
            for r in rows
        ],
        total,
        params,
    )

