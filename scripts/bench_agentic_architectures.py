"""Offline parity/latency probe for the current engine or a baseline checkout.

The probe mocks the provider transport, so it never bills an API. It runs the
same three request analyses and one approved-reply scenario, then writes the
normalized user-visible outputs, API-call names and elapsed milliseconds.

Typical use (from the repository root):

    backend/.venv/bin/python scripts/bench_agentic_architectures.py \
        --backend backend --db /tmp/new.db --out /tmp/new.json
    git worktree add /tmp/briefready-baseline d5a788b
    backend/.venv/bin/python scripts/bench_agentic_architectures.py \
        --backend /tmp/briefready-baseline/backend --db /tmp/base.db --out /tmp/base.json
    python scripts/compare_agentic_architectures.py /tmp/new.json /tmp/base.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

BAKERY = (
    "Build a 4-page bakery website with a product catalogue, a contact form, and mobile support. "
    "We will provide the photos. Our budget is ₹40,000. Add online checkout only if budget allows."
)
CLOTHING = (
    "Build a clothing store with online payments via Razorpay, an admin dashboard, and no Google login. "
    "Deadline is 15 March 2027."
)
RESTAURANT = "Build a bilingual restaurant website. Use Stripe. We already have hosting."
REPLY = "Our budget is now ₹35,000. Include online checkout. We'll keep supplying the photos."
CASES = (("bakery", BAKERY), ("clothing", CLOTHING), ("restaurant", RESTAURANT))


def item(title, field, quote, category="confirmed", value="", explanation="", intent="include", condition=""):
    return {
        "title": title, "field": field, "category": category, "value": value,
        "quote": quote, "explanation": explanation or f"{title}.",
        "intent": intent, "phase": "", "condition": condition,
    }


def extraction_items(text: str) -> list[dict]:
    if "bakery" in text:
        return [
            item("Bakery website", "feature", "bakery website"),
            item("Product catalogue", "feature", "product catalogue"),
            item("Contact form", "feature", "contact form"),
            item("Mobile support", "feature", "mobile support"),
            item("Page count", "page_count", "4-page bakery website", value="4"),
            item("Content ownership", "content_ownership", "We will provide the photos.",
                 value="We will provide the photos."),
            item("Budget", "budget", "Our budget is ₹40,000.", value="₹40,000"),
            item("Checkout flow", "feature", "Add online checkout only if budget allows.",
                 category="unclear", intent="conditional", explanation="Checkout depends on budget.",
                 condition="budget allows"),
        ]
    if "clothing" in text:
        return [
            item("Clothing store", "feature", "clothing store"),
            item("Online payments", "feature", "online payments"),
            item("Payment provider", "payment_gateway", "Razorpay", value="Razorpay"),
            item("Admin dashboard", "feature", "admin dashboard"),
            item("Google login", "feature", "no Google login", category="excluded", intent="exclude"),
            item("Deadline", "deadline", "Deadline is 15 March 2027.", value="15 March 2027"),
        ]
    if "restaurant" in text:
        return [
            item("Restaurant website", "feature", "restaurant website"),
            item("Bilingual content", "scope_detail", "bilingual", value="bilingual"),
            item("Payment provider", "payment_gateway", "Stripe", value="Stripe"),
            item("Hosting", "hosting", "We already have hosting.", value="client provides hosting"),
        ]
    if "budget is now" in text:
        return [
            item("Budget", "budget", "Our budget is now ₹35,000.", value="₹35,000"),
            item("Checkout flow", "feature", "Include online checkout.", value="online checkout"),
            item("Content ownership", "content_ownership", "We'll keep supplying the photos.",
                 value="We'll keep supplying the photos."),
        ]
    return []


class FakeResponse:
    status_code = 200

    def __init__(self, content: dict):
        self._content = content

    def json(self):
        return {"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps(self._content),
        }}]}


def make_fake_client(calls: list[str]):
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None, params=None):
            payload = json or {}
            schema = payload.get("response_format", {}).get("json_schema", {}).get("name", "?")
            calls.append(schema)
            user = ""
            messages = payload.get("messages") or []
            if len(messages) > 1:
                user = messages[1].get("content", "")
            if schema == "requirements":
                block = re.search(r"<request>(.*?)</request>", user, re.S)
                source = block.group(1).strip() if block else user
                return FakeResponse({"requirements": extraction_items(source), "question_updates": []})
            if schema == "question_reviews":
                return FakeResponse({"reviews": [], "added_questions": []})
            if schema == "unclear_requirements_review":
                return FakeResponse({"reviews": []})
            if schema == "flagged_review":
                return FakeResponse({"requirement_reviews": [], "question_reviews": []})
            if schema == "sharing_review":
                return FakeResponse({"approved": True, "feedback": "ok"})
            return FakeResponse({})

    return FakeClient


def normalize(body: dict) -> dict:
    def norm(s: str) -> str:
        return " ".join(str(s or "").lower().split())

    reqs = sorted(
        (
            {"title": r.get("title", ""), "field": r.get("field", ""),
             "category": r.get("category", ""), "value": r.get("value", "")}
            for r in body.get("requirements", [])
            if r.get("status") == "active"
        ),
        key=lambda r: (r["field"], norm(r["title"]), norm(r["value"])),
    )
    return {
        "requirements": reqs,
        "questions": sorted(q.get("text", "") for q in body.get("questions", []) if not q.get("dismissed")),
        "pricing": sorted(
            (p.get("name", ""), p.get("price_paise"), bool(p.get("included")))
            for p in body.get("pricing", [])
        ),
        "deliverables": sorted(d.get("text", "") for d in body.get("deliverables", [])),
        "totals": body.get("totals", {}),
        "open_questions": sum(
            1 for q in body.get("questions", []) if q.get("status") == "open" and not q.get("dismissed")
        ),
        "excluded": sorted(
            (r.get("title", ""), r.get("field", ""))
            for r in body.get("requirements", [])
            if r.get("category") == "excluded" and r.get("status") == "active"
        ),
    }


def run(backend: Path, db: Path) -> dict:
    if not (backend / "app" / "main.py").exists():
        raise SystemExit(f"Not a BriefReady backend checkout: {backend}")
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db) + suffix)
        if p.exists():
            p.unlink()
    db.parent.mkdir(parents=True, exist_ok=True)

    os.environ.update(
        DATABASE_URL=f"sqlite:///{db}",
        AI_PROVIDER="adaption",
        ADAPTION_API_KEY="offline-test",
        ADAPTION_MODEL="glm-5.3-flash",
        ADAPTION_REVIEW_MODEL="",
        ADAPTION_FALLBACK_MODEL="",
        AI_ENABLED="true",
        RATE_LIMIT_PER_MINUTE="1000",
    )
    sys.path.insert(0, str(backend))
    os.chdir(backend)

    from app.services import ai  # noqa: E402
    from fastapi.testclient import TestClient  # noqa: E402
    from app.main import app  # noqa: E402

    calls: list[str] = []
    ai.httpx.Client = make_fake_client(calls)

    results: dict[str, dict] = {}
    with TestClient(app) as client:
        for name, text in CASES:
            calls.clear()
            start = time.perf_counter()
            response = client.post("/api/projects", json={"name": name, "request_text": text})
            elapsed = (time.perf_counter() - start) * 1000
            body = response.json()
            results[name] = {
                "status": response.status_code,
                "elapsed_ms": round(elapsed, 2),
                "calls": list(calls),
                "snapshot": normalize(body),
                "ai_status": body.get("diagnostic", {}).get("ai_status"),
                "project_id": body.get("id"),
            }

        pid = results["bakery"]["project_id"]
        approved = client.post(f"/api/projects/{pid}/brief/approve", json={"note": "Client approved"})
        before = client.get(f"/api/projects/{pid}").json()
        calls.clear()
        start = time.perf_counter()
        reply_response = client.post(f"/api/projects/{pid}/responses", json={"text": REPLY})
        elapsed = (time.perf_counter() - start) * 1000
        payload = reply_response.json()
        after = client.get(f"/api/projects/{pid}").json()
        results["reply"] = {
            "status": reply_response.status_code,
            "approve_status": approved.status_code,
            "elapsed_ms": round(elapsed, 2),
            "calls": list(calls),
            "answered": len(payload.get("answered", [])),
            "conflicts": len(payload.get("conflicts", [])),
            "new_questions": len(payload.get("new_questions", [])),
            "scope_changes": [
                {"proposed_scope": s.get("proposed_scope", ""), "decision": s.get("decision", "")}
                for s in after.get("scope_changes", [])
            ],
            "totals_before": before.get("totals", {}),
            "totals_after": after.get("totals", {}),
            "checkout_categories": sorted(
                (r.get("category", ""), r.get("value", ""))
                for r in after.get("requirements", [])
                if "checkout" in (r.get("title", "") + r.get("value", "")).lower()
                and r.get("status") == "active"
            ),
            "ai_status": payload.get("ai_status"),
            "project": normalize(after),
        }
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", default=".", help="Backend checkout to probe")
    parser.add_argument("--db", default="/tmp/briefready-agentic-bench.db", help="Scratch SQLite path")
    parser.add_argument("--out", required=True, help="JSON result path")
    args = parser.parse_args()

    results = run(Path(args.backend).resolve(), Path(args.db).resolve())
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    summary = {
        case: {
            "status": data["status"],
            "elapsed_ms": data["elapsed_ms"],
            "calls": data["calls"],
            "ai_status": data.get("ai_status"),
        }
        for case, data in results.items()
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
