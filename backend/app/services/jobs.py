from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Callable

from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.db.session import SessionLocal
from app.models.billing import Job

logger = logging.getLogger(__name__)


class JobRunner:
    """In-process background runner. Replaceable by Celery/ARQ without changing API contracts."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task] = set()
        self._threads: set[threading.Thread] = set()

    def submit(self, job_id: str, func: Callable[[Session], dict]) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:
            task = loop.create_task(self._run_async(job_id, func))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        else:
            thread = threading.Thread(target=self._run_sync, args=(job_id, func), daemon=True)
            self._threads.add(thread)
            thread.start()

    def _mark_running(self, db: Session, job_id: str) -> Job | None:
        job = db.get(Job, job_id)
        if not job:
            return None
        job.status = "running"
        job.started_at = utcnow()
        db.commit()
        return job

    def _mark_done(self, db: Session, job_id: str, result: dict | None = None, error: str | None = None) -> None:
        job = db.get(Job, job_id)
        if not job:
            return
        if error is not None:
            job.status = "failed"
            job.error_message = error[:2000]
        else:
            job.status = "succeeded"
            job.result_json = json.dumps(result or {}, ensure_ascii=False, default=str)
        job.finished_at = utcnow()
        db.commit()

    def _run_sync(self, job_id: str, func: Callable[[Session], dict]) -> None:
        db = SessionLocal()
        try:
            if not self._mark_running(db, job_id):
                return
            result = func(db)
            self._mark_done(db, job_id, result=result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("job failed: %s", exc)
            db.rollback()
            self._mark_done(db, job_id, error=str(exc))
        finally:
            db.close()

    async def _run_async(self, job_id: str, func: Callable[[Session], dict]) -> None:
        db = SessionLocal()
        try:
            if not self._mark_running(db, job_id):
                return
            result = await asyncio.to_thread(func, db)
            self._mark_done(db, job_id, result=result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("job failed: %s", exc)
            db.rollback()
            self._mark_done(db, job_id, error=str(exc))
        finally:
            db.close()

    def wait_idle(self, timeout: float = 30.0) -> None:
        import time

        deadline = time.time() + timeout
        for thread in list(self._threads):
            remaining = max(0.0, deadline - time.time())
            thread.join(timeout=remaining)
        self._threads = {t for t in self._threads if t.is_alive()}

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        self.wait_idle(timeout=5.0)


job_runner = JobRunner()

