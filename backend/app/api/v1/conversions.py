from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.converter.converters import convert
from app.adapters.subscription.parsers import NodeDTO
from app.core.auth import require_admin
from app.core.security import decrypt_secret
from app.db.session import get_db
from app.models.node import Node
from app.models.user import User

router = APIRouter()


class ConversionRequest(BaseModel):
    node_ids: list[str] = Field(default_factory=list)
    format: str = "base64"


def node_dto(node: Node) -> NodeDTO:
    raw = decrypt_secret(node.credential_ciphertext)
    try:
        secrets = json.loads(raw) if raw else {}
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


@router.post("/conversions/preview", tags=["conversions"])
def preview(payload: ConversionRequest, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Node).where(Node.deleted_at.is_(None), Node.enabled.is_(True))
    if payload.node_ids:
        stmt = stmt.where(Node.id.in_(payload.node_ids))
    nodes = db.scalars(stmt).all()
    if not nodes:
        raise HTTPException(status_code=400, detail="没有可转换的节点")
    try:
        result = convert([node_dto(n) for n in nodes], payload.format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "content": result.content,
        "content_type": result.content_type,
        "warnings": result.warnings,
        "skipped": result.skipped,
        "supported": result.supported,
        "node_count": len(nodes),
    }
