from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.subscription.parsers import NodeDTO, parse_subscription
from app.core.security import decrypt_secret, encrypt_secret
from app.core.time import utcnow
from app.models.node import Node, NodeSource, SourceRefreshRun, SubscriptionSource


class RefreshError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def store_node(db: Session, dto: NodeDTO) -> tuple[Node, bool]:
    digest = dto.normalized_hash()
    node = db.scalar(select(Node).where(Node.normalized_hash == digest))
    created = False
    if not node:
        node = Node(
            name=dto.name,
            protocol=dto.protocol,
            server=dto.server,
            port=int(dto.port),
            credential_ciphertext=encrypt_secret(json.dumps(dto.secrets, ensure_ascii=False)),
            tls_enabled=dto.tls_enabled,
            sni=dto.sni,
            transport=dto.transport,
            network_options_json=json.dumps(dto.network_options, ensure_ascii=False),
            security_options_json=json.dumps(dto.security_options, ensure_ascii=False),
            raw_uri_ciphertext=encrypt_secret(dto.raw_uri) if dto.raw_uri else None,
            normalized_hash=digest,
            status="active",
            enabled=True,
        )
        db.add(node)
        db.flush()
        created = True
    return node, created


def apply_subscription_text(db: Session, source: SubscriptionSource, run: SourceRefreshRun, text: str) -> dict:
    nodes, errors, detected_format = parse_subscription(text)
    created_count = 0
    seen_count = 0
    now = utcnow()
    for dto in nodes:
        node, created = store_node(db, dto)
        if created:
            created_count += 1
        else:
            seen_count += 1
        exists = db.scalar(
            select(NodeSource).where(
                NodeSource.node_id == node.id,
                NodeSource.source_id == source.id,
                NodeSource.source_item_key == dto.source_item_key,
            )
        )
        if not exists:
            db.add(
                NodeSource(
                    node_id=node.id,
                    source_id=source.id,
                    source_item_key=dto.source_item_key,
                    first_seen_at=now,
                    last_seen_at=now,
                )
            )
        else:
            exists.last_seen_at = now

    run.status = "succeeded" if not errors else "partial"
    run.parsed_count = len(nodes)
    run.failed_count = len(errors)
    run.created_count = created_count
    run.updated_count = seen_count
    run.finished_at = now
    run.content_summary = f"format={detected_format}, nodes={len(nodes)}, errors={len(errors)}"
    run.details_json = json.dumps(errors[:200], ensure_ascii=False)

    source.last_refresh_at = now
    source.last_error_code = None
    source.last_error_message = None
    if nodes or not errors:
        source.last_success_at = now
    db.flush()
    return {
        "detected_format": detected_format,
        "parsed_count": len(nodes),
        "failed_count": len(errors),
        "created_count": created_count,
        "seen_count": seen_count,
        "errors": errors[:50],
    }


def refresh_source(db: Session, source_id: str) -> dict:
    from app.services.fetcher import FetchError, fetch_subscription
    import asyncio

    source = db.get(SubscriptionSource, source_id)
    if not source or source.deleted_at:
        raise RefreshError("SOURCE_NOT_FOUND", "订阅源不存在")
    run = SourceRefreshRun(source_id=source.id, status="running", started_at=utcnow())
    db.add(run)
    db.flush()
    try:
        if source.source_type == "text":
            text = decrypt_secret(source.content_ciphertext) or ""
            if not text.strip():
                raise RefreshError("SOURCE_EMPTY", "文本内容为空")
            run.http_status = None
        else:
            url = decrypt_secret(source.url_ciphertext)
            if not url:
                raise RefreshError("SOURCE_URL_MISSING", "订阅地址缺失或无法解密")
            result = asyncio.run(fetch_subscription(url))
            text = result.text
            run.http_status = result.status_code
        if not text.strip():
            raise RefreshError("SOURCE_EMPTY", "订阅内容为空")
        summary = apply_subscription_text(db, source, run, text)
        db.commit()
        return {"run_id": run.id, **summary}
    except (RefreshError, FetchError) as exc:
        db.rollback()
        run = db.get(SourceRefreshRun, run.id)
        if run:
            run.status = "failed"
            run.error_code = exc.code
            run.error_message = exc.message
            run.finished_at = utcnow()
            source = db.get(SubscriptionSource, source_id)
            if source:
                source.last_error_code = exc.code
                source.last_error_message = exc.message
                source.last_refresh_at = utcnow()
            db.commit()
        raise
