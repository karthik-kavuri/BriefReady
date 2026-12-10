"""State and optimizer regressions identified during the frontend redesign."""

from app.services.knapsack import Item, optimize


def test_knapsack_equal_cost_prefers_fewer_features():
    result = optimize(0, 100, [Item("A", 50, 1), Item("B", 50, 1), Item("Z", 100, 2)])
    assert result.selected == ["Z"]


def test_reanalysis_preserves_reply_evidence_and_original_snapshot(client):
    original = "Build a modern website with online payments."
    p = client.post("/api/projects", json={"request_text": original}).json()
    pid = p["id"]
    reply = "Use Razorpay for payments. The budget is INR 40,000."
    response = client.post(
        f"/api/projects/{pid}/responses", json={"text": reply}
    ).json()
    old_rows = {r["id"]: r["quote"] for r in p["requirements"]}
    result = client.post(
        f"/api/projects/{pid}/request",
        json={"text": "Build a professional website with online payments."},
    ).json()
    assert result["brief"]["sections"]["budget"] == "INR 40,000"
    assert any(
        r["field"] == "payment_gateway"
        and r["category"] == "confirmed"
        and r["status"] == "active"
        for r in result["requirements"]
    )
    for row in result["requirements"]:
        if row["id"] in old_rows:
            assert row["quote"] == old_rows[row["id"]]
    sources = {s["id"]: s["text"] for s in result["sources"]}
    for row in result["requirements"]:
        if row["quote"] and row["source_id"]:
            assert row["quote"] in sources[row["source_id"]]
    assert response["project"]["responses"][0]["analysis"]["answered"]


def test_optimizer_apply_is_atomic_and_rejects_stale_recommendation(client, project):
    pid = project["id"]
    a = client.post(
        f"/api/projects/{pid}/pricing",
        json={"name": "Core", "price_inr": 100, "essential": True},
    ).json()
    b = client.post(
        f"/api/projects/{pid}/pricing",
        json={"name": "Optional", "price_inr": 200, "essential": False},
    ).json()
    client.put(f"/api/projects/{pid}/budget", json={"budget_inr": 150})
    result = client.post(f"/api/projects/{pid}/optimize").json()
    applied = client.post(
        f"/api/projects/{pid}/optimize/apply", json={"revision": result["revision"]}
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["totals"]["total_paise"] == 10000
    assert all(p["included"] for p in applied.json()["pricing"] if p["essential"])
    result = client.post(f"/api/projects/{pid}/optimize").json()
    client.patch(f"/api/pricing/{b['id']}", json={"price_inr": 25})
    stale = client.post(
        f"/api/projects/{pid}/optimize/apply", json={"revision": result["revision"]}
    )
    assert stale.status_code == 409
    assert (
        client.patch(f"/api/pricing/{a['id']}", json={"included": False}).status_code
        == 409
    )


def test_deferred_scope_remains_in_brief_and_statistics(client):
    p = client.post("/api/projects", json={"request_text": "Build a website."}).json()
    pid = p["id"]
    response = client.post(
        f"/api/projects/{pid}/responses", json={"text": "Add Google login."}
    ).json()
    change = response["project"]["scope_changes"][0]
    deferred = client.post(
        f"/api/scope-changes/{change['id']}/decision", json={"decision": "later"}
    ).json()["project"]
    assert deferred["stats"]["scope_pending"] == 1
    assert deferred["brief"]["sections"]["proposed_scope"]
    accepted = client.post(
        f"/api/scope-changes/{change['id']}/decision", json={"decision": "yes"}
    ).json()["project"]
    assert accepted["stats"]["scope_pending"] == 0
    assert accepted["scope_changes"][0]["applied_cost_delta"] > 0
    assert (
        client.post(
            f"/api/scope-changes/{change['id']}/decision", json={"decision": "yes"}
        ).status_code
        == 409
    )


def test_approved_document_preserves_rich_text_and_deliverables(client):
    p = client.post(
        "/api/projects", json={"request_text": "Build a portfolio website."}
    ).json()
    pid = p["id"]
    sections = {
        "rich_document": {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "Manual scope"}],
                }
            ],
        },
        "rich_document_text": "Manual scope",
    }
    client.patch(
        f"/api/projects/{pid}/brief",
        json={"sections": sections, "edited_fields": list(sections)},
    )
    approval = client.post(
        f"/api/projects/{pid}/brief/approve", json={"note": "Approved in test"}
    ).json()["version"]
    client.post(
        f"/api/projects/{pid}/deliverables", json={"text": "Proposed follow-up"}
    )
    current = client.get(f"/api/projects/{pid}").json()
    saved = client.get(f"/api/projects/{pid}/versions/{approval['id']}").json()
    assert saved["sections"] == approval["sections"]
    assert current["brief"]["stale"]
    assert current["brief"]["sections"]["rich_document_text"] == "Manual scope"


def test_unrelated_response_does_not_reopen_answered_deadline(client):
    p = client.post(
        "/api/projects", json={"request_text": "Build a website quickly."}
    ).json()
    pid = p["id"]
    client.post(
        f"/api/projects/{pid}/responses",
        json={"text": "Deliver within 30 days from approval."},
    )
    result = client.post(
        f"/api/projects/{pid}/responses", json={"text": "Add Google login."}
    ).json()["project"]
    assert not any(
        q["field"] == "deadline" and q["status"] == "open" for q in result["questions"]
    )


def test_replacement_demotes_old_outputs_without_erasing_history(client):
    p=client.post("/api/projects",json={"request_text":"Build a website with a blog. Budget INR 40,000."}).json()
    pid=p["id"]
    new=client.post(f"/api/projects/{pid}/request",json={"text":"Create a mobile app with notifications."}).json()
    assert new["budget_paise"] is None
    assert all(d["origin"]=="proposed" for d in new["deliverables"] if d["text"]=="Blog")
    assert all(not row["included"] for row in new["pricing"] if row["name"]=="Blog")
    assert len(new["sources"])>=2
    cleared=client.delete(f"/api/projects/{pid}/request")
    assert cleared.status_code==200
    assert cleared.json()["request"]["text"]==""
    assert cleared.json()["sources"]


def test_tolerant_ai_quote_is_canonicalized_to_exact_source():
    from app.services.extraction import merge
    from app.services.rules import Extraction
    source="Build a custom   approval workflow."
    result,_=merge(source,Extraction(),[{"title":"Approval workflow","field":"feature","category":"confirmed","quote":"custom approval workflow"}])
    assert result.findings[0].quote=="custom   approval workflow"
    row=result.findings[0]
    assert source[row.start:row.end]==row.quote
