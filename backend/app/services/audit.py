from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.billing import AuditLog


def audit(
    db: Session,
    *,
    action: str,
    actor_id: str | None = None,
    actor_email: str | None = None,
    resource_type: str = "",
    resource_id: str | None = None,
    detail: dict | None = None,
    ip_address: str | None = None,
) -> None:
    import json

    db.add(
        AuditLog(
            actor_id=actor_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail_json=json.dumps(detail or {}, ensure_ascii=False, default=str),
            ip_address=ip_address,
            created_at=utcnow(),
        )
    )
