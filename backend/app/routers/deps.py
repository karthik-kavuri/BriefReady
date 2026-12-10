"""Shared router helpers."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import AnonSession, Project


def owned(db: Session, model, entity_id: str, session: AnonSession):
    row = db.get(model, entity_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    project = db.get(Project, row.project_id)
    if project is None or project.session_id != session.id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


def suggest_name(text: str) -> str:
    text = " ".join(text.split())
    if not text:
        return "Untitled project"
    first = text.split(".")[0]
    words = first.split()
    full = " ".join(words[:8])
    truncated = len(full) > 70
    name = full[:67] if truncated else full
    name = name.rstrip(" ,;:-–—")
    if not name:
        return "Untitled project"
    if truncated:
        name = name.rstrip(".") + "..."
    return name[:1].upper() + name[1:]
