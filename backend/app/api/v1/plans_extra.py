from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.pagination import PageDep, paginated
from app.db.session import get_db
from app.models.billing import Plan, UserSubscription
from app.models.user import User
from app.schemas import PlanRead

router = APIRouter()


@router.get("/plans/{plan_id}/subscriptions", tags=["plans"])
def plan_subscriptions(plan_id: str, params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise __import__("fastapi").HTTPException(status_code=404, detail="套餐不存在")
    stmt = select(UserSubscription).where(UserSubscription.plan_id == plan_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(UserSubscription.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated(
        [
            {"id": r.id, "user_id": r.user_id, "status": r.status, "expires_at": r.expires_at,
             "quota_bytes": r.quota_bytes, "used_bytes": r.used_bytes}
            for r in rows
        ],
        total,
        params,
    )
