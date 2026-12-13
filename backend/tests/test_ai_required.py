import pytest
from app.config import settings
from app.services import ai
from app.agents.intake_pipeline import intake_pipeline
from app.agents.response_pipeline import response_pipeline


def test_required_ai_never_uses_rules_when_unconfigured(client, monkeypatch):
    monkeypatch.setattr(settings, 'ai_required', True)
    monkeypatch.setattr(ai, 'is_configured', lambda: False)
    result = client.post('/api/projects', json={'request_text': 'Build a website with a contact form.'})
    assert result.status_code == 503
    assert result.json()['detail'] == 'AI could not complete this request. Please try again shortly.'


def test_required_intake_outage_does_not_accept_rules_result(monkeypatch):
    from app.agents import intake_pipeline as module
    monkeypatch.setattr(settings, 'ai_required', True)
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(module, 'classify_request', lambda _: (_ for _ in ()).throw(ai.AIUnavailable('private provider error')))
    with pytest.raises(ai.AIUnavailable):
        intake_pipeline.run('Build a website.')


def test_required_reply_outage_never_becomes_rules_answers(monkeypatch):
    monkeypatch.setattr(settings, 'ai_required', True)
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'review_questions', lambda *args, **kwargs: (_ for _ in ()).throw(ai.AIUnavailable('private provider error')))
    with pytest.raises(ai.AIUnavailable):
        response_pipeline.decide([{'id': 'q', 'text': 'Which payment method?'}], 'Use cash on delivery.')
