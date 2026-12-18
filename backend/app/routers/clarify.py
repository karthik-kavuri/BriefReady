"""Clarification questions, client responses, conflicts and scope changes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Conflict, Project, Question, ScopeChange
from app.ratelimit import limit
from app.schemas import (
    ConflictResolveIn, QuestionCreate, QuestionShare, QuestionUpdate, ResponseIn, ScopeDecisionIn,
)
from app.serializers import (
    conflict as ser_conflict, question as ser_question,
    response as ser_response, scope_change as ser_scope_change, workspace_payload,
)
from app.services import ai, client_decisions, collaboration, jobs, workspace
from app.services.semantic_writes import StaleEvidence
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
    if payload.answer is not None:
        if payload.model_fields_set - {"answer"}:
            raise HTTPException(422, "Save question settings and the answer separately.")
        answer = payload.answer.strip()
        if not client_decisions.freelancer_owns_answer(db, row):
            raise HTTPException(409, "Only the client who submitted this answer can change it.")
        if answer:
            if row.dismissed:
                raise HTTPException(409, "This clarification is unavailable.")
            project = db.get(Project, row.project_id)
            actor = collaboration.owner_actor(project, db)
            try:
                client_decisions.apply_freelancer_answer(db, project, actor, row, answer)
            except StaleEvidence:
                raise HTTPException(409, "The project changed while this answer was being processed. Reload and retry.") from None
            return {**ser_question(row, actor.name), "revalidated": False}
        if client_decisions.has_synced_answer(db, row):
            raise HTTPException(409, "Undo this answer from My Activity to update the brief, planner, and budget together.")
        row.answer = ""
        row.status = "open"
        row.answer_quote = ""
        row.answer_response_id = None
        row.answered_at = None
        project = db.get(Project, row.project_id)
        db.commit()
        jobs.refresh_documents(db, project)
        if not ai.is_configured():
            jobs.refresh_existing_plan(db, project)
        return {**ser_question(row), "revalidated": False}
    revalidated = False
    if payload.text is not None:
        new_text = payload.text.strip()
        if new_text and new_text != row.text:
            # A materially edited question invalidates the answer it carried.
            if row.status == "answered" and _materially_different(row.text, new_text):
                if not client_decisions.freelancer_owns_answer(db, row) or client_decisions.has_synced_answer(db, row):
                    raise HTTPException(409, "This question has an applied answer. Add a new question or ask the answer’s author to undo it first.")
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
    if payload.shared is not None:
        row.shared = payload.shared
        if not payload.shared:
            row.shared_with = None
    db.commit()
    return {**ser_question(row), "revalidated": revalidated}


@router.post("/projects/{project_id}/questions/share")
def share_questions(
    payload: QuestionShare,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    wanted = list(dict.fromkeys(payload.question_ids))
    rows = db.scalars(select(Question).where(
        Question.project_id == project.id, Question.id.in_(wanted)
    )).all()
    if len(rows) != len(wanted):
        raise HTTPException(404, "Question not found.")
    member_ids = None
    if payload.shared and payload.member_ids is not None:
        member_ids = list(dict.fromkeys(payload.member_ids))
        if not member_ids:
            raise HTTPException(422, "Choose at least one client for this question.")
        from app.collaboration_models import ProjectMember
        members = db.scalars(select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.id.in_(member_ids),
            ProjectMember.status == "active",
        )).all()
        eligible = {row.id for row in members if "answer" in collaboration.normalize_permissions(row.permissions)}
        if eligible != set(member_ids):
            raise HTTPException(422, "Choose active clients with question-answer permission.")
    for row in rows:
        was_shared = row.shared
        previous_members = row.shared_with
        row.shared = payload.shared
        row.shared_with = member_ids if payload.shared else None
        if payload.shared and (not was_shared or previous_members != member_ids):
            collaboration.record(
                db, project, collaboration.owner_actor(project, db), "question_shared",
                "Shared a project question.", entity=row.id, permission="question_shared",
                details={"member_ids": member_ids}, announce=False,
            )
    db.commit()
    return {"questions": [ser_question(row) for row in rows]}


@router.post("/projects/{project_id}/questions/{question_id}/share")
def share_question(
    question_id: str,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(Question).where(
        Question.project_id == project.id, Question.id == question_id
    ))
    if not row:
        raise HTTPException(404, "Question not found.")
    if not row.shared:
        collaboration.record(
            db, project, collaboration.owner_actor(project, db), "question_shared",
            "Shared a project question.", entity=row.id, permission="question_shared",
            details={"member_ids": None}, announce=False,
        )
    row.shared = True
    row.shared_with = None
    db.commit()
    return ser_question(row)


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
        import json
        if job.kind != "process_response" or json.loads(job.payload_json).get("text", "").strip() != payload.text.strip():
            raise HTTPException(status_code=409, detail="Wait for the current operation to finish before submitting a reply.")
        response.status_code = 202
        return {"project": workspace_payload(db, project)}
    result = workspace.process_response(db, project, payload.text)
    jobs.refresh_existing_plan(db, project)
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
    workspace.resolve_conflict(db, row, payload.choice, defer_brief=ai.is_configured())
    jobs.refresh_answer_outputs(db, db.get(Project, row.project_id))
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
    from app.collaboration_models import CollaborationReview
    from app.services import ai, collaboration as collab
    row = owned(db, ScopeChange, change_id, session)
    project = collab.write_lock(db, row.project_id)
    db.refresh(row)
    if row.applied:
        raise HTTPException(status_code=409, detail="This change has already been decided")
    try:
        workspace.decide_scope_change(db, row, payload.decision, commit=False)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    matched_reviews = []
    for review in db.scalars(select(CollaborationReview).where(CollaborationReview.project_id == project.id,
                                                               CollaborationReview.kind == "scope")):
        if review.details.get("scope_change_id") == row.id:
            review.status = {"yes": "accepted", "no": "rejected", "later": "later"}[payload.decision]
            matched_reviews.append(review)
    collab.record(db, project, collab.owner_actor(project, db), "scope_decided",
                  "Reviewed a scope proposal.", entity=row.id, permission="requirements",
                  details={"decision": payload.decision, "feature": row.feature_name, "type": row.change_type})
    if payload.decision == "yes":
        workspace.working_brief(db, project).stale = True
    db.commit()
    if payload.decision == "yes" and matched_reviews:
        from app.revision_models import ProjectRevision
        latest = db.scalar(select(ProjectRevision).where(
            ProjectRevision.project_id == project.id,
        ).order_by(ProjectRevision.number.desc()).limit(1))
        if latest:
            for review in matched_reviews:
                review.details = {**review.details, "applied_revision_id": latest.id}
            db.commit()
    try:
        jobs.refresh_documents(db, project)
    except (ai.AIUnavailable, ValueError):
        db.rollback()
    if payload.decision == "yes":
        jobs.refresh_existing_plan(db, project, "approved_scope")
    return {"change": ser_scope_change(row, project.currency), "project": workspace_payload(db, project)}
