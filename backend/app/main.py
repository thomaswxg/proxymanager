from __future__ import annotations

import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import auth, billing, conversions, dashboard, nodes, panels, plans_extra, users
from app.api.v1.billing import portal_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler
from app.core.logging import configure_logging
from app.core.middleware import request_id_middleware
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.services.bootstrap import seed_initial_data
from app.services.jobs import job_runner
from app.services.scheduler import scheduler

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    scheduler.start()
    yield
    scheduler.shutdown()
    await job_runner.shutdown()


app = FastAPI(title="ProxyManager API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(request_id_middleware)
app.add_exception_handler(AppError, app_error_handler)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    import logging

    logging.getLogger(__name__).exception("unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": "服务器内部错误", "request_id": getattr(request.state, "request_id", None), "details": {}}},
    )


@app.get(f"{settings.api_prefix}/health", tags=["system"])
def health():
    return {"status": "ok", "service": "proxymanager-api", "environment": settings.environment}


for router in (auth.router, nodes.router, panels.router, billing.router, conversions.router, users.router, plans_extra.router, dashboard.router):
    app.include_router(router, prefix=settings.api_prefix)
app.include_router(portal_router, prefix=settings.api_prefix)


