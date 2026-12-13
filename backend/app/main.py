"""BriefReady API entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.services import ai
from app.db import run_migrations
from app.routers import brief, clarify, money, projects
from app.session import get_session  # noqa: F401 - imported so the cookie dependency is registered

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("briefready")

@asynccontextmanager
async def lifespan(app: FastAPI):
    run_migrations()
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


@app.get("/api/health")
def health():
    configured = ai.is_configured()
    return {
        "status": "ok",
        "environment": settings.environment,
        "revision": settings.app_revision,
        "ai_configured": configured,
        "ai_provider": settings.ai_provider,
        "model": ai.model_name() if configured else "rules-only",
        "review_model": ai.model_name(review=True) if configured else "rules-only",
    }


for r in (projects.router, clarify.router, money.router, brief.router):
    app.include_router(r, prefix="/api")
