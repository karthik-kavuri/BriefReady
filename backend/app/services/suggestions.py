"""Generate, verify, persist and invalidate drafts without approving project scope."""
import json
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.agents import collaboration_intelligence as intelligence
from app.agents.graph import compute_input_hash
from app.agents.suggestion_contracts import SuggestionBundle, SUGGESTIONS_PROMPT, REVIEW_PROMPT
from app.models import Question, ScopeChange, utcnow
from app.suggestion_models import ProjectSuggestion
from app.services import ai, collaboration, suggestion_context

intelligence.TASKS["workspace_suggestions"] = (SuggestionBundle, SUGGESTIONS_PROMPT)
intelligence.TASKS["workspace_suggestions_review"] = (SuggestionBundle, REVIEW_PROMPT)
SUPPORTED = {"confirmed", "excluded", "accepted", "approved", "published", "current", "current_request"}


def _citations(refs, context, classification):
    registry = context["evidence"]
    checked = []
    for ref in refs:
        source = registry.get(ref["evidence_id"])
        if not source or not ref["quote"].strip() or ref["quote"] not in source["text"]:
            raise ai.AIUnavailable(json.dumps({"code": "evidence_quote_mismatch", "evidence_id": ref["evidence_id"],
                "invalid_quote": ref["quote"], "exact_source_text": source["text"] if source else None}, ensure_ascii=False))
        checked.append({**ref, "label": source["label"], "entity_id": source["entity_id"],
                        "kind": source["kind"], "authority": source["authority"]})
    if not checked:
        raise ai.AIUnavailable("A suggestion did not include supporting context.")
    if classification == "supported" and not any(ref["authority"] in SUPPORTED for ref in checked):
        raise ai.AIUnavailable("An unresolved source cannot establish an agreed answer.")
    return checked


def _store(db, snapshot, surface, target, data):
    audience = snapshot["actor"].id
    fingerprint = compute_input_hash(data)
    query = select(ProjectSuggestion).where(ProjectSuggestion.project_id == snapshot["project"].id,
        ProjectSuggestion.audience == audience, ProjectSuggestion.revision == snapshot["revision"],
        ProjectSuggestion.surface == surface, ProjectSuggestion.target_id == target,
        ProjectSuggestion.fingerprint == fingerprint)
    existing = db.scalar(query)
    if existing:
        return existing
    row = ProjectSuggestion(project_id=snapshot["project"].id, audience=audience,
        revision=snapshot["revision"], surface=surface, target_id=target,
        fingerprint=fingerprint, data=data, model=db.info.get("collaboration_result_model") or ai.model_name(review=True))
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        row = db.scalar(query)
        if row is None:
            raise
    return row


def public(row):
    return {"id": row.id, "revision": row.revision, "surface": row.surface,
            "target_id": row.target_id, "status": row.status, "edited_text": row.edited_text,
            "entity_id": row.entity_id, **row.data, "reviewed": True}


def _unchanged(db, original, connection):
    db.commit()  # Only immutable AI receipts have been written so far.
    latest = suggestion_context.build(db, original["project"], original["actor"], connection, refresh=True)
    if latest["revision"] != original["revision"]:
        raise HTTPException(409, "The project changed while suggestions were being reviewed. Refresh the suggestions.")
    return latest


