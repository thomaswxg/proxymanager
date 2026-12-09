from __future__ import annotations

import socket
from time import perf_counter

from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.node import LatencyCheck, Node


def probe_tcp(host: str, port: int, timeout: float = 5.0) -> tuple[int | None, str, str | None]:
    start = perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed = int((perf_counter() - start) * 1000)
            return elapsed, "up", None
    except socket.timeout:
        return None, "timeout", "TCP_TIMEOUT"
    except ConnectionRefusedError:
        return None, "refused", "TCP_REFUSED"
    except socket.gaierror:
        return None, "dns_error", "DNS_ERROR"
    except OSError as exc:
        return None, "error", f"TCP_ERROR:{exc.errno}"


def probe_node(db: Session, node_id: str, timeout: float = 5.0) -> dict:
    node = db.get(Node, node_id)
    if not node:
        raise ValueError("node not found")
    latency, status, error = probe_tcp(node.server, node.port, timeout)
    now = utcnow()
    check = LatencyCheck(
        node_id=node.id,
        probe_type="tcp",
        latency_ms=latency,
        status=status,
        error_code=error,
        checked_at=now,
    )
    db.add(check)
    node.latency_ms = latency
    node.latency_status = status
    node.last_checked_at = now
    db.flush()
    return {"node_id": node.id, "latency_ms": latency, "status": status, "error_code": error}
