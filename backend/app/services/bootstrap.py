from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import hash_password
from app.models.user import Permission, Role, User

ROLE_DEFS = {
    "super_admin": {
        "description": "超级管理员：全站配置与最高权限",
        "permissions": ["*"],
    },
    "ops_admin": {
        "description": "运营管理员：节点、用户、套餐与订单",
        "permissions": ["nodes:*", "sources:*", "panels:*", "users:*", "plans:*", "orders:*", "subscriptions:*"],
    },
    "readonly_ops": {
        "description": "只读运维：查看节点、同步和任务状态",
        "permissions": ["nodes:read", "sources:read", "panels:read", "jobs:read", "dashboard:read"],
    },
    "user": {
        "description": "普通用户：仅访问本人资源",
        "permissions": ["portal:read", "portal:write"],
    },
}


def seed_initial_data(db: Session) -> None:
    permission_cache: dict[str, Permission] = {p.code: p for p in db.scalars(select(Permission)).all()}
    roles: dict[str, Role] = {r.name: r for r in db.scalars(select(Role)).all()}
    for role_name, definition in ROLE_DEFS.items():
        role = roles.get(role_name)
        if not role:
            role = Role(name=role_name, description=definition["description"])
            db.add(role)
            db.flush()
            roles[role_name] = role
        for code in definition["permissions"]:
            perm = permission_cache.get(code)
            if not perm:
                perm = Permission(code=code, description=code)
                db.add(perm)
                db.flush()
                permission_cache[code] = perm
            if perm not in role.permissions:
                role.permissions.append(perm)

    admin = db.scalar(select(User).where(User.email == "admin@proxymanager.com"))
    if not admin:
        admin = User(
            email="admin@proxymanager.com",
            password_hash=hash_password("Admin@123456"),
            display_name="系统管理员",
            status="active",
            roles=[roles["super_admin"]],
        )
        db.add(admin)

    demo = db.scalar(select(User).where(User.email == "demo@proxymanager.com"))
    if not demo:
        demo = User(
            email="demo@proxymanager.com",
            password_hash=hash_password("Demo@123456"),
            display_name="演示用户",
            status="active",
            roles=[roles["user"]],
        )
        db.add(demo)
    db.commit()

