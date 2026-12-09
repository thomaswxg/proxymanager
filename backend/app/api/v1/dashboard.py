from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.db.session import get_db
from app.models.billing import AuditLog, Job, Order
from app.models.node import Node, SourceRefreshRun, SubscriptionSource
from app.models.panel import Panel, PanelClient
from app.models.user import User

router = APIRouter()


@router.get("/dashboard", tags=["dashboard"])
def dashboard(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    node_total = db.scalar(select(func.count()).select_from(Node).where(Node.deleted_at.is_(None))) or 0
    node_active = db.scalar(select(func.count()).select_from(Node).where(Node.deleted_at.is_(None), Node.enabled.is_(True))) or 0
    source_total = db.scalar(select(func.count()).select_from(SubscriptionSource).where(SubscriptionSource.deleted_at.is_(None))) or 0
    source_error = db.scalar(
        select(func.count()).select_from(SubscriptionSource).where(SubscriptionSource.last_error_code.isnot(None))
    ) or 0
    panel_total = db.scalar(select(func.count()).select_from(Panel).where(Panel.deleted_at.is_(None))) or 0
    panel_error = db.scalar(select(func.count()).select_from(Panel).where(Panel.last_error.isnot(None))) or 0
    client_total = db.scalar(select(func.count()).select_from(PanelClient)) or 0
    user_total = db.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None))) or 0
    order_total = db.scalar(select(func.count()).select_from(Order)) or 0
    revenue = db.scalar(select(func.coalesce(func.sum(Order.amount_minor), 0)).where(Order.status == "fulfilled")) or 0
    pending_jobs = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"]))) or 0

    recent_runs = db.scalars(select(SourceRefreshRun).order_by(SourceRefreshRun.created_at.desc()).limit(5)).all()
    recent_audit = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(8)).all()
    return {
        "nodes": {"total": node_total, "active": node_active, "disabled": node_total - node_active},
        "sources": {"total": source_total, "error": source_error},
        "panels": {"total": panel_total, "error": panel_error, "clients": client_total},
        "users": {"total": user_total},
        "orders": {"total": order_total, "revenue_minor": int(revenue)},
        "pending_jobs": pending_jobs,
        "recent_runs": [
            {"id": r.id, "source_id": r.source_id, "status": r.status, "parsed": r.parsed_count,
             "failed": r.failed_count, "created_at": r.created_at}
            for r in recent_runs
        ],
        "recent_audit": [
            {"id": a.id, "action": a.action, "actor_email": a.actor_email, "created_at": a.created_at}
            for a in recent_audit
        ],
    }
