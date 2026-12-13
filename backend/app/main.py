"""BriefReady API entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.services import jobs, ai
from app.db import SessionLocal, run_migrations
from app.routers import brief, clarify, money, projects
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


for r in (projects.router, clarify.router, money.router, brief.router):
    app.include_router(r, prefix="/api")
