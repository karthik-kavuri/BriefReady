"""Permission-scoped shared project projections and human-reviewed changes."""
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import collaboration_intelligence as intelligence
from app.agents.graph import compute_input_hash
from app.collaboration_models import (
    ActivityComment, CollaborationReview, ProjectActivity, ProjectMember, ProjectMessage, SharedBrief,
)
from app.db import get_db
from app.models import AnalysisJob, ClientResponse, Question, Requirement, ScopeChange, utcnow
from app.ratelimit import limit
from app.routers.group import context, visible_activity, TextInput
from app.serializers import iso, requirement
from app.services import ai, collaboration as c, jobs, planning, reversals, version_control as versions, workspace

router = APIRouter(prefix="/collaboration/{space}/{key}")


def question_answer_revision(question: Question) -> str:
    return compute_input_hash({
        "id": question.id,
        "text": question.text,
        "answer": question.answer,
        "answer_response_id": question.answer_response_id,
        "status": question.status,
        "dismissed": question.dismissed,
        "shared": question.shared,
        "shared_with": question.shared_with,
    })


class ReviewInput(TextInput):
    kind: Literal["answer", "scope", "revision", "approval", "reversal", "reversal_approval"]
    entity_id: str = Field(max_length=64, default="")
    revision: str = Field(max_length=64, default="")
    source_suggestion_id: str = Field(max_length=64, default="")


class Publish(BaseModel):
    body: str = Field(default="", max_length=100000)
    revision: str = Field(min_length=64, max_length=64)
    approvers: list[str] = Field(default_factory=list, max_length=50)


class Decision(BaseModel):
    decision: Literal["accept", "reject", "later", "withdraw"]
    confirmed: bool = False


class PersonalRevert(BaseModel):
    current_revision: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="", max_length=2000)
    confirmed: bool = False


class Selected(BaseModel):
    messages: list[str] = Field(default_factory=list, max_length=20)
    comments: list[str] = Field(default_factory=list, max_length=20)
    reviews: list[str] = Field(default_factory=list, max_length=20)


def require_owner(actor):
    if not actor.owner:
        raise HTTPException(403, "This action is available to the project owner.")


def brief_revision(project):
    draft = next((row for row in project.briefs if row.status == "draft"), None)
    return compute_input_hash({"id": draft.id, "content": draft.content}) if draft else ""


def project_revision(project):
    return compute_input_hash({
        "budget": project.client_budget_paise,
        "currency": project.currency,
        "draft": brief_revision(project),
        "requirements": sorted((r.id, r.status, r.category, r.value) for r in project.requirements),
        "scope": sorted((row.id, row.decision) for row in project.scope_changes),
        "pricing": sorted((p.id, p.price_paise, p.included, p.archived) for p in project.pricing),
        "plan": project.plan_json,
    })


def shared_brief(db, project):
    from app.services import live_brief
    return live_brief.latest_shared(db, project.id)


def public_review(row):
    return {"id": row.id, "actor_id": row.actor_id, "name": row.actor_name, "kind": row.kind,
            "entity_id": row.entity_id, "revision": row.revision, "body": row.body,
            "status": row.status, "created_at": c.timestamp(row.created_at)}


