from app.services.panels import _parse_epoch
from app.adapters.subscription.parsers import parse_uri, NodeDTO


def test_parse_epoch_milliseconds():
    from datetime import timezone
    dt = _parse_epoch(1_700_000_000_000)
    assert dt is not None and dt.tzinfo == timezone.utc
    assert _parse_epoch(0) is None


def test_ledger_delta_after_reset_uses_epoch(client, auth_headers):
    from app.db.session import SessionLocal
    from app.models.billing import UsageLedger
    from app.services.panels import _record_usage
    from app.models.panel import Panel, PanelClient, UsageSnapshot

    db = SessionLocal()
    try:
        panel = Panel(name="ledger-panel", base_url="https://panel.example.com")
        db.add(panel)
        db.flush()
        pc = PanelClient(panel_id=panel.id, remote_client_id="c1", last_seen_up=100, last_seen_down=200)
        db.add(pc)
        db.flush()
        snap = UsageSnapshot(panel_client_id=pc.id, upload_bytes=150, download_bytes=260)
        db.add(snap)
        db.flush()
        _record_usage(db, panel, pc, snap, 110)
        _record_usage(db, panel, pc, snap, 110)  # duplicate must be ignored
        db.commit()
        rows = db.query(UsageLedger).all()
        assert len(rows) == 1
        assert rows[0].delta_bytes == 110
    finally:
        db.close()
