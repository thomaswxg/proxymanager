from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.config import settings
from app.core.pagination import PageDep, paginated
from app.core.security import decrypt_secret, encrypt_secret, mask_secret
from app.models.billing import Job
from app.models.node import Node, NodeGroup, NodeGroupNode, NodeSource, NodeTag, SourceRefreshRun, SubscriptionSource
from app.models.user import User
from app.schemas import (
    BulkGroupRequest,
    GroupCreate,
    GroupRead,
    NodeDetail,
    NodeRead,
    NodeUpdate,
    RefreshRunRead,
    SourceCreate,
    SourceRead,
    SourceUpdate,
)
from app.services.audit import audit
from app.db.session import get_db
from app.services.jobs import job_runner
from app.core.time import utcnow
from app.services.sources import RefreshError, refresh_source

router = APIRouter()


def source_to_read(source: SubscriptionSource) -> SourceRead:
    url = decrypt_secret(source.url_ciphertext)
    return SourceRead(
        id=source.id,
        name=source.name,
        source_type=source.source_type,
        url_masked=mask_secret(url, 8) if url else None,
        refresh_interval=source.refresh_interval,
        enabled=source.enabled,
        last_refresh_at=source.last_refresh_at,
        last_success_at=source.last_success_at,
        last_error_code=source.last_error_code,
        last_error_message=source.last_error_message,
        created_at=source.created_at,
    )


