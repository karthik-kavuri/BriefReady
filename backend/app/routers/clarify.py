"""Clarification questions, client responses, conflicts and scope changes."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Conflict, Project, Question, ScopeChange
from app.ratelimit import limit
from app.schemas import (
    ConflictResolveIn, QuestionCreate, QuestionUpdate, ResponseIn, ScopeDecisionIn,
)
from app.serializers import (
    analysis_job as ser_job, conflict as ser_conflict, question as ser_question,
    response as ser_response, scope_change as ser_scope_change, workspace_payload,
)
from app.services import jobs, workspace
from app.session import AnonSession, get_project, get_session
from app.routers.deps import owned

router = APIRouter(tags=["clarification"])


# --------------------------------------------------------------------------
# questions
# --------------------------------------------------------------------------

@router.post("/projects/{project_id}/questions", status_code=201)
def add_question(
    payload: QuestionCreate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    count = len(project.questions)
    row = Question(
        project_id=project.id,
        code=f"Q{count + 1}",
        text=payload.text.strip(),
        field=payload.field,
        priority=payload.priority,
        origin="manual",
    )
    db.add(row)
    db.commit()
    return ser_question(row)


@router.patch("/questions/{question_id}")
def update_question(
    question_id: str,
    payload: QuestionUpdate,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, Question, question_id, session)
    revalidated = False
    if payload.text is not None:
        new_text = payload.text.strip()
        if new_text and new_text != row.text:
            # A materially edited question invalidates the answer it carried.
            if row.status == "answered" and _materially_different(row.text, new_text):
                row.status = "open"
                row.answer = ""
                row.answer_response_id = None
                row.answer_quote = ""
                row.answered_at = None
                revalidated = True
            row.text = new_text[:600]
    if payload.priority is not None:
        row.priority = payload.priority
    if payload.dismissed is not None:
        row.dismissed = payload.dismissed
    if payload.answer is not None:
        ans = payload.answer.strip()
        if ans:
            row.answer = ans[:2000]
            row.status = "answered"
            row.answer_quote = ""
            row.answer_response_id = None
            row.answered_at = datetime.now(timezone.utc)
        else:
            row.answer = ""
            row.status = "open"
            row.answer_quote = ""
            row.answer_response_id = None
            row.answered_at = None
    db.commit()
    return {**ser_question(row), "revalidated": revalidated}


@router.delete("/questions/{question_id}", status_code=204)
def delete_question(
    question_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, Question, question_id, session)
    db.delete(row)
    db.commit()
    return None


def _materially_different(a: str, b: str) -> bool:
    """Only formatting-only edits can retain an existing answer safely."""
    import re
    normalise = lambda text: re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return normalise(a) != normalise(b)


# --------------------------------------------------------------------------
# client responses
# --------------------------------------------------------------------------

@router.post("/projects/{project_id}/responses", status_code=201)
def add_response(
    payload: ResponseIn,
    request: Request,
    response: Response,
    async_mode: bool = Query(default=False, alias="async"),
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "analyze", 3)
    if async_mode:
        job, _ = jobs.enqueue_job(db, project, "process_response", {"text": payload.text})
        response.status_code = 202
        return {"job": ser_job(job), "project": workspace_payload(db, project)}
    result = workspace.process_response(db, project, payload.text)
    return {**result, "project": workspace_payload(db, project)}


@router.delete("/responses/{response_id}", status_code=204)
def delete_response(
    response_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    from app.models import ClientResponse
    row = owned(db, ClientResponse, response_id, session)
    db.delete(row)
    db.commit()
    return None


# --------------------------------------------------------------------------
# conflicts
# --------------------------------------------------------------------------

@router.post("/conflicts/{conflict_id}/resolve")
def resolve_conflict(
    conflict_id: str,
    payload: ConflictResolveIn,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, Conflict, conflict_id, session)
    if payload.choice == "later":
        return {"conflict": ser_conflict(row), "note": "Conflict left open."}
    workspace.resolve_conflict(db, row, payload.choice)
    return {"conflict": ser_conflict(row)}


# --------------------------------------------------------------------------
# scope changes
# --------------------------------------------------------------------------

@router.post("/scope-changes/{change_id}/decision")
def decide(
    change_id: str,
    payload: ScopeDecisionIn,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, ScopeChange, change_id, session)
    if row.applied:
        raise HTTPException(status_code=409, detail="This change has already been decided")
    try:
        workspace.decide_scope_change(db, row, payload.decision)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    project = db.get(Project, row.project_id)
    return {"change": ser_scope_change(row), "project": workspace_payload(db, project)}
