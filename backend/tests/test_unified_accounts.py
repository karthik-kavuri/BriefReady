import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from app.config import settings
from app.account_models import FreelancerAccount
from app.db import SessionLocal
from app.models import AnonSession
from app.services import collaboration
from sqlalchemy import create_engine, inspect, text

from app.main import app


def test_migration_upgrades_existing_account_and_client_tables():
    engine = create_engine("sqlite:///:memory:")
    migration_path = Path(__file__).resolve().parents[1] / "alembic/versions/0016_unified_accounts.py"
    spec = importlib.util.spec_from_file_location("migration_0016", migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE sessions (id VARCHAR(64) PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE project_members (id VARCHAR(64) PRIMARY KEY)"))
        connection.execute(text("""
            CREATE TABLE freelancer_accounts (
                id VARCHAR(64) PRIMARY KEY,
                owner_session_id VARCHAR(64) NOT NULL UNIQUE REFERENCES sessions(id) ON DELETE CASCADE,
                username VARCHAR(80) NOT NULL UNIQUE,
                display_name VARCHAR(200) NOT NULL,
                password_hash VARCHAR(160) NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE TABLE client_connections (
                id VARCHAR(64) PRIMARY KEY,
                browser_hash VARCHAR(64) NOT NULL,
                member_id VARCHAR(64) NOT NULL REFERENCES project_members(id) ON DELETE CASCADE,
                generation INTEGER NOT NULL,
                project_label VARCHAR(200) NOT NULL,
                freelancer_label VARCHAR(200) NOT NULL,
                expires_at DATETIME NOT NULL,
                CONSTRAINT uq_client_connections_browser_member UNIQUE (browser_hash, member_id)
            )
        """))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()

        account_columns = {column["name"]: column for column in inspect(connection).get_columns("freelancer_accounts")}
        connection_columns = {column["name"] for column in inspect(connection).get_columns("client_connections")}
        assert account_columns["username"]["nullable"] is True
        assert account_columns["email"]["type"].length == 254
        assert {"is_demo", "demo_workspace", "demo_expires_at"} <= account_columns.keys()
        assert "account_id" in connection_columns
        assert "uq_freelancer_accounts_email" in {
            index["name"] for index in inspect(connection).get_indexes("freelancer_accounts")
        }
        assert "uq_client_connections_account_member" in {
            index["name"] for index in inspect(connection).get_indexes("client_connections")
        }
        with Operations.context(context):
            migration.downgrade()
        assert "email" not in {column["name"] for column in inspect(connection).get_columns("freelancer_accounts")}
        assert "account_id" not in {column["name"] for column in inspect(connection).get_columns("client_connections")}


def test_workspace_role_migration_preserves_existing_accounts_as_freelancers():
    engine = create_engine("sqlite:///:memory:")
    migration_path = Path(__file__).resolve().parents[1] / "alembic/versions/0017_account_workspace_roles.py"
    spec = importlib.util.spec_from_file_location("migration_0017", migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with engine.begin() as connection:
        connection.execute(text("""CREATE TABLE freelancer_accounts (
            id VARCHAR(64) PRIMARY KEY, display_name VARCHAR(200) NOT NULL)"""))
        connection.execute(text("INSERT INTO freelancer_accounts (id, display_name) VALUES ('old', 'Existing account')"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        columns = {column["name"] for column in inspect(connection).get_columns("freelancer_accounts")}
        assert "role" in columns
        assert connection.scalar(text("SELECT role FROM freelancer_accounts WHERE id='old'")) == "freelancer"
        connection.execute(text("INSERT INTO freelancer_accounts (id, display_name) VALUES ('new', 'New account')"))
        assert connection.scalar(text("SELECT role FROM freelancer_accounts WHERE id='new'")) == "freelancer"


def test_workspace_role_migration_keeps_connection_only_accounts_in_client_workspace():
    engine = create_engine("sqlite:///:memory:")
    migration_path = Path(__file__).resolve().parents[1] / "alembic/versions/0017_account_workspace_roles.py"
    spec = importlib.util.spec_from_file_location("migration_0017_clients", migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with engine.begin() as connection:
        connection.execute(text("""CREATE TABLE freelancer_accounts (
            id VARCHAR(64) PRIMARY KEY, owner_session_id VARCHAR(64) NOT NULL UNIQUE)"""))
        connection.execute(text("CREATE TABLE projects (id VARCHAR(64) PRIMARY KEY, session_id VARCHAR(64))"))
        connection.execute(text("CREATE TABLE client_connections (id VARCHAR(64) PRIMARY KEY, account_id VARCHAR(64))"))
        connection.execute(text("INSERT INTO freelancer_accounts (id, owner_session_id) VALUES ('client-only', 's1'), ('both', 's2')"))
        connection.execute(text("INSERT INTO projects (id, session_id) VALUES ('p1', 's2')"))
        connection.execute(text("INSERT INTO client_connections (id, account_id) VALUES ('c1', 'client-only'), ('c2', 'both')"))
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        assert connection.scalar(text("SELECT role FROM freelancer_accounts WHERE id='client-only'")) == "client"
        assert connection.scalar(text("SELECT role FROM freelancer_accounts WHERE id='both'")) == "freelancer"


def test_email_account_persists_projects_and_supports_settings(client):
    browser = TestClient(app)
    signup = {
        "name": "  Riley Morgan ",
        "email": "Riley.Morgan@example.net",
        "password": "account-password-123",
        "confirm_password": "account-password-123",
    }
    created = browser.post("/api/account/signup", json=signup)
    assert created.status_code == 201, created.text
    assert created.json()["account"]["email"] == "riley.morgan@example.net"

    project = browser.post("/api/projects", json={"name": "Cross-device project"}).json()["id"]
    other_device = TestClient(app)
    assert other_device.post("/api/account/login", json={
        "email": "RILEY.MORGAN@EXAMPLE.NET", "password": "wrong-password",
    }).status_code == 401
    signed_in = other_device.post("/api/account/login", json={
        "email": "RILEY.MORGAN@EXAMPLE.NET", "password": signup["password"],
    })
    assert signed_in.status_code == 200, signed_in.text
    assert other_device.get(f"/api/projects/{project}").status_code == 200

    duplicate = TestClient(app).post("/api/account/signup", json={
        **signup, "email": "riley.morgan@example.net",
    })
    assert duplicate.status_code == 409
    mismatch = TestClient(app).post("/api/account/signup", json={
        **signup, "email": "another@example.net", "confirm_password": "different-password",
    })
    assert mismatch.status_code == 422

    renamed = browser.patch("/api/account", json={"name": "Riley M."})
    assert renamed.status_code == 200
    assert renamed.json()["account"]["name"] == "Riley M."
    changed = browser.post("/api/account/password", json={
        "current_password": signup["password"],
        "new_password": "new-account-password-456",
        "confirm_password": "new-account-password-456",
    })
    assert changed.status_code == 200
    assert other_device.get("/api/account").json()["account"] is None
    assert other_device.post("/api/account/login", json={
        "email": signup["email"], "password": signup["password"],
    }).status_code == 401
    assert other_device.post("/api/account/login", json={
        "email": signup["email"], "password": "new-account-password-456",
    }).status_code == 200

    assert browser.delete("/api/account/session").status_code == 204
    assert browser.get("/api/account").json()["account"] is None


def test_client_connections_follow_account_without_expanding_permissions(client, monkeypatch):
    monkeypatch.setattr(settings, "collaboration_key", Fernet.generate_key().decode())
    owner = TestClient(app)
    assert owner.post("/api/account/freelancer/signup", json={
        "name": "Project Owner", "email": "unified-owner@example.net",
        "password": "unified-owner-password", "confirm_password": "unified-owner-password",
    }).status_code == 201
    project = owner.post("/api/projects", json={"name": "Private client project"}).json()["id"]
    assert owner.post(f"/api/collaboration/owner/{project}/group", json={"name": "Client group"}).status_code == 201
    member = owner.post(f"/api/projects/{project}/members", json={
        "name": "Client", "password": "member-password-123", "permissions": ["brief"],
    }).json()

    guest = TestClient(app)
    credentials = member["credentials"]
    assert guest.post("/api/client/projects", json=credentials).status_code == 401
    connected = guest.post("/api/account/client/signup", json={
        "name": "Client Account", "email": "client.account@example.net",
        "password": "client-account-password", "confirm_password": "client-account-password",
    })
    assert connected.status_code == 201
    connected = guest.post("/api/client/projects", json=credentials)
    assert connected.status_code == 200, connected.text
    connection_id = connected.json()["id"]
    relabeled = guest.post("/api/client/projects", json={**credentials,
        "project_label": "My private project label", "freelancer_label": "My freelancer label"})
    assert relabeled.status_code == 200, relabeled.text
    assert relabeled.json()["name"] == "My private project label"
    other_device = TestClient(app)
    assert other_device.post("/api/account/client/login", json={
        "email": "client.account@example.net", "password": "client-account-password",
    }).status_code == 200
    assert other_device.get("/api/projects").status_code == 403
    listing = other_device.get("/api/client/projects").json()["projects"]
    assert [row["id"] for row in listing] == [connection_id]
    projection = other_device.get(f"/api/collaboration/client/{connection_id}/project")
    assert projection.status_code == 200, projection.text
    assert projection.json()["permissions"] == ["brief"]
    assert "questions" not in projection.json()
    assert other_device.get(f"/api/collaboration/client/{connection_id}/group").status_code == 403

    assert other_device.delete("/api/account/session").status_code == 204
    assert other_device.get("/api/client/projects").status_code == 401
    assert other_device.get(f"/api/collaboration/client/{connection_id}/project").status_code == 401


def test_workspace_roles_are_separate_and_guest_access_is_denied(client):
    browser = TestClient(app)
    assert browser.get("/api/projects").status_code == 401
    assert browser.get("/api/client/projects").status_code == 401
    freelancer = browser.post("/api/account/freelancer/signup", json={
        "name": "Freelancer Identity", "email": "freelancer.role@example.net",
        "password": "freelancer-role-password", "confirm_password": "freelancer-role-password",
    })
    assert freelancer.status_code == 201, freelancer.text
    assert browser.get("/api/projects").status_code == 200
    assert browser.get("/api/client/projects").status_code == 403
    client_account = TestClient(app)
    assert client_account.post("/api/account/client/signup", json={
        "name": "Other identity", "email": "client.role@example.net",
        "password": "client-role-password", "confirm_password": "client-role-password",
    }).status_code == 201
    assert client_account.get("/api/account").json()["account"]["role"] == "client"
    assert client_account.get("/api/projects").status_code == 403
    assert client_account.get("/api/client/projects").json() == {"projects": []}
    assert client_account.post("/api/account/freelancer/login", json={
        "email": "client.role@example.net", "password": "client-role-password",
    }).status_code == 401
    other_device = TestClient(app)
    assert other_device.post("/api/account/freelancer/login", json={
        "email": "client.role@example.net", "password": "client-role-password",
    }).status_code == 401
    assert other_device.post("/api/account/client/login", json={
        "email": "client.role@example.net", "password": "client-role-password",
    }).status_code == 200
    assert other_device.post("/api/account/client/signup", json={
        "name": "Duplicate", "email": "CLIENT.ROLE@example.net",
        "password": "client-role-password", "confirm_password": "client-role-password",
    }).status_code == 409


def test_existing_username_account_can_still_sign_in(client):
    with SessionLocal() as db:
        owner = AnonSession()
        db.add(owner)
        db.flush()
        db.add(FreelancerAccount(owner_session_id=owner.id, username="existing-freelancer",
            email=None, display_name="Existing freelancer",
            password_hash=collaboration.encode_password("legacy-password-123")))
        db.commit()
    browser = TestClient(app)
    response = browser.post("/api/account/freelancer/login", json={
        "username": "existing-freelancer", "password": "legacy-password-123",
    })
    assert response.status_code == 200, response.text
    assert response.json()["account"]["role"] == "freelancer"
    assert browser.get("/api/projects").status_code == 200
