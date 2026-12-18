"""Evidence synchronization and guarded writes for the authoritative implementation plan."""
from __future__ import annotations

import json
import hashlib

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agents.base import AgentIntent, AgentStatus
from app.agents.graph import compute_input_hash
from app.agents.orchestrator import orchestrator
from app.agents.project_planner import Plan, TASK_EDITABLE_FIELDS, merge_plan
from app.models import AnalysisJob, Project, utcnow
from app.planning_models import PlanRevision
from app.services import ai, planning_evidence as evidence
from app.services.planning_evidence import confirmed_sources

EMPTY_PLAN = {"phases": [], "deliverables": [], "tasks": []}


def current(project):
    return json.loads(project.plan_json or "{}")


def structure(record):
    return Plan.model_validate({key: record.get(key, value) for key, value in EMPTY_PLAN.items()})


def read(db: Session, project: Project) -> dict:
    record = current(project)
    sources = confirmed_sources(db, project.id)
    hashes = {key: compute_input_hash(value) for key, value in sources.items()}
    previous = record.get("sources", {})
    context = evidence.collect(db, project)
    fingerprint = evidence.revision(context)
    changed = sorted(key for key in hashes.keys() | previous.keys() if hashes.get(key) != previous.get(key))
    task_plan = structure(record).model_dump()
    projection = {**task_plan, "source_labels": {key: value["title"] for key, value in sources.items()}}
    live_tasks = evidence.active_tasks(projection)
    return {
        **projection,
        "version": record.get("version", 0),
        "revision": compute_input_hash(record),
        "source_revision": fingerprint,
        "applied_source_revision": record.get("evidence_revision", ""),
        "affected_ids": changed,
        "stale": bool(changed or (record.get("evidence_revision") and record["evidence_revision"] != fingerprint)),
        "generation_at": record.get("generation_at"),
        "generation_mode": record.get("generation_mode", "ai"),
        "progress": evidence.progress(live_tasks),
        "pending_decisions": [
            {"id": question.id, "title": question.text}
            for question in sorted(project.questions, key=lambda row: row.id)
            if question.shared and question.status == "open" and not question.dismissed
        ],
        "auto_enabled": ai.is_configured(),
    }


def lock_project(db: Session, project_id: str) -> Project:
    if db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    project = db.scalar(select(Project).where(Project.id == project_id).with_for_update().execution_options(populate_existing=True))
    if project is None:
        raise ValueError("Project no longer exists.")
    return project


def write_revision(db, project, record, next_record, origin, summary):
    version = record.get("version", 0)
    if version and not db.scalar(select(PlanRevision.id).where(
        PlanRevision.project_id == project.id, PlanRevision.version == version,
    )):
        db.add(PlanRevision(project_id=project.id, version=version,
                            evidence_revision=record.get("evidence_revision", ""),
                            origin="legacy", summary="Plan before revision history", content=json.dumps(record)))
    if version and structure(record).model_dump() == structure(next_record).model_dump():
        next_record["version"] = version
        project.plan_json = json.dumps(next_record, ensure_ascii=False)
        return
    latest_version = db.scalar(select(func.max(PlanRevision.version)).where(
        PlanRevision.project_id == project.id,
    )) or 0
    next_record["version"] = max(version, latest_version) + 1
    project.plan_json = json.dumps(next_record, ensure_ascii=False)
    db.add(PlanRevision(project_id=project.id, version=next_record["version"],
                        evidence_revision=next_record.get("evidence_revision", ""),
                        origin=origin, summary=summary, content=project.plan_json))


