"""Role-checked account sessions with backend-enforced project isolation."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from hashlib import sha256

from app.config import settings
from app.account_models import FreelancerAccount, FreelancerLogin
from app.db import get_db
from app.models import AnonSession, Project

COOKIE = settings.session_cookie
ACCOUNT_COOKIE = "br_owner"


def _new_id() -> str:
    return secrets.token_urlsafe(32)[:48]


def active_account(request: Request, db: Session) -> FreelancerAccount | None:
    token = request.cookies.get(ACCOUNT_COOKIE, "")
    if not 32 <= len(token) <= 100:
        return None
    login = db.get(FreelancerLogin, sha256(token.encode()).hexdigest())
    if not login:
        return None
    expires = login.expires_at if login.expires_at.tzinfo else login.expires_at.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        return None
    account = db.get(FreelancerAccount, login.account_id)
    if account and account.is_demo:
        demo_expiry = account.demo_expires_at
        if not demo_expiry or (demo_expiry if demo_expiry.tzinfo else demo_expiry.replace(tzinfo=timezone.utc)) <= datetime.now(timezone.utc):
            return None
    return account


def require_account_role(request: Request, db: Session, role: str) -> FreelancerAccount:
    account = active_account(request, db)
    if not account:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if account.role != role:
        raise HTTPException(status_code=403, detail="This account cannot access that workspace.")
    return account


def _guest_session(request: Request, response: Response, db: Session) -> AnonSession:
    """Create/read the pre-auth session used only to preserve data during signup."""
    sid = request.cookies.get(COOKIE)
    if sid:
        sess = db.get(AnonSession, sid)
        if sess and not db.scalar(select(FreelancerAccount.id).where(FreelancerAccount.owner_session_id == sid)):
            return sess
    sess = AnonSession(id=_new_id())
    db.add(sess)
    db.commit()
    response.set_cookie(COOKIE, sess.id, max_age=settings.session_max_age, httponly=True,
                        samesite="lax", secure=settings.cookie_secure, path="/")
    return sess


def get_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AnonSession:
    account = require_account_role(request, db, "freelancer")
    owner = db.get(AnonSession, account.owner_session_id)
    if not owner:
        raise HTTPException(status_code=401, detail="The freelancer account session is unavailable.")
    now = datetime.now(timezone.utc)
    last = owner.last_seen if owner.last_seen.tzinfo else owner.last_seen.replace(tzinfo=timezone.utc)
    if (now - last).total_seconds() > 60:
        owner.last_seen = now
        db.commit()
    return owner


def signup_session(request: Request, response: Response, db: Session, role: str) -> AnonSession:
    """Freelancers may claim legacy browser work; client accounts start isolated."""
    if role == "freelancer":
        return _guest_session(request, response, db)
    owner = AnonSession(id=_new_id())
    db.add(owner)
    db.flush()
    return owner


def get_project(
    project_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
) -> Project:
    project = db.get(Project, project_id)
    # Same 404 for "missing" and "belongs to someone else": no ID enumeration.
    if not project or project.session_id != session.id:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def require_project(db: Session, project_id: str, session_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project or project.session_id != session_id:
        raise HTTPException(status_code=404, detail="Project not found")
    return project
