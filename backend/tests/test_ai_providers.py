"""Provider routing, safe failures, and evidence validation without live API calls."""
import json
import httpx
import pytest
from app.config import settings
from app.services import ai
from app.services.extraction import analyze


@pytest.fixture
def adaption(monkeypatch):
    monkeypatch.setattr(settings, 'ai_provider', 'adaption')
    monkeypatch.setattr(settings, 'adaption_api_key', 'test-secret')
    monkeypatch.setattr(settings, 'adaption_fallback_model', '')
    monkeypatch.setattr(settings, 'ai_enabled', True)
    original_client = httpx.Client
    requests = []
    def connect(body, status=200):
        def handle(request):
            requests.append(request)
            return httpx.Response(status, json=body)
        monkeypatch.setattr(ai.httpx, 'Client', lambda **kwargs: original_client(
            transport=httpx.MockTransport(handle), **kwargs))
    return connect, requests


def test_adaption_payload_and_evidence_gate(adaption):
    connect, requests = adaption
    items = [
        {'title': 'Barcode scanning', 'field': 'feature', 'category': 'confirmed',
         'quote': 'barcode scanning'},
        {'title': 'Invented export', 'field': 'feature', 'category': 'confirmed',
         'quote': 'Export all data to Excel'},
    ]
    connect({'choices': [{'finish_reason': 'stop', 'message': {
        'content': json.dumps({'requirements': items})}}]})
    extraction, diag = analyze('Build an app with barcode scanning.')
    assert diag['ai_status'] == 'ok'
    assert diag['model'] == settings.adaption_model
    assert diag['ai_accepted'] == 1
    assert diag['ai_rejected_quote'] == 1
    assert any(f.title == 'Barcode scanning' for f in extraction.findings)
    payload = json.loads(requests[0].content)
    assert str(requests[0].url) == ai.ADAPTION_ENDPOINT
    assert requests[0].headers['authorization'] == 'Bearer test-secret'
    assert payload['store'] is False
    assert payload['response_format']['json_schema']['schema']['type'] == 'object'
    assert len(requests) == 1


def test_adaption_routes_only_reviews_to_configured_review_model(adaption, monkeypatch):
    connect, requests = adaption
    monkeypatch.setattr(settings, "adaption_model", "primary-model")
    monkeypatch.setattr(settings, "adaption_review_model", "review-model")
    connect({"choices": [{"finish_reason": "stop", "message": {
        "content": json.dumps({"requirements": [], "reviews": []}),
    }}]})

    _, diagnostic = analyze("Build a portfolio website.")
    ai.review_questions([{"id": "1", "text": "Who supplies the photos?"}], "Build a portfolio website.")

    assert diagnostic["model"] == "primary-model"
    assert [json.loads(request.content)["model"] for request in requests] == ["primary-model", "review-model"]


def test_truncated_primary_uses_backup_and_reports_actual_model(adaption, monkeypatch):
    _, _ = adaption
    monkeypatch.setattr(settings, "adaption_model", "primary-model")
    monkeypatch.setattr(settings, "adaption_fallback_model", "backup-model")
    original_client = httpx.Client
    models = []

    def respond(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "primary-model":
            return httpx.Response(200, json={"choices": [{"finish_reason": "length"}]})
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"requirements": []}),
        }}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kwargs: original_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    _, diagnostic = analyze("Build a portfolio website.")
    assert diagnostic["engine"] == "ai"
    assert diagnostic["model"] == "backup-model"
    assert "token limit" in diagnostic["primary_ai_detail"]
    assert models == ["primary-model", "backup-model"]
    assert ai.model_name() == "primary-model"


@pytest.mark.parametrize('status', [401, 402, 429, 500])
def test_errors_fall_back_without_leaking_key_and_with_bounded_transient_retry(adaption, status, monkeypatch):
    from app.services import provider_transport
    monkeypatch.setattr(provider_transport, 'sleep', lambda delay: None)
    connect, requests = adaption
    connect({'error': 'test-secret private upstream details'}, status)
    _, diag = analyze('Build a portfolio website.')
    assert diag['ai_status'] == 'failed'
    assert diag['engine'] == 'rules'
    assert str(status) in diag['ai_detail']
    assert 'test-secret' not in diag['ai_detail']
    assert len(requests) == (4 if status == 429 else 1)


def test_malformed_output_falls_back(adaption):
    connect, _ = adaption
    connect({'choices': [{'message': {'content': 'not json'}}]})
    _, diag = analyze('Build a portfolio website.')
    assert diag['ai_status'] == 'failed'


def test_missing_selected_key_does_not_use_other_account(monkeypatch):
    monkeypatch.setattr(settings, 'ai_provider', 'adaption')
    monkeypatch.setattr(settings, 'adaption_api_key', '')
    monkeypatch.setattr(settings, 'gemini_api_key', 'other-account')
    assert not ai.is_configured()
    _, diag = analyze('Build a portfolio website.')
    assert diag['ai_status'] == 'not_configured'