def save_edits(db: Session, project_id: str, revision: str, plan: Plan, release: dict | None = None,
               resolve: dict | None = None) -> None:
    db.rollback()
    project = lock_project(db, project_id)
    record = current(project)
    if revision != compute_input_hash(record):
        raise ValueError("The plan was updated. Reload it and retry your edit.")
    previous = {row.id: row for row in structure(record).tasks}
    context = evidence.collect(db, project)
    allowed = set(context["sources"])
    now = utcnow().isoformat()
    phase_ids = {row.id for row in plan.phases}
    deliverable_ids = {row.id for row in plan.deliverables}
    all_ids = {row.id for row in plan.tasks}
    # Archive deletions server-side so the current aggregate retains completion history.
    for task_id in previous.keys() - all_ids:
        old = previous[task_id]
        if old.phase_id in phase_ids and old.deliverable_id in deliverable_ids:
            plan.tasks.append(old.model_copy(update={"archived": True, "updated_at": now}))
    for task in plan.tasks:
        old = previous.get(task.id)
        if not set(task.source_ids) <= allowed | (set(old.source_ids) if old else set()):
            raise ValueError("Manual tasks may only link confirmed project requirements")
        task.provenance = [{"requirement_id": key, **context["provenance"][key]}
                           for key in task.source_ids if key in context["provenance"]]
        if not old:
            task.manual, task.manual_created, task.created_at = True, True, now
            task.generation_revision = ""
            task.updated_at = now
            continue
        task.provenance = [*task.provenance, *(ref for ref in old.provenance if ref.get("requirement_id") not in allowed)]
        task.generation_revision, task.created_at = old.generation_revision, old.created_at or now
        updates = {key for key in TASK_EDITABLE_FIELDS if getattr(task, key) != getattr(old, key)}
        # Changing the completion checkboxes is a state change, not ownership of the checklist text.
        if "steps" in updates and [(step.id, step.title, step.description) for step in task.steps] == [
            (step.id, step.title, step.description) for step in old.steps
        ]:
            updates.remove("steps")
        task.manual_created = old.manual_created
        strategy = (resolve or {}).get(task.id)
        if strategy == "accept":
            for field, value in (old.proposed_update or {}).items():
                if field in TASK_EDITABLE_FIELDS:
                    setattr(task, field, getattr(type(task).model_validate({**task.model_dump(), field: value}), field))
        task.overrides = sorted((set(old.overrides) | updates)
                                - (set((release or {}).get(task.id, [])) & TASK_EDITABLE_FIELDS)
                                - (set(old.proposed_update or {}) if strategy == "accept" else set()))
        task.manual = bool(task.overrides or task.manual_created or (old.manual and not old.overrides and not release))
        task.review_reason = old.review_reason if strategy not in {"accept", "keep"} else ""
        task.proposed_update = old.proposed_update if strategy not in {"accept", "keep"} else None
        if not set(task.source_ids) <= allowed and not task.archived:
            task.review_reason = "Supporting scope was removed. Archive the task or update its evidence."
        task.updated_at = now if task.model_dump(exclude={"updated_at"}) != old.model_dump(exclude={"updated_at"}) else old.updated_at
    plan.validate_links(allowed, set())
    write_revision(db, project, record, {**record, **plan.model_dump()}, "manual", "Updated implementation plan")
    from app.services import collaboration as collab
    for task in plan.tasks:
        old = previous.get(task.id)
        before = evidence.progress([old.model_dump()]) if old else None
        after = evidence.progress([task.model_dump()])
        if before and before["completed"] != after["completed"]:
            collab.record(db, project, collab.owner_actor(project, db), "task_progress",
                          "Updated implementation progress.", entity=task.id, permission="progress",
                          details={"before": before, "after": after})
    db.commit()