def apply_client_answer(db, project, actor, connection, body, question):
    """Apply an answer to its explicitly selected question and keep client attribution."""
    from app.services import client_decisions

    answer = body.body.strip()
    recovered_review_id = None
    legacy_budget_response_id = None
    if not answer:
        raise HTTPException(422, "Write an answer before submitting.")
    if not c.question_visible(question, actor):
        raise HTTPException(404, "Clarification not found.")
    if question.dismissed:
        raise HTTPException(409, "This clarification is unavailable.")
    if question.status != "open":
        if question.status != "answered":
            raise HTTPException(409, "This clarification is unavailable.")
        existing_response = db.get(ClientResponse, question.answer_response_id) if question.answer_response_id else None
        metadata = json.loads(existing_response.analysis_json or "{}") if existing_response else {}
        if not existing_response or metadata.get("member_id") != actor.id:
            raise HTTPException(409, "Only the client who submitted this answer can edit it.")
        if existing_response and metadata.get("member_id") == actor.id and existing_response.text == answer:
            if client_decisions.needs_budget_answer_repair(project, existing_response):
                legacy_budget_response_id = existing_response.id
            else:
                review = db.get(CollaborationReview, metadata.get("review_id", ""))
                if review:
                    return public_review(review)
                recovered_review_id = metadata.get("review_id")

    # Create the draft before starting the reply pipeline; first-draft creation
    # commits internally and must not split the client's answer into a second revision.
    workspace.working_brief(db, project)

    revision_input = {"project": project_revision(project), "question": question.text, "body": answer}
    if legacy_budget_response_id:
        revision_input["reprocess_budget_answer"] = legacy_budget_response_id
    revision = compute_input_hash(revision_input)
    review = db.scalar(select(CollaborationReview).where(
        CollaborationReview.project_id == project.id, CollaborationReview.actor_id == actor.id,
        CollaborationReview.kind == "answer", CollaborationReview.entity_id == question.id,
        CollaborationReview.revision == revision))
    new_review = review is None
    if body.source_suggestion_id:
        from app.services.suggestions import item_for_actor
        suggestion, _current_context = item_for_actor(
            db, project, actor, connection, body.source_suggestion_id, current=False)
        if suggestion.surface != "answers" or suggestion.target_id != question.id:
            raise HTTPException(422, "This draft belongs to a different question.")

    if review is None:
        review = CollaborationReview(
            id=recovered_review_id or compute_input_hash({"actor": actor.id, "revision": revision}),
            project_id=project.id, actor_id=actor.id, actor_name=actor.name,
            kind="answer", entity_id=question.id, revision=revision, body=answer,
            status="accepted", details={"question": question.text},
        )
    from app.services import ai
    from app.services.semantic_writes import StaleEvidence
    try:
        # A targeted clarification answer is deterministic when no AI provider
        # is configured; never hold the write lock through an unnecessary call.
        if ai.is_configured():
            result = client_decisions.interpret(db, project, review, question)
        else:
            result = client_decisions.apply_locally(db, project, review, question)
    except StaleEvidence:
        raise HTTPException(409, "The project changed while this answer was being processed. Review the latest state and retry.") from None
    response = db.get(ClientResponse, result.get("response_id", ""))
    if not response:
        raise HTTPException(500, "The client answer was saved without a response record.")
    if new_review:
        db.add(review)
    review.body, review.status = answer, "accepted"
    review.details = {**review.details, "question": question.text, "response_id": response.id,
                      "analysis": result}
    if body.source_suggestion_id:
        suggestion.status, suggestion.edited_text = "used", answer
        suggestion.entity_id = review.id
        review.details = {**review.details, "source_suggestion_id": suggestion.id,
                          "suggestion_revision": suggestion.revision}
    activity = c.record(
        db, project, actor, "answer_applied",
        f"{actor.name} answered {question.code or 'a clarification'}.",
        entity=review.id, permission="answer", details={"question_id": question.id},
    )

    # Link the durable content revision to the response so only its author can
    # request an inverse operation later.
    from app.revision_models import ProjectRevision
    answer_revision = next((row for row in db.scalars(select(ProjectRevision).where(
        ProjectRevision.project_id == project.id, ProjectRevision.actor_id == actor.id,
        ProjectRevision.operation == "client_answer").order_by(ProjectRevision.number.desc())).all()
        if any(change.get("section") == "questions" and change.get("entity") == question.id
               and change.get("field") == "answer_response_id" and change.get("after") == response.id
               for change in row.changes)), None)
    if answer_revision:
        response_meta = json.loads(response.analysis_json or "{}")
        response_meta["answer_revision_id"] = answer_revision.id
        response.analysis_json = json.dumps(response_meta, ensure_ascii=False)
        review.details = {**review.details, "answer_revision_id": answer_revision.id}
        activity.metadata_json = {**activity.metadata_json, "project_revision_id": answer_revision.id}
    db.commit()
    jobs.refresh_answer_outputs(db, project)
    return public_review(review)


