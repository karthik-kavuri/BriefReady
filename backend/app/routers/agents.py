"""Agent execution history and real-time Server-Sent Events (SSE) stream."""
from __future__ import annotations

import queue

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import event_broker
from app.db import get_db
from app.models import AgentRun, Project
from app.serializers import agent_run as ser_agent_run
from app.session import get_project

router = APIRouter(tags=["agents"])


@router.get("/projects/{project_id}/agent-runs")
def list_agent_runs(
    limit_count: int = Query(default=10, ge=1, le=50, alias="limit"),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(AgentRun)
        .where(AgentRun.project_id == project.id)
        .order_by(AgentRun.created_at.desc())
        .limit(limit_count)
    ).all()
    return {"runs": [ser_agent_run(r) for r in rows]}


@router.get("/projects/{project_id}/agent-runs/stream")
def stream_agent_events(
    once: bool = Query(default=False),
    project: Project = Depends(get_project),
):
    """Stream real-time AgentEvents over Server-Sent Events (SSE)."""
    past, sub = event_broker.subscribe(project.id)

    def generate():
        try:
            for ev in past:
                yield f"data: {ev.model_dump_json()}\n\n"
                if once and ev.event_type in {"run_completed", "run_failed"}:
                    return
            if once:
                return
            while True:
                try:
                    ev = sub.get(timeout=15.0)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    continue
                if ev is None:
                    break
                yield f"data: {ev.model_dump_json()}\n\n"
        finally:
            event_broker.unsubscribe(project.id, sub)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
