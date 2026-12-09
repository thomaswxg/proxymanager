from __future__ import annotations

import asyncio
import logging

from app.db.session import SessionLocal
from app.models.node import SubscriptionSource
from app.services.sources import refresh_source
from sqlalchemy import select

logger = logging.getLogger(__name__)


class MiniScheduler:
    """Minimal in-process scheduler for local/single-instance use. Production should use Celery Beat."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=300)
            except asyncio.TimeoutError:
                await asyncio.to_thread(self._tick)
            except asyncio.CancelledError:
                break

    def _tick(self) -> None:
        from app.core.time import ensure_utc, utcnow
        from datetime import timedelta

        db = SessionLocal()
        try:
            sources = db.scalars(select(SubscriptionSource).where(SubscriptionSource.enabled.is_(True), SubscriptionSource.deleted_at.is_(None))).all()
            now = utcnow()
            for source in sources:
                if source.source_type != "url":
                    continue
                last = ensure_utc(source.last_refresh_at)
                if last and (now - last) < timedelta(seconds=source.refresh_interval):
                    continue
                try:
                    refresh_source(db, source.id)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("scheduled refresh failed for %s: %s", source.id, exc)
        finally:
            db.close()

    def shutdown(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()


scheduler = MiniScheduler()


