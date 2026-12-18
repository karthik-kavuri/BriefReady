"""Suggestions remain drafts within the existing owner and client workflows."""
from typing import Literal
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Project
from app.routers.group import context
from app.session import get_project
from app.services import collaboration, suggestion_context, suggestions as service
from app.ratelimit import limit

router = APIRouter(tags=["suggestions"])


class Action(BaseModel):
    action: Literal["use", "ignore", "question", "scope"]
    text: str | None = Field(default=None, max_length=6000)


@router.get('/projects/{project_id}/suggestions/context')
def owner_context(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    snapshot = suggestion_context.build(db, project, collaboration.owner_actor(project, db))
    return {'revision': snapshot['revision'], 'available': bool(snapshot['data']['evidence'])}


@router.get('/projects/{project_id}/suggestions')
def owner_suggestions(request: Request, surface: Literal['requirements', 'conflicts', 'scope', 'brief', 'planner', 'reversal'] | None = None,
                      target_id: str = '', operation: Literal["revert", "restore"] = "revert", project: Project = Depends(get_project), db: Session = Depends(get_db)):
    limit(request, 'suggestions', 1)
    return service.workspace(db, project, collaboration.owner_actor(project, db), surface=surface, target_id=target_id, operation=operation)


@router.get('/projects/{project_id}/suggestions/{identifier}')
def owner_draft(identifier: str, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    row, _ = service.item_for_actor(db, project, collaboration.owner_actor(project, db), None, identifier)
    return service.public(row)


@router.post('/projects/{project_id}/suggestions/{identifier}/actions')
def owner_action(identifier: str, body: Action, project: Project = Depends(get_project), db: Session = Depends(get_db)):
    return service.act(db, project, collaboration.owner_actor(project, db), None, identifier, body.action, body.text)


@router.post('/collaboration/{space}/{key}/suggestion-items/{identifier}/actions')
def audience_action(identifier: str, body: Action, ctx=Depends(context), db: Session = Depends(get_db)):
    project, actor, connection = ctx
    return service.act(db, project, actor, connection, identifier, body.action, body.text)