@router.get("/questions/{question_id}/answer-history")
def client_answer_history(question_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("answer")
    question = db.get(Question, question_id)
    if (not question or question.project_id != project.id or question.dismissed
            or not c.question_visible(question, actor)):
        raise HTTPException(404, "Clarification not found.")

    responses = db.scalars(select(ClientResponse).where(
        ClientResponse.project_id == project.id
    ).order_by(ClientResponse.seq.desc(), ClientResponse.id.desc())).all()
    items = []
    for response in responses:
        metadata = json.loads(response.analysis_json or "{}")
        if metadata.get("member_id") != actor.id:
            continue
        answer = next((item for item in metadata.get("answered", [])
                       if item.get("question_id") == question.id), None)
        if answer:
            items.append({
                "id": response.id,
                "body": answer.get("answer", response.text),
                "created_at": c.timestamp(response.created_at),
                "current": response.id == question.answer_response_id,
            })
    for number, item in enumerate(reversed(items), start=1):
        item["number"] = number

    current_response = db.get(ClientResponse, question.answer_response_id) if question.answer_response_id else None
    current_metadata = json.loads(current_response.analysis_json or "{}") if current_response else {}
    return {
        "question": {"id": question.id, "code": question.code, "text": question.text},
        "can_set": question.status != "answered" or current_metadata.get("member_id") == actor.id,
        "items": items,
    }


@router.get("/questions/{question_id}/answer-history/owner")
def owner_answer_history(question_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    require_owner(actor)
    question = db.scalar(select(Question).where(
        Question.id == question_id, Question.project_id == project.id))
    if not question or question.dismissed:
        raise HTTPException(404, "Clarification not found.")

    from app.services.client_decisions import freelancer_owns_answer

    items = []
    current_marked = False
    for revision in reversals.personal_revisions(db, project, actor):
        for change in revision.changes:
            if (change.get("section") != "questions" or change.get("entity") != question.id
                    or change.get("field") != "answer"):
                continue
            answer = change.get("after")
            if not isinstance(answer, str) or not answer.strip():
                continue
            is_current = answer == question.answer and not current_marked
            current_marked = current_marked or is_current
            items.append({
                "id": revision.id, "body": answer,
                "created_at": c.timestamp(revision.created_at), "current": is_current,
            })
    for number, item in enumerate(reversed(items), start=1):
        item["number"] = number

    return {
        "question": {"id": question.id, "code": question.code, "text": question.text},
        "current_revision": question_answer_revision(question),
        "can_set": freelancer_owns_answer(db, question),
        "items": items,
    }


class RestoreAnswerVersion(BaseModel):
    current_revision: str = Field(min_length=1, max_length=64)


@router.post("/questions/{question_id}/answer-history/{revision_id}/restore")
def restore_owner_answer(question_id: str, revision_id: str, body: RestoreAnswerVersion,
                         ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    require_owner(actor)
    from app.services.client_decisions import apply_freelancer_answer, freelancer_owns_answer
    from app.services.semantic_writes import StaleEvidence

    question = db.scalar(select(Question).where(
        Question.id == question_id, Question.project_id == project.id))
    if not question or question.dismissed:
        raise HTTPException(404, "Clarification not found.")

    if question_answer_revision(question) != body.current_revision:
        raise HTTPException(409, "This question changed. Reload its answer history before choosing a version.")
    if not freelancer_owns_answer(db, question):
        raise HTTPException(409, "The current answer belongs to the client and cannot be replaced here.")

    revision = next((row for row in reversals.personal_revisions(db, project, actor)
                     if row.id == revision_id), None)
    answer = next((change.get("after") for change in revision.changes
                   if change.get("section") == "questions" and change.get("entity") == question.id
                   and change.get("field") == "answer"), None) if revision else None
    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(404, "Earlier answer version not found.")
    if answer == question.answer:
        raise HTTPException(409, "This answer version is already current.")

    try:
        apply_freelancer_answer(db, project, actor, question, answer)
    except StaleEvidence:
        raise HTTPException(409, "This project changed. Reload the answer history before trying again.") from None
    applied = versions.latest(db, project.id)
    return {"revision_id": applied.id if applied else "", "answer": answer}


@router.get("/project")
def get_projection(ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, connection = ctx
    output = {"name": connection.project_label if connection else project.name,
              "freelancer": connection.freelancer_label if connection else "Freelancer",
              "currency": project.currency, "status": project.status, "permissions": sorted(actor.permissions),
              "actor_id": actor.id, "revision": project_revision(project)}
    if actor.can("answer"):
        from app.services import suggestion_context
        output["suggestion_revision"] = suggestion_context.build(db, project, actor, connection)["revision"]
    if actor.owner:
        output["requirements"] = [requirement(row) for row in project.requirements if row.status == "active"
                                  and row.field not in {"budget", "cost"}]
        output["budget"] = {"amount": project.client_budget_paise}
        output["estimates"] = [{"name": row.name, "amount": row.price_paise,
                                "included": row.included} for row in project.pricing if not row.archived]
    else:
        # Requirements and internal analysis are not client-facing. Keep the
        # legacy projection key empty for older clients.
        output["requirements"] = []
    if actor.can("answer"):
        visible_questions = [row for row in project.questions
                             if not row.dismissed and (actor.owner or c.question_visible(row, actor))]
        answer_responses = {row.id: row for row in db.scalars(select(ClientResponse).where(
            ClientResponse.id.in_([q.answer_response_id for q in visible_questions if q.answer_response_id]))).all()}
        answer_metadata = {key: json.loads(row.analysis_json or "{}") for key, row in answer_responses.items()}
        output["questions"] = [{
            "id": row.id, "requirement_id": row.requirement_id if actor.owner else None,
            "code": row.code, "text": row.text, "field": row.field, "priority": row.priority,
            "status": row.status, "answer": row.answer, "answer_quote": row.answer_quote,
            "answer_response_id": row.answer_response_id, "answered_at": iso(row.answered_at),
            "answer_author": answer_metadata.get(row.answer_response_id, {}).get("answered_by", ""),
            "budget_answer": answer_metadata.get(row.answer_response_id, {}).get("budget_answer"),
            "can_edit_answer": bool(not actor.owner and answer_metadata.get(row.answer_response_id, {}).get("member_id") == actor.id),
            "dismissed": row.dismissed, "shared": row.shared,
            "shared_with": row.shared_with if actor.owner else None,
        } for row in visible_questions]
    if actor.can("progress"):
        plan = planning.read(db, project)
        from app.services.planning_evidence import active_tasks, progress as work_progress
        active = active_tasks(plan)
        detail = work_progress(active)
        def progress(rows):
            return work_progress(rows)["percent"]
        phases = [{"id": phase["id"], "title": phase["title"], "archived": bool(phase.get("archived")),
                   "progress": progress([task for task in active if task["phase_id"] == phase["id"]])}
                  for phase in plan["phases"] if not phase.get("archived")]
        deliverables = [
            {"id": item["id"], "title": item["title"], "accepted": item.get("accepted", False),
             "description": item.get("description", ""),
             "acceptance_criteria": item.get("acceptance_criteria", []),
             "progress": progress([task for task in active if task.get("deliverable_id") == item["id"]])}
            for item in plan["deliverables"]]
        output["progress"] = detail["percent"]
        output["progress_detail"] = detail
        output["phases"] = phases
        output["deliverables"] = deliverables
        plan_payload = {"version": plan.get("version", 0), "revision": plan.get("revision", ""),
                        "stale": bool(plan.get("stale")), "generation_at": plan.get("generation_at"),
                        "progress": detail, "phases": phases, "deliverables": deliverables}
        if actor.can("tasks"):
            tasks = [{"id": task["id"], "title": task["title"],
                      "description": task.get("description", ""), "phase_id": task["phase_id"],
                      "deliverable_id": task.get("deliverable_id", ""),
                      "priority": task.get("priority", "medium"), "status": task.get("state", "ready"),
                      "state": task.get("state", "ready"), "done": bool(task.get("done")),
                      "archived": False, "source_ids": list(task.get("source_ids", [])),
                      "steps": [{"id": step["id"], "title": step["title"], "done": bool(step["done"])}
                                for step in task.get("steps", [])]} for task in active]
            output["tasks"] = tasks
            plan_payload["tasks"] = tasks
        output["plan"] = plan_payload
        output["plan_version"] = plan_payload["version"]
        output["plan_stale"] = plan_payload["stale"]
        output["plan_generation_at"] = plan_payload["generation_at"]
    if actor.can("brief"):
        from app.services import live_brief
        shared = live_brief.latest_shared(db, project.id)
        if project.brief_shared:
            shared = live_brief.ensure_current(db, project, actor) or shared
        current = live_brief.current_revision(db, project)
        visible = bool(actor.owner or project.brief_shared)
        output["brief_shared"] = bool(project.brief_shared)
        output["brief_revision"] = current if actor.owner else (shared.revision if shared and visible else "")
        output["shared_brief"] = None
        if shared and visible:
            output["shared_brief"] = live_brief.shared_view(db, project, shared, actor)
    elif actor.owner:
        output["brief_shared"] = bool(project.brief_shared)
    return output


@router.get("/brief/history")
def published_history(
    ctx=Depends(context),
    db: Session = Depends(get_db),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0),
):
    project, actor, connection = ctx
    actor.require("brief")
    if not actor.owner and not project.brief_shared:
        raise HTTPException(403, "The brief is not currently shared with clients.")
    from app.services import live_brief
    if project.brief_shared:
        live_brief.ensure_current(db, project, actor)
    latest = live_brief.latest_shared(db, project.id)
    current = latest.revision if latest else ""
    query = select(SharedBrief).where(
        SharedBrief.project_id == project.id, SharedBrief.deleted_at.is_(None))
    if not actor.owner:
        query = query.where(SharedBrief.shared.is_(True))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    shared = db.scalars(query.order_by(
        SharedBrief.number.desc(), SharedBrief.created_at.desc(), SharedBrief.id.desc()
    ).offset(offset).limit(limit + 1)).all()
    has_more = len(shared) > limit
    return {
        "items": [live_brief.history_item(db, project, row, current) for row in shared[:limit]],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
    }


class BriefRevisionSharing(BaseModel):
    shared: bool


@router.patch("/brief/history/{brief_id}")
def update_published_revision(
    brief_id: str,
    body: BriefRevisionSharing,
    ctx=Depends(context),
    db: Session = Depends(get_db),
):
    project, actor, _ = ctx
    require_owner(actor)
    project = c.write_lock(db, project.id)
    row = db.get(SharedBrief, brief_id)
    if not row or row.project_id != project.id or row.deleted_at is not None:
        raise HTTPException(404, "Brief revision not found.")
    if row.shared != body.shared:
        row.shared = body.shared
        label = row.number or row.revision[:12]
        c.record(
            db, project, actor,
            "brief_revision_shared" if body.shared else "brief_revision_unshared",
            f"{'Shared' if body.shared else 'Hid'} brief revision {label} {'with' if body.shared else 'from'} clients.",
            entity=row.id, permission="brief",
            details={"revision": row.revision, "number": row.number, "shared": body.shared},
        )
        db.commit()
    from app.services import live_brief
    latest = live_brief.latest_shared(db, project.id)
    return {"item": live_brief.history_item(db, project, row, latest.revision if latest else "")}


@router.delete("/brief/history/{brief_id}")
def delete_published_revision(
    brief_id: str,
    ctx=Depends(context),
    db: Session = Depends(get_db),
):
    project, actor, _ = ctx
    require_owner(actor)
    project = c.write_lock(db, project.id)
    row = db.get(SharedBrief, brief_id)
    if not row or row.project_id != project.id or row.deleted_at is not None:
        raise HTTPException(404, "Brief revision not found.")
    row.deleted_at = utcnow()
    label = row.number or row.revision[:12]
    c.record(
        db, project, actor, "brief_revision_deleted",
        f"Deleted brief revision {label} from history.",
        entity=row.id, permission="brief",
        details={"revision": row.revision, "number": row.number},
    )
    db.commit()
    return {"id": row.id, "deleted": True}


@router.get("/brief/draft")
def publication_draft(ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    require_owner(actor)
    from app.services import live_brief
    from app.services.publication import saved_document
    text, document = saved_document(project)
    return {"body": text, "document": document, "revision": live_brief.current_revision(db, project)}


@router.post("/brief/publish")
def publish(body: Publish, ctx=Depends(context), db: Session = Depends(get_db)):
    """Legacy publish call: enables persistent sharing for the saved draft."""
    project, actor, _ = ctx
    require_owner(actor)
    c.require_group(project)
    project = c.write_lock(db, project.id)
    from app.services import live_brief
    if not body.revision or body.revision != live_brief.current_revision(db, project):
        raise HTTPException(409, "The draft changed. Open the latest brief before publishing.")
    from app.services.publication import saved_document
    text, _document = saved_document(project)
    if not text.strip():
        raise HTTPException(422, "The saved brief is empty.")
    eligible = set(live_brief.approver_ids(db, project.id))
    if body.approvers and not set(body.approvers) <= eligible:
        raise HTTPException(422, "Select active members with brief approval permission.")
    project.brief_shared = True
    row = live_brief.sync_shared_revision(db, project, actor=actor)
    if not row:
        raise HTTPException(422, "The saved brief is empty.")
    if not row.shared:
        row.shared = True
    db.commit()
    return {"id": row.id}


@router.get("/reviews")
def reviews(ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    query = select(CollaborationReview).where(
        CollaborationReview.project_id == project.id,
        CollaborationReview.kind.notin_(("reversal", "version_reversal", "reversal_approval")),
    )
    if not actor.owner:
        query = query.where(CollaborationReview.actor_id == actor.id)
    rows = db.scalars(query.order_by(CollaborationReview.created_at.desc()).limit(100))
    return {"items": [public_review(row) for row in rows if actor.owner or row.actor_id == actor.id]}


def find_review(db, project, actor, review_id):
    row = db.get(CollaborationReview, review_id)
    if not row or row.project_id != project.id or (not actor.owner and row.actor_id != actor.id):
        raise HTTPException(404, "Review not found.")
    return row


@router.post("/reviews", status_code=201)
def submit(body: ReviewInput, request: Request, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, connection = ctx
    if body.kind in {"reversal", "reversal_approval"}:
        raise HTTPException(409, "Personal changes are reverted directly from history; no reversal request or approval is needed.")
    if body.kind == "scope":
        actor.require("chat")
    else:
        permission = {"answer": "answer", "revision": "request_revision",
                      "approval": "approve"}[body.kind]
        actor.require(permission)
    limit(request, "collab_review", 3)
    if actor.owner or not body.body.strip():
        raise HTTPException(422, "A client and submitted text are required.")
    if body.kind == "answer":
        question = db.get(Question, body.entity_id)
        if not question or question.project_id != project.id:
            raise HTTPException(404, "Clarification not found.")
        return apply_client_answer(db, project, actor, connection, body, question)
    c.write_lock(db, project.id)
    revision = project_revision(project)
    status = "pending"
    details = {}
    if body.kind in {"approval", "revision"}:
        from app.services import live_brief
        shared = shared_brief(db, project)
        if (not project.brief_shared or not shared or shared.id != body.entity_id
                or shared.revision != body.revision):
            raise HTTPException(409, "This brief revision is no longer current.")
        if body.kind == "approval" and actor.id not in live_brief.approver_ids(db, project.id):
            raise HTTPException(403, "You are not a designated approver for this revision.")
        revision = shared.revision
        if body.kind == "approval":
            status = "accepted"
    if body.kind == "scope":
        pending = db.scalar(select(CollaborationReview).where(
            CollaborationReview.project_id == project.id, CollaborationReview.actor_id == actor.id,
            CollaborationReview.kind == "scope", CollaborationReview.body == body.body.strip(),
            CollaborationReview.status.in_(("pending", "later"))))
        if pending:
            return public_review(pending)
        revision = compute_input_hash({"revision": revision, "body": body.body.strip()})
    lookup = select(CollaborationReview).where(
        CollaborationReview.project_id == project.id, CollaborationReview.actor_id == actor.id,
        CollaborationReview.kind == body.kind, CollaborationReview.entity_id == body.entity_id,
        CollaborationReview.revision == revision)
    row = db.scalar(lookup)
    if row:
        if row.status in {"rejected", "withdrawn"} and body.kind in {"answer", "scope", "revision"}:
            # Resubmitting the same wording after a decision reopens the submission
            # instead of silently returning the old rejected/withdrawn row.
            row.body, row.status, row.details = body.body.strip(), status, details
            if details.get("source_suggestion_id"):
                from app.suggestion_models import ProjectSuggestion
                source = db.get(ProjectSuggestion, details["source_suggestion_id"])
                source.status, source.edited_text, source.entity_id = "used", body.body.strip(), row.id
            c.record(db, project, actor, f"{body.kind}_submitted",
                     {"answer": "Submitted a clarification answer.", "scope": "Proposed a scope change.",
                      "revision": "Requested a brief revision."}[body.kind],
                     entity=row.id, permission={"answer": "answer", "revision": "brief", "scope": "chat"}[body.kind])
            db.commit()
        return public_review(row)
    row = CollaborationReview(project_id=project.id, actor_id=actor.id, actor_name=actor.name,
                              kind=body.kind, entity_id=body.entity_id, revision=revision,
                              body=body.body.strip(), status=status, details=details)
    db.add(row)
    db.flush()
    if details.get('source_suggestion_id'):
        from app.suggestion_models import ProjectSuggestion
        source = db.get(ProjectSuggestion, details['source_suggestion_id'])
        source.status, source.edited_text, source.entity_id = 'used', body.body.strip(), row.id
    c.record(db, project, actor, f"{body.kind}_submitted",
             {"answer": "Submitted a clarification answer.", "scope": "Proposed a scope change.",
              "revision": "Requested a brief revision.", "approval": "Approved the shared brief revision."}[body.kind],
             entity=row.id, permission={"answer": "answer", "approval": "brief", "revision": "brief",
                                        "scope": "chat"}[body.kind],
             announce=body.kind != "approval")
    db.commit()
    return public_review(row)


@router.post("/questions/{question_id}/undo")
def undo_client_answer(question_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    _, actor, _ = ctx
    if actor.owner:
        raise HTTPException(403, "Question answers are submitted by clients.")
    actor.require("answer")
    raise HTTPException(409, "Submitted answers are preserved. Review eligible personal changes in My Activity.")


@router.get("/reviews/{review_id}")
def review_detail(review_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    row = find_review(db, project, actor, review_id)
    if row.kind in {"reversal", "version_reversal", "reversal_approval"}:
        raise HTTPException(409, "Personal reversals are applied directly from history; no approval workflow is used.")
    result = public_review(row)
    if actor.owner and row.kind == "answer":
        from app.models import AnalysisJob
        candidates = db.scalars(select(AnalysisJob).where(AnalysisJob.project_id == project.id,
            AnalysisJob.kind == "process_review").order_by(AnalysisJob.created_at.desc())).all()
        job = next((job for job in candidates if json.loads(job.payload_json or "{}").get("review_id") == row.id), None)
        if job:
            result["processing"] = job.status in {"queued", "running"}
            result["processing_error"] = "Answer analysis failed. Review the project and retry." if job.status == "failed" else ""
    if actor.owner:
        result["details"] = row.details
    result["activity_id"] = db.scalar(select(ProjectActivity.id).where(
        ProjectActivity.project_id == project.id, ProjectActivity.entity_id == row.id).order_by(ProjectActivity.created_at).limit(1))
    return result


@router.post("/reviews/{review_id}/impact")
def analyze_impact(review_id: str, request: Request, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    require_owner(actor)
    limit(request, "collab_ai", 5)
    raise HTTPException(409, "Personal reversals are reviewed directly from history; impact analysis requests are no longer used.")


@router.post("/reviews/{review_id}/decision")
def decide(review_id: str, body: Decision, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    # The background interpreter fences its model result before the first write.
    # Holding BEGIN IMMEDIATE across inference blocks every SQLite writer.
    if not db.info.get("processing_client_review"):
        c.write_lock(db, project.id)
    row = find_review(db, project, actor, review_id)
    if row.kind in {"reversal", "version_reversal", "reversal_approval"}:
        raise HTTPException(409, "Personal reversals are applied directly from history; no approval decision is needed.")
    if row.status not in {"pending", "later"}:
        raise HTTPException(409, "This submission was already decided.")
    if body.decision == "withdraw":
        if row.kind == "answer":
            raise HTTPException(409, "Submitted answers are preserved in project history.")
        if actor.owner or row.actor_id != actor.id:
            raise HTTPException(403, "Only the author can withdraw this submission.")
    else:
        require_owner(actor)
    if (body.decision == "accept" and row.kind == "answer" and ai.is_configured()
            and not db.info.get("processing_client_review")):
        if not body.confirmed:
            raise HTTPException(422, "Confirm before processing this client answer.")
        db.commit()
        job, _ = jobs.enqueue_job(db, project, "process_review", {"review_id": row.id})
        if job.kind != "process_review" or json.loads(job.payload_json).get("review_id") != row.id:
            raise HTTPException(409, "Wait for current project analysis to finish.")
        from fastapi.encoders import jsonable_encoder
        from fastapi.responses import JSONResponse
        return JSONResponse(jsonable_encoder({**public_review(row), "processing": True}), status_code=202)
    changed = False
    interpreted_answer = False
    if body.decision == "accept":
        if row.kind in {"answer", "scope"} and not body.confirmed:
            raise HTTPException(422, "Confirm before changing the agreed project.")
        if not db.info.get("processing_client_review") and jobs.get_active_job(db, project.id):
            raise HTTPException(409, "Wait for project analysis to finish before applying this decision.")
        if row.kind == "answer":
            q = db.get(Question, row.entity_id)
            previous_response = db.get(ClientResponse, q.answer_response_id) if q and q.answer_response_id else None
            already_interpreted = bool(previous_response and
                json.loads(previous_response.analysis_json or "{}").get("review_id") == row.id)
            if not q or (q.status != "open" and not already_interpreted) or q.dismissed or q.text != row.details.get("question"):
                raise HTTPException(409, "This question has changed or has already been answered.")
            if ai.is_configured() or already_interpreted:
                from app.services.client_decisions import interpret
                interpret(db, project, row, q)
                interpreted_answer = True
            else:
                if q.field in {"budget", "payment_gateway"}:
                    raise HTTPException(409, "Review this answer with the existing client-response analysis before applying it.")
                response = ClientResponse(project_id=project.id, seq=workspace._next_seq(db, ClientResponse, project.id),
                                          text=row.body, summary=f"Clarification submitted by {row.actor_name}",
                                          analysis_json=json.dumps({"member_id": row.actor_id, "review_id": row.id,
                                                                    "question_id": q.id, "revision": row.revision}))
                db.add(response)
                db.flush()
                q.answer, q.answer_quote, q.answer_response_id = row.body, row.body, response.id
                q.status, q.answered_at = "answered", utcnow()
                # A general answer is recorded against its question without creating an unsupported scope item.
                if q.field not in {"feature", "scope_detail", "general"}:
                    workspace._apply_answer(db, project, q.field, row.body, row.body, response.id)
            changed = True
        if row.kind == "scope":
            change = db.get(ScopeChange, row.details.get("scope_change_id")) if row.details.get("scope_change_id") else None
            if not change or change.decision != "yes" or not change.applied:
                raise HTTPException(409, "Analyze this submission and accept its scope proposal in Clarifications first.")
    row.status = {"accept": "accepted", "reject": "rejected", "later": "later", "withdraw": "withdrawn"}[body.decision]
    if changed and not interpreted_answer:
        draft = workspace.working_brief(db, project)
        draft.stale = True
    c.record(db, project, actor, f"{row.kind}_{row.status}", f"Marked a {row.kind} submission {row.status}.",
             entity=row.id, permission="answer" if row.kind == "answer" else
             "chat" if row.kind == "scope" else "brief" if row.kind == "revision" else "activity")
    db.commit()
    if changed:
        if interpreted_answer:
            jobs.refresh_answer_outputs(db, project)
        else:
            try:
                jobs.refresh_documents(db, project)
            except (ai.AIUnavailable, ValueError):
                db.rollback()
            jobs.refresh_existing_plan(db, project)
    return public_review(row)


@router.post("/analyze")
def analyze(body: Selected, request: Request, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    require_owner(actor)
    limit(request, "collab_ai", 5)
    sources = []
    for key in dict.fromkeys(body.messages):
        row = db.get(ProjectMessage, key)
        if not row or row.project_id != project.id:
            raise HTTPException(404, "Message not found.")
        sources.append({"id": row.id, "body": row.body, "author": row.actor_name, "actor_id": row.actor_id})
    for key in dict.fromkeys(body.comments):
        row = db.get(ActivityComment, key)
        if not row or row.deleted_at:
            raise HTTPException(404, "Comment not found.")
        parent = visible_activity(db, project, actor, row.activity_id)
        sources.append({"id": row.id, "body": row.body, "author": row.actor_name, "actor_id": row.actor_id, "context": parent.description})
    for key in dict.fromkeys(body.reviews):
        row = find_review(db, project, actor, key)
        if row.status not in {"pending", "later"} or row.kind not in {"answer", "scope"}:
            raise HTTPException(409, "Select an open answer or scope submission.")
        sources.append({"id": row.id, "body": row.body, "author": row.actor_name, "actor_id": row.actor_id,
                        "question_id": row.entity_id if row.kind == "answer" else "",
                        "context": row.details.get("question", "")})
    if not sources or sum(len(row["body"]) for row in sources) > 12000:
        raise HTTPException(422, "Select discussion evidence up to 12,000 characters.")
    pid, revision = project.id, project_revision(project)
    context_items = [{"id": row.id, "title": row.title, "category": row.category, "value": row.value}
                     for row in project.requirements if row.status == "active"]
    task = "stakeholder_review" if body.reviews and all(
        db.get(CollaborationReview, key).kind == "answer" for key in body.reviews) and not (body.messages or body.comments) else "discussion_review"
    result = intelligence.run(db, project, task, {"sources": sources, "requirements": context_items, "revision": revision})
    db.commit()
    evidence = {row["id"]: row for row in sources}
    scope_findings = [finding for finding in result["findings"] if finding["kind"] in {"add", "remove", "modify"}]
    needs_review = bool(scope_findings)
    if needs_review:
        from app.agents.scope_reconciliation import reconcile
        corrected = reconcile(db, project, scope_findings, [row for row in project.requirements if row.status == "active"], sources)
        result["findings"] = [row for row in result["findings"] if row["kind"] not in {"add", "remove", "modify"}] + corrected
        db.commit()
    locked = c.write_lock(db, pid)
    db.expire(locked, ["requirements", "scope_changes", "pricing"])
    if project_revision(locked) != revision:
        raise HTTPException(409, "The project changed during analysis. Review the latest scope first.")
    draft = []
    for finding in result["findings"]:
        if finding["kind"] not in {"add", "remove", "modify"}:
            continue
        parent = evidence[finding["source_id"]]
        pending_review = db.get(CollaborationReview, parent["id"]) if parent["id"] in body.reviews else None
        if pending_review and pending_review.details.get("scope_change_id"):
            pending_change = db.get(ScopeChange, pending_review.details["scope_change_id"])
            if (needs_review and pending_change and not pending_change.applied
                    and pending_change.decision in {"pending", "later"}
                    and pending_change.quote == finding["quote"]):
                pending_change.feature_name = finding["title"].strip()
                pending_change.change_type = finding["kind"]
            continue
        feature = finding["title"].strip()
        current = next((row for row in locked.requirements if row.status == "active" and row.category == "confirmed"
                        and row.field == "feature" and row.title.casefold() == feature.casefold()), None)
        if (finding["kind"] == "add") == bool(current):
            continue
        existing = db.scalar(select(ScopeChange).where(ScopeChange.project_id == pid, ScopeChange.quote == finding["quote"],
                                                        ScopeChange.feature_name == feature, ScopeChange.change_type == finding["kind"]))
        if existing:
            if pending_review:
                pending_review.details = {**pending_review.details, "scope_change_id": existing.id}
                if existing.applied and existing.decision == "yes":
                    pending_review.status = "accepted"
            continue
        response = ClientResponse(project_id=pid, seq=workspace._next_seq(db, ClientResponse, pid),
                                  text=parent["body"], summary=f"Selected discussion by {parent['author']}",
                                  analysis_json=json.dumps({"discussion_source_id": parent["id"], "revision": revision}))
        db.add(response)
        db.flush()
        change = ScopeChange(project_id=pid, response_id=response.id, feature_name=feature, change_type=finding["kind"],
                             description=finding["description"], proposed_scope=finding["quote"],
                             previous_scope=current.value if current else "", quote=finding["quote"])
        db.add(change)
        db.flush()
        if pending_review:
            pending_review.details = {**pending_review.details, "scope_change_id": change.id}
        draft.append(change.id)
    db.commit()
    return {"findings": result["findings"], "scope_proposals": draft}


@router.get("/suggestions")
def suggestions(request: Request, question_id: str | None = Query(default=None, max_length=64),
                targets: list[str] | None = Query(default=None, max_length=8),
                ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, connection = ctx
    actor.require("answer")
    limit(request, "collab_ai", 1)
    from app.services.suggestions import answers
    if targets and (question_id is not None or any(not value or len(value) > 64 for value in targets)):
        raise HTTPException(422, "Choose a single question or a batch of questions.")
    return answers(db, project, actor, connection, question_id, targets=targets)


def personal_revisions(db, project, actor):
    return reversals.personal_revisions(db, project, actor)


def personal_change_data(db, row):
    reversed_row = reversals.reverted_revision(db, row)
    sections = sorted({change["section"] for change in row.changes})
    question_id = next((change["entity"] for change in row.changes
                        if change.get("section") == "questions"
                        and change.get("field") in {"answer", "answer_quote", "answer_response_id", "answered_at", "status"}),
                       None)
    content_changes = any(change.get("section") != "publications" for change in row.changes)
    return {"id": row.id, "number": row.number, "title": row.title, "sections": sections,
            "created_at": c.timestamp(row.created_at), "actor_name": row.actor_name,
            "reason": row.reason or "", "operation": row.operation,
            "question_id": question_id, "reverted": bool(reversed_row),
            "reversible": bool(row.before and content_changes and not reversed_row)}


def safe_personal_changes(changes):
    allowed = {"requirements", "questions", "scope_changes", "plan_tasks", "plan_deliverables",
               "plan_phases", "brief"}
    private = {"price_impact_paise", "applied_cost_delta", "price_paise", "budget"}
    plan_fields = {"id", "title", "done", "state", "archived", "source_ids", "phase_id",
                   "deliverable_id", "dependencies"}
    result = []
    for item in changes:
        section = item["section"]
        if section not in allowed or item["field"] in private:
            continue
        safe = {key: item[key] for key in ("section", "field", "before", "after")}
        if section == "brief":
            safe.update(before="Earlier shared brief draft", after="Updated shared brief draft")
        else:
            for side in ("before", "after"):
                if isinstance(safe[side], dict):
                    fields = plan_fields if section.startswith("plan_") else None
                    safe[side] = {
      key: value for key, value in safe[side].items()
      if key not in private and (fields is None or key in fields)
                    }
        result.append(safe)
    return result


def personal_revert_preview(db, project, row):
    return reversals.revert_preview(db, project, row)


def presented_changes(changes, owner):
    if owner:
        return [
            {"section": item["section"], "field": item.get("field"),
             "before": item.get("before"), "after": item.get("after")}
            for item in changes if item.get("section") != "publications"
        ]
    return safe_personal_changes(changes)


@router.get("/changes")
def personal_changes(q: str = Query(default="", max_length=120),
                     ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("reversal")
    rows = personal_revisions(db, project, actor)
    term = q.strip().casefold()
    items = []
    for row in rows:
        changes = presented_changes(row.changes, actor.owner)
        searchable = " ".join((row.title, row.reason, json.dumps(changes, ensure_ascii=False))).casefold()
        if not term or term in searchable:
            items.append(personal_change_data(db, row))
    return {"items": items}


@router.get("/changes/{revision_id}/preview")
def preview_personal_revert(revision_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("reversal")
    row = next((item for item in personal_revisions(db, project, actor) if item.id == revision_id), None)
    if not row:
        raise HTTPException(404, "Personal change not found.")
    if not personal_change_data(db, row)["reversible"]:
        raise HTTPException(409, "This personal change has already been reverted.")
    preview = personal_revert_preview(db, project, row)
    return {
        "original": personal_change_data(db, row),
        "current_revision": preview["current_revision"],
        "changes": presented_changes(preview["changes"], actor.owner),
        "blockers": preview["blockers"],
        "conflicts": [{"section": item["section"], "field": item.get("field"),
                       "message": item.get("message") or "A later project change modified this information."}
                      for item in preview["conflicts"]],
        "completed_work": preview["completed_work"],
        "dependency_conflicts": preview["dependency_conflicts"],
        "contract_conflicts": preview["contract_conflicts"],
    }


@router.post("/changes/{revision_id}/revert")
def revert_personal_change(revision_id: str, body: PersonalRevert,
         ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("reversal")
    if not body.confirmed:
        raise HTTPException(422, "Confirm Revert Change after reviewing its impact.")
    project = c.write_lock(db, project.id)
    row = next((item for item in personal_revisions(db, project, actor) if item.id == revision_id), None)
    if not row:
        raise HTTPException(404, "Personal change not found.")
    applied, brief_warning = reversals.execute_safe_revert(
        db, project, actor, row, body.current_revision, body.reason,
        activity_kind="personal_change_reverted",
        activity_text=f"{actor.name} reverted personal change {row.number}.",
    )
    return {"revision_id": applied.id if applied else "", "number": applied.number if applied else 0,
            "brief_warning": brief_warning}


@router.get("/changes/{revision_id}")
def personal_change_detail(revision_id: str, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("reversal")
    row = next((item for item in personal_revisions(db, project, actor) if item.id == revision_id), None)
    if not row:
        raise HTTPException(404, "Personal change not found.")
    # Only the member's shared requirement and clarification content is disclosed.
    return {**personal_change_data(db, row), "changes": presented_changes(row.changes, actor.owner)}


@router.get("/analyses")
def analyses(ctx=Depends(context), db: Session = Depends(get_db)):
    from app.collaboration_models import CollaborationAIResult
    project, actor, _ = ctx
    require_owner(actor)
    rows = db.scalars(select(CollaborationAIResult).where(
        CollaborationAIResult.project_id == project.id,
        CollaborationAIResult.task.in_(("discussion_review", "stakeholder_review")))
        .order_by(CollaborationAIResult.created_at.desc()).limit(10)).all()
    return {"items": [{"id": row.id, "task": row.task, "result": row.result,
                        "created_at": row.created_at} for row in rows]}
