"""Editable project brief, approved versions and the deliverables checklist."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import AgentIntent
from app.agents.orchestrator import orchestrator
from app.db import get_db
from app.models import BriefVersion, ClientResponse, Deliverable, Project, RequestSnapshot
from app.ratelimit import limit
from app.schemas import ApproveIn, BriefHelperIn, BriefUpdate, ShareReviewIn
from app.serializers import brief_version, deliverable as ser_deliverable, workspace_payload
from app.services import ai, brief_ai, collaboration, jobs, live_brief, workspace
from app.session import AnonSession, get_project, get_session
from app.routers.deps import owned

router = APIRouter(tags=["brief"])


@router.post("/projects/{project_id}/brief/ask")
def ask_about_brief(
    payload: BriefHelperIn,
    request: Request,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "brief-helper", 8)
    try:
        return brief_ai.ask(
            db, project, payload.question,
            [turn.model_dump() for turn in payload.history],
        )
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from None
    except ai.AIUnavailable:
        raise HTTPException(status_code=503, detail="The AI helper is unavailable. Try again shortly.") from None


@router.post("/projects/{project_id}/brief/share-review")
def review_share(
    payload: ShareReviewIn,
    request: Request,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "share-review", 3)
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="There is no content to review.")
    if payload.version_id:
        version = db.get(BriefVersion, payload.version_id)
        if not version or version.project_id != project.id or version.status != "approved":
            raise HTTPException(status_code=404, detail="Saved version not found.")
        source = dict(version.sections)
        source.pop("rich_document", None)
        source.pop("rich_document_text", None)
    else:
        snapshot = db.scalars(select(RequestSnapshot).where(
            RequestSnapshot.project_id == project.id
        ).order_by(RequestSnapshot.seq.desc()).limit(1)).first()
        replies = db.scalars(select(ClientResponse).where(
            ClientResponse.project_id == project.id
        ).order_by(ClientResponse.seq)).all()
        source = {
            "current_brief_facts": workspace.compose_brief(db, project),
            "client_request": snapshot.text if snapshot else "",
            "client_replies": [reply.text for reply in replies],
        }
    if len(payload.text) + len(json.dumps(source, ensure_ascii=False)) > 48_000:
        raise HTTPException(status_code=413, detail="This content is too long for a complete AI review. No copy or download was released.")
    db.rollback()
    try:
        _run_row, orch_state = orchestrator.run(
            db, project, project.session_id, AgentIntent.REVIEW_SHARE, payload.text,
            metadata={"kind": payload.kind, "source": source},
        )
        verdict = orch_state.quality_verdict
        db.commit()
    except (ai.AIUnavailable, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="AI review is unavailable. Try again before sharing.") from None
    if not isinstance(verdict, dict) or type(verdict.get("approved")) is not bool:
        raise HTTPException(status_code=503, detail="AI review did not return a valid decision. Try again before sharing.")
    if not verdict["approved"]:
        feedback = verdict.get("feedback")
        raise HTTPException(
            status_code=422,
            detail=feedback.strip()[:500] if isinstance(feedback, str) and feedback.strip()
            else "AI flagged this content. Check the scope and client facts before sharing.",
        )
    return {"text": payload.text}


@router.post("/projects/{project_id}/brief/refresh")
def refresh(
    request: Request,
    response: Response,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    limit(request, "write", 5)
    if jobs.get_active_job(db, project.id):
        raise HTTPException(status_code=409, detail="Wait for the current project operation to finish.")
    row = workspace.working_brief(db, project)
    row.stale = True
    db.commit()
    job, created = jobs.enqueue_job(db, project, "refresh_brief", {"force": True})
    if not created and job.kind != "refresh_brief":
        raise HTTPException(status_code=409, detail="Wait for the current project operation to finish.")
    response.status_code = 202
    return workspace_payload(db, project)


@router.post("/projects/{project_id}/brief/suggestion/{decision}")
def decide_suggestion(decision: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    if decision not in {"accept", "reject"}:
        raise HTTPException(status_code=400, detail="Choose accept or reject.")
    project = collaboration.write_lock(db, project.id)
    row = workspace.working_brief(db, project)
    sections = row.sections
    suggestion = sections.pop("suggested_document", None)
    if suggestion is None:
        raise HTTPException(status_code=409, detail="There is no pending document suggestion.")
    if decision == "accept":
        sections = suggestion
        row.edited_fields = "[]"
    row.content = json.dumps(sections, ensure_ascii=False)
    row.stale = decision == "reject"
    live_brief.sync_shared_revision(db, project, draft=row)
    db.commit()
    return brief_version(row)


class BriefSharingIn(BaseModel):
    shared: bool


@router.patch("/projects/{project_id}/brief/sharing")
def set_brief_sharing(
    payload: BriefSharingIn,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    project = collaboration.write_lock(db, project.id)
    if payload.shared:
        draft = workspace.working_brief(db, project)
        text, _document = live_brief.saved_state(db, project, draft)
        if not text.strip():
            raise HTTPException(status_code=422, detail="Save a brief before sharing it with clients.")
        changed = not project.brief_shared
        project.brief_shared = True
        row = live_brief.sync_shared_revision(db, project, draft=draft)
        if row is not None and not row.shared:
            row.shared = True
        if changed:
            collaboration.record(
                db, project, collaboration.owner_actor(project, db), "brief_shared",
                "Enabled live brief sharing with clients.", entity=row.id if row else "",
                permission="brief", details={"revision": row.revision, "number": row.number} if row else {},
            )
    else:
        if project.brief_shared:
            collaboration.record(
                db, project, collaboration.owner_actor(project, db), "brief_sharing_disabled",
                "Disabled live brief sharing with clients.", permission="brief",
            )
        project.brief_shared = False
    db.commit()
    db.refresh(project)
    return workspace_payload(db, project)


@router.patch("/projects/{project_id}/brief")
def update_brief(
    payload: BriefUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    project = collaboration.write_lock(db, project.id)
    row = workspace.working_brief(db, project)
    current = live_brief.current_revision(db, project, row)
    if payload.base_revision is not None and payload.base_revision != current:
        raise HTTPException(status_code=409, detail="The brief changed. Reload the latest saved version before saving.")
    if row.status == "approved":
        raise HTTPException(status_code=409, detail="Approved versions are immutable")
    merged = {**row.sections, **payload.sections}
    row.content = json.dumps(merged, ensure_ascii=False)
    edited = sorted(set(json.loads(row.edited_fields or "[]")) | set(payload.edited_fields or list(payload.sections.keys())))
    row.edited_fields = json.dumps(edited)
    row.stale = False
    live_brief.sync_shared_revision(db, project, draft=row)
    db.commit()
    return brief_version(row)


@router.post("/projects/{project_id}/brief/approve", status_code=201)
def approve(
    payload: ApproveIn,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    row = workspace.approve_brief(db, project, payload.note)
    return {"version": brief_version(row), "project": workspace_payload(db, project)}


@router.get("/projects/{project_id}/versions/{version_id}")
def get_version(
    version_id: str,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    row = db.get(BriefVersion, version_id)
    if not row or row.project_id != project.id:
        raise HTTPException(status_code=404, detail="Version not found")
    return brief_version(row)


@router.get("/projects/{project_id}/versions/{version_id}/compare")
def compare_version(
    version_id: str,
    against: str | None = None,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    target = db.get(BriefVersion, version_id)
    if not target or target.project_id != project.id:
        raise HTTPException(status_code=404, detail="Version not found")
    if against:
        base = db.get(BriefVersion, against)
        if not base or base.project_id != project.id:
            raise HTTPException(status_code=404, detail="Comparison version not found")
    else:
        base = workspace.working_brief(db, project)
    diff = _diff(base.sections, target.sections)
    run_row, orch_state = orchestrator.run(
        db, project, project.session_id, AgentIntent.COMPARE_VERSIONS,
        metadata={"diff": diff},
    )
    db.commit()
    return {
        "base": brief_version(base, full=False),
        "target": brief_version(target, full=False),
        "diff": diff,
        "summary": orch_state.brief_plan.get("summary", ""),
    }


@router.post("/projects/{project_id}/versions/{version_id}/restore")
def restore_version(
    version_id: str,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    target = db.get(BriefVersion, version_id)
    if not target or target.project_id != project.id:
        raise HTTPException(status_code=404, detail="Version not found")
    project = collaboration.write_lock(db, project.id)
    draft = workspace.working_brief(db, project)
    draft.content = target.content
    draft.edited_fields = json.dumps(sorted(target.sections.keys()))
    draft.stale = False
    live_brief.sync_shared_revision(db, project, draft=draft)
    db.commit()
    return brief_version(draft)


def _diff(base: dict, target: dict) -> dict:
    def index(sections: dict) -> dict[str, str]:
        out: dict[str, str] = {}
        for key in ("features", "confirmed_requirements"):
            for item in sections.get(key, []) or []:
                if isinstance(item, dict):
                    out[f"{key}:{item.get('title')}"] = str(item.get("value") or item.get("evidence") or "")
        for key in ("deliverables",):
            for item in sections.get(key, []) or []:
                if isinstance(item, dict):
                    out[f"deliverable:{item.get('text')}"] = item.get("origin", "")
        for key in ("title", "overview", "budget", "deadline", "hosting", "content_ownership", "acceptance_criteria", "definition_of_done", "commercial_terms", "rich_document_text"):
            out[key] = str(sections.get(key, ""))
        return out

    a, b = index(base), index(target)
    added = [k for k in b if k not in a]
    removed = [k for k in a if k not in b]
    changed = [
        {"key": k, "from": a[k], "to": b[k]}
        for k in a.keys() & b.keys() if str(a[k]).strip() != str(b[k]).strip()
    ]
    return {"added": added, "removed": removed, "changed": changed}


# --------------------------------------------------------------------------
# deliverables
# --------------------------------------------------------------------------

@router.post("/projects/{project_id}/deliverables", status_code=201)
def add_deliverable(
    payload: dict,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    text = str(payload.get("text", "")).strip()
    if not text:
        raise HTTPException(status_code=400, detail="Deliverable text is required")
    row = Deliverable(
        project_id=project.id,
        text=text[:300],
        origin="proposed",
        done=False,
    )
    db.add(row)
    db.commit()
    workspace.refresh_brief(db, project)
    return ser_deliverable(row)


@router.patch("/deliverables/{deliverable_id}")
def update_deliverable(
    deliverable_id: str,
    payload: dict,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, Deliverable, deliverable_id, session)
    if "text" in payload:
        text = str(payload["text"]).strip()
        if not text:
            raise HTTPException(status_code=400, detail="Deliverable text cannot be empty")
        row.text = text[:300]
    if "done" in payload:
        # Completion is a delivery status, not a scope change.
        row.done = bool(payload["done"])
    db.commit()
    workspace.refresh_brief(db, db.get(Project, row.project_id))
    return ser_deliverable(row)


@router.delete("/deliverables/{deliverable_id}", status_code=204)
def delete_deliverable(
    deliverable_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, Deliverable, deliverable_id, session)
    project = db.get(Project, row.project_id)
    db.delete(row)
    db.commit()
    workspace.refresh_brief(db, project)
    return None
