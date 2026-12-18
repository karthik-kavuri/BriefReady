"""Transactional content ledger and checked inverse operations."""
import copy
from datetime import datetime
from sqlalchemy import event, select, func
from sqlalchemy.orm import Session
from app import models as m
from app.revision_models import ProjectRevision
from app.collaboration_models import CollaborationReview, SharedBrief

ENTITIES = {cls.__tablename__: cls for cls in (
    m.Requirement, m.Question, m.ScopeChange, m.PricingFeature, m.Deliverable, m.Conflict,
)}
PROJECT_FIELDS = ("currency", "rate_per_inr", "client_budget_paise", "budget_source")
UNTRACKED_PROJECT_FIELDS = {"name", "client_name"}
IGNORE = {"project_id", "created_at", "updated_at"}
MISSING = {"__absent__": True}


def snapshot(connection, project_id):
    project = connection.execute(select(m.Project.__table__).where(m.Project.id == project_id)).mappings().first()
    if not project:
        return {}
    result = {"costs": {"budget": {key: project[key] for key in PROJECT_FIELDS}}}
    for name, cls in ENTITIES.items():
        result[name] = {row["id"]: {key: value.isoformat() if isinstance(value, datetime) else value
                                   for key, value in row.items() if key not in IGNORE}
                        for row in connection.execute(select(cls.__table__).where(cls.project_id == project_id)).mappings()}
    import json
    plan = json.loads(project["plan_json"] or "{}")
    for name in ("tasks", "phases", "deliverables"):
        result["plan_" + name] = {row["id"]: row for row in plan.get(name, [])}
    result["planning"] = {
        "order": {name: [row["id"] for row in plan.get(name, [])] for name in ("tasks", "phases", "deliverables")},
        "configuration": {key: value for key, value in plan.items()
                          if key not in {"tasks", "phases", "deliverables", "version", "generation_at"}},
    }
    draft = connection.execute(select(m.BriefVersion.__table__).where(
        m.BriefVersion.project_id == project_id, m.BriefVersion.status == "draft")).mappings().first()
    result["publications"] = {row["id"]: {"revision": row["revision"], "content": row["content"],
                                         "document": row["document"]}
        for row in connection.execute(select(SharedBrief.__table__).where(SharedBrief.project_id == project_id)).mappings()}
    result["brief"] = {"content": draft["content"], "edited_fields": draft["edited_fields"]} if draft else {}
    return result


def normalize_snapshot(state):
    """Keep legacy project-field snapshots compatible with the costs-only ledger."""
    state = copy.deepcopy(state or {})
    legacy = state.pop("project", {})
    if "costs" not in state:
        state["costs"] = {}
    if "budget" not in state["costs"]:
        values = {key: legacy[key] for key in PROJECT_FIELDS if key in legacy}
        if values:
            state["costs"]["budget"] = values
    return state


def normalize_changes(changes):
    normalized = []
    for original in changes:
        change = copy.deepcopy(original)
        if change.get("section") == "project":
            field = change.get("field")
            if field in UNTRACKED_PROJECT_FIELDS or field not in PROJECT_FIELDS:
                continue
            change.update(section="costs", entity="budget")
        normalized.append(change)
    return normalized


def diff(before, after):
    before = normalize_snapshot(before)
    after = normalize_snapshot(after)
    changes = []
    for section in sorted(before.keys() | after.keys()):
        left, right = before.get(section, {}), after.get(section, {})
        for key in sorted(left.keys() | right.keys()):
            old, new = left.get(key, MISSING), right.get(key, MISSING)
            if old == new:
                continue
            if isinstance(old, dict) and isinstance(new, dict) and old != MISSING and new != MISSING:
                for field in sorted(old.keys() | new.keys()):
                    a, b = old.get(field, MISSING), new.get(field, MISSING)
                    if a != b:
                        changes.append({"section": section, "entity": key, "field": field, "before": a, "after": b})
            else:
                changes.append({"section": section, "entity": key, "field": None, "before": old, "after": new})
    return changes


def latest(db, pid):
    return db.scalar(select(ProjectRevision).where(ProjectRevision.project_id == pid).order_by(ProjectRevision.number.desc()))