def answers(db, project, actor, connection=None, question_id=None, *, targets=None):
    snapshot = suggestion_context.build(db, project, actor, connection)
    snapshot["actor"].require("answer")
    context = snapshot["data"]
    requested = {question_id} if question_id is not None else set(targets or [])
    questions = [row for row in context["questions"] if row["status"] == "open"
                 and (not requested or row["id"] in requested)]
    if requested and len(questions) != len(requested):
        raise HTTPException(404, "Open question not found.")
    if not actor.owner and not ai.is_configured():
        return evidence_only_answers(db, snapshot, questions)
    output = []
    # Every active project question is covered for members with answer permission.
    for start in range(0, len(questions), 8):
        batch = questions[start:start + 8]
        payload = {"context": context, "generation_revision": snapshot["revision"],
                   "project": context["project"]["name"], "questions": batch,
                   "scope": context["requirements"],
                   "accepted_decisions": [row for row in context["questions"] if row["status"] == "answered"]}
        if actor.owner:
            payload["original_request"] = context["original_request"]
        generated = intelligence.run(db, project, "answer_suggestions", payload)
        db.commit()
        reviewed = intelligence.run(db, project, "answer_suggestion_review", {**payload, "candidates": generated})
        db.commit()  # Retain immutable review receipts even when evidence validation rejects a draft.
        by_id = {row["id"]: row for row in batch}
        def validate_answers(candidate):
            if {row["question_id"] for row in candidate["items"]} != set(by_id):
                raise ai.AIUnavailable("Reviewed drafts did not cover the requested questions.")
            for item in candidate["items"]:
                for choice in item["choices"]:
                    refs = choice.get("evidence") or [{"evidence_id": by_id[item["question_id"]]["evidence_id"],
                                                       "quote": by_id[item["question_id"]]["text"]}]
                    _citations(refs, context, choice["classification"])
        try:
            validate_answers(reviewed)
        except ai.AIUnavailable as error:
            db.commit()
            reviewed = intelligence.run(db, project, "answer_suggestion_review", {
                **payload, "candidates": reviewed, "validation_feedback": str(error)})
            db.commit()
            validate_answers(reviewed)
        latest = _unchanged(db, snapshot, connection)
        latest["actor"].require("answer")
        for item in reviewed["items"]:
            question = by_id[item["question_id"]]
            options = []
            for choice in item["choices"]:
                refs = choice.get("evidence") or [{"evidence_id": question["evidence_id"], "quote": question["text"]}]
                citations = _citations(refs, context, choice["classification"])
                data = {"draft": choice["text"], "why": item["why"], "tradeoff": choice["tradeoff"],
                        "classification": choice["classification"], "evidence": citations,
                        "requires_approval": choice["classification"] == "scope_expansion", "action": "answer"}
                row = _store(db, latest, "answers", item["question_id"], data)
                if not actor.owner or row.status != "ignored":
                    options.append(public(row))
            if not options:
                continue
            output.append({"question_id": item["question_id"], "why": item["why"],
                "alternatives": [row["draft"] for row in options],
                "tradeoffs": [row["tradeoff"] for row in options], "options": options,
                "revision": snapshot["revision"], "reviewed": True})
        db.commit()
    return {"items": output, "revision": snapshot["revision"], "reviewed": True}


def evidence_only_answers(db, snapshot, questions):
    context = snapshot["data"]
    output = []
    for question in questions:
        citations = _citations([{"evidence_id": question["evidence_id"], "quote": question["text"]}],
                               context, "confirmation")
        draft = "The shared project information does not confirm this yet. Please clarify: " + question["text"]
        why = ("No authorized shared evidence confirms this detail. This draft keeps it unresolved "
               "rather than treating an assumption as a requirement.")
        data = {"draft": draft, "why": why,
                "tradeoff": "Requests confirmation before committing this detail.",
                "classification": "confirmation", "evidence": citations,
                "requires_approval": False, "action": "answer"}
        row = _store(db, snapshot, "answers", question["id"], data)
        output.append({"question_id": question["id"], "why": why,
                       "alternatives": [row.data["draft"]],
                       "tradeoffs": [row.data["tradeoff"]],
                       "options": [public(row)], "revision": snapshot["revision"],
                       "reviewed": False})
    db.commit()
    return {"items": output, "revision": snapshot["revision"], "reviewed": False,
            "generation_mode": "evidence_only"}


