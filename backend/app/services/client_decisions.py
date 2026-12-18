"""Interpret accepted stakeholder replies through the existing response pipeline."""
import json
from app.models import ClientResponse
from app.services import currency, jobs, workspace


def _apply(db, project, review, question, use_ai: bool):
    attribution = {
        "member_id": review.actor_id, "answered_by": review.actor_name,
        "review_id": review.id, "question_id": question.id, "client_answer": True,
    }
    previous = next((row for row in project.responses
                     if json.loads(row.analysis_json or "{}").get("review_id") == review.id), None)
    if previous:
        review.details = {**review.details, "response_id": previous.id}
        return {"response_id": previous.id}
    result = workspace.process_response(
        db, project, review.body, use_ai=use_ai, source_metadata=attribution,
        progress_cb=db.info.get("job_progress"), target_question_id=question.id,
        target_answer=review.body, defer_brief=use_ai,
        revision_meta={
            "actor_id": review.actor_id, "actor_name": review.actor_name, "actor_role": "Client",
            "title": f"{review.actor_name} answered {question.code or 'a clarification'}",
            "operation": "client_answer", "reason": f"Clarification answered by {review.actor_name}.",
        },
    )
    response = db.get(ClientResponse, result["response_id"])
    response.analysis_json = json.dumps({
        **json.loads(response.analysis_json or "{}"),
        "member_id": review.actor_id, "review_id": review.id, "question_id": question.id,
    })
    review.details = {**review.details, "response_id": response.id,
                      "analysis": result}
    return result


def interpret(db, project, review, question):
    return _apply(db, project, review, question, use_ai=True)


def apply_locally(db, project, review, question):
    """Record a specific clarification answer without an AI provider call."""
    return _apply(db, project, review, question, use_ai=False)


def needs_budget_answer_repair(project, response):
    """Allow an unchanged legacy answer to be saved once under the new cap validation."""
    metadata = json.loads(response.analysis_json or "{}")
    if metadata.get("budget_answer"):
        return False
    caps = currency.explicit_budget_caps(response.text, project.currency)
    amounts = {value for value, _quote in caps}
    return len(amounts) == 1 and None not in amounts and project.client_budget_paise not in amounts


def freelancer_owns_answer(db, question):
    if not question.answer_response_id:
        return True  # Older manual answers have no response row.
    response = db.get(ClientResponse, question.answer_response_id)
    return bool(response and json.loads(response.analysis_json or "{}").get("freelancer_answer"))


def apply_freelancer_answer(db, project, actor, question, answer):
    from app.services import ai

    if answer == question.answer and question.status == "answered" and question.answer_response_id:
        previous = db.get(ClientResponse, question.answer_response_id)
        if not previous or not needs_budget_answer_repair(project, previous):
            return
    uses_ai = ai.is_configured()
    workspace.process_response(
        db, project, answer, target_question_id=question.id, target_answer=answer, defer_brief=uses_ai,
        source_metadata={"freelancer_answer": True, "answered_by": actor.name, "question_id": question.id},
        revision_meta={
            "actor_id": actor.id, "actor_name": actor.name, "actor_role": actor.role,
            "operation": "freelancer_answer",
            "title": f"{actor.name} answered {question.code or 'a clarification'}",
        },
    )
    jobs.refresh_answer_outputs(db, project)


def has_synced_answer(db, question):
    """An answer with downstream changes must be undone through the revision ledger."""
    from sqlalchemy import select
    from app.revision_models import ProjectRevision

    if not question.answer_response_id:
        return False
    for revision in db.scalars(select(ProjectRevision).where(
        ProjectRevision.project_id == question.project_id,
        ProjectRevision.operation == "freelancer_answer",
    ).order_by(ProjectRevision.number.desc())):
        if any(change.get("entity") == question.id and change.get("field") == "answer_response_id"
               and change.get("after") == question.answer_response_id for change in revision.changes):
            return any(change.get("section") != "questions" for change in revision.changes)
    return False
