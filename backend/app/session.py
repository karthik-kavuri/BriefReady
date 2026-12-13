"""Anonymous, cookie-based sessions with backend-enforced isolation."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import AnonSession, Project

COOKIE = settings.session_cookie


def _new_id() -> str:
    return secrets.token_urlsafe(32)[:48]


def get_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AnonSession:
    sid = request.cookies.get(COOKIE)
    if sid:
        sess = db.get(AnonSession, sid)
        if sess:
            now = datetime.now(timezone.utc)
            last = sess.last_seen if sess.last_seen.tzinfo else sess.last_seen.replace(tzinfo=timezone.utc)
            if (now - last).total_seconds() > 60:
                sess.last_seen = now
                db.commit()
            return sess

    sess = AnonSession(id=_new_id())
    db.add(sess)
    db.commit()
    response.set_cookie(
        COOKIE,
        sess.id,
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return sess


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