def _validate_item(item, context):
    data = item.model_dump()
    targets = {row["entity_id"] for row in context["evidence"].values()}
    if item.target_id and item.target_id not in targets:
        raise ai.AIUnavailable("A suggestion referenced an unknown project item.")
    data["evidence"] = _citations(data["evidence"], context, item.classification)
    data["requires_approval"] = item.classification == "scope_expansion"
    if item.classification == "scope_expansion" and item.action == "task":
        raise ai.AIUnavailable("Unapproved scope cannot become implementation work.")
    confirmed = {row['id']: row for row in context['requirements'] if row['category'] == 'confirmed' and row['field'] == 'feature'}
    if item.action == 'scope' and (not item.feature_name or (item.scope_change != 'add' and item.target_id not in confirmed)):
        raise ai.AIUnavailable("A scope recommendation did not identify the relevant agreed feature.")
    if item.action == 'conflict' and item.target_id not in {row['id'] for row in context['conflicts'] if row['status'] == 'open'}:
        raise ai.AIUnavailable("A conflict suggestion did not identify an open conflict.")
    if item.action == "question" and any(row["status"] == "answered" and
        row["text"].strip().casefold() == item.draft.strip().casefold() for row in context["questions"]):
        raise ai.AIUnavailable("A suggestion repeated an already resolved question.")
    if item.action == "task":
        task = item.task
        plan = context.get("plan") or {}
        allowed = set(plan.get("source_labels", {}))
        phases = {row["id"] for row in plan.get("phases", []) if not row.get("archived")}
        tasks = {row["id"] for row in plan.get("tasks", []) if not row.get("archived")}
        deliverables = {row["id"] for row in plan.get("deliverables", [])}
        if (not task or task.phase_id not in phases or not task.source_ids or not set(task.source_ids) <= allowed
                or not set(task.dependencies) <= tasks or (task.deliverable_id and task.deliverable_id not in deliverables)
                or item.target_id in task.dependencies or (item.target_id and item.target_id not in tasks)):
            raise ai.AIUnavailable("The task draft did not reference current confirmed implementation evidence.")
        edges = {row["id"]: row.get("dependencies", []) for row in plan.get("tasks", []) if not row.get("archived")}
        if item.target_id:
            edges[item.target_id] = task.dependencies
            def reaches(start, target, visited):
                if start == target: return True
                if start in visited: return False
                visited.add(start)
                return any(reaches(next_id, target, visited) for next_id in edges.get(start, []))
            if any(reaches(dep, item.target_id, set()) for dep in task.dependencies):
                raise ai.AIUnavailable("A task suggestion would create a dependency cycle.")
    return data


def workspace(db, project, actor, connection=None, surface=None, target_id="", operation="revert"):
    if not actor.owner:
        raise HTTPException(403, "Workspace suggestions are available to the project owner.")
    snapshot = suggestion_context.build(db, project, actor, connection)
    context = snapshot["data"]
    if not context["evidence"]:
        return {"items": [], "revision": snapshot["revision"]}
    focus = {"surface": surface or "all", "target_id": target_id}
    if surface == "reversal" and target_id:
        from app.revision_models import ProjectRevision
        from app.services.version_control import preview
        revision = db.get(ProjectRevision, target_id)
        if not revision or revision.project_id != project.id:
            raise HTTPException(404, "Revision not found.")
        impact = preview(db, project, revision, operation)
        impact.pop("target", None)
        focus.update(operation=operation, impact=impact)
    payload = {"context": context, "generation_revision": snapshot["revision"], "focus": focus}
    generated = intelligence.run(db, project, "workspace_suggestions", payload)
    db.commit()
    reviewed = intelligence.run(db, project, "workspace_suggestions_review", {**payload, "candidates": generated})
    db.commit()
    def relevant(candidate):
        return [item for item in SuggestionBundle.model_validate(candidate).items
                if (not surface or item.surface == surface) and (not target_id or item.target_id == target_id)]
    def validate_bundle(candidate):
        accepted, rejected = [], []
        for item in relevant(candidate):
            try:
                accepted.append(_validate_item(item, context))
            except (ai.AIUnavailable, ValueError) as error:
                rejected.append({"title": item.title, "reason": str(error), "candidate": item.model_dump()})
        return accepted, rejected
    checked, rejected = validate_bundle(reviewed)
    if rejected:
        reviewed = intelligence.run(db, project, "workspace_suggestions_review", {
            **payload, "candidates": reviewed, "validation_feedback": rejected})
        db.commit()
        checked, rejected = validate_bundle(reviewed)
    # Preserve domain-validation outcomes privately. Invalid cards never become usable suggestions.
    from app.collaboration_models import CollaborationAIResult
    receipt_hash = compute_input_hash({"revision": snapshot["revision"], "focus": focus, "reviewed": reviewed})
    if not db.scalar(select(CollaborationAIResult.id).where(CollaborationAIResult.project_id == project.id,
            CollaborationAIResult.task == "suggestion_validation", CollaborationAIResult.revision == receipt_hash)):
        try:
            with db.begin_nested():
                db.add(CollaborationAIResult(project_id=project.id, task="suggestion_validation", revision=receipt_hash,
                    model=ai.model_name(review=True), result={"accepted_count": len(checked), "rejected": rejected}, elapsed_ms=0))
                db.flush()
        except IntegrityError:
            pass  # A concurrent request already retained the same immutable validation receipt.
    db.commit()
    if rejected and not checked:
        raise ai.AIUnavailable("No workspace suggestion passed evidence validation.")
    latest = _unchanged(db, snapshot, connection)
    items = []
    for data in checked:
        item = SuggestionBundle.model_validate({"items": [data]}).items[0]
        row = _store(db, latest, item.surface, item.target_id, data)
        if (not surface or item.surface == surface) and (not target_id or item.target_id == target_id):
            items.append(public(row))
    db.commit()
    return {"items": items, "revision": snapshot["revision"], "reviewed": True}


