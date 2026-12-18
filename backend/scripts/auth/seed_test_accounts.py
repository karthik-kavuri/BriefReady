"""Create isolated local-only auth accounts and one client connection for manual QA."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.account_models import FreelancerAccount
from app.collaboration_models import ClientConnection, ProjectMember, SharedBrief
from app.config import settings
from app.db import SessionLocal, run_migrations
from app.models import AnonSession, Project, RequestSnapshot, _uuid
from app.services import collaboration as c
from app.agents.graph import compute_input_hash
from sqlalchemy import select
from sqlalchemy.engine import make_url

FREELANCER_EMAIL = "freelancer.test@briefready.local"
FREELANCER_PASSWORD = "BriefReady-Freelancer-2026!"
CLIENT_EMAIL = "client.test@briefready.local"
CLIENT_PASSWORD = "BriefReady-Client-2026!"
PROJECT_TOKEN = "briefready-local-test-token-2026"
PROJECT_PASSWORD = "BriefReady-Project-2026!"


def main():
    database = make_url(settings.database_url)
    test_database = Path("/tmp/briefready-auth-test.db").resolve()
    if settings.environment != "development" or database.drivername != "sqlite" or not database.database \
            or Path(database.database).expanduser().resolve() != test_database:
        raise SystemExit("Refusing to seed. Use development mode and DATABASE_URL=sqlite:////tmp/briefready-auth-test.db.")
    if not settings.collaboration_key:
        raise SystemExit("Set COLLABORATION_KEY before creating the test client connection.")
    run_migrations()
    with SessionLocal() as db:
        existing = db.query(FreelancerAccount).filter(FreelancerAccount.email.in_([
            FREELANCER_EMAIL, CLIENT_EMAIL,
        ])).all()
        if existing:
            accounts = {row.email: row for row in existing}
            freelancer = accounts.get(FREELANCER_EMAIL)
            client = accounts.get(CLIENT_EMAIL)
            project = db.scalar(select(Project).where(
                Project.session_id == freelancer.owner_session_id,
                Project.name == "Local authentication test project",
            )) if freelancer else None
            member = db.scalar(select(ProjectMember).where(ProjectMember.token_hash == c.digest(PROJECT_TOKEN)))
            connection = db.scalar(select(ClientConnection.id).where(
                ClientConnection.account_id == client.id,
                ClientConnection.member_id == member.id,
            )) if client and member else None
            if freelancer and freelancer.role == "freelancer" and client and client.role == "client" \
                    and project and member and member.project_id == project.id and connection:
                print("Local auth test accounts already exist. No data changed.")
                return
            raise SystemExit("A test email already exists or the test fixture is incomplete. Use a fresh test database.")

        owner_session = AnonSession(id=_uuid())
        client_session = AnonSession(id=_uuid())
        db.add_all([owner_session, client_session])
        db.flush()
        freelancer = FreelancerAccount(owner_session_id=owner_session.id, email=FREELANCER_EMAIL,
            role="freelancer", display_name="BriefReady Test Freelancer",
            password_hash=c.encode_password(FREELANCER_PASSWORD))
        client = FreelancerAccount(owner_session_id=client_session.id, email=CLIENT_EMAIL,
            role="client", display_name="BriefReady Test Client",
            password_hash=c.encode_password(CLIENT_PASSWORD))
        db.add_all([freelancer, client])
        db.flush()

        project = Project(session_id=owner_session.id, name="Local authentication test project",
            client_name="BriefReady Test Client", group_name="BriefReady local test group",
            group_description="Synthetic project for local authentication checks.", status="analyzed",
            currency="INR", analysis_state="done")
        db.add(project)
        db.flush()
        snapshot = RequestSnapshot(project_id=project.id, seq=1, origin="sample", text=(
            "Build a small website for a local bookshop. Include a book catalogue and opening hours. "
            "The client will provide the text and images."
        ))
        db.add(snapshot)
        db.flush()
        member = ProjectMember(project_id=project.id, name="BriefReady Test Client", role="Client",
            permissions=["answer", "brief", "chat", "activity"], generation=1)
        c.issue(member, PROJECT_PASSWORD, PROJECT_TOKEN)
        db.add(member)
        db.flush()
        revision = compute_input_hash({"project": project.id, "brief": "Local test brief"})
        db.add(SharedBrief(project_id=project.id, revision=revision,
            content="Local test brief\n\nA small bookshop website with a catalogue and opening hours.",
            document=None, approvers=[]))
        db.add(ClientConnection(browser_hash=c.digest("local-test-client-browser"),
            account_id=client.id, member_id=member.id, generation=member.generation,
            expires_at=c.session_expiry(), project_label=project.name,
            freelancer_label="BriefReady Test Freelancer"))
        db.commit()
        print(f"Created isolated test project {project.id} with freelancer and client accounts.")


if __name__ == "__main__":
    main()