def generate(db: Session, project: Project, job_id: str, phase_id: str = "", progress_cb=None) -> dict:
    pid = project.id
    context = evidence.collect(db, project)
    fingerprint = evidence.revision(context)
    sources = context["sources"]
    source_hashes = {key: compute_input_hash(value) for key, value in sources.items()}
    record = current(project)
    existing = structure(record)
    previous = record.get("sources", {})
    changed = {key for key in sources if source_hashes[key] != previous.get(key)}
    target = changed.copy()
    context_only = not phase_id and not changed and bool(sources) and bool(existing.tasks)
    context_hashes = {key: compute_input_hash(value) for key, value in context.items()
                      if key not in {"sources", "provenance", "brief"}}
    changed_context = [key for key, value in context_hashes.items()
                       if value != record.get("context_hashes", {}).get(key)]
    if phase_id:
        target = {key for task in existing.tasks if task.phase_id == phase_id and not task.archived for key in task.source_ids} & sources.keys()
    elif fingerprint == record.get("evidence_revision"):
        return {}
    elif context_only and fingerprint != record.get("evidence_revision"):
        target = set(sources)
    if not sources and not existing.tasks:
        raise ValueError("Confirm implementation scope before generating a plan.")
    payload = {**context, "target": sorted(target), "target_phase": phase_id,
               "evidence_revision": fingerprint, "context_only": context_only,
               "changed_context": changed_context,
               "changed_task_ids": [task.id for task in existing.tasks if set(task.source_ids) & changed],
               "existing": existing.model_dump(), "previous_source_revision": record.get("evidence_revision")}
    if target:
        if progress_cb:
            progress_cb("planning", "Planning implementation and checking evidence…")
        _, state = orchestrator.run(db, project, project.session_id, AgentIntent.PLAN_PROJECT,
                                    job_id=job_id, metadata={"planner": payload})
        result = state.step_results.get("ProjectPlannerAgent")
        if not result or result.status != AgentStatus.COMPLETED:
            db.commit()
            raise ai.AIUnavailable("The planner could not produce a validated result. Please retry.")
        plan = Plan.model_validate(result.data)
    else:
        plan = merge_plan(payload, Plan.model_validate(EMPTY_PLAN))
    db.commit()
    db.expire_all()
    project = lock_project(db, pid)
    job = db.get(AnalysisJob, job_id)
    if not job or job.status != "running":
        raise ValueError("Plan synchronization was cancelled.")
    if current(project) != record or evidence.revision(evidence.collect(db, project)) != fingerprint:
        raise StalePlan("Project evidence or manual work changed during planning.")
    now = utcnow().isoformat()
    previous_tasks = {row.id: row for row in existing.tasks}
    for row in plan.tasks:
        old = previous_tasks.get(row.id)
        row.created_at = old.created_at if old and old.created_at else now
        if not old or row.model_dump(exclude={"updated_at"}) != old.model_dump(exclude={"updated_at"}):
            row.updated_at = now
    applied = {key: source_hashes[key] if key in target else previous[key]
               for key in sources if key in target or key in previous}
    write_revision(db, project, record, {
        **plan.model_dump(), "sources": applied, "generation_at": now,
        "context_hashes": record.get("context_hashes", {}) if phase_id else context_hashes,
        "evidence_revision": record.get("evidence_revision", "") if phase_id else fingerprint,
    }, "generated", "Synchronized with confirmed project evidence")
    job.status, job.stage = "done", "done"
    db.commit()
    return {"evidence_revision": fingerprint, "tasks": len(plan.tasks)}


