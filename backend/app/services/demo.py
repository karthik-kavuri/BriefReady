"""Private, disposable copies of the Northstar submission walkthrough."""

import json
import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from secrets import token_urlsafe

from sqlalchemy import delete, select

from app.account_models import FreelancerAccount
from app.agents.graph import compute_input_hash
from app.collaboration_models import ClientConnection, CollaborationReview, ProjectMember, ProjectMessage, SharedBrief
from app.config import settings
from app.models import AnonSession, BriefVersion, ClientResponse, Deliverable, PricingFeature, Project, Question, Requirement, RequestSnapshot, _uuid, utcnow
from app.planning_models import PlanRevision
from app.services import collaboration, live_brief, planning_evidence, workspace

COOKIE = "br_demo"
LIFETIME = timedelta(hours=2)
DOMAIN = "@demo.briefready.test"
EMAILS = {role: role + DOMAIN for role in ("freelancer", "client")}
PASSWORD = "NorthstarDemo!"
PROJECT_NAME = "Northstar Bookshop"
FREELANCER_NAME = "Alex Rivera"
CLIENT_NAME = "Jamie Chen"


@lru_cache(maxsize=1)
def _fixture():
    return (Path(__file__).resolve().parents[1] / "data" / "northstar_demo.json").read_text(encoding="utf-8")


def _copy_fixture(project, lead, reviewer):
    # Preserve every link between a source, answer, requirement and plan task
    # without preserving the production QA project's identifiers.
    ids = {"demo:project": project.id, "demo:lead": lead.id, "demo:reviewer": reviewer.id}
    return json.loads(re.sub(r"demo:[a-z]+(?::\d+)?", lambda match: ids.setdefault(match[0], _uuid()), _fixture()))


def _project_member(project, name, role, permissions):
    member = ProjectMember(id=_uuid(), project_id=project.id, name=name, role=role,
                           permissions=collaboration.permissions(permissions), generation=1)
    collaboration.issue(member, token_urlsafe(18))
    return member


