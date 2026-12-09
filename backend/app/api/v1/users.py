from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.pagination import PageDep, paginated
from app.core.auth import hash_password
from app.core.time import utcnow
from app.db.session import get_db
from app.models.panel import PanelClient
from app.schemas import UserCreate, UserRead, UserUpdate
from app.models.user import Role, User
from app.services.audit import audit

router = APIRouter()


def _read(user: User) -> UserRead:
    return UserRead(
        id=user.id, email=user.email, display_name=user.display_name,
        status=user.status, roles=[r.name for r in user.roles], last_login_at=user.last_login_at,
    )


@router.get("/users/{user_id}/overview", tags=["users"])
def user_overview(user_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    clients = db.scalars(select(PanelClient).where(PanelClient.user_id == user_id)).all()
    return {
        "user": _read(user),
        "panel_clients": [
            {"id": c.id, "panel_id": c.panel_id, "email": c.email, "enabled": c.enabled,
             "total_bytes": c.total_bytes, "last_seen_up": c.last_seen_up, "last_seen_down": c.last_seen_down}
            for c in clients
        ],
        "subscription_count": len(user.subscriptions),
    }


@router.post("/users/{user_id}/reset-password", tags=["users"])
def reset_password(user_id: str, payload: dict, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    password = str(payload.get("password") or "")
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="密码至少 8 位")
    user.password_hash = hash_password(password)
    audit(db, action="user.reset_password", actor_id=admin.id, actor_email=admin.email, resource_type="user", resource_id=user.id)
    db.commit()
    return {"status": "ok"}


@router.get("/audit-logs", tags=["system"])
def audit_logs(params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    from app.models.billing import AuditLog

    stmt = select(AuditLog)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated(
        [
            {"id": r.id, "action": r.action, "actor_email": r.actor_email, "resource_type": r.resource_type,
             "resource_id": r.resource_id, "created_at": r.created_at}
            for r in rows
        ],
        total,
        params,
    )

