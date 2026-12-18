"""A permission-projected evidence snapshot shared by every suggestion surface."""
import json
from sqlalchemy import select
from fastapi import HTTPException

from app.agents.graph import compute_input_hash
from app.collaboration_models import (
    ActivityComment, CollaborationReview, ProjectActivity, ProjectMember,
    ProjectMessage, SharedBrief, ClientConnection,
)
from app.models import Project
from app.revision_models import ProjectRevision
from app.services import ai, collaboration as access, planning, currency

VERSION = 4


def build(db, project, actor, connection=None, *, refresh=False):
    connection_id = connection.id if connection else None
    if refresh:
        pid, owner_session = project.id, project.session_id
        db.expire_all()
        project = db.get(Project, pid)
        if not project or project.session_id != owner_session:
            raise HTTPException(404, "Project not found.")
    if not actor.owner:
        member = db.get(ProjectMember, actor.id)
        current = db.get(ClientConnection, connection_id) if connection_id else None
        if not member or not current or not access.connection_active(current, member):
            raise HTTPException(403, "Reconnect to restore access to this project.")
        actor = access.member_actor(member)
        connection = current
    owner = actor.owner
    sources = {}

    def evidence(kind, key, text, authority="context", label=""):
        if not text or not str(text).strip():
            return None
        identifier = f"{kind.upper()}-{len(sources) + 1:04d}"
        sources[identifier] = {"kind": kind, "entity_id": key, "text": str(text),
                               "authority": authority, "label": label or kind.replace("_", " ")}
        return identifier

    def encode(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)

    snapshots = sorted(project.snapshots, key=lambda row: (row.seq, row.id))
    data = {"project": {"id": project.id, "name": connection.project_label if connection else project.name,
                        "status": project.status},
            "audience": {"id": actor.id, "owner": owner, "permissions": sorted(actor.permissions)},
            "original_request": snapshots[0].text if owner and snapshots else None,
            "current_request": snapshots[-1].text if owner and snapshots else None,
            "requirements": [], "questions": [], "replies": [], "decisions": [],
            "scope_changes": [], "conflicts": [], "group_discussions": [], "activity": [],
            "comments": [], "brief": None, "published_brief": None, "plan": None,
            "budget": None, "history": [], "approved_documents": [], "limitations": []}
    if owner:
        for row in snapshots:
            evidence("request", row.id, row.text, "current_request" if row == snapshots[-1] else "history", "Client request")
        for row in sorted(project.requirements, key=lambda row: row.id):
            if row.status != "active":
                continue
            item = {"id": row.id, "title": row.title, "field": row.field, "value": row.value,
                    "category": row.category, "quote": row.quote, "origin": row.origin}
            item["evidence_id"] = evidence("requirement", row.id, row.quote or f"{row.title}: {row.value}",
                row.category, row.title)
            data["requirements"].append(item)
        for row in sorted(project.responses, key=lambda row: (row.seq, row.id)):
            metadata = json.loads(row.analysis_json or "{}")
            data["replies"].append({"id": row.id, "text": row.text,
                "member_id": metadata.get("member_id"), "review_id": metadata.get("review_id"),
                "evidence_id": evidence("reply", row.id, row.text, "client_statement", "Client reply")})
        for row in sorted(project.scope_changes, key=lambda row: row.id):
            item = {"id": row.id, "feature": row.feature_name, "kind": row.change_type,
                    "proposed": row.proposed_scope, "decision": row.decision, "applied": row.applied, "quote": row.quote}
            item["evidence_id"] = evidence("scope", row.id, encode(item),
                "approved" if row.applied and row.decision == "yes" else "pending", row.feature_name)
            data["scope_changes"].append(item)
        for row in sorted(project.conflicts, key=lambda row: row.id):
            item = {"id": row.id, "field": row.field, "previous": row.previous_value, "new": row.new_value,
                    "status": row.status, "resolution": row.resolution, "previous_quote": row.previous_quote, "new_quote": row.new_quote}
            item["evidence_id"] = evidence("conflict", row.id, encode(item), "unresolved" if row.status == "open" else "resolved")
            data["conflicts"].append(item)
        data["budget"] = {"currency": project.currency, "amount_minor": project.client_budget_paise,
                          "source": project.budget_source,
                          "estimates": [{"id": row.id, "feature": row.name, "amount_minor": row.price_paise,
                              "included": row.included, "manual": row.origin == "manual"}
                              for row in project.pricing if not row.archived]}
        if project.client_budget_paise is not None or data['budget']['estimates']:
            evidence("budget", project.id,
                f"Current project budget: {currency.major(project.client_budget_paise, project.currency) if project.client_budget_paise is not None else 'not set'} {project.currency}.\n"
                f"Budget decision source: {project.budget_source}.\n"
                + "\n".join(f"Estimate: {row['feature']}; {currency.major(row['amount_minor'], project.currency)} {project.currency}; manual: {row['manual']}; included: {row['included']}." for row in data['budget']['estimates']),
                "current", "Current budget and estimates")
        from app.services.publication import saved_document
        text, document = saved_document(project) if any(row.status == "draft" for row in project.briefs) else ("", None)
        data["brief"] = {"text": text, "document": document,
                         "evidence_id": evidence("brief", project.id, text, "draft", "Current private brief draft")}
        for version in sorted(project.briefs, key=lambda row: row.version_no):
            if version.status == "approved":
                content = encode(version.sections)
                data["approved_documents"].append({"id": version.id, "version": version.version_no,
                    "content": version.sections, "note": version.approval_note,
                    "evidence_id": evidence("approved_brief", version.id, content, "history", "Previously approved brief snapshot")})
    else:
        data["limitations"] = ["The original request, internal requirements, budget and private brief draft are not shared.",
                               "Use project questions, shared documents and permitted collaboration material."]

    for row in sorted(project.questions, key=lambda row: row.id):
        if row.dismissed or (not owner and (
            not actor.can("answer") or not row.shared
            or (row.shared_with is not None and actor.id not in row.shared_with)
        )):
            continue
        item = {"id": row.id, "text": row.text, "field": row.field, "status": row.status,
                "answer": row.answer, "shared": True, "priority": row.priority}
        item["evidence_id"] = evidence("question", row.id, row.text, "open_question" if row.status == "open" else "answered_question")
        if row.answer and row.status == "answered":
            item["answer_evidence_id"] = evidence("answer", row.id, row.answer_quote or row.answer, "accepted", "Accepted clarification answer")
        data["questions"].append(item)

    if owner or actor.can("brief"):
        from app.services import live_brief
        shared = live_brief.latest_shared(db, project.id)
        visible_shared = bool(shared and (owner or project.brief_shared))
        if visible_shared:
            approvers = live_brief.approver_ids(db, project.id)
            data["published_brief"] = {"id": shared.id, "revision": shared.revision, "text": shared.content,
                "evidence_id": evidence("published_brief", shared.id, shared.content, "published", "Published project brief"),
                "designated_approver": actor.id in approvers, **({"approvers": approvers} if owner else {})}

    if owner or actor.can("progress"):
        current_plan = planning.read(db, project)
        if owner:
            data["plan"] = current_plan
        else:
            from app.services.planning_evidence import active_tasks
            active = active_tasks(current_plan)
            data["plan"] = {"phases": [{"id": row["id"], "title": row["title"]}
                for row in current_plan["phases"] if not row.get("archived")], "progress": current_plan["progress"],
                "deliverables": [{key: row.get(key) for key in ("id", "title", "description", "acceptance_criteria", "accepted")}
                                 for row in current_plan["deliverables"]]}
            if actor.can("tasks"):
                data["plan"]["tasks"] = [{key: row.get(key) for key in ("id", "title", "description", "phase_id",
                    "deliverable_id", "priority", "state", "done", "source_ids")} | {
                    "steps": [{key: step.get(key) for key in ("id", "title", "done")} for step in row["steps"]]} for row in active]
        if owner or actor.can("tasks"):
            for row in data["plan"]["tasks"]:
                evidence("task", row["id"], encode(row), "implementation", row["title"])
            for row in data["plan"]["deliverables"]:
                evidence("deliverable", row["id"], encode(row), "implementation", row["title"])
        else:
            for row in current_plan["phases"]:
                evidence("phase", row["id"], row["title"], "implementation", row["title"])

    visible = {"shared", *actor.permissions}
    if owner or actor.can("chat"):
        messages = db.scalars(select(ProjectMessage).where(ProjectMessage.project_id == project.id)
                             .order_by(ProjectMessage.created_at, ProjectMessage.id)).all()
        for row in messages:
            if not owner and row.visibility not in visible:
                continue
            data["group_discussions"].append({"id": row.id, "author": row.actor_name, "text": row.body,
                "evidence_id": evidence("message", row.id, row.body, "discussion", "Group discussion")})
    if owner or actor.can("activity"):
        activities = db.scalars(select(ProjectActivity).where(ProjectActivity.project_id == project.id)
                                .order_by(ProjectActivity.created_at, ProjectActivity.id)).all()
        activities = [row for row in activities if (owner or row.visibility in visible)
                      and row.kind not in access.ROUTINE_ACTIVITY_KINDS
                      and not row.kind.startswith("suggestion_")]
        for row in activities:
            item = {"id": row.id, "kind": row.kind, "text": row.description, "entity_id": row.entity_id}
            if owner:
                item["details"] = row.metadata_json
            item["evidence_id"] = evidence("activity", row.id, encode(item), "history", "Project activity")
            data["activity"].append(item)
        ids = [row.id for row in activities]
        comments = db.scalars(select(ActivityComment).where(ActivityComment.activity_id.in_(ids),
                ActivityComment.deleted_at.is_(None)).order_by(ActivityComment.created_at, ActivityComment.id)).all() if ids else []
        for row in comments:
            data["comments"].append({"id": row.id, "activity_id": row.activity_id, "author": row.actor_name, "text": row.body,
                "evidence_id": evidence("comment", row.id, row.body, "discussion", "Activity discussion")})

    reviews = db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == project.id,
        CollaborationReview.kind.notin_(("reversal", "version_reversal", "reversal_approval")),
    ).order_by(CollaborationReview.created_at, CollaborationReview.id)).all()
    for row in reviews:
        if not owner and row.actor_id != actor.id:
            continue
        item = {"id": row.id, "kind": row.kind, "status": row.status, "body": row.body, "entity_id": row.entity_id}
        if owner:
            item["details"] = row.details
        item["evidence_id"] = evidence("review", row.id, row.body, "accepted" if row.status == "accepted" else "pending", "Stakeholder decision")
        data["decisions"].append(item)
    if owner:
        revisions = db.scalars(select(ProjectRevision).where(ProjectRevision.project_id == project.id)
                              .order_by(ProjectRevision.number)).all()
        for row in revisions:
            changes = [{key: value for key, value in change.items()
                        if key not in {"before", "after"} or change["section"] not in {"brief", "publications", "planning"}}
                       for change in row.changes]
            item = {"id": row.id, "number": row.number, "operation": row.operation, "original_id": row.original_id,
                    "reason": row.reason, "changes": changes}
            item["evidence_id"] = evidence("revision", row.id, encode(item), "history", "Revision and reversal history")
            data["history"].append(item)
    data["evidence"] = sources
    from app.agents.collaboration_intelligence import VERSION as GENERATION_VERSION
    revision = compute_input_hash({"version": VERSION, "generation_version": GENERATION_VERSION, "model": ai.model_name(review=True), "context": data})
    return {"revision": revision, "data": data, "project": project, "actor": actor}
