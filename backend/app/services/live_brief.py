"""Authoritative live project brief, immutable revisions and per-client approvals."""
from __future__ import annotations

import json
from hashlib import sha256

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.collaboration_models import CollaborationReview, ProjectMember, SharedBrief
from app.models import BriefVersion, Project
from app.services.publication import document_text, saved_document


def draft_row(db: Session, project: Project) -> BriefVersion | None:
    return db.scalar(select(BriefVersion).where(
        BriefVersion.project_id == project.id, BriefVersion.status == "draft",
    ).order_by(BriefVersion.version_no.desc()).limit(1))


def latest_shared(db: Session, project_id: str) -> SharedBrief | None:
    return db.scalar(select(SharedBrief).where(
        SharedBrief.project_id == project_id,
        SharedBrief.shared.is_(True),
        SharedBrief.deleted_at.is_(None),
    ).order_by(SharedBrief.number.desc(), SharedBrief.created_at.desc(), SharedBrief.id.desc()).limit(1))


def _digest(text: str, document: dict | None) -> str:
    payload = json.dumps({"text": text, "document": document}, sort_keys=True,
                         ensure_ascii=False, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def saved_state(db: Session, project: Project, draft: BriefVersion | None = None) -> tuple[str, dict | None]:
    draft = draft if draft is not None else draft_row(db, project)
    if not draft:
        return "", None
    return saved_document(project, draft)


def current_revision(db: Session, project: Project, draft: BriefVersion | None = None) -> str:
    """Hash of the canonical saved document, distinct for every content revision.

    Volatile draft metadata (stale flags, pending AI suggestions or fact hashes)
    never changes the revision. Reverting content to an earlier document still
    produces a fresh revision so prior approvals cannot silently apply again.
    """
    draft = draft if draft is not None else draft_row(db, project)
    if not draft:
        return ""
    text, document = saved_document(project, draft)
    latest = latest_shared(db, project.id)
    if latest and latest.content == text and latest.document == document:
        return latest.revision
    digest = _digest(text, document)
    existing = set(db.scalars(select(SharedBrief.revision).where(
        SharedBrief.project_id == project.id)).all())
    if digest not in existing:
        return digest
    suffix = 2
    while True:
        candidate = _digest(f"{digest}:{suffix}", None)
        if candidate not in existing:
            return candidate
        suffix += 1


def approver_members(db: Session, project_id: str) -> list[ProjectMember]:
    from app.services import collaboration
    rows = db.scalars(select(ProjectMember).where(
        ProjectMember.project_id == project_id, ProjectMember.status == "active",
    ).order_by(ProjectMember.name, ProjectMember.id)).all()
    return [row for row in rows
            if {"brief", "approve"} <= set(collaboration.normalize_permissions(row.permissions))]


def approver_ids(db: Session, project_id: str) -> list[str]:
    return [row.id for row in approver_members(db, project_id)]


def sync_shared_revision(db: Session, project: Project, draft: BriefVersion | None = None,
                         actor=None) -> SharedBrief | None:
    """Create an immutable revision when saved content changes while sharing is enabled."""
    if not getattr(project, "brief_shared", False):
        return None
    draft = draft if draft is not None else draft_row(db, project)
    if not draft:
        return None
    text, document = saved_document(project, draft)
    if not text.strip():
        return None
    latest = latest_shared(db, project.id)
    if latest and latest.content == text and latest.document == document:
        return latest
    revision = current_revision(db, project, draft)
    existing = db.scalar(select(SharedBrief).where(
        SharedBrief.project_id == project.id, SharedBrief.revision == revision,
        SharedBrief.deleted_at.is_(None)))
    if existing:
        return existing
    number = (db.scalar(select(func.max(SharedBrief.number)).where(
        SharedBrief.project_id == project.id)) or 0) + 1
    row = SharedBrief(
        project_id=project.id, number=number, revision=revision, shared=True,
        content=text, document=document, approvers=approver_ids(db, project.id),
    )
    db.add(row)
    db.flush()
    from app.services import collaboration
    who = actor or collaboration.owner_actor(project, db)
    collaboration.record(
        db, project, who, "brief_shared",
        f"Shared brief revision {number} with clients.",
        entity=row.id, permission="brief", details={"revision": revision, "number": number},
    )
    return row


def approval_overview(db: Session, project: Project, shared: SharedBrief, actor=None) -> dict:
    members = approver_members(db, project.id)
    eligible = {row.id for row in members}
    approvals = db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == project.id,
        CollaborationReview.kind == "approval",
        CollaborationReview.revision == shared.revision,
        CollaborationReview.status == "accepted",
    ).order_by(CollaborationReview.created_at)).all()
    approval_by_actor = {}
    for row in approvals:
        if row.actor_id in eligible and row.actor_id not in approval_by_actor:
            approval_by_actor[row.actor_id] = row
    requests = db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == project.id,
        CollaborationReview.kind == "revision",
        CollaborationReview.entity_id == shared.id,
        CollaborationReview.revision == shared.revision,
        CollaborationReview.status.in_(("pending", "later")),
    ).order_by(CollaborationReview.created_at)).all()
    request_by_actor = {}
    for row in requests:
        if row.actor_id in eligible and row.actor_id not in request_by_actor:
            request_by_actor[row.actor_id] = row
    summary = []
    approved_count = 0
    for member in members:
        approval = approval_by_actor.get(member.id)
        request = request_by_actor.get(member.id)
        if request is not None:
            status = "changes_requested"
            timestamp = collaboration_timestamp(request.created_at)
        elif approval is not None:
            status = "approved"
            timestamp = collaboration_timestamp(approval.created_at)
            approved_count += 1
        else:
            status = "awaiting"
            timestamp = None
        summary.append({
            "id": member.id, "name": member.name, "status": status,
            "acted_at": timestamp,
            "approval_id": approval.id if approval else None,
            "request_id": request.id if request else None,
            "request_body": (request.body if request and actor is not None
                             and (actor.owner or actor.id == member.id) else ""),
        })
    required = len(summary)
    approved_rows = [row for member in members
                     if (row := approval_by_actor.get(member.id)) is not None
                     and member.id not in request_by_actor]
    mine = next((item for item in summary if actor is not None and item["id"] == actor.id), None)
    my_status = mine["status"] if mine else None
    can_approve = bool(
        actor is not None and not actor.owner and actor.can("approve")
        and actor.id in eligible and my_status == "awaiting"
    )
    # A client with brief review access may request a correction even when they
    # are not a designated approver. The summary still counts only approvers.
    can_request = bool(
        actor is not None and not actor.owner and actor.can("request_revision")
        and my_status != "changes_requested"
    )
    return {
        "approval_summary": summary,
        "approvals": [{"id": row.id, "actor_id": row.actor_id, "name": row.actor_name,
                       "date": collaboration_timestamp(row.created_at)} for row in approved_rows],
        "approved_count": approved_count,
        "required_count": required,
        "fully_approved": bool(required > 0 and approved_count == required),
        "changes_requested_count": sum(1 for item in summary if item["status"] == "changes_requested"),
        "my_status": my_status,
        "can_approve": can_approve,
        "can_request_revision": can_request,
    }


