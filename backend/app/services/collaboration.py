"""Shared collaboration authorization, credential storage, and ledger helpers."""
from dataclasses import dataclass
from datetime import timedelta, timezone
from hashlib import sha256, scrypt
from hmac import compare_digest
import json
from secrets import token_bytes, token_urlsafe

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, Response
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.collaboration_models import ClientConnection, ProjectActivity, ProjectMember, ProjectMessage
from app.config import settings
from app.models import Project, utcnow, _uuid

COOKIE = "br_client"
SYSTEM_MESSAGE_ACTOR_ID = "project-activity"
CHAT_NOTICE_KINDS = ("member_joined", "member_left")
# Routine/system audit entries remain in ProjectActivity for internal history,
# but are not part of the visible project activity feed or AI activity evidence.
ROUTINE_ACTIVITY_KINDS = (
    "group_created", "member_added", "member_joined", "member_updated",
    "member_password", "member_rotate", "member_suspend", "member_restore",
    "member_remove", "member_left", "message_sent", "suggestion_reviewed",
)
PERMISSIONS = {
    "answer": "View all project questions and submit answers for review",
    "brief": "Review the shared brief",
    "approve": "Approve the brief",
    "request_revision": "Request brief revisions",
    "progress": "View project progress",
    "tasks": "View detailed tasks",
    "chat": "Participate in group chat",
    "activity": "View group activity",
    "comment": "Comment on activities",
    "reversal": "Review and directly revert your own eligible project changes",
}
DEPENDENCIES = {
    "approve": "brief", "request_revision": "brief", "comment": "activity",
    "tasks": "progress",
}
# Retired client permissions remain accepted on existing records and legacy API
# calls. They are normalized to the closest safe capability instead of being
# deleted from history.
LEGACY_PERMISSIONS = frozenset({"requirements", "scope", "budget", "estimates"})
PERMISSION_ALIASES = {"scope": "chat"}


def normalize_permissions(values):
    choices = set()
    for value in values or []:
        if value in PERMISSION_ALIASES:
            choices.add(PERMISSION_ALIASES[value])
        elif value in PERMISSIONS:
            choices.add(value)
    return sorted(choices)


def permissions(values):
    raw = set(values)
    unknown = raw - PERMISSIONS.keys() - LEGACY_PERMISSIONS - PERMISSION_ALIASES.keys()
    if unknown:
        raise HTTPException(422, "Unknown permission.")
    choices = set()
    for value in raw:
        if value in PERMISSION_ALIASES:
            choices.add(PERMISSION_ALIASES[value])
        elif value in PERMISSIONS:
            choices.add(value)
    for key, required in DEPENDENCIES.items():
        if key in choices and required not in choices:
            raise HTTPException(422, f"{PERMISSIONS[key]} requires {PERMISSIONS[required].lower()}.")
    return sorted(choices)


def vault():
    try:
        return Fernet(settings.collaboration_key.encode())
    except (ValueError, TypeError):
        raise HTTPException(503, "Credential encryption is unavailable. Ask the workspace administrator to configure it.") from None


def digest(value):
    return sha256(value.encode()).hexdigest()


def password_digest(password, salt):
    return scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def encode_password(password):
    salt = token_bytes(16)
    return f"{salt.hex()}:{password_digest(password, salt)}"


def verify_password(password, stored):
    salt, expected = stored.split(":") if stored else ("00" * 16, "00" * 64)
    return compare_digest(password_digest(password, bytes.fromhex(salt)), expected)


def issue(member, password, token=None):
    token = token or token_urlsafe(36)
    member.token_hash = digest(token)
    member.password_hash = encode_password(password)
    member.encrypted_credentials = vault().encrypt(json.dumps({"token": token, "password": password}).encode()).decode()
    return {"token": token, "password": password}


def disclose(member):
    try:
        return json.loads(vault().decrypt(member.encrypted_credentials.encode()))
    except InvalidToken:
        raise HTTPException(409, "Credentials could not be recovered. Reset the password and token.") from None