def generate_evidence_plan(db: Session, project: Project, job_id: str | None = None) -> dict:
    """Keep the plan synchronized with confirmed evidence when AI planning is unavailable."""
    context = evidence.collect(db, project)
    fingerprint = evidence.revision(context)
    record = current(project)
    if record.get("evidence_revision") == fingerprint:
        return {"evidence_revision": fingerprint, "tasks": len(structure(record).tasks)}

    sources = context["sources"]
    previous = structure(record)
    existing_tasks = {row.id: row for row in previous.tasks}
    existing_deliverables = {row.id: row for row in previous.deliverables}
    active_tasks = [row for row in previous.tasks if not row.archived]
    target = set(sources)
    source_hashes = {key: compute_input_hash(value) for key, value in sources.items()}
    default_phase = next((row for row in previous.phases if not row.archived), None)
    phase_id = default_phase.id if default_phase else "phase-evidence-" + hashlib.sha256(
        project.id.encode()).hexdigest()[:16]
    phases = [] if default_phase else [{"id": phase_id, "title": "Confirmed implementation"}]
    task_proposals: dict[str, dict] = {}
    deliverable_proposals: dict[str, dict] = {}

    for source_id, source in sources.items():
        old = next((row for row in active_tasks if source_id in row.source_ids), None)
        if old:
            task_id, task_phase, deliverable_id = old.id, old.phase_id, old.deliverable_id
            linked_sources = [key for key in old.source_ids if key in sources]
            task_title = old.title
        else:
            suffix = hashlib.sha256(source_id.encode()).hexdigest()[:16]
            task_id = "task-evidence-" + suffix
            if task_id in existing_tasks:
                task_id += "-" + fingerprint[:8]
            task_phase, linked_sources = phase_id, [source_id]
            task_title = "Implement " + source["title"]
            deliverable_id = "deliverable-evidence-" + suffix
            if deliverable_id not in existing_deliverables:
                deliverable_proposals.setdefault(deliverable_id, {
                    "id": deliverable_id, "title": source["title"], "source_ids": [],
                    "description": source["value"][:1200],
                    "acceptance_criteria": [f"Deliver the confirmed requirement: {source['title'][:180]}"],
                })

        if deliverable_id in existing_deliverables:
            deliverable = existing_deliverables[deliverable_id].model_dump()
            deliverable_proposals.setdefault(deliverable_id, deliverable)
        deliverable_proposals[deliverable_id]["source_ids"] = list(dict.fromkeys(
            [*deliverable_proposals[deliverable_id]["source_ids"], *linked_sources]))
        task = task_proposals.get(task_id)
        if task is None:
            blocking_ids = [row.id for row in project.questions
                            if row.status == "open" and not row.dismissed and row.requirement_id in linked_sources]
            task = {
                "id": task_id, "title": task_title[:200],
                "description": ("Implement only the confirmed requirement using its cited project evidence: "
                                + source["value"][:1200]),
                "source_ids": linked_sources, "phase_id": task_phase,
                "deliverable_id": deliverable_id, "priority": "medium", "dependencies": [],
                "steps": [
                    {"id": task_id + "-build", "title": "Implement the confirmed requirement"},
                    {"id": task_id + "-verify", "title": "Verify the delivered behavior against its evidence"},
                ],
                "acceptance_criteria": [f"Implementation matches the confirmed requirement: {source['title'][:180]}"],
                "inferred": False, "blocking_ids": blocking_ids,
                "state": "blocked" if blocking_ids else "ready",
                "generation_revision": fingerprint,
                "provenance": [{"requirement_id": key, **context["provenance"].get(key, {})}
                               for key in linked_sources],
            }
            task_proposals[task_id] = task
        else:
            task["source_ids"] = list(dict.fromkeys([*task["source_ids"], *linked_sources]))
            task["provenance"] = [{"requirement_id": key, **context["provenance"].get(key, {})}
                                  for key in task["source_ids"]]

    payload = {
        **context, "existing": previous.model_dump(), "target": sorted(target),
        "target_phase": "", "evidence_revision": fingerprint,
        "changed_task_ids": [row.id for row in active_tasks
                             if set(row.source_ids) & target],
    }
    proposal = Plan.model_validate({
        "phases": phases,
        "deliverables": list(deliverable_proposals.values()),
        "tasks": list(task_proposals.values()),
    })
    plan = merge_plan(payload, proposal)
    now = utcnow().isoformat()
    for row in plan.tasks:
        old = existing_tasks.get(row.id)
        row.created_at = old.created_at if old and old.created_at else now
        if not old or row.model_dump(exclude={"updated_at"}) != old.model_dump(exclude={"updated_at"}):
            row.updated_at = now

    write_revision(db, project, record, {
        **plan.model_dump(), "sources": source_hashes,
        "generation_at": now, "generation_mode": "evidence_only",
        "context_hashes": {key: compute_input_hash(value) for key, value in context.items()
                           if key not in {"sources", "provenance", "brief"}},
        "evidence_revision": fingerprint,
    }, "generated", "Synchronized with confirmed project evidence")
    if job_id:
        job = db.get(AnalysisJob, job_id)
        if job:
            job.status, job.stage = "done", "done"
            job.progress_message = "Evidence-based plan ready"
            job.error = ""
            job.result_json = json.dumps({"evidence_revision": fingerprint,
                                          "tasks": len(plan.tasks), "generation_mode": "evidence_only"})
            job.finished_at = utcnow()
    db.commit()
    return {"evidence_revision": fingerprint, "tasks": len(plan.tasks), "generation_mode": "evidence_only"}


class StalePlan(ValueError):
    """A newer authoritative change invalidated a background planner run."""
