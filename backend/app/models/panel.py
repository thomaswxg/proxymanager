from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, new_uuid


class Panel(Base, TimestampMixin):
    __tablename__ = "panels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    base_url: Mapped[str] = mapped_column(String(500))
    auth_mode: Mapped[str] = mapped_column(String(30), default="bearer_token")
    credential_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    tls_verify: Mapped[bool] = mapped_column(default=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=15)
    version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    capability_json: Mapped[str] = mapped_column(Text, default="{}")
    enabled: Mapped[bool] = mapped_column(default=True)
    readonly: Mapped[bool] = mapped_column(default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    inbounds: Mapped[list["Inbound"]] = relationship(back_populates="panel", cascade="all, delete-orphan")
    sync_runs: Mapped[list["PanelSyncRun"]] = relationship(back_populates="panel", cascade="all, delete-orphan")


class PanelSyncRun(Base, TimestampMixin):
    __tablename__ = "panel_sync_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    panel_id: Mapped[str] = mapped_column(String(36), ForeignKey("panels.id", ondelete="CASCADE"), index=True)
    sync_type: Mapped[str] = mapped_column(String(30), default="full")
    status: Mapped[str] = mapped_column(String(20), default="running")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    panel: Mapped[Panel] = relationship(back_populates="sync_runs")


class Inbound(Base, TimestampMixin):
    __tablename__ = "inbounds"
    __table_args__ = (UniqueConstraint("panel_id", "remote_id", name="uq_inbound_panel_remote"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    panel_id: Mapped[str] = mapped_column(String(36), ForeignKey("panels.id", ondelete="CASCADE"), index=True)
    remote_id: Mapped[str] = mapped_column(String(60), index=True)
    protocol: Mapped[str] = mapped_column(String(30))
    port: Mapped[int] = mapped_column(Integer)
    remark: Mapped[str] = mapped_column(String(200), default="")
    raw_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    remote_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    panel: Mapped[Panel] = relationship(back_populates="inbounds")
    clients: Mapped[list["PanelClient"]] = relationship(back_populates="inbound", cascade="all, delete-orphan")


class PanelClient(Base, TimestampMixin):
    __tablename__ = "panel_clients"
    __table_args__ = (UniqueConstraint("panel_id", "remote_client_id", name="uq_panel_client_remote"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    panel_id: Mapped[str] = mapped_column(String(36), ForeignKey("panels.id", ondelete="CASCADE"), index=True)
    inbound_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("inbounds.id", ondelete="SET NULL"), nullable=True)
    remote_client_id: Mapped[str] = mapped_column(String(120), index=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    expiry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_bytes: Mapped[int] = mapped_column(default=0)
    last_seen_up: Mapped[int] = mapped_column(default=0)
    last_seen_down: Mapped[int] = mapped_column(default=0)
    counter_epoch: Mapped[int] = mapped_column(default=0)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    inbound: Mapped[Inbound | None] = relationship(back_populates="clients")


class UsageSnapshot(Base):
    __tablename__ = "usage_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    panel_client_id: Mapped[str] = mapped_column(String(36), ForeignKey("panel_clients.id", ondelete="CASCADE"), index=True)
    upload_bytes: Mapped[int] = mapped_column(default=0)
    download_bytes: Mapped[int] = mapped_column(default=0)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    counter_epoch: Mapped[int] = mapped_column(default=0)
