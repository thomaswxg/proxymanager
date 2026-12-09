from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.converter.converters import convert
from app.adapters.subscription.parsers import NodeDTO
from app.core.auth import get_current_user, is_admin, require_admin
from app.core.pagination import PageDep, paginated
from app.core.security import decrypt_secret, hash_token, new_opaque_token, sign_payload, verify_signature
from app.core.time import ensure_utc, utcnow
from app.db.session import get_db
from app.models.billing import Order, PaymentTransaction, Plan, PlanVersion, SubscriptionEntitlement, UserSubscription, UserSubscriptionToken
from app.models.node import Node, NodeGroupNode, NodeSource
from app.models.user import User
from app.schemas import (
    GrantSubscriptionRequest,
    OrderCreate,
    OrderRead,
    PaymentCallback,
    PlanCreate,
    PlanRead,
    UserSubscriptionRead,
)
from app.services.audit import audit

router = APIRouter()
portal_router = APIRouter()


# --- Plans ---
@router.get("/plans", tags=["plans"])
def list_plans(params: PageDep, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Plan).where(Plan.deleted_at.is_(None))
    if not is_admin(_):
        stmt = stmt.where(Plan.status == "active")
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Plan.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([PlanRead.model_validate(p) for p in rows], total, params)


@router.post("/plans", response_model=PlanRead, tags=["plans"])
def create_plan(payload: PlanCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Plan).where(Plan.name == payload.name)):
        raise HTTPException(status_code=409, detail="套餐名称已存在")
    plan = Plan(
        name=payload.name,
        description=payload.description,
        duration_days=payload.duration_days,
        traffic_limit_bytes=payload.traffic_limit_bytes,
        speed_limit_mbps=payload.speed_limit_mbps,
        device_limit=payload.device_limit,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        status=payload.status,
        node_scope_json=json.dumps(payload.node_scope, ensure_ascii=False),
    )
    db.add(plan)
    db.flush()
    db.add(
        PlanVersion(
            plan_id=plan.id,
            version=1,
            snapshot_json=json.dumps(payload.model_dump(), ensure_ascii=False),
            created_at=utcnow(),
        )
    )
    audit(db, action="plan.create", actor_id=admin.id, actor_email=admin.email, resource_type="plan", detail={"name": payload.name})
    db.commit()
    db.refresh(plan)
    return PlanRead.model_validate(plan)


@router.patch("/plans/{plan_id}", response_model=PlanRead, tags=["plans"])
def update_plan(plan_id: str, payload: PlanCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="套餐不存在")
    latest = db.scalar(select(func.max(PlanVersion.version)).where(PlanVersion.plan_id == plan.id)) or 1
    for field, value in payload.model_dump(exclude={"node_scope"}).items():
        setattr(plan, field, value)
    plan.node_scope_json = json.dumps(payload.node_scope, ensure_ascii=False)
    db.add(PlanVersion(plan_id=plan.id, version=latest + 1, snapshot_json=json.dumps(payload.model_dump(), ensure_ascii=False), created_at=utcnow()))
    audit(db, action="plan.update", actor_id=admin.id, actor_email=admin.email, resource_type="plan", resource_id=plan.id)
    db.commit()
    db.refresh(plan)
    return PlanRead.model_validate(plan)


# --- Grant subscription ---
@router.post("/subscriptions/grant", tags=["subscriptions"])
def grant_subscription(payload: GrantSubscriptionRequest, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, payload.user_id)
    plan = db.get(Plan, payload.plan_id)
    if not user or not plan:
        raise HTTPException(status_code=404, detail="用户或套餐不存在")
    now = utcnow()
    sub = UserSubscription(
        user_id=user.id,
        plan_id=plan.id,
        plan_snapshot_json=json.dumps({k: getattr(plan, k) for k in ("name", "duration_days", "traffic_limit_bytes", "speed_limit_mbps", "device_limit")}, default=str),
        starts_at=now,
        expires_at=now + timedelta(days=plan.duration_days),
        quota_bytes=plan.traffic_limit_bytes,
        used_bytes=0,
        speed_limit_mbps=plan.speed_limit_mbps,
        device_limit=plan.device_limit,
        status="active",
    )
    db.add(sub)
    db.flush()
    for node_id in payload.node_ids:
        db.add(SubscriptionEntitlement(user_subscription_id=sub.id, node_id=node_id))
    for group_id in payload.group_ids:
        db.add(SubscriptionEntitlement(user_subscription_id=sub.id, group_id=group_id))
    if not payload.node_ids and not payload.group_ids:
        for node_id in db.scalars(select(Node.id)).all():
            db.add(SubscriptionEntitlement(user_subscription_id=sub.id, node_id=node_id))
    audit(db, action="subscription.grant", actor_id=admin.id, actor_email=admin.email, resource_type="subscription", detail={"user_id": user.id, "plan_id": plan.id})
    db.commit()
    return {"subscription_id": sub.id}