def _seed(db, freelancer, client):
    project = Project(id=_uuid(), session_id=freelancer.owner_session_id, name=PROJECT_NAME, client_name=CLIENT_NAME,
                      group_name=PROJECT_NAME, group_description="Book catalogue launch and review.",
                      status="clarifying", currency="INR", client_budget_paise=1_000_000,
                      budget_source="client", analysis_state="done", brief_shared=True)
    db.add(project)
    db.flush()
    lead = _project_member(project, CLIENT_NAME, "Project lead", list(collaboration.PERMISSIONS))
    reviewer = _project_member(project, "Morgan Lee", "Catalogue reviewer", ["brief", "progress"])
    db.add_all([lead, reviewer])
    db.flush()
    db.add(ClientConnection(account_id=client.id, member_id=lead.id, browser_hash=collaboration.digest(client.id),
                            generation=lead.generation, project_label=PROJECT_NAME, freelancer_label=FREELANCER_NAME,
                            expires_at=client.demo_expires_at))
    data = _copy_fixture(project, lead, reviewer)

    for row in data["requests"]:
        db.add(RequestSnapshot(project_id=project.id, origin="sample", **row))
    for row in data["responses"]:
        analysis = row.pop("analysis")
        row["created_at"] = datetime.fromisoformat(row["created_at"])
        db.add(ClientResponse(project_id=project.id, analysis_json=json.dumps(analysis), **row))
    db.flush()

    for row in data["requirements"]:
        source_id = row.pop("source_id")
        source_kind = row.pop("source_kind")
        reference = "response_id" if source_kind == "response" else "snapshot_id"
        db.add(Requirement(project_id=project.id, **row, **{reference: source_id}))
    db.flush()

    for row in data["questions"]:
        if row["answered_at"]:
            row["answered_at"] = datetime.fromisoformat(row["answered_at"])
        if row["status"] == "open":
            # The two answered decisions remain visible. Offer a live practice
            # question against the same catalogue scope.
            if row["field"] in {"hosting", "budget"}:
                row["dismissed"] = True
            if row["field"] == "search_behavior":
                row["shared"] = True
        db.add(Question(project_id=project.id, **row))
    for row in data["pricing"]:
        db.add(PricingFeature(project_id=project.id, **row))
    for row in data["deliverables"]:
        db.add(Deliverable(project_id=project.id, **row))
    brief = BriefVersion(project_id=project.id, status="draft", content=json.dumps(data["brief"], ensure_ascii=False))
    db.add(brief)
    db.flush()

    facts = workspace.compose_brief(db, project)
    brief.content = json.dumps({**data["brief"], **facts,
                                "document_fact_hashes": workspace.brief_fingerprints(project, facts)}, ensure_ascii=False)
    plan = data["plan"]
    sources = planning_evidence.confirmed_sources(db, project.id)
    plan["sources"] = {key: compute_input_hash(value) for key, value in sources.items()}
    plan["evidence_revision"] = planning_evidence.revision(planning_evidence.collect(db, project))
    project.plan_json = json.dumps(plan, ensure_ascii=False)
    for row in data["plan_revisions"]:
        prior = {**row["plan"], "version": row["version"]}
        current = row["version"] == plan["version"]
        db.add(PlanRevision(project_id=project.id, version=row["version"], origin=row["origin"],
                            summary=row["summary"], evidence_revision=plan["evidence_revision"] if current else "",
                            content=project.plan_json if current else json.dumps(prior, ensure_ascii=False)))

    for old in data["history"]:
        db.add(SharedBrief(project_id=project.id, number=old["number"],
                           revision=compute_input_hash({"demo_project": project.id, "revision": old["number"]}),
                           content=old["body"], document=old["document"], approvers=[lead.id]))
    db.flush()
    published = live_brief.sync_shared_revision(db, project, brief)
    db.add(CollaborationReview(project_id=project.id, actor_id=lead.id, actor_name=lead.name, kind="approval",
                               entity_id=published.id, revision=published.revision, body="Approved the catalogue launch brief.",
                               status="accepted"))
    owner = collaboration.owner_actor(project, db)
    db.add(ProjectMessage(project_id=project.id, actor_id=owner.id, actor_name=owner.name, actor_role=owner.role,
                          request_id=_uuid(), body="The Northstar catalogue is ready for scope review."))
    collaboration.record(db, project, collaboration.member_actor(lead), "approval_submitted",
                         "Approved the shared brief revision.", entity=published.id, permission="brief", announce=False)


def account_for_browser(db, request, response, role):
    now = utcnow()
    token = request.cookies.get(COOKIE, "")
    if re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
        namespace = collaboration.digest(token)
        account = db.scalar(select(FreelancerAccount).where(
            FreelancerAccount.email == f"{role}-{namespace}{DOMAIN}",
            FreelancerAccount.is_demo.is_(True), FreelancerAccount.demo_expires_at > now,
        ))
        if account:
            return account

    # A bounded sweep removes expired demo projects, logins and connections via
    # foreign keys, without touching normal accounts or active demos.
    expired = db.scalars(select(FreelancerAccount.owner_session_id).where(
        FreelancerAccount.is_demo.is_(True), FreelancerAccount.demo_expires_at <= now,
    ).limit(40)).all()
    if expired:
        db.execute(delete(AnonSession).where(AnonSession.id.in_(expired)))
    token = token_urlsafe(32)
    namespace = collaboration.digest(token)
    demo_accounts = {}
    for workspace_role, name in (("freelancer", FREELANCER_NAME), ("client", CLIENT_NAME)):
        owner = AnonSession(id=_uuid())
        db.add(owner)
        db.flush()
        account = FreelancerAccount(id=_uuid(), owner_session_id=owner.id, role=workspace_role, display_name=name,
                                    email=f"{workspace_role}-{namespace}{DOMAIN}",
                                    password_hash=collaboration.encode_password(token_urlsafe(32)),
                                    is_demo=True, demo_workspace=workspace_role, demo_expires_at=now + LIFETIME)
        db.add(account)
        demo_accounts[workspace_role] = account
    db.flush()
    _seed(db, demo_accounts["freelancer"], demo_accounts["client"])
    response.set_cookie(COOKIE, token, max_age=int(LIFETIME.total_seconds()), httponly=True,
                        secure=settings.cookie_secure, samesite="lax", path="/")
    return demo_accounts[role]
