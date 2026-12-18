import os
import pathlib
import uuid
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "test_briefready.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DB}")
os.environ.setdefault("AI_ENABLED", "true")
os.environ.setdefault("GEMINI_API_KEY", "")
os.environ["AI_PROVIDER"] = "gemini"
os.environ["ADAPTION_API_KEY"] = ""
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "1000")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def ensure_account(browser, role="freelancer"):
    current = browser.get("/api/account").json().get("account")
    if current and current.get("role") == role:
        return current
    suffix = uuid.uuid4().hex[:12]
    result = browser.post(f"/api/account/{role}/signup", json={
        "name": f"Test {role.title()}", "email": f"{role}-{suffix}@briefready.test",
        "password": "test-account-password-123", "confirm_password": "test-account-password-123",
    })
    assert result.status_code == 201, result.text
    return result.json()["account"]


@pytest.fixture(scope="session")
def client():
    for suffix in ("", "-wal", "-shm"):
        p = pathlib.Path(str(TEST_DB) + suffix)
        if p.exists():
            p.unlink()
    with TestClient(app) as c:
        ensure_account(c, "freelancer")
        yield c


@pytest.fixture()
def project(client):
    r = client.post("/api/projects", json={"name": "Test project"})
    assert r.status_code == 201
    return r.json()