def item_for_actor(db, project, actor, connection, identifier, *, current=True):
    if not actor.owner:
        actor.require("answer")
    row = db.get(ProjectSuggestion, identifier)
    if not row or row.project_id != project.id or row.audience != actor.id:
        raise HTTPException(404, "Suggestion not found.")
    snapshot = suggestion_context.build(db, project, actor, connection)
    if current and row.revision != snapshot["revision"]:
        raise HTTPException(409, "This suggestion is out of date. Review the updated suggestions first.")
    return row, snapshot


def act(db, project, actor, connection, identifier, action, text=None):
    project = collaboration.write_lock(db, project.id)
    row, snapshot = item_for_actor(db, project, actor, connection, identifier, current=False)
    if action == "ignore" and not actor.owner:
        raise HTTPException(403, "Clients cannot ignore shared questions or answer suggestions.")
    if row.status == "drafted" and row.entity_id:
        return {"status": row.status, "entity_id": row.entity_id}
    if row.revision != snapshot["revision"]:
        raise HTTPException(409, "This suggestion is out of date. Review the updated suggestions first.")
    if action in {"question", "scope"} and not actor.owner:
        raise HTTPException(403, "Only the project owner can create workspace drafts.")
    draft = text.strip() if text is not None else row.data["draft"]
    if action != "ignore" and not draft:
        raise HTTPException(422, "Enter a draft before using the suggestion.")
    if action in {"question", "scope"} and row.data["action"] != action:
        raise HTTPException(422, "Use the review workflow indicated by this suggestion.")
    if action == "question":
        if len(draft) > 600:
            raise HTTPException(422, "Keep the question within 600 characters.")
        entity = Question(project_id=project.id, code=f"Q{len(project.questions) + 1}", text=draft,
                          field="general", priority=3, origin="manual", shared=False)
        db.add(entity); db.flush()
        row.entity_id = entity.id
    elif action == "scope":
        target = next((item for item in project.requirements if item.id == row.target_id and item.status == 'active'
                       and item.category == 'confirmed' and item.field == 'feature'), None)
        if row.data['scope_change'] != 'add' and not target:
            raise HTTPException(409, "The agreed feature changed. Refresh this recommendation.")
        entity = ScopeChange(project_id=project.id, feature_name=target.title if target else row.data["feature_name"],
            change_type=row.data['scope_change'], previous_scope=target.value if target else '',
            proposed_scope=draft, description="Owner-reviewed AI recommendation. Separate scope approval is required.",
            quote=row.data["evidence"][0]["quote"], decision="pending", applied=False)
        db.add(entity); db.flush()
        row.entity_id = entity.id
    row.status = "ignored" if action == "ignore" else "drafted" if action in {"question", "scope"} else "used"
    row.edited_text = draft
    row.updated_at = utcnow()
    collaboration.record(db, project, actor, "suggestion_reviewed", "Reviewed a project suggestion.",
                         entity=row.id, permission="requirements" if actor.owner else "answer", announce=False)
    db.commit()
    return {"status": row.status, "entity_id": row.entity_id, "draft": draft}
