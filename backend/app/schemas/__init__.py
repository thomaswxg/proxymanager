from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserRead"


class UserRead(ORMModel):
    id: str
    email: str
    display_name: str
    status: str
    last_login_at: datetime | None = None
    roles: list[str] = []


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    display_name: str = ""


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=200)


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    display_name: str = ""
    role: str = "user"


class UserUpdate(BaseModel):
    display_name: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)
    status: str | None = None
    role: str | None = None


class MeResponse(BaseModel):
    user: UserRead
    permissions: list[str]


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    source_type: str = Field(default="url", pattern="^(url|text)$")
    url: str | None = None
    content: str | None = None
    refresh_interval: int = Field(default=3600, ge=60, le=86400 * 7)
    enabled: bool = True


class SourceUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=160)
    url: str | None = None
    content: str | None = None
    refresh_interval: int | None = Field(default=None, ge=60, le=86400 * 7)
    enabled: bool | None = None


class SourceRead(ORMModel):
    id: str
    name: str
    source_type: str
    url_masked: str | None = None
    refresh_interval: int
    enabled: bool
    last_refresh_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    created_at: datetime | None = None


class RefreshRunRead(ORMModel):
    id: str
    source_id: str
    status: str
    http_status: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    parsed_count: int = 0
    failed_count: int = 0
    created_count: int = 0
    updated_count: int = 0
    content_summary: str | None = None


class NodeRead(ORMModel):
    id: str
    name: str
    protocol: str
    server: str
    port: int
    tls_enabled: bool
    sni: str | None = None
    transport: str
    status: str
    enabled: bool
    region: str | None = None
    latency_ms: int | None = None
    latency_status: str | None = None
    last_checked_at: datetime | None = None
    created_at: datetime | None = None
    tags: list[str] = []
    group_ids: list[str] = []
    source_ids: list[str] = []


class NodeDetail(NodeRead):
    network_options: dict[str, Any] = {}
    security_options: dict[str, Any] = {}


class NodeUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    status: str | None = None
    region: str | None = None
    tags: list[str] | None = None


class BulkGroupRequest(BaseModel):
    node_ids: list[str] = Field(min_length=1)
    group_id: str
    action: str = Field(default="add", pattern="^(add|remove|move)$")


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    color: str = "#1677ff"
    sort_order: int = 0


class GroupRead(ORMModel):
    id: str
    name: str
    description: str
    color: str
    sort_order: int
    node_count: int = 0


class PanelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    base_url: str
    auth_mode: str = Field(default="bearer_token", pattern="^(bearer_token|session_cookie)$")
    credential: str = ""
    tls_verify: bool = True
    timeout_seconds: int = Field(default=15, ge=3, le=60)


class PanelUpdate(BaseModel):
    name: str | None = None
    base_url: str | None = None
    credential: str | None = None
    tls_verify: bool | None = None
    enabled: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=3, le=60)


class PanelRead(ORMModel):
    id: str
    name: str
    base_url: str
    auth_mode: str
    tls_verify: bool
    timeout_seconds: int
    version: str | None = None
    enabled: bool
    readonly: bool
    last_sync_at: datetime | None = None
    last_error: str | None = None


class PanelClientRead(ORMModel):
    id: str
    panel_id: str
    inbound_id: str | None = None
    remote_client_id: str
    email: str | None = None
    user_id: str | None = None
    enabled: bool
    expiry_at: datetime | None = None
    total_bytes: int
    last_seen_up: int
    last_seen_down: int
    counter_epoch: int
    last_synced_at: datetime | None = None


class PlanCreate(BaseModel):
    name: str
    description: str = ""
    duration_days: int = Field(default=30, ge=1, le=3650)
    traffic_limit_bytes: int | None = None
    speed_limit_mbps: int | None = None
    device_limit: int | None = None
    amount_minor: int = Field(default=0, ge=0)
    currency: str = "CNY"
    status: str = Field(default="active", pattern="^(draft|active|archived)$")
    node_scope: dict[str, Any] = {}


class PlanRead(ORMModel):
    id: str
    name: str
    description: str
    duration_days: int
    traffic_limit_bytes: int | None
    speed_limit_mbps: int | None
    device_limit: int | None
    amount_minor: int
    currency: str
    status: str


class GrantSubscriptionRequest(BaseModel):
    user_id: str
    plan_id: str
    node_ids: list[str] = []
    group_ids: list[str] = []


class UserSubscriptionRead(ORMModel):
    id: str
    user_id: str
    plan_id: str | None
    starts_at: datetime | None
    expires_at: datetime | None
    quota_bytes: int | None
    used_bytes: int
    speed_limit_mbps: int | None
    device_limit: int | None
    status: str


class OrderCreate(BaseModel):
    plan_id: str


class OrderRead(ORMModel):
    id: str
    order_no: str
    user_id: str
    plan_id: str | None
    amount_minor: int
    currency: str
    status: str
    provider: str | None = None
    provider_trade_no: str | None = None
    paid_at: datetime | None = None
    fulfilled_at: datetime | None = None
    created_at: datetime | None = None


class PaymentCallback(BaseModel):
    order_no: str
    provider_trade_no: str
    amount_minor: int
    currency: str = "CNY"
    status: str = "paid"


TokenResponse.model_rebuild()

