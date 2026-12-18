"""Shared project conversations and attributed activity threads."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.collaboration_models import (
    ActivityComment, CollaborationReview, GroupReadState, ProjectActivity, ProjectMember, ProjectMessage,
    ProjectMessageReaction, ProjectSectionReadState,
)
from app.db import get_db
from app.models import Question, utcnow
from app.ratelimit import limit
from app.services import collaboration as c
from app.session import get_session, require_project

router = APIRouter(prefix="/collaboration/{space}/{key}")


def context(space: Literal["owner", "client"], key: str, request: Request, response: Response,
            db: Session = Depends(get_db)):
    if space == "owner":
        session = get_session(request, response, db)
        project = require_project(db, key, session.id)
        return project, c.owner_actor(project, db), None
    return c.client_context(db, request, key)


def group_context(ctx=Depends(context)):
    c.require_group(ctx[0])
    return ctx


@router.get("/events")
async def collaboration_events(
    space: Literal["owner", "client"], key: str, request: Request, response: Response
):
    """Authenticated refresh stream; clients reload their own projections."""
    from app import events
    from app.db import SessionLocal
    with SessionLocal() as db:
        context(space, key, request, response, db)
    return events.stream(request)


class GroupSetup(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=500)


class TextInput(BaseModel):
    body: str = Field(min_length=1, max_length=6000)


class MessageInput(TextInput):
    request_id: str = Field(min_length=16, max_length=64)
    reply_to_id: str | None = Field(default=None, max_length=64)


class ReactionInput(BaseModel):
    emoji: Literal["👍", "❤️", "😂", "😮", "🙏"]


class ReadStateInput(BaseModel):
    stream: Literal["chat", "activity"]


SectionName = Literal[
    "brief", "brief_history", "brief_approvals", "questions", "request", "costs", "planner_progress",
]


class SectionReadStateInput(BaseModel):
    section: SectionName


SECTION_PERMISSIONS = {
    "brief": ("brief",),
    "brief_history": ("brief",),
    "brief_approvals": ("brief",),
    "questions": ("answer",),
    "request": (),
    "costs": ("budget",),
    "planner_progress": ("progress", "tasks"),
}
SECTION_KINDS = {
    "brief": {"brief_shared"},
    "brief_history": {"brief_shared"},
    "brief_approvals": set(),
    "questions": {"question_shared"},
    "request": {"request_updated", "client_request_updated", "project_request_updated"},
    "costs": {"budget_updated", "costs_updated", "estimate_updated", "pricing_updated"},
    "planner_progress": {
        "task_progress", "plan_updated", "planner_updated", "milestone_updated",
        "phase_updated", "progress_updated",
    },
}
SECTION_PREFIXES = {
    "brief": ("approval_", "revision_"),
    "brief_history": (),
    "brief_approvals": ("approval_", "revision_"),
    "questions": ("answer_", "scope_"),
}


def section_allowed(actor, section):
    if actor.owner:
        return True
    permissions = SECTION_PERMISSIONS[section]
    return bool(permissions) and any(actor.can(permission) for permission in permissions)


def section_events(db, project, actor, section, seen_at=None, seen_id=None):
    kinds = SECTION_KINDS[section]
    prefixes = SECTION_PREFIXES.get(section, ())
    matches = ([ProjectActivity.kind.in_(kinds)] if kinds else [])
    matches.extend(ProjectActivity.kind.startswith(prefix) for prefix in prefixes)
    query = select(ProjectActivity).where(ProjectActivity.project_id == project.id, or_(*matches))
    if section != "brief_history":
        query = query.where(ProjectActivity.actor_id != actor.id)
    if not actor.owner:
        query = query.where(ProjectActivity.visibility.in_({"shared", *actor.permissions, "question_shared"}))
    if seen_at is not None:
        query = query.where(after_cursor(
            ProjectActivity.created_at, ProjectActivity.id, seen_at, seen_id,
        ))
    rows = db.scalars(query.order_by(ProjectActivity.created_at.desc(), ProjectActivity.id.desc())).all()
    if section != "questions" or actor.owner:
        return rows
    visible = []
    for row in rows:
        if row.kind.startswith("answer_"):
            review = db.get(CollaborationReview, row.entity_id)
            question = db.get(Question, review.entity_id) if review and review.kind == "answer" else None
            if question is not None and c.question_visible(question, actor):
                visible.append(row)
            continue
        if row.kind != "question_shared":
            visible.append(row)
            continue
        recipients = row.metadata_json.get("member_ids")
        question = db.get(Question, row.entity_id)
        if (actor.can("answer") and (recipients is None or actor.id in recipients)
                and question is not None and c.question_visible(question, actor)):
            visible.append(row)
    return visible


def section_read_state(db, project, actor, section):
    state = db.scalar(select(ProjectSectionReadState).where(
        ProjectSectionReadState.project_id == project.id,
        ProjectSectionReadState.actor_id == actor.id,
        ProjectSectionReadState.section == section,
    ))
    if state:
        return state
    latest = section_events(db, project, actor, section)
    row = ProjectSectionReadState(
        project_id=project.id,
        actor_id=actor.id,
        section=section,
        seen_at=latest[0].created_at if latest else None,
        seen_id=latest[0].id if latest else None,
    )
    db.add(row)
    try:
        db.commit()
        return row
    except IntegrityError:
        db.rollback()
        state = db.scalar(select(ProjectSectionReadState).where(
            ProjectSectionReadState.project_id == project.id,
            ProjectSectionReadState.actor_id == actor.id,
            ProjectSectionReadState.section == section,
        ))
        if not state:
            raise
        return state


def latest_message(db, project, actor):
    query = select(ProjectMessage).where(ProjectMessage.project_id == project.id, c.visible_chat_message())
    if not actor.owner:
        query = query.where(ProjectMessage.visibility.in_({"shared", *actor.permissions}))
    return db.scalar(query.order_by(ProjectMessage.created_at.desc(), ProjectMessage.id.desc()).limit(1))


def latest_activity(db, project, actor):
    query = select(ProjectActivity).where(
        ProjectActivity.project_id == project.id,
        ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
    )
    if not actor.owner:
        query = query.where(ProjectActivity.visibility.in_({"shared", *actor.permissions}))
    return db.scalar(query.order_by(ProjectActivity.created_at.desc(), ProjectActivity.id.desc()).limit(1))


def latest_activity_comment(db, project, actor):
    query = select(ActivityComment).join(
        ProjectActivity, ProjectActivity.id == ActivityComment.activity_id,
    ).where(
        ProjectActivity.project_id == project.id,
        ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
        ActivityComment.deleted_at.is_(None),
    )
    if not actor.owner:
        query = query.where(ProjectActivity.visibility.in_({"shared", *actor.permissions}))
    return db.scalar(query.order_by(ActivityComment.created_at.desc(), ActivityComment.id.desc()).limit(1))


def read_state(db, project, actor):
    state = db.scalar(select(GroupReadState).where(
        GroupReadState.project_id == project.id, GroupReadState.actor_id == actor.id))
    if state:
        return state
    message = latest_message(db, project, actor) if actor.can("chat") else None
    activity = latest_activity(db, project, actor) if actor.can("activity") else None
    comment = latest_activity_comment(db, project, actor) if actor.can("activity") else None
    state = GroupReadState(
        project_id=project.id,
        actor_id=actor.id,
        chat_seen_at=message.created_at if message else None,
        chat_seen_id=message.id if message else None,
        activity_seen_at=activity.created_at if activity else None,
        activity_seen_id=activity.id if activity else None,
        comment_seen_at=comment.created_at if comment else None,
        comment_seen_id=comment.id if comment else None,
    )
    db.add(state)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        state = db.scalar(select(GroupReadState).where(
            GroupReadState.project_id == project.id, GroupReadState.actor_id == actor.id))
        if not state:
            raise
    return state


def after_cursor(timestamp_column, id_column, seen_at, seen_id):
    if seen_at is None:
        return True
    return or_(timestamp_column > seen_at, (timestamp_column == seen_at) & (id_column > (seen_id or "")))


def message(row, reply_to=None, reactions=None):
    return {"id": row.id, "actor_id": row.actor_id, "name": row.actor_name, "role": row.actor_role,
            "body": row.body, "created_at": c.timestamp(row.created_at),
            "system": row.actor_id == c.SYSTEM_MESSAGE_ACTOR_ID,
            "reply_to": ({"id": reply_to.id, "name": reply_to.actor_name, "body": reply_to.body}
                         if reply_to else None),
            "reactions": reactions or []}


def message_rows(db, rows, actor):
    if not rows:
        return []
    project_id = rows[0].project_id
    visible = {"shared", *actor.permissions}
    reply_ids = {row.reply_to_id for row in rows if row.reply_to_id}
    parent_query = select(ProjectMessage).where(
        ProjectMessage.project_id == project_id, ProjectMessage.id.in_(reply_ids), c.visible_chat_message()
    )
    if not actor.owner:
        parent_query = parent_query.where(ProjectMessage.visibility.in_(visible))
    parents = db.scalars(parent_query).all() if reply_ids else []
    parent_by_id = {row.id: row for row in parents}
    reactions = db.scalars(select(ProjectMessageReaction).where(
        ProjectMessageReaction.project_id == project_id,
        ProjectMessageReaction.message_id.in_([row.id for row in rows]),
    )).all()
    grouped = {}
    for reaction in reactions:
        summary = grouped.setdefault(reaction.message_id, {}).setdefault(
            reaction.emoji, {"emoji": reaction.emoji, "count": 0, "mine": False}
        )
        summary["count"] += 1
        summary["mine"] = summary["mine"] or reaction.actor_id == actor.id
    return [
        message(row, parent_by_id.get(row.reply_to_id),
                sorted(grouped.get(row.id, {}).values(), key=lambda item: item["emoji"]))
        for row in rows
    ]


def activity(row, count=0, db=None, actor=None):
    revision_id = row.metadata_json.get("project_revision_id")
    reversible = False
    reverted = False
    if revision_id and db is not None and actor is not None:
        from app.revision_models import ProjectRevision
        from app.services import reversals
        revision = db.get(ProjectRevision, revision_id)
        if revision and revision.project_id == row.project_id:
            reverted = bool(reversals.reverted_revision(db, revision))
            reversible = bool(
                actor.can("reversal") and revision.before and not reverted
                and any(item.get("section") != "publications" for item in revision.changes)
                and reversals.owns_revision(db, actor, revision)
            )
    return {"id": row.id, "actor_id": row.actor_id, "name": row.actor_name, "role": row.actor_role,
            "kind": row.kind, "description": row.description, "entity_id": row.entity_id,
            "created_at": c.timestamp(row.created_at), "comment_count": count,
            "revision_id": revision_id, "revision_reversible": reversible,
            "revision_reverted": reverted}


def comment(row):
    return {"id": row.id, "actor_id": row.actor_id, "name": row.actor_name, "role": row.actor_role,
            "body": row.body, "created_at": c.timestamp(row.created_at), "edited": bool(row.revisions)}


GROUP_ACTIONS = ("chat", "activity", "comment", "reversal")


def group_action(actor):
    return actor.owner or any(actor.can(permission) for permission in GROUP_ACTIONS)


def visible_activity(db, project, actor, activity_id):
    row = db.get(ProjectActivity, activity_id)
    own = row is not None and row.project_id == project.id and row.actor_id == actor.id
    if not group_action(actor):
        actor.require("activity")
    # A member's own contributions stay inspectable even when group history is not.
    visible = (row is not None and row.project_id == project.id
               and row.kind not in c.ROUTINE_ACTIVITY_KINDS
               and (row.visibility == "shared" or actor.can(row.visibility)
                    or (own and group_action(actor))))
    if not visible:
        raise HTTPException(404, "Activity not found.")
    return row


def older_than(query, model, db, cursor, project_column, parent):
    if not cursor:
        return query
    row = db.get(model, cursor)
    if not row or getattr(row, project_column) != parent:
        raise HTTPException(404, "Cursor not found.")
    return query.where(or_(model.created_at < row.created_at,
                           (model.created_at == row.created_at) & (model.id < row.id)))


@router.get("/group")
def group_info(ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    if not group_action(actor):
        raise HTTPException(403, "Group access is unavailable.")
    if project.group_name is None:
        return {"created": False, "suggested_name": project.name}
    members = db.scalars(select(ProjectMember).where(ProjectMember.project_id == project.id,
                                                     ProjectMember.status == "active").order_by(ProjectMember.name)).all()
    owner = c.owner_actor(project, db)
    return {"created": True, "name": project.group_name, "description": project.group_description,
            "actor_id": actor.id, "count": len(members) + 1,
            "members": [{"id": owner.id, "name": owner.name, "role": "Project owner"},
                        *[{"id": row.id, "name": row.name, "role": row.role} for row in members]]}


@router.post("/group", status_code=201)
def create_group(body: GroupSetup, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    if not actor.owner:
        raise HTTPException(403, "Only the project owner can create the group.")
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Enter a group name.")
    project = c.write_lock(db, project.id)
    if project.group_name is not None:
        raise HTTPException(409, "This project already has a group.")
    project.group_name = name
    project.group_description = body.description.strip()
    db.commit()
    return group_info((project, actor, None), db)


@router.get("/unread")
def unread_counts(ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    state = read_state(db, project, actor)
    chat = 0
    activity = 0
    if actor.can("chat"):
        query = select(func.count(ProjectMessage.id)).where(
            ProjectMessage.project_id == project.id, ProjectMessage.actor_id != actor.id, c.visible_chat_message())
        if not actor.owner:
            query = query.where(ProjectMessage.visibility.in_({"shared", *actor.permissions}))
        chat = db.scalar(query.where(after_cursor(
            ProjectMessage.created_at, ProjectMessage.id, state.chat_seen_at, state.chat_seen_id))) or 0
    if actor.can("activity"):
        query = select(func.count(ProjectActivity.id)).where(
            ProjectActivity.project_id == project.id,
            ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
            ProjectActivity.actor_id != actor.id,
        )
        if not actor.owner:
            query = query.where(ProjectActivity.visibility.in_({"shared", *actor.permissions}))
        activity = db.scalar(query.where(after_cursor(
            ProjectActivity.created_at, ProjectActivity.id,
            state.activity_seen_at, state.activity_seen_id))) or 0
        comments = select(func.count(ActivityComment.id)).join(
            ProjectActivity, ProjectActivity.id == ActivityComment.activity_id,
        ).where(
            ProjectActivity.project_id == project.id,
            ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
            ActivityComment.deleted_at.is_(None),
            ActivityComment.actor_id != actor.id,
        )
        if not actor.owner:
            comments = comments.where(ProjectActivity.visibility.in_({"shared", *actor.permissions}))
        activity += db.scalar(comments.where(after_cursor(
            ActivityComment.created_at, ActivityComment.id,
            state.comment_seen_at, state.comment_seen_id))) or 0
    return {"chat": chat, "activity": activity}


@router.get("/notifications")
def section_notifications(ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    result = {}
    for section in SECTION_PERMISSIONS:
        if not section_allowed(actor, section):
            continue
        state = section_read_state(db, project, actor, section)
        result[section] = len(section_events(
            db, project, actor, section, state.seen_at, state.seen_id,
        ))
    return result


@router.post("/notifications/read-state", status_code=204)
def mark_section_read(body: SectionReadStateInput, request: Request, ctx=Depends(context),
                      db: Session = Depends(get_db)):
    project, actor, _ = ctx
    if not section_allowed(actor, body.section):
        raise HTTPException(403, "You cannot access this project section.")
    state = section_read_state(db, project, actor, body.section)
    latest = section_events(db, project, actor, body.section)
    if latest and state.seen_id != latest[0].id:
        state.seen_at, state.seen_id = latest[0].created_at, latest[0].id
        db.commit()
    else:
        request.state.skip_workspace_refresh = True


@router.post("/read-state", status_code=204)
def mark_read(body: ReadStateInput, request: Request, ctx=Depends(group_context),
              db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("chat" if body.stream == "chat" else "activity")
    state = read_state(db, project, actor)
    if body.stream == "chat":
        cursors = [("chat", latest_message(db, project, actor))]
    else:
        cursors = [("activity", latest_activity(db, project, actor)),
                   ("comment", latest_activity_comment(db, project, actor))]
    updated = False
    for channel, row in cursors:
        if row and getattr(state, f"{channel}_seen_id") != row.id:
            setattr(state, f"{channel}_seen_id", row.id)
            setattr(state, f"{channel}_seen_at", row.created_at)
            updated = True
    if updated:
        db.commit()
    else:
        # Live views repeat this request after fetching new data. Publishing an
        # event for an unchanged cursor would make them fetch and post forever.
        request.state.skip_workspace_refresh = True


@router.get("/messages")
def get_messages(before: str | None = None, q: str = Query(default="", max_length=120),
                 ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("chat")
    query = select(ProjectMessage).where(ProjectMessage.project_id == project.id, c.visible_chat_message())
    if not actor.owner:
        query = query.where(ProjectMessage.visibility.in_({"shared", *actor.permissions}))
    if q.strip():
        query = query.where(ProjectMessage.body.icontains(q.strip(), autoescape=True))
    query = older_than(query, ProjectMessage, db, before, "project_id", project.id)
    rows = db.scalars(query.order_by(ProjectMessage.created_at.desc(), ProjectMessage.id.desc()).limit(51)).all()
    page = list(reversed(rows[:50]))
    return {"items": message_rows(db, page, actor), "before": rows[49].id if len(rows) > 50 else None}


@router.post("/messages", status_code=201)
def send_message(body: MessageInput, request: Request, ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("chat")
    limit(request, "collab_message")
    if not body.body.strip():
        raise HTTPException(422, "Write a message first.")
    reply_to = db.get(ProjectMessage, body.reply_to_id) if body.reply_to_id else None
    if body.reply_to_id and (
        not reply_to or reply_to.project_id != project.id
        or reply_to.actor_id == c.SYSTEM_MESSAGE_ACTOR_ID
        or (not actor.owner and reply_to.visibility not in {"shared", *actor.permissions})
    ):
        raise HTTPException(404, "Message not found.")
    lookup = select(ProjectMessage).where(ProjectMessage.project_id == project.id,
                                          ProjectMessage.actor_id == actor.id, ProjectMessage.request_id == body.request_id)
    row = db.scalar(lookup)
    if row:
        return message_rows(db, [row], actor)[0]
    row = ProjectMessage(project_id=project.id, actor_id=actor.id, actor_name=actor.name, actor_role=actor.role,
                         request_id=body.request_id, body=body.body.strip(), reply_to_id=body.reply_to_id)
    db.add(row)
    try:
        db.flush()
        c.record(db, project, actor, "message_sent", "Sent a group message.", entity=row.id,
                 permission="chat", announce=False)
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.scalar(lookup)
        if row is None:
            raise
    return message_rows(db, [row], actor)[0]


@router.post("/messages/{message_id}/reactions")
def toggle_message_reaction(message_id: str, body: ReactionInput, request: Request,
                            ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("chat")
    limit(request, "collab_message")
    row = db.get(ProjectMessage, message_id)
    if (not row or row.project_id != project.id or row.actor_id == c.SYSTEM_MESSAGE_ACTOR_ID
            or (not actor.owner and row.visibility not in {"shared", *actor.permissions})):
        raise HTTPException(404, "Message not found.")
    existing = db.scalar(select(ProjectMessageReaction).where(
        ProjectMessageReaction.project_id == project.id,
        ProjectMessageReaction.message_id == row.id,
        ProjectMessageReaction.actor_id == actor.id,
        ProjectMessageReaction.emoji == body.emoji,
    ))
    if existing:
        db.delete(existing)
    else:
        db.add(ProjectMessageReaction(project_id=project.id, message_id=row.id,
                                      actor_id=actor.id, emoji=body.emoji))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Reaction changed concurrently. Try again.") from None
    return {"reactions": message_rows(db, [row], actor)[0]["reactions"]}


@router.get("/activity")
def read_activity(mine: bool = False, before: str | None = None, kind: str = "",
                  q: str = Query(default="", max_length=120),
                  ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    if mine:
        if not group_action(actor):
            actor.require("activity")
    else:
        actor.require("activity")
    counts = select(func.count(ActivityComment.id)).where(
        ActivityComment.activity_id == ProjectActivity.id, ActivityComment.deleted_at.is_(None)).correlate(ProjectActivity).scalar_subquery()
    query = select(ProjectActivity, counts).where(
        ProjectActivity.project_id == project.id,
        ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
    )
    # A member's own contributions and comments stay inspectable through My Activity
    # even when they cannot browse the full group history.
    if not actor.owner and not mine:
        query = query.where(ProjectActivity.visibility.in_({"shared", *actor.permissions}))
    if mine:
        query = query.where(or_(ProjectActivity.actor_id == actor.id, ProjectActivity.id.in_(
            select(ActivityComment.activity_id).where(ActivityComment.actor_id == actor.id))))
    if kind:
        query = query.where(ProjectActivity.kind == kind)
    term = q.strip()
    if term:
        comment_match = select(ActivityComment.id).where(
            ActivityComment.activity_id == ProjectActivity.id,
            ActivityComment.deleted_at.is_(None),
            or_(ActivityComment.actor_name.icontains(term, autoescape=True),
                ActivityComment.actor_role.icontains(term, autoescape=True),
                ActivityComment.body.icontains(term, autoescape=True)),
        ).exists()
        query = query.where(or_(
            ProjectActivity.actor_name.icontains(term, autoescape=True),
            ProjectActivity.actor_role.icontains(term, autoescape=True),
            ProjectActivity.kind.icontains(term, autoescape=True),
            ProjectActivity.description.icontains(term, autoescape=True),
            comment_match,
        ))
    query = older_than(query, ProjectActivity, db, before, "project_id", project.id)
    rows = db.execute(query.order_by(ProjectActivity.created_at.desc(), ProjectActivity.id.desc()).limit(31)).all()
    return {"items": [activity(*row, db=db, actor=actor) for row in rows[:30]],
            "before": rows[29][0].id if len(rows) > 30 else None}


@router.get("/activity/{activity_id}/comments")
def read_comments(activity_id: str, before: str | None = None, ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    visible_activity(db, project, actor, activity_id)
    query = select(ActivityComment).where(ActivityComment.activity_id == activity_id, ActivityComment.deleted_at.is_(None))
    query = older_than(query, ActivityComment, db, before, "activity_id", activity_id)
    rows = db.scalars(query.order_by(ActivityComment.created_at.desc(), ActivityComment.id.desc()).limit(51)).all()
    return {"items": [comment(row) for row in reversed(rows[:50])], "before": rows[49].id if len(rows) > 50 else None}


@router.post("/activity/{activity_id}/comments", status_code=201)
def add_comment(activity_id: str, body: TextInput, request: Request, ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    actor.require("comment")
    limit(request, "collab_comment")
    visible_activity(db, project, actor, activity_id)
    if not body.body.strip():
        raise HTTPException(422, "Write a comment first.")
    row = ActivityComment(activity_id=activity_id, actor_id=actor.id, actor_name=actor.name,
                          actor_role=actor.role, body=body.body.strip())
    db.add(row)
    db.commit()
    return comment(row)


def owned_comment(db, project, actor, activity_id, comment_id):
    actor.require("comment")
    visible_activity(db, project, actor, activity_id)
    row = db.get(ActivityComment, comment_id)
    if not row or row.activity_id != activity_id or row.actor_id != actor.id or row.deleted_at:
        raise HTTPException(404, "Comment not found.")
    return row


@router.patch("/activity/{activity_id}/comments/{comment_id}")
def edit_comment(activity_id: str, comment_id: str, body: TextInput, ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    c.write_lock(db, project.id)
    row = owned_comment(db, project, actor, activity_id, comment_id)
    if not body.body.strip():
        raise HTTPException(422, "Write a comment first.")
    if row.body != body.body.strip():
        row.revisions = [*row.revisions, {"body": row.body, "replaced_at": utcnow().isoformat()}]
        row.body = body.body.strip()
        db.commit()
    return comment(row)


@router.delete("/activity/{activity_id}/comments/{comment_id}", status_code=204)
def remove_comment(activity_id: str, comment_id: str, ctx=Depends(group_context), db: Session = Depends(get_db)):
    project, actor, _ = ctx
    c.write_lock(db, project.id)
    row = owned_comment(db, project, actor, activity_id, comment_id)
    row.deleted_at = utcnow()
    db.commit()
