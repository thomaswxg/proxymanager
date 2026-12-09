from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, new_uuid


class SubscriptionSource(Base, TimestampMixin):
    __tablename__ = "subscription_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), index=True)
    url_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    url_fingerprint: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    source_type: Mapped[str] = mapped_column(String(20), default="url")  # url/text
    content_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_interval: Mapped[int] = mapped_column(Integer, default=3600)  # seconds
    enabled: Mapped[bool] = mapped_column(default=True)
    last_refresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)

    runs: Mapped[list["SourceRefreshRun"]] = relationship(back_populates="source", cascade="all, delete-orphan")


class SourceRefreshRun(Base, TimestampMixin):
    __tablename__ = "source_refresh_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("subscription_sources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running", index=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_count: Mapped[int] = mapped_column(Integer, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    content_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    source: Mapped[SubscriptionSource] = relationship(back_populates="runs")


class Node(Base, TimestampMixin):
    __tablename__ = "nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200), index=True)
    protocol: Mapped[str] = mapped_column(String(30), index=True)
    server: Mapped[str] = mapped_column(String(255), index=True)
    port: Mapped[int] = mapped_column(Integer)
    credential_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON with secrets
    tls_enabled: Mapped[bool] = mapped_column(default=False)
    sni: Mapped[str | None] = mapped_column(String(255), nullable=True)
    transport: Mapped[str] = mapped_column(String(30), default="tcp")
    network_options_json: Mapped[str] = mapped_column(Text, default="{}")
    security_options_json: Mapped[str] = mapped_column(Text, default="{}")
    raw_uri_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)  # active/disabled
    region: Mapped[str | None] = mapped_column(String(60), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NodeSource(Base):
    __tablename__ = "node_sources"
    __table_args__ = (UniqueConstraint("node_id", "source_id", "source_item_key", name="uq_node_source_item"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    node_id: Mapped[str] = mapped_column(String(36), ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("subscription_sources.id", ondelete="CASCADE"), index=True)
    source_item_key: Mapped[str] = mapped_column(String(200), default="")
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NodeGroup(Base, TimestampMixin):
    __tablename__ = "node_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    color: Mapped[str] = mapped_column(String(20), default="#1677ff")

    nodes: Mapped[list["Node"]] = relationship(secondary="node_group_nodes", lazy="selectin")


class NodeGroupNode(Base):
    __tablename__ = "node_group_nodes"

    group_id: Mapped[str] = mapped_column(String(36), ForeignKey("node_groups.id", ondelete="CASCADE"), primary_key=True)
    node_id: Mapped[str] = mapped_column(String(36), ForeignKey("nodes.id", ondelete="CASCADE"), primary_key=True)


class NodeTag(Base, TimestampMixin):
    __tablename__ = "node_tags"
    __table_args__ = (UniqueConstraint("node_id", "tag", name="uq_node_tag"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    node_id: Mapped[str] = mapped_column(String(36), ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    tag: Mapped[str] = mapped_column(String(60), index=True)


class LatencyCheck(Base):
    __tablename__ = "latency_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    node_id: Mapped[str] = mapped_column(String(36), ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    probe_type: Mapped[str] = mapped_column(String(30), default="tcp")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="unknown")
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
