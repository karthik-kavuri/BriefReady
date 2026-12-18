"""BriefReady API entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.services import jobs, ai
from app.services import version_control  # noqa: F401
from app.db import SessionLocal, run_migrations
from app.routers import history, accounts, brief, clarify, group, membership, money, planner, projects, reviews, suggestions
from app.session import get_session  # noqa: F401 - imported so the cookie dependency is registered

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("briefready")

@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations()
    with SessionLocal() as db:
        jobs.fail_interrupted_jobs_on_startup(db)
    log.info("BriefReady API ready (env=%s)", settings.environment)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="BriefReady API",
    version="2.0.0",
    description="Turns a vague client request into an evidence-backed project brief.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def keep_collaboration_private(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith(("/api/client/", "/api/collaboration/", "/api/account")) or "/members" in path or "/history" in path or "/suggestions" in path:
        # Event streams must remain uncompressed so individual refresh signals
        # are flushed immediately through the frontend proxy.
        response.headers["Cache-Control"] = (
            "private, no-store, no-transform" if path.endswith("/events") else "private, no-store"
        )
    if (request.method not in {"GET", "HEAD", "OPTIONS"} and response.status_code < 400
            and not getattr(request.state, "skip_workspace_refresh", False)):
        from app import events
        events.publish()
    return response


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(ai.AIUnavailable)
async def ai_unavailable_handler(_: Request, exc: ai.AIUnavailable):
    return JSONResponse(status_code=503, content={"detail": "AI could not complete this request. Please try again shortly."})


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "environment": settings.environment,
        "revision": settings.app_revision,
    }


for r in (history.router, projects.router, clarify.router, money.router, brief.router, planner.router, membership.router, group.router, reviews.router, accounts.router, suggestions.router):
    app.include_router(r, prefix="/api")