@router.get("/sources", tags=["sources"])
def list_sources(params: PageDep, q: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(SubscriptionSource).where(SubscriptionSource.deleted_at.is_(None))
    if q:
        stmt = stmt.where(SubscriptionSource.name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(SubscriptionSource.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([source_to_read(s) for s in rows], total, params)


@router.post("/sources", response_model=SourceRead, tags=["sources"])
def create_source(payload: SourceCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if payload.source_type == "url" and not payload.url:
        raise HTTPException(status_code=400, detail="URL 类型订阅源必须提供 url")
    if payload.source_type == "text" and not payload.content:
        raise HTTPException(status_code=400, detail="文本类型订阅源必须提供 content")
    source = SubscriptionSource(
        name=payload.name,
        source_type=payload.source_type,
        url_ciphertext=encrypt_secret(payload.url) if payload.url else None,
        content_ciphertext=encrypt_secret(payload.content) if payload.content else None,
        refresh_interval=payload.refresh_interval,
        enabled=payload.enabled,
        created_by=admin.id,
    )
    if payload.url:
        import hashlib

        source.url_fingerprint = hashlib.sha256(payload.url.encode()).hexdigest()
    db.add(source)
    audit(db, action="source.create", actor_id=admin.id, actor_email=admin.email, resource_type="source", detail={"name": payload.name})
    db.commit()
    db.refresh(source)
    return source_to_read(source)


@router.get("/sources/{source_id}", response_model=SourceRead, tags=["sources"])
def get_source(source_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    source = db.get(SubscriptionSource, source_id)
    if not source or source.deleted_at:
        raise HTTPException(status_code=404, detail="订阅源不存在")
    return source_to_read(source)


@router.patch("/sources/{source_id}", response_model=SourceRead, tags=["sources"])
def update_source(source_id: str, payload: SourceUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    source = db.get(SubscriptionSource, source_id)
    if not source or source.deleted_at:
        raise HTTPException(status_code=404, detail="订阅源不存在")
    if payload.name is not None:
        source.name = payload.name
    if payload.url is not None:
        source.url_ciphertext = encrypt_secret(payload.url)
        import hashlib

        source.url_fingerprint = hashlib.sha256(payload.url.encode()).hexdigest()
    if payload.content is not None:
        source.content_ciphertext = encrypt_secret(payload.content)
    if payload.refresh_interval is not None:
        source.refresh_interval = payload.refresh_interval
    if payload.enabled is not None:
        source.enabled = payload.enabled
    audit(db, action="source.update", actor_id=admin.id, actor_email=admin.email, resource_type="source", resource_id=source.id)
    db.commit()
    db.refresh(source)
    return source_to_read(source)


@router.delete("/sources/{source_id}", tags=["sources"])
def delete_source(source_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    source = db.get(SubscriptionSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="订阅源不存在")
    source.deleted_at = utcnow()
    source.enabled = False
    audit(db, action="source.delete", actor_id=admin.id, actor_email=admin.email, resource_type="source", resource_id=source.id)
    db.commit()
    return {"status": "ok"}


@router.post("/sources/{source_id}/refresh", status_code=202, tags=["sources"])
def start_refresh(source_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    source = db.get(SubscriptionSource, source_id)
    if not source or source.deleted_at:
        raise HTTPException(status_code=404, detail="订阅源不存在")
    job = Job(job_type="source.refresh", status="queued", payload_json=json.dumps({"source_id": source_id}), created_at=utcnow())
    db.add(job)
    db.flush()

    def task(session: Session) -> dict:
        return refresh_source(session, source_id)

    db.commit()
    job_runner.submit(job.id, task)
    audit(db, action="source.refresh", actor_id=admin.id, actor_email=admin.email, resource_type="source", resource_id=source_id, detail={"job_id": job.id})
    db.commit()
    return {"job_id": job.id}


@router.get("/sources/{source_id}/runs", tags=["sources"])
def list_runs(source_id: str, params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(SourceRefreshRun).where(SourceRefreshRun.source_id == source_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(SourceRefreshRun.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated([RefreshRunRead.model_validate(r) for r in rows], total, params)


def _node_tags(db: Session, node_ids: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {nid: [] for nid in node_ids}
    if not node_ids:
        return result
    for tag in db.scalars(select(NodeTag).where(NodeTag.node_id.in_(node_ids))).all():
        result.setdefault(tag.node_id, []).append(tag.tag)
    return result


def _node_groups(db: Session, node_ids: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {nid: [] for nid in node_ids}
    if not node_ids:
        return result
    rows = db.execute(
        select(NodeGroupNode.group_id, NodeGroupNode.node_id).where(NodeGroupNode.node_id.in_(node_ids))
    ).all()
    for group_id, node_id in rows:
        result.setdefault(node_id, []).append(group_id)
    return result


def _node_sources(db: Session, node_ids: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {nid: [] for nid in node_ids}
    if not node_ids:
        return result
    for ns in db.scalars(select(NodeSource).where(NodeSource.node_id.in_(node_ids))).all():
        result.setdefault(ns.node_id, []).append(ns.source_id)
    return result


def node_to_read(node: Node, tags: list[str], groups: list[str], sources: list[str]) -> NodeRead:
    return NodeRead(
        id=node.id,
        name=node.name,
        protocol=node.protocol,
        server=node.server,
        port=node.port,
        tls_enabled=node.tls_enabled,
        sni=node.sni,
        transport=node.transport,
        status=node.status,
        enabled=node.enabled,
        region=node.region,
        latency_ms=node.latency_ms,
        latency_status=node.latency_status,
        last_checked_at=node.last_checked_at,
        created_at=node.created_at,
        tags=tags,
        group_ids=groups,
        source_ids=sources,
    )


@router.get("/nodes", tags=["nodes"])
def list_nodes(
    params: PageDep,
    q: str | None = None,
    protocol: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    tag: str | None = None,
    group_id: str | None = None,
    source_id: str | None = None,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Node).where(Node.deleted_at.is_(None))
    if q:
        stmt = stmt.where(or_(Node.name.ilike(f"%{q}%"), Node.server.ilike(f"%{q}%")))
    if protocol:
        stmt = stmt.where(Node.protocol == protocol)
    if status_filter:
        stmt = stmt.where(Node.latency_status == status_filter)
    if tag:
        stmt = stmt.where(Node.id.in_(select(NodeTag.node_id).where(NodeTag.tag == tag)))
    if group_id:
        stmt = stmt.where(Node.id.in_(select(NodeGroupNode.node_id).where(NodeGroupNode.group_id == group_id)))
    if source_id:
        stmt = stmt.where(Node.id.in_(select(NodeSource.node_id).where(NodeSource.source_id == source_id)))
    allowed_sort = {"created_at", "name", "latency_ms", "protocol", "server"}
    sort_col = getattr(Node, params.sort) if params.sort in allowed_sort else Node.created_at
    order = sort_col.asc() if params.order == "asc" else sort_col.desc()
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    nodes = db.scalars(stmt.order_by(order).offset(params.offset).limit(params.page_size)).all()
    ids = [n.id for n in nodes]
    tags, groups, sources = _node_tags(db, ids), _node_groups(db, ids), _node_sources(db, ids)
    return paginated(
        [node_to_read(n, tags.get(n.id, []), groups.get(n.id, []), sources.get(n.id, [])) for n in nodes],
        total,
        params,
    )


@router.get("/nodes/{node_id}", response_model=NodeDetail, tags=["nodes"])
def get_node(node_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    node = db.get(Node, node_id)
    if not node or node.deleted_at:
        raise HTTPException(status_code=404, detail="节点不存在")
    tags = _node_tags(db, [node.id]).get(node.id, [])
    groups = _node_groups(db, [node.id]).get(node.id, [])
    sources = _node_sources(db, [node.id]).get(node.id, [])
    base = node_to_read(node, tags, groups, sources)
    return NodeDetail(
        **base.model_dump(),
        network_options=json.loads(node.network_options_json or "{}"),
        security_options=json.loads(node.security_options_json or "{}"),
    )


@router.patch("/nodes/{node_id}", response_model=NodeRead, tags=["nodes"])
def update_node(node_id: str, payload: NodeUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    node = db.get(Node, node_id)
    if not node or node.deleted_at:
        raise HTTPException(status_code=404, detail="节点不存在")
    if payload.name is not None:
        node.name = payload.name
    if payload.enabled is not None:
        node.enabled = payload.enabled
    if payload.status is not None:
        node.status = payload.status
    if payload.region is not None:
        node.region = payload.region
    if payload.tags is not None:
        for existing in db.scalars(select(NodeTag).where(NodeTag.node_id == node.id)).all():
            db.delete(existing)
        for tag in payload.tags:
            db.add(NodeTag(node_id=node.id, tag=tag))
    audit(db, action="node.update", actor_id=admin.id, actor_email=admin.email, resource_type="node", resource_id=node.id)
    db.commit()
    db.refresh(node)
    return node_to_read(node, payload.tags or _node_tags(db, [node.id]).get(node.id, []), _node_groups(db, [node.id]).get(node.id, []), _node_sources(db, [node.id]).get(node.id, []))


@router.post("/nodes/bulk-group", tags=["nodes"])
def bulk_group(payload: BulkGroupRequest, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    group = db.get(NodeGroup, payload.group_id)
    if not group:
        raise HTTPException(status_code=404, detail="分组不存在")
    for node_id in payload.node_ids:
        node = db.get(Node, node_id)
        if not node:
            continue
        existing = db.get(NodeGroupNode, (payload.group_id, node_id))
        if payload.action in {"add", "move"} and not existing:
            db.add(NodeGroupNode(group_id=payload.group_id, node_id=node_id))
        if payload.action == "remove" and existing:
            db.delete(existing)
        if payload.action == "move" and existing:
            for link in db.scalars(select(NodeGroupNode).where(NodeGroupNode.node_id == node_id)).all():
                db.delete(link)
            db.add(NodeGroupNode(group_id=payload.group_id, node_id=node_id))
    audit(db, action="node.bulk_group", actor_id=admin.id, actor_email=admin.email, detail={"group_id": payload.group_id, "count": len(payload.node_ids)})
    db.commit()
    return {"status": "ok", "affected": len(payload.node_ids)}


@router.get("/node-groups", tags=["nodes"])
def list_groups(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    groups = db.scalars(select(NodeGroup).order_by(NodeGroup.sort_order, NodeGroup.name)).all()
    counts = dict(
        db.execute(select(NodeGroupNode.group_id, func.count()).group_by(NodeGroupNode.group_id)).all()
    )
    return [
        GroupRead(
            id=g.id, name=g.name, description=g.description, color=g.color,
            sort_order=g.sort_order, node_count=counts.get(g.id, 0),
        )
        for g in groups
    ]


@router.post("/node-groups", response_model=GroupRead, tags=["nodes"])
def create_group(payload: GroupCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(NodeGroup).where(NodeGroup.name == payload.name)):
        raise HTTPException(status_code=409, detail="分组名称已存在")
    group = NodeGroup(**payload.model_dump())
    db.add(group)
    audit(db, action="group.create", actor_id=admin.id, actor_email=admin.email, resource_type="group", detail={"name": payload.name})
    db.commit()
    db.refresh(group)
    return GroupRead(id=group.id, name=group.name, description=group.description, color=group.color, sort_order=group.sort_order)


@router.delete("/node-groups/{group_id}", tags=["nodes"])
def delete_group(group_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    group = db.get(NodeGroup, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="分组不存在")
    db.delete(group)
    audit(db, action="group.delete", actor_id=admin.id, actor_email=admin.email, resource_type="group", resource_id=group_id)
    db.commit()
    return {"status": "ok"}


@router.post("/nodes/{node_id}/probe", status_code=202, tags=["nodes"])
def probe_node_endpoint(node_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    node = db.get(Node, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="节点不存在")
    job = Job(job_type="node.probe", status="queued", payload_json=json.dumps({"node_id": node_id}), created_at=utcnow())
    db.add(job)
    db.flush()

    def task(session: Session) -> dict:
        from app.services.probe import probe_node

        return probe_node(session, node_id)

    db.commit()
    job_runner.submit(job.id, task)
    db.commit()
    return {"job_id": job.id}


@router.get("/jobs/{job_id}", tags=["jobs"])
def get_job(job_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {
        "id": job.id,
        "type": job.job_type,
        "status": job.status,
        "result": json.loads(job.result_json) if job.result_json else None,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


@router.get("/jobs", tags=["jobs"])
def list_jobs(params: PageDep, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    stmt = select(Job)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    jobs = db.scalars(stmt.order_by(Job.created_at.desc()).offset(params.offset).limit(params.page_size)).all()
    return paginated(
        [
            {"id": j.id, "type": j.job_type, "status": j.status, "error_message": j.error_message,
             "created_at": j.created_at, "finished_at": j.finished_at}
            for j in jobs
        ],
        total,
        params,
    )