@router.get("/subscriptions", tags=["subscriptions"])
def list_subscriptions(params: PageDep, user_id: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(UserSubscription)
    if user_id:
        stmt = stmt.where(UserSubscription.user_id == user_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(UserSubscription.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([UserSubscriptionRead.model_validate(s) for s in rows], total, params)


# --- Portal ---
def _active_subscription(db: Session, user: User) -> UserSubscription | None:
    now = utcnow()
    return db.scalar(
        select(UserSubscription)
        .where(UserSubscription.user_id == user.id, UserSubscription.status == "active")
        .order_by(UserSubscription.expires_at.desc())
    )


def _entitled_nodes(db: Session, sub: UserSubscription) -> list[Node]:
    ids: set[str] = set()
    group_ids: set[str] = set()
    for ent in sub.entitlements:
        if ent.node_id:
            ids.add(ent.node_id)
        if ent.group_id:
            group_ids.add(ent.group_id)
    if group_ids:
        ids.update(db.scalars(select(NodeGroupNode.node_id).where(NodeGroupNode.group_id.in_(group_ids))).all())
    if not ids:
        return []
    return db.scalars(select(Node).where(Node.id.in_(ids), Node.deleted_at.is_(None), Node.enabled.is_(True), Node.status == "active")).all()


def _node_dto(node: Node) -> NodeDTO:
    secrets = {}
    raw = decrypt_secret(node.credential_ciphertext)
    if raw:
        try:
            secrets = json.loads(raw)
        except json.JSONDecodeError:
            secrets = {}
    return NodeDTO(
        name=node.name,
        protocol=node.protocol,
        server=node.server,
        port=node.port,
        secrets=secrets,
        tls_enabled=node.tls_enabled,
        sni=node.sni,
        transport=node.transport,
        network_options=json.loads(node.network_options_json or "{}"),
        security_options=json.loads(node.security_options_json or "{}"),
    )


@portal_router.get("/portal/overview", tags=["portal"])
def portal_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sub = _active_subscription(db, user)
    nodes = _entitled_nodes(db, sub) if sub else []
    return {
        "user": {"id": user.id, "email": user.email, "display_name": user.display_name, "status": user.status},
        "subscription": UserSubscriptionRead.model_validate(sub) if sub else None,
        "node_count": len(nodes),
        "recent_sync": sub.plan_snapshot_json if sub else None,
    }


@portal_router.get("/portal/subscription", tags=["portal"])
def portal_subscription(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sub = _active_subscription(db, user)
    if not sub:
        raise HTTPException(status_code=404, detail="当前没有有效套餐")
    nodes = _entitled_nodes(db, sub)
    return {
        "subscription": UserSubscriptionRead.model_validate(sub),
        "nodes": [
            {"id": n.id, "name": n.name, "protocol": n.protocol, "server": n.server, "port": n.port,
             "latency_ms": n.latency_ms, "latency_status": n.latency_status, "region": n.region}
            for n in nodes
        ],
    }


@portal_router.get("/portal/tokens", tags=["portal"])
def list_tokens(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserSubscriptionToken).where(UserSubscriptionToken.user_id == user.id).order_by(UserSubscriptionToken.created_at.desc())).all()
    return [
        {"id": r.id, "prefix": r.token_prefix, "status": r.status, "expires_at": r.expires_at, "last_used_at": r.last_used_at}
        for r in rows
    ]


@portal_router.post("/portal/tokens", tags=["portal"])
def create_token(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    raw = new_opaque_token("sub")
    token = UserSubscriptionToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        token_prefix=raw[:10],
        status="active",
        created_at=utcnow(),
    )
    db.add(token)
    audit(db, action="subscription_token.create", actor_id=user.id, actor_email=user.email, resource_type="subscription_token")
    db.commit()
    return {"id": token.id, "token": raw, "note": "请立即保存；服务端只保存哈希"}


@portal_router.delete("/portal/tokens/{token_id}", tags=["portal"])
def revoke_token(token_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    token = db.get(UserSubscriptionToken, token_id)
    if not token or token.user_id != user.id:
        raise HTTPException(status_code=404, detail="令牌不存在")
    token.status = "revoked"
    audit(db, action="subscription_token.revoke", actor_id=user.id, actor_email=user.email, resource_type="subscription_token", resource_id=token.id)
    db.commit()
    return {"status": "ok"}


def _token_subscription(db: Session, raw: str) -> UserSubscriptionToken:
    token = db.scalar(select(UserSubscriptionToken).where(UserSubscriptionToken.token_hash == hash_token(raw)))
    if not token or token.status != "active":
        raise HTTPException(status_code=401, detail="订阅令牌无效")
    if ensure_utc(token.expires_at) and ensure_utc(token.expires_at) < utcnow():
        token.status = "expired"
        db.commit()
        raise HTTPException(status_code=401, detail="订阅令牌已过期")
    token.last_used_at = utcnow()
    db.commit()
    return token


@portal_router.get("/sub/{raw_token}", tags=["subscription-output"])
def subscription_output(raw_token: str, fmt: str = Query("base64"), db: Session = Depends(get_db)):
    token = _token_subscription(db, raw_token)
    user = db.get(User, token.user_id)
    sub = _active_subscription(db, user) if user else None
    if not user or not sub:
        raise HTTPException(status_code=403, detail="无有效套餐")
    if ensure_utc(sub.expires_at) and ensure_utc(sub.expires_at) < utcnow():
        raise HTTPException(status_code=403, detail="套餐已过期")
    if sub.quota_bytes is not None and sub.used_bytes >= sub.quota_bytes:
        raise HTTPException(status_code=403, detail="流量已用尽")
    nodes = [_node_dto(n) for n in _entitled_nodes(db, sub)]
    try:
        result = convert(nodes, fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    headers = {"Content-Disposition": f'attachment; filename="subscription.{fmt}"'}
    return Response(content=result.content, media_type=result.content_type, headers=headers)


@portal_router.get("/portal/orders", tags=["portal"])
def portal_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    return [OrderRead.model_validate(o) for o in rows]


@portal_router.post("/portal/orders", response_model=OrderRead, tags=["portal"])
def create_order(payload: OrderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = db.get(Plan, payload.plan_id)
    if not plan or plan.status != "active":
        raise HTTPException(status_code=400, detail="套餐不可购买")
    order_no = f"PM{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{secrets.randbelow(10000):04d}"
    order = Order(
        order_no=order_no,
        user_id=user.id,
        plan_id=plan.id,
        plan_snapshot_json=json.dumps(PlanRead.model_validate(plan).model_dump(), ensure_ascii=False, default=str),
        amount_minor=plan.amount_minor,
        currency=plan.currency,
        status="pending_payment",
    )
    db.add(order)
    audit(db, action="order.create", actor_id=user.id, actor_email=user.email, resource_type="order", detail={"order_no": order_no})
    db.commit()
    db.refresh(order)
    return OrderRead.model_validate(order)


@router.get("/orders", tags=["orders"])
def admin_orders(params: PageDep, status_filter: str | None = Query(None, alias="status"), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Order)
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Order.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([OrderRead.model_validate(o) for o in rows], total, params)


@router.post("/payments/mock/callback", tags=["payments"])
def mock_callback(payload: PaymentCallback, request: Request, db: Session = Depends(get_db)):
    """Simulated provider webhook. Requires HMAC signature header X-Mock-Signature."""
    body = json.dumps(payload.model_dump(), separators=(",", ":"), ensure_ascii=False).encode()
    signature = request.headers.get("x-mock-signature", "")
    if not verify_signature(body, signature):
        raise HTTPException(status_code=400, detail="签名校验失败")
    order = db.scalar(select(Order).where(Order.order_no == payload.order_no))
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if payload.amount_minor != order.amount_minor or payload.currency != order.currency:
        raise HTTPException(status_code=400, detail="金额或币种不匹配")
    existing = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.provider == "mock",
            PaymentTransaction.provider_trade_no == payload.provider_trade_no,
        )
    )
    if existing:
        return {"status": "duplicate", "order_status": order.status}
    tx = PaymentTransaction(
        order_id=order.id,
        provider="mock",
        provider_trade_no=payload.provider_trade_no,
        status="succeeded",
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        raw_event_json=json.dumps(payload.model_dump(), ensure_ascii=False),
        verified_at=utcnow(),
    )
    db.add(tx)
    if payload.status == "paid":
        order.status = "paid"
        order.provider = "mock"
        order.provider_trade_no = payload.provider_trade_no
        order.paid_at = utcnow()
        order.status = "fulfilled"
        order.fulfilled_at = utcnow()
        plan = db.get(Plan, order.plan_id) if order.plan_id else None
        if plan:
            now = utcnow()
            sub = UserSubscription(
                user_id=order.user_id,
                plan_id=plan.id,
                plan_snapshot_json=order.plan_snapshot_json,
                starts_at=now,
                expires_at=now + timedelta(days=plan.duration_days),
                quota_bytes=plan.traffic_limit_bytes,
                used_bytes=0,
                speed_limit_mbps=plan.speed_limit_mbps,
                device_limit=plan.device_limit,
                status="active",
            )
            db.add(sub)
            db.flush()
            for node_id in db.scalars(select(Node.id)).all():
                db.add(SubscriptionEntitlement(user_subscription_id=sub.id, node_id=node_id))
    audit(db, action="payment.mock.callback", resource_type="order", resource_id=order.id, detail={"trade_no": payload.provider_trade_no})
    db.commit()
    return {"status": "ok", "order_status": order.status}


@router.post("/payments/mock/sign", tags=["payments"])
def mock_sign(payload: PaymentCallback):
    body = json.dumps(payload.model_dump(), separators=(",", ":"), ensure_ascii=False).encode()
    return {"signature": sign_payload(body)}