def verify(db, token, password):
    member = db.scalar(select(ProjectMember).where(ProjectMember.token_hash == digest(token)))
    valid = verify_password(password, member.password_hash if member else "")
    if not member or not valid or member.status != "active":
        raise HTTPException(401, "Invalid credentials or access is unavailable.")
    return member


def timestamp(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def connection_active(connection, member):
    return (member.status == "active" and connection.generation == member.generation
            and (connection.account_id is not None or timestamp(connection.expires_at) > utcnow()))


def browser_hash(request):
    secret = request.cookies.get(COOKIE, "")
    return digest(secret) if 32 <= len(secret) <= 100 else None


def new_browser(response: Response):
    secret = token_urlsafe(36)
    response.set_cookie(COOKIE, secret, max_age=30 * 86400, httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")
    return digest(secret)


@dataclass
class Actor:
    id: str
    name: str
    role: str
    permissions: frozenset
    owner: bool = False

    def can(self, permission):
        return self.owner or permission in self.permissions

    def require(self, permission):
        if not self.can(permission):
            raise HTTPException(403, "Your membership does not allow this action.")


def owner_actor(project, db=None):
    from app.account_models import FreelancerAccount

    name = db.scalar(select(FreelancerAccount.display_name).where(
        FreelancerAccount.owner_session_id == project.session_id)) if db is not None else None
    return Actor(f"owner:{project.id}", name or "Freelancer", "Project owner", frozenset(), True)


def question_visible(question, actor):
    return bool(question.shared) and (
        question.shared_with is None or actor.id in question.shared_with
    )


def member_actor(member):
    return Actor(member.id, member.name, member.role or "Client",
                 frozenset(normalize_permissions(member.permissions)))


def client_context(db, request, connection_id):
    from app.session import require_account_role

    account = require_account_role(request, db, "client")
    connection = db.get(ClientConnection, connection_id)
    if not connection or connection.account_id != account.id:
        raise HTTPException(404, "Project connection not found.")
    member = db.get(ProjectMember, connection.member_id)
    if not member or not connection_active(connection, member):
        raise HTTPException(403, "Reconnect to restore access to this project.")
    project = db.get(Project, member.project_id)
    if not project:
        raise HTTPException(404, "Project connection not found.")
    return project, member_actor(member), connection


def connection_authorized(db, request, connection):
    from app.session import active_account

    account = active_account(request, db)
    return bool(account and account.role == "client" and connection.account_id == account.id)


def require_group(project):
    if project.group_name is None:
        raise HTTPException(409, "Create the project group first.")


def write_lock(db: Session, project_id: str):
    if db.bind.dialect.name == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    return db.scalar(select(Project).where(Project.id == project_id).with_for_update()
                     .execution_options(populate_existing=True))


def visible_chat_message():
    """Include human chat and membership notices, including in legacy message history."""
    membership_notice = select(ProjectActivity.id).where(
        ProjectActivity.id == ProjectMessage.request_id,
        ProjectActivity.project_id == ProjectMessage.project_id,
        ProjectActivity.kind.in_(CHAT_NOTICE_KINDS),
    ).exists()
    return or_(ProjectMessage.actor_id != SYSTEM_MESSAGE_ACTOR_ID, membership_notice)


def record(db, project, actor, kind, description, *, entity="", permission="shared", details=None, announce=True):
    db.info.setdefault("revision_meta", {}).update(
        actor_id=actor.id, actor_name=actor.name, actor_role=actor.role)
    row = ProjectActivity(id=_uuid(), project_id=project.id, actor_id=actor.id, actor_name=actor.name,
                          actor_role=actor.role, kind=kind, description=description,
                          entity_id=entity, visibility=permission, metadata_json=details or {})
    db.add(row)
    db.info.setdefault("revision_activities", []).append(row)
    if announce and kind in CHAT_NOTICE_KINDS and project.group_name is not None:
        db.add(ProjectMessage(project_id=project.id, actor_id=SYSTEM_MESSAGE_ACTOR_ID,
            actor_name=actor.name, actor_role="Project update", request_id=row.id,
            body=description, visibility=permission))
    return row


def session_expiry():
    return utcnow() + timedelta(days=30)
