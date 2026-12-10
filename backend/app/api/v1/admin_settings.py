from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, hash_password, require_admin, verify_password
from app.core.config import settings
from app.core.security import encrypt_secret
from app.db.session import get_db
from app.models.setting import Setting
from app.models.user import User
from app.services.audit import audit

router = APIRouter()

SETTING_KEYS = {"secret_key", "encryption_key"}


class SecretRotate(BaseModel):
    key: str = Field(pattern="^(secret_key|encryption_key)$")
    value: str = Field(min_length=16, max_length=500)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=200)


class SettingRead(BaseModel):
    key: str
    updated_at: str | None = None
    updated_by: str | None = None


def _read(s: Setting) -> SettingRead:
    return SettingRead(key=s.key, updated_by=s.updated_by)


@router.get("/admin/settings", tags=["settings"])
def list_settings(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Setting).where(Setting.deleted_at.is_(None))).all()
    known = {r.key: _read(r) for r in rows}
    known.setdefault("secret_key", SettingRead(key="secret_key"))
    known.setdefault("encryption_key", SettingRead(key="encryption_key"))
    return {"items": list(known.values()), "note": "值为敏感信息，只写不读"}


@router.put("/admin/settings/{key}", tags=["settings"])
def upsert_setting(key: str, payload: SecretRotate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if key not in SETTING_KEYS or payload.key != key:
        raise HTTPException(status_code=400, detail="不支持的设置项")
    row = db.get(Setting, key)
    if not row or row.deleted_at:
        row = Setting(key=key, updated_by=admin.email)
        db.add(row)
    row.value = encrypt_secret(payload.value)
    row.updated_by = admin.email
    audit(db, action="setting.update", actor_id=admin.id, actor_email=admin.email, resource_type="setting", resource_id=key, detail={"key": key})
    db.commit()
    return {"status": "ok", "message": "已保存，重启服务后生效"}


@router.post("/auth/change-password", tags=["auth"])
def change_password(payload: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码错误")
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")
    user.password_hash = hash_password(payload.new_password)
    audit(db, action="auth.password_change", actor_id=user.id, actor_email=user.email)
    db.commit()
    return {"status": "ok", "message": "密码已修改"}