@event.listens_for(Session, "before_flush")
def remember(db, *_):
    if db.info.get("writing_revision"):
        return
    candidates = set()
    db.info.setdefault("revision_new_projects", []).extend(
        row for row in db.new if isinstance(row, m.Project))
    for row in list(db.new) + list(db.dirty) + list(db.deleted):
        if isinstance(row, m.Project):
            if row.id:
                candidates.add(row.id)
        elif isinstance(row, tuple(ENTITIES.values()) + (m.BriefVersion, SharedBrief)):
            if row.project_id:
                candidates.add(row.project_id)
    remembered = db.info.setdefault("revision_before", {})
    for pid in sorted(candidates - remembered.keys()):
        # Serialize writers for the complete content transaction.
        db.execute(select(m.Project.id).where(m.Project.id == pid).with_for_update())
        remembered[pid] = snapshot(db.connection(), pid)


@event.listens_for(Session, "after_flush_postexec")
def initial_projects(db, *_):
    for row in db.info.pop("revision_new_projects", []):
        db.info.setdefault("revision_before", {}).setdefault(row.id, {})


@event.listens_for(Session, "before_commit")
def record(db):
    if db.info.get("writing_revision"):
        return
    db.flush()
    remembered = db.info.pop("revision_before", {})
    db.info["writing_revision"] = True
    try:
        for pid, before in remembered.items():
            after = snapshot(db.connection(), pid)
            changes = diff(before, after)
            if not after or not changes:
                continue
            parent = latest(db, pid)
            if parent is None and before:
                parent = ProjectRevision(project_id=pid, number=1, parent_id=None,
                    actor_id="system", actor_name="BriefReady", actor_role="System",
                    title="Existing project baseline", before=before, after=before, changes=[])
                db.add(parent)
                db.flush()
            meta = db.info.get("revision_meta", {})
            sections = sorted({row["section"].replace("_", " ") for row in changes})
            revision = ProjectRevision(project_id=pid, number=parent.number + 1 if parent else 1,
                parent_id=parent.id if parent else None, before=before, after=after, changes=changes,
                actor_id=meta.get("actor_id", "owner:" + pid), actor_name=meta.get("actor_name", "Project owner"),
                actor_role=meta.get("actor_role", "Project owner"), title=meta.get("title", "Updated " + ", ".join(sections)),
                reason=meta.get("reason", ""), operation=meta.get("operation", "change"), original_id=meta.get("original_id"))
            db.add(revision)
            db.flush()
            for activity in db.info.get("revision_activities", []):
                if activity.project_id == pid:
                    activity.metadata_json = {**activity.metadata_json, "project_revision_id": revision.id}
        db.flush()
    finally:
        db.info.pop("writing_revision", None)
        db.info.pop("revision_meta", None)
        db.info.pop("revision_activities", None)


@event.listens_for(Session, "after_rollback")
def clear(db):
    db.info.pop("revision_before", None)
    db.info.pop("revision_meta", None)
    db.info.pop("revision_new_projects", None)
    db.info.pop("revision_activities", None)


