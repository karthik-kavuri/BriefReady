"""Owner-only access management and separate client workspace connections."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.collaboration_models import ClientConnection, ProjectActivity, ProjectMember, SharedBrief
from app.db import get_db
from app.config import settings
from app.models import Project, Question
from app.ratelimit import limit
from app.services import collaboration as c
from app.session import active_account, get_project, require_account_role

router = APIRouter()


class Credentials(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=1, max_length=128)


class Labels(BaseModel):
    project_label: str = Field(default="", max_length=200)
    freelancer_label: str = Field(default="", max_length=200)


class Connect(Credentials, Labels):
    reconnect_id: str | None = None


class MemberDetails(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(default="", max_length=120)
    permissions: list[str] = Field(default_factory=list, max_length=20)


class MemberCreate(MemberDetails):
    password: str = Field(min_length=10, max_length=128)


class RevealCredentials(BaseModel):
    owner_password: str = Field(default="", max_length=128)


class AccessChange(BaseModel):
    action: Literal["rotate", "password", "suspend", "restore", "remove"]
    password: str = Field(default="", max_length=128)


def member_data(member):
    return {"id": member.id, "name": member.name, "role": member.role,
            "status": member.status, "permissions": c.normalize_permissions(member.permissions)}


def owner_member(db, project, member_id):
    member = db.get(ProjectMember, member_id)
    if not member or member.project_id != project.id:
        raise HTTPException(404, "Member not found.")
    return member


@router.get("/projects/{project_id}/members")
def members(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    rows = db.scalars(select(ProjectMember).where(ProjectMember.project_id == project.id)
                      .order_by(ProjectMember.name)).all()
    return {"members": [member_data(row) for row in rows],
            "permissions": c.PERMISSIONS, "dependencies": c.DEPENDENCIES, "project_name": project.name}


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(body: MemberCreate, request: Request, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    c.require_group(project)
    limit(request, "collab_members", 4)
    if not body.name.strip():
        raise HTTPException(422, "Member name is required.")
    member = ProjectMember(project_id=project.id, name=body.name.strip(), role=body.role.strip(),
                           permissions=c.permissions(body.permissions))
    credentials = c.issue(member, body.password)
    db.add(member)
    db.flush()
    c.record(db, project, c.owner_actor(project, db), "member_added", f"Added {member.name} to the project group.", entity=member.id)
    db.commit()
    return {"member": member_data(member), "credentials": credentials}


@router.get("/projects/{project_id}/members/{member_id}")
def get_member(member_id: str, request: Request, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    member = owner_member(db, project, member_id)
    recent = db.scalars(select(ProjectActivity).where(
                        ProjectActivity.project_id == project.id,
                        ProjectActivity.actor_id == member.id,
                        ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS))
                        .order_by(ProjectActivity.created_at.desc()).limit(8)).all()
    return {**member_data(member), "reauthentication": bool(active_account(request, db)),
            "recent_activity": [{"id": row.id, "description": row.description,
                                 "created_at": row.created_at} for row in recent]}


@router.patch("/projects/{project_id}/members/{member_id}")
def edit_member(member_id: str, body: MemberDetails, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    c.write_lock(db, project.id)
    member = owner_member(db, project, member_id)
    if member.status == "removed" or not body.name.strip():
        raise HTTPException(409, "This member cannot be edited.")
    previous = (member.name, member.role, member.permissions)
    member.name, member.role, member.permissions = body.name.strip(), body.role.strip(), c.permissions(body.permissions)
    if previous != (member.name, member.role, member.permissions):
        c.record(db, project, c.owner_actor(project, db), "member_updated",
                 f"Updated project access for {member.name}.", entity=member.id)
    db.commit()
    return member_data(member)


@router.post("/projects/{project_id}/members/{member_id}/credentials")
def reveal(member_id: str, request: Request, body: RevealCredentials | None = None,
           project: Project = Depends(get_project), db: Session = Depends(get_db)):
    limit(request, "collab_secrets", 5)
    account = active_account(request, db)
    if account and not c.verify_password(body.owner_password if body else "", account.password_hash):
        raise HTTPException(401, "Confirm your freelancer password to retrieve credentials.")
    member = owner_member(db, project, member_id)
    if member.status == "removed":
        raise HTTPException(409, "This membership was removed.")
    return c.disclose(member)


@router.post("/projects/{project_id}/members/{member_id}/access")
def change_access(member_id: str, body: AccessChange, request: Request, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    limit(request, "collab_members", 4)
    c.write_lock(db, project.id)
    member = owner_member(db, project, member_id)
    if member.status == "removed":
        raise HTTPException(409, "This membership was removed.")
    credentials = None
    if body.action in {"rotate", "password"}:
        if body.action == "password" and len(body.password) < 10:
            raise HTTPException(422, "Use at least 10 characters.")
        current = c.disclose(member)
        credentials = c.issue(member, body.password if body.action == "password" else current["password"],
                              current["token"] if body.action == "password" else None)
    else:
        member.status = {"suspend": "suspended", "restore": "active", "remove": "removed"}[body.action]
        if member.status == "removed":
            member.encrypted_credentials = ""
    member.generation += 1
    descriptions = {
        "remove": f"Removed {member.name} from the project group.",
        "suspend": f"Suspended project access for {member.name}.",
        "restore": f"Restored project access for {member.name}.",
        "rotate": f"Regenerated the access token for {member.name}.",
        "password": f"Changed the assigned password for {member.name}.",
    }
    c.record(db, project, c.owner_actor(project, db), "member_" + body.action,
             descriptions[body.action], entity=member.id)
    db.commit()
    return {"member": member_data(member), "credentials": credentials}


def connection_data(connection, member, project, db):
    active = c.connection_active(connection, member)
    result = {"id": connection.id, "name": connection.project_label, "freelancer": connection.freelancer_label,
            "status": project.status if active else "reconnect",
            "permissions": c.normalize_permissions(member.permissions) if active else [],
            "member_name": member.name}
    if not active:
        return result
    actor = c.member_actor(member)
    if actor.can("progress"):
        from app.services import planning
        plan = planning.read(db, project)
        from app.services.planning_evidence import active_tasks, progress
        result["progress"] = progress(active_tasks(plan))["percent"]
    if actor.can("answer"):
        query = select(Question).where(
            Question.project_id == project.id, Question.status == "open", Question.shared.is_(True),
            Question.dismissed.is_(False))
        questions = db.scalars(query).all()
        result["open_questions"] = sum(
            1 for question in questions
            if question.shared_with is None or member.id in question.shared_with
        )
    if actor.can("brief"):
        result["shared_brief"] = bool(project.brief_shared and db.scalar(select(SharedBrief.id).where(
            SharedBrief.project_id == project.id, SharedBrief.shared.is_(True),
            SharedBrief.deleted_at.is_(None)).limit(1)))
    if actor.can("activity"):
        result["latest_activity"] = db.scalar(select(ProjectActivity.description).where(
            ProjectActivity.project_id == project.id,
            ProjectActivity.kind.notin_(c.ROUTINE_ACTIVITY_KINDS),
            ProjectActivity.visibility.in_({"shared", *actor.permissions})).order_by(ProjectActivity.created_at.desc()).limit(1))
    return result


@router.get("/client/projects")
def client_projects(request: Request, db: Session = Depends(get_db)):
    account = require_account_role(request, db, "client")
    access = [ClientConnection.account_id == account.id]
    rows = db.execute(select(ClientConnection, ProjectMember, Project).select_from(ClientConnection)
                      .join(ProjectMember, ProjectMember.id == ClientConnection.member_id)
                      .join(Project, Project.id == ProjectMember.project_id)
                      .where(or_(*access))).all()
    return {"projects": [connection_data(*row, db) for row in rows]}


@router.get("/client/events")
async def client_events(request: Request):
    """Authenticated client refresh stream for their connection list."""
    from app import events
    from app.db import SessionLocal
    with SessionLocal() as db:
        require_account_role(request, db, "client")
    return events.stream(request)


@router.post("/client/verify")
def verify_project(body: Credentials, request: Request, db: Session = Depends(get_db)):
    require_account_role(request, db, "client")
    limit(request, "collab_verify", 8)
    member = c.verify(db, body.token, body.password)
    project = db.get(Project, member.project_id)
    return {"project_label": project.name, "freelancer_label": c.owner_actor(project, db).name}


@router.post("/client/projects")
def connect(body: Connect, request: Request, response: Response, db: Session = Depends(get_db)):
    account = require_account_role(request, db, "client")
    limit(request, "collab_verify", 8)
    member = c.verify(db, body.token, body.password)
    project = db.get(Project, member.project_id)
    c.write_lock(db, project.id)
    db.refresh(member)
    if member.status != "active" or member.token_hash != c.digest(body.token):
        raise HTTPException(401, "Invalid credentials or access is unavailable.")
    c.verify(db, body.token, body.password)
    row = db.scalar(select(ClientConnection).where(
        ClientConnection.member_id == member.id, ClientConnection.account_id == account.id
    ))
    if row and row.account_id != account.id:
        raise HTTPException(409, "This project connection belongs to another account.")
    if body.reconnect_id and (not row or row.id != body.reconnect_id):
        raise HTTPException(409, "These credentials belong to a different membership.")
    other = db.scalar(select(ClientConnection.id).join(ProjectMember).where(
        ClientConnection.account_id == account.id, ProjectMember.project_id == project.id,
        ClientConnection.member_id != member.id,
    ))
    if other:
        raise HTTPException(409, "This browser already has a connection to this project.")
    if not row:
        row = ClientConnection(browser_hash=c.browser_hash(request) or c.new_browser(response),
                               account_id=account.id, member_id=member.id,
                               generation=member.generation, expires_at=c.session_expiry(),
                               project_label=body.project_label.strip() or project.name,
                               freelancer_label=body.freelancer_label.strip() or c.owner_actor(project, db).name)
        db.add(row)
        joined = not db.scalar(select(func.count(ClientConnection.id)).where(ClientConnection.member_id == member.id))
        if joined:
            c.record(db, project, c.member_actor(member), "member_joined", "Joined the project group.", entity=member.id)
    else:
        row.project_label = body.project_label.strip() or row.project_label
        row.freelancer_label = body.freelancer_label.strip() or row.freelancer_label
    row.generation = member.generation
    row.expires_at = c.session_expiry()
    db.commit()
    return connection_data(row, member, project, db)


@router.patch("/client/projects/{connection_id}/settings")
def labels(connection_id: str, body: Labels, request: Request, db: Session = Depends(get_db)):
    project, actor, connection = c.client_context(db, request, connection_id)
    connection.project_label = body.project_label.strip() or project.name
    connection.freelancer_label = body.freelancer_label.strip() or "Freelancer"
    db.commit()
    return {"name": connection.project_label, "freelancer": connection.freelancer_label}


def record_left_if_last_connection(db, member):
    """Announce a member leaving only after their final browser connection closes."""
    if not member or member.status != "active":
        return
    remaining = db.scalar(select(func.count(ClientConnection.id)).where(
        ClientConnection.member_id == member.id))
    if remaining:
        return
    project = db.get(Project, member.project_id)
    if project and project.group_name is not None:
        c.record(db, project, c.member_actor(member), "member_left", "Left the project group.",
                 entity=member.id)


@router.delete("/client/projects/{connection_id}", status_code=204)
def disconnect(connection_id: str, request: Request, db: Session = Depends(get_db)):
    connection = db.get(ClientConnection, connection_id)
    if not connection or not c.connection_authorized(db, request, connection):
        raise HTTPException(404, "Project connection not found.")
    member = db.get(ProjectMember, connection.member_id)
    db.delete(connection)
    db.flush()
    record_left_if_last_connection(db, member)
    db.commit()


@router.delete("/client/session", status_code=204)
def sign_out(request: Request, response: Response, db: Session = Depends(get_db)):
    members = {}
    query = select(ClientConnection).where(ClientConnection.browser_hash == c.browser_hash(request))
    account = active_account(request, db)
    if account:
        query = query.where(ClientConnection.account_id.is_(None))
    for row in db.scalars(query):
        member = db.get(ProjectMember, row.member_id)
        if member:
            members[member.id] = member
        db.delete(row)
    db.flush()
    for member in members.values():
        record_left_if_last_connection(db, member)
    db.commit()
    response.delete_cookie(c.COOKIE, secure=settings.cookie_secure, httponly=True, samesite="lax")
