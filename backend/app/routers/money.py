"""Feature-wise pricing and the 0/1 knapsack budget optimiser."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.base import AgentIntent
from app.agents.orchestrator import orchestrator
from app.db import get_db
from app.models import PricingFeature, Project
from app.schemas import BudgetIn, PricingCreate, PricingUpdate, OptimizeApply
from app.serializers import pricing as ser_pricing, workspace_payload
from app.services import currency, jobs, workspace
from app.services.knapsack import Item, optimize
from app.session import AnonSession, get_project, get_session
from app.routers.deps import owned

router = APIRouter(tags=["pricing"])


@router.post("/projects/{project_id}/pricing", status_code=201)
def add_pricing(
    payload: PricingCreate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    row = PricingFeature(
        project_id=project.id,
        name=payload.name.strip()[:200],
        description=payload.description[:600],
        reason="Added by the user.",
        price_paise=currency.minor(payload.price_inr, project.currency),
        essential=payload.essential,
        priority=payload.priority,
        included=True,
        origin="manual",
    )
    db.add(row)
    db.commit()
    db.refresh(project)
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return ser_pricing(row, project.currency)


@router.patch("/pricing/{pricing_id}")
def update_pricing(
    pricing_id: str,
    payload: PricingUpdate,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, PricingFeature, pricing_id, session)
    project = db.get(Project, row.project_id)
    if payload.name is not None:
        row.name = payload.name.strip()[:200] or row.name
    if payload.price_inr is not None:
        row.price_paise = currency.minor(payload.price_inr, project.currency)
        row.origin = "manual"
    if payload.essential is not None:
        row.essential = payload.essential
        if payload.essential:
            row.included = True
    if payload.priority is not None:
        row.priority = payload.priority
    if row.archived and (payload.included or payload.essential):
        raise HTTPException(status_code=409, detail="Approve this feature in scope before including its estimate.")
    if payload.included is not None:
        if row.essential and not payload.included:
            raise HTTPException(
                status_code=409,
                detail="Mark this feature optional before excluding it.",
            )
        row.included = payload.included
    if payload.description is not None:
        row.description = payload.description[:600]
    if payload.reason is not None:
        row.reason = payload.reason[:600]
    db.commit()
    project = db.get(Project, row.project_id)
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return ser_pricing(row, project.currency)


@router.delete("/pricing/{pricing_id}", status_code=204)
def delete_pricing(
    pricing_id: str,
    session: AnonSession = Depends(get_session),
    db: Session = Depends(get_db),
):
    row = owned(db, PricingFeature, pricing_id, session)
    project = db.get(Project, row.project_id)
    db.delete(row)
    db.commit()
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return None


@router.put("/projects/{project_id}/budget")
def set_budget(
    payload: BudgetIn,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    previous_budget = project.client_budget_paise
    project.client_budget_paise = (
        currency.minor(payload.budget_inr, project.currency) if payload.budget_inr is not None else None
    )
    project.budget_source = "manual" if payload.budget_inr is not None else "unknown"
    if previous_budget != project.client_budget_paise:
        from app.services import collaboration as collab
        collab.record(db, project, collab.owner_actor(project, db), "budget_updated", "Updated the shared budget.",
                      permission="budget", details={"before": previous_budget, "after": project.client_budget_paise,
                                                    "currency": project.currency})
    db.commit()
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return workspace.pricing_totals(project, project.pricing)


@router.post("/projects/{project_id}/optimize")
def run_optimizer(
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    if any(not row.archived and row.reason.startswith("Enter a ") and row.origin == "estimate" for row in project.pricing):
        raise HTTPException(status_code=409, detail="Enter the missing feature estimates or set a planning exchange rate before optimizing.")
    try:
        _run_row, orch_state = orchestrator.run(
            db, project, project.session_id, AgentIntent.OPTIMIZE_BUDGET,
        )
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "revision": pricing_revision(project),
        **orch_state.budget_plan,
    }


def pricing_revision(project: Project) -> str:
    data = {
        "currency": project.currency,
        "budget": project.client_budget_paise,
        "features": sorted(
            [
                (r.id, r.name, r.price_paise, r.essential, r.included, r.priority, r.archived)
                for r in project.pricing
            ]
        ),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


@router.post("/projects/{project_id}/optimize/apply")
def apply_optimizer(
    payload: OptimizeApply,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
):
    # Reserve the SQLite writer before validating the multi-feature operation.
    db.rollback()
    if db.bind.dialect.name == "sqlite":
        from sqlalchemy import text

        db.execute(text("BEGIN IMMEDIATE"))
    db.refresh(project)
    if payload.revision != pricing_revision(project):
        raise HTTPException(
            status_code=409, detail="Prices or budget changed. Run the optimizer again."
        )
    result = run_optimizer(project=project, db=db)
    if not result["feasible"]:
        raise HTTPException(status_code=409, detail=result["reason"])
    selected = set(result["selected"])
    for row in project.pricing:
        row.included = not row.archived and (row.essential or row.name in selected)
    db.commit()
    jobs.refresh_documents(db, project)
    jobs.refresh_existing_plan(db, project)
    return workspace_payload(db, project)