def preview(db, project, revision, operation):
    current = normalize_snapshot(snapshot(db.connection(), project.id))
    target = normalize_snapshot(revision.after if operation == "restore" else current)
    conflicts = []
    if operation == "revert" and not revision.before:
        conflicts.append({"section": "project", "entity": "baseline", "field": None,
                          "before": None, "after": "The initial project baseline cannot be reverted."})
    if operation == "revert":
        for change in normalize_changes(revision.changes):
            section, key, field = change["section"], change["entity"], change["field"]
            existing = current.get(section, {}).get(key, MISSING)
            value = existing.get(field, MISSING) if field and existing != MISSING else existing
            if value != change["after"]:
                if section == "brief":
                    continue
                conflicts.append(change)
                continue
            container = target.setdefault(section, {})
            if field:
                container = container.setdefault(key, {})
                key = field
            if change["before"] == MISSING:
                container.pop(key, None)
            else:
                container[key] = copy.deepcopy(change["before"])
    if operation == "revert":
        remaining = set(target.get("requirements", {}))
        removed = set(current.get("requirements", {})) - remaining
        for task in target.get("plan_tasks", {}).values():
            if set(task.get("source_ids", [])) & removed:
                task["archived"] = True
        for estimate in target.get("pricing_features", {}).values():
            if estimate.get("requirement_id") in removed:
                estimate.update(archived=True, included=False, requirement_id=None)
        for question in target.get("questions", {}).values():
            if question.get("requirement_id") in removed:
                question.update(dismissed=True, requirement_id=None)
    target["publications"] = copy.deepcopy(current.get("publications", {}))
    changes = diff(current, target)
    tasks = target.get("plan_tasks", {})
    source_ids = {key for key, row in target.get("requirements", {}).items()
                  if row.get("category") == "confirmed" and row.get("status") == "active"}
    dependencies = []
    completed = []
    for key, task in current.get("plan_tasks", {}).items():
        if task != tasks.get(key) and (task.get("done") or any(step.get("done") for step in task.get("steps", []))):
            completed.append(task["title"])
    for key, task in tasks.items():
        if task.get("archived"):
            continue
        if (any(key not in tasks or tasks[key].get("archived") for key in task.get("dependencies", []))
                or not set(task.get("source_ids", [])) <= source_ids):
            dependencies.append(task["title"])
    evidence_models = {"snapshot_id": m.RequestSnapshot, "response_id": m.ClientResponse,
                       "answer_response_id": m.ClientResponse}
    for section in ENTITIES:
        for row in target.get(section, {}).values():
            for field, cls in evidence_models.items():
                if row.get(field) and db.get(cls, row[field]) is None:
                    dependencies.append("Original source evidence is unavailable for " +
                                        str(row.get("title", row.get("text", section)))[:200])
    contract_conflicts = []
    contractual_sections = {
        "requirements", "questions", "scope_changes", "plan_tasks", "plan_deliverables", "plan_phases", "brief",
    }
    if operation == "revert" and any(change["section"] in contractual_sections for change in changes):
        later_briefs = select(SharedBrief).where(
            SharedBrief.project_id == project.id,
            SharedBrief.created_at > revision.created_at,
        )
        if revision.operation in {"client_answer", "freelancer_answer"}:
            # Automatic draft sharing must not lock the author's answer. A later
            # client approval still protects the project state it approved.
            later_briefs = later_briefs.where(select(CollaborationReview.id).where(
                CollaborationReview.project_id == SharedBrief.project_id,
                CollaborationReview.revision == SharedBrief.revision,
                CollaborationReview.kind == "approval",
                CollaborationReview.status == "accepted",
            ).exists())
        later_brief = db.scalar(later_briefs.order_by(SharedBrief.number.desc(), SharedBrief.created_at.desc()).limit(1))
        if later_brief:
            contract_conflicts.append(
                f"A newer shared brief (revision {later_brief.revision[:12]}) depends on this project state."
            )
    return {"target": target, "changes": changes, "conflicts": conflicts,
            "completed_work": completed, "dependency_conflicts": dependencies,
            "contract_conflicts": contract_conflicts}


def apply(db, project, target):
    import json
    target = normalize_snapshot(target)
    for key, value in target.get("costs", {}).get("budget", {}).items():
        if key in PROJECT_FIELDS:
            setattr(project, key, value)
    for section, cls in ENTITIES.items():
        desired = target.get(section, {})
        rows = {row.id: row for row in db.scalars(select(cls).where(cls.project_id == project.id))}
        for key, values in desired.items():
            row = rows.pop(key, None)
            if row is None:
                row = cls(id=key, project_id=project.id)
                db.add(row)
            for column, value in values.items():
                if column in IGNORE or column == "id":
                    continue
                if isinstance(cls.__table__.c[column].type, m.DateTime) and value:
                    value = datetime.fromisoformat(value)
                setattr(row, column, value)
        for row in rows.values():
            db.delete(row)
        db.flush()
    old = json.loads(project.plan_json or "{}")
    from app.services import planning
    plan = {**target.get("planning", {}).get("configuration", {})}
    for name in ("tasks", "phases", "deliverables"):
        rows = target.get("plan_" + name, {})
        order = target.get("planning", {}).get("order", {}).get(name, [])
        keys = list(dict.fromkeys([*order, *rows]))
        plan[name] = [rows[key] for key in keys if key in rows]
    planning.write_revision(db, project, old, plan, "manual", "Restored project content")
    drafts = db.scalars(select(m.BriefVersion).where(
        m.BriefVersion.project_id == project.id, m.BriefVersion.status == "draft")).all()
    for previous in drafts:
        previous.status = "superseded"
    number = db.scalar(select(func.max(m.BriefVersion.version_no)).where(
        m.BriefVersion.project_id == project.id)) or 0
    draft = m.BriefVersion(project_id=project.id, version_no=number + 1,
        status="draft", content=target.get("brief", {}).get("content", "{}"),
        edited_fields=target.get("brief", {}).get("edited_fields", "[]"), stale=True)
    db.add(draft)
    project.status = "clarifying"
    db.flush()
