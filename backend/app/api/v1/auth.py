from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select

from app.core.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    is_admin,
    require_admin,
    user_permissions,
    verify_password,
)
from app.core.pagination import PageDep, paginated
from app.core.time import utcnow
from app.core.throttle import login_throttle
from app.models.user import Permission, Role, User
from app.schemas import (
    LoginRequest,
    MeResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    TokenResponse,
    UserCreate,
    UserRead,
    UserUpdate,
)
from app.services.audit import audit
from app.db.session import get_db
from sqlalchemy.orm import Session

router = APIRouter()


def user_to_read(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status,
        last_login_at=user.last_login_at,
        roles=[r.name for r in user.roles],
    )


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    throttle_key = f"{client_ip}:{payload.email.lower()}"
    remaining = login_throttle.check(throttle_key)
    if remaining:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"登录失败次数过多，请 {remaining} 秒后重试",
        )
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        login_throttle.record_failure(throttle_key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="邮箱或密码错误")
    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被冻结")
    login_throttle.reset(throttle_key)
    user.last_login_at = utcnow()
    audit(db, action="auth.login", actor_id=user.id, actor_email=user.email, ip_address=request.client.host if request.client else None)
    db.commit()
    return TokenResponse(access_token=create_access_token(user.id), user=user_to_read(user))


@router.post("/auth/logout", tags=["auth"])
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    audit(db, action="auth.logout", actor_id=user.id, actor_email=user.email)
    db.commit()
    return {"status": "ok"}


@router.get("/me", response_model=MeResponse, tags=["auth"])
def me(user: User = Depends(get_current_user)):
    return MeResponse(user=user_to_read(user), permissions=sorted(user_permissions(user)))


@router.get("/users", response_model=dict, tags=["users"])
def list_users(
    params: PageDep,
    q: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.deleted_at.is_(None))
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%"))
    if status_filter:
        stmt = stmt.where(User.status == status_filter)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(stmt.order_by(User.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([user_to_read(u) for u in users], total, params)


@router.post("/users", response_model=UserRead, tags=["users"])
def create_user(payload: UserCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == payload.email.lower())):
        raise HTTPException(status_code=409, detail="邮箱已存在")
    role = db.scalar(select(Role).where(Role.name == payload.role))
    if not role:
        raise HTTPException(status_code=400, detail="角色不存在")
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        status="active",
        roles=[role],
    )
    db.add(user)
    audit(db, action="user.create", actor_id=admin.id, actor_email=admin.email, resource_type="user", detail={"email": payload.email})
    db.commit()
    db.refresh(user)
    return user_to_read(user)


@router.patch("/users/{user_id}", response_model=UserRead, tags=["users"])
def update_user(user_id: str, payload: UserUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if payload.display_name is not None:
        user.display_name = payload.display_name
    if payload.password:
        user.password_hash = hash_password(payload.password)
    if payload.status:
        user.status = payload.status
    if payload.role:
        role = db.scalar(select(Role).where(Role.name == payload.role))
        if not role:
            raise HTTPException(status_code=400, detail="角色不存在")
        user.roles = [role]
    audit(db, action="user.update", actor_id=admin.id, actor_email=admin.email, resource_type="user", resource_id=user.id)
    db.commit()
    db.refresh(user)
    return user_to_read(user)


@router.get("/roles", tags=["users"])
def list_roles(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    roles = db.scalars(select(Role).order_by(Role.name)).all()
    return [{"id": r.id, "name": r.name, "description": r.description, "permissions": [p.code for p in r.permissions]} for r in roles]





# --- Public registration ---
@router.post("/auth/register", response_model=TokenResponse, tags=["auth"])
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    throttle_key = f"register:{client_ip}"
    remaining = login_throttle.check(throttle_key)
    if remaining:
        raise HTTPException(status_code=429, detail=f"注册过于频繁，请 {remaining} 秒后重试")
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        login_throttle.record_failure(throttle_key)
        raise HTTPException(status_code=409, detail="该邮箱已注册")
    role = db.scalar(select(Role).where(Role.name == "user"))
    if not role:
        raise HTTPException(status_code=500, detail="系统未初始化")
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name or email.split("@")[0],
        status="active",
        roles=[role],
    )
    db.add(user)
    db.flush()
    login_throttle.reset(throttle_key)
    audit(db, action="auth.register", actor_id=user.id, actor_email=email, ip_address=client_ip)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id), user=user_to_read(user))


# --- Password reset (dev token flow, no mail server required) ---
@router.post("/auth/password-reset", tags=["auth"])
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    email = payload.email.lower()
    user = db.scalar(select(User).where(User.email == email))
    # Always return ok to avoid account enumeration.
    if not user or user.status != "active":
        return {"status": "ok", "message": "如果该邮箱存在，重置链接已发送"}
    import secrets as _secrets

    raw = _secrets.token_urlsafe(24)
    from app.core.security import encrypt_secret

    user.reset_token_ciphertext = encrypt_secret(raw)
    user.reset_token_expires_at = utcnow() + timedelta(minutes=30)
    audit(db, action="auth.password_reset.request", actor_email=email)
    db.commit()
    return {"status": "ok", "message": "如果该邮箱存在，重置链接已发送", "reset_token": raw}


@router.post("/auth/password-reset/confirm", tags=["auth"])
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    from app.core.security import decrypt_secret
    from app.models.user import User as _U

    users = db.scalars(select(_U).where(_U.reset_token_ciphertext.is_not(None))).all()
    target = None
    for u in users:
        try:
            if decrypt_secret(u.reset_token_ciphertext) == payload.token:
                if u.reset_token_expires_at and u.reset_token_expires_at < utcnow():
                    raise HTTPException(status_code=400, detail="重置链接已过期")
                target = u
                break
        except Exception:  # noqa: BLE001
            continue
    if not target:
        raise HTTPException(status_code=400, detail="重置链接无效")
    target.password_hash = hash_password(payload.new_password)
    target.reset_token_ciphertext = None
    target.reset_token_expires_at = None
    audit(db, action="auth.password_reset.confirm", actor_email=target.email)
    db.commit()
    return {"status": "ok", "message": "密码已重置，请使用新密码登录"}