def test_gemini_routing_preserved(monkeypatch):
    monkeypatch.setattr(settings, 'ai_provider', 'gemini')
    monkeypatch.setattr(settings, 'gemini_api_key', 'test-key')
    monkeypatch.setattr(settings, 'ai_enabled', True)
    monkeypatch.setattr(ai, '_extract_gemini', lambda text: [{'quote': text}])
    assert ai.extract_requirements('hello') == [{'quote': 'hello'}]


def test_timeout_falls_back_once_without_leaking_credentials(adaption, monkeypatch):
    original_client=httpx.Client
    requests=[]
    def timeout(request):
        requests.append(request)
        raise httpx.ReadTimeout('test-secret upstream private details')
    monkeypatch.setattr(ai.httpx,'Client',lambda **kw: original_client(transport=httpx.MockTransport(timeout),**kw))
    _,diag=analyze('Build a website with a contact form.')
    assert diag['engine']=='rules' and diag['ai_status']=='failed'
    assert 'ReadTimeout' in diag['ai_detail'] and 'test-secret' not in diag['ai_detail']
    assert len(requests)==1


def test_gemma_fallback_is_logged_and_reported_for_extraction_and_review(adaption, monkeypatch, caplog):
    _, _ = adaption
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "gemma-4-26b-a4b-it")
    original_client = httpx.Client
    models = []

    def respond(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "glm-5.3-flash":
            raise httpx.ReadTimeout("slow primary")
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps({"requirements": [], "reviews": []}),
        }}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kwargs: original_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    with caplog.at_level("WARNING"):
        _, diagnostic = analyze("Build a portfolio website.")
        with ai.track_ai_telemetry() as q_telemetry:
            ai.review_questions([{"id": "1", "text": "Who supplies photos?"}], "Build a portfolio website.")

    assert diagnostic["model"] == "gemma-4-26b-a4b-it"
    assert diagnostic["stage_models"] == {"extraction": "gemma-4-26b-a4b-it"}
    assert len(diagnostic["fallback_events"]) == 1
    assert q_telemetry["stage_models"] == {"question_review": "gemma-4-26b-a4b-it"}
    assert len(q_telemetry["fallback_events"]) == 1
    assert models == ["glm-5.3-flash", "gemma-4-26b-a4b-it", "glm-5.3-flash", "gemma-4-26b-a4b-it"]
    assert "AI fallback triggered" in caplog.text


def test_document_generation_and_sharing_audit_use_separate_models(adaption, monkeypatch):
    connect, requests = adaption
    monkeypatch.setattr(settings, "adaption_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_review_model", "")
    monkeypatch.setattr(settings, "adaption_sharing_review_model", "deepseek-v4.1-flash-1017")
    connect({"choices": [{"finish_reason": "stop", "message": {"content": '{"approved":true}'}}]})

    ai._call_provider("Write a brief", "Sample evidence", "project_brief_document", {})
    assert ai.review_for_sharing("brief", "Saved brief", {})["approved"]
    assert [json.loads(request.content)["model"] for request in requests] == [
        "glm-5.3-flash", "deepseek-v4.1-flash-1017",
    ]


def test_sharing_audit_falls_back_to_dedicated_backup_and_records_both_attempts(adaption, monkeypatch):
    from app.services.runtime_metrics import trace

    _, requests = adaption
    monkeypatch.setattr(settings, "adaption_sharing_review_model", "")
    monkeypatch.setattr(settings, "adaption_sharing_review_fallback_model", "deepseek-v4.1-flash-1017")
    monkeypatch.setattr(settings, "adaption_review_model", "glm-5.3-flash")
    monkeypatch.setattr(settings, "adaption_fallback_model", "gemma-4-26b-a4b-it")
    original_client = httpx.Client

    def respond(request):
        requests.append(request)
        if json.loads(request.content)["model"] == "glm-5.3-flash":
            raise httpx.ReadTimeout("Simulated provider timeout")
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"approved":true}'}}]})

    monkeypatch.setattr(ai.httpx, "Client", lambda **kwargs: original_client(
        transport=httpx.MockTransport(respond), **kwargs))
    metrics = {"provider_stages": []}
    token = trace.set(metrics)
    try:
        with ai.track_ai_telemetry() as telemetry:
            assert ai.review_for_sharing("brief", "Saved brief", {})["approved"]
    finally:
        trace.reset(token)

    assert telemetry["stage_models"] == {"sharing_review": "deepseek-v4.1-flash-1017"}
    assert [entry["model"] for entry in metrics["provider_stages"]] == ["glm-5.3-flash", "deepseek-v4.1-flash-1017"]
    assert [entry["outcome"] for entry in metrics["provider_stages"]] == ["AIUnavailable", "completed"]
    assert len(requests) == 2