def collaboration_timestamp(value) -> str:
    from app.services import collaboration
    return collaboration.timestamp(value).isoformat()


def shared_view(db: Session, project: Project, shared: SharedBrief, actor,
                revision: str | None = None) -> dict:
    latest = latest_shared(db, project.id)
    current = latest is not None and shared.id == latest.id
    payload = {
        "id": shared.id, "revision": shared.revision, "body": shared.content,
        "document": shared.document, "number": shared.number,
        "current": current,
        "unpublished_changes": not current,
        "published_at": collaboration_timestamp(shared.created_at),
    }
    payload.update(approval_overview(db, project, shared, actor))
    return payload


def history_item(db: Session, project: Project, shared: SharedBrief, current: str) -> dict:
    approvals = db.scalars(select(CollaborationReview).where(
        CollaborationReview.project_id == project.id,
        CollaborationReview.kind == "approval",
        CollaborationReview.revision == shared.revision,
        CollaborationReview.status == "accepted",
    ).order_by(CollaborationReview.created_at)).all()
    return {
        "id": shared.id, "number": shared.number, "revision": shared.revision,
        "body": shared.content, "created_at": collaboration_timestamp(shared.created_at),
        "document": shared.document, "shared": bool(shared.shared),
        # Required approvers are evaluated from current active permissions so a
        # member who joins later, or loses approval access, is reflected in the
        # live approval state. Individual approval records stay immutable.
        "required": len(approver_ids(db, project.id)),
        "current": shared.revision == current,
        "approvals": [{"id": row.id, "actor_id": row.actor_id, "name": row.actor_name,
                       "date": collaboration_timestamp(row.created_at)} for row in approvals],
    }


def ensure_current(db: Session, project: Project, actor=None) -> SharedBrief | None:
    """Lazily persist a missed authoritative update while sharing is enabled.

    Revisions the owner explicitly unshared or deleted are never resurrected by
    a client read. A saved document matching any existing revision (shared,
    private or deleted) is left for the owner to choose how to publish.
    """
    if not getattr(project, "brief_shared", False):
        return None
    before = latest_shared(db, project.id)
    draft = draft_row(db, project)
    if draft is not None:
        text, document = saved_document(project, draft)
        rows = db.scalars(select(SharedBrief).where(SharedBrief.project_id == project.id)).all()
        if any(row.content == text and row.document == document for row in rows):
            return before
    # Lazy reconciliation is a system/owner action even when a client read
    # triggered it; the client must never be recorded as publishing the brief.
    row = sync_shared_revision(db, project)
    if row is not None and (before is None or row.id != before.id):
        db.commit()
    return row
