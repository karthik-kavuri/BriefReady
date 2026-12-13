import json
from app.agents.base import AgentContext, AgentIntent


def test_reply_context_preserves_late_evidence_and_pending_approvals():
    original = 'Build the project. ' * 150 + 'The event date differs from the delivery deadline.'
    context = AgentContext(project_id='p', session_id='s', intent=AgentIntent.PROCESS_REPLY,
        original_request=original,
        previous_responses=[{'id': 'r', 'text': 'Collect registrations without creating accounts.'}],
        clarification_history=[{'id': 'q', 'text': 'Which languages at launch?', 'status': 'open'}],
        scope_changes=[{'id': 'c', 'decision': 'pending', 'feature_name': 'Downloadable brochure'}])
    data = json.loads(context.to_prompt_context())
    assert data['original_brief'] == original
    assert data['prior_responses'][0]['id'] == 'r'
    assert data['open_questions'][0]['question_id'] == 'q'
    assert data['scope_decisions'][0]['decision'] == 'pending'


def test_nonlanguage_deferral_retires_previous_unclear_requirement(client, monkeypatch):
    from app.services import ai, brief_document
    monkeypatch.setattr(brief_document, 'generate', lambda *args, **kwargs: (_ for _ in ()).throw(ValueError('Document generation outside this test')))
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai, 'review_questions', lambda *args, **kwargs: {'reviews': []})
    monkeypatch.setattr(ai, 'review_unclear_requirements', lambda *args, **kwargs: [])
    monkeypatch.setattr(ai, 'extract_requirements', lambda text, **kwargs: [
        {'title': 'Live chat', 'field': 'feature', 'category': 'unclear',
         'quote': 'Live chat might be useful.', 'intent': 'conditional'},
    ] if 'might' in text else [
        {'title': 'Live chat', 'field': 'feature', 'category': 'unclear',
         'quote': 'Live chat belongs in phase 2.', 'intent': 'defer', 'phase': 'phase 2'},
    ])
    created = client.post('/api/projects', json={'request_text': 'Build a website. Live chat might be useful.'})
    assert created.status_code == 201
    project = created.json()
    updated = client.post(f"/api/projects/{project['id']}/responses", json={'text': 'Live chat belongs in phase 2.'})
    assert updated.status_code == 201
    current = updated.json()['project']
    active = [r for r in current['requirements'] if r['status'] == 'active' and r['title'] == 'Live chat']
    assert len(active) == 1 and active[0]['quote'] == 'Live chat belongs in phase 2.'
    assert not any('chat' in row['name'].lower() for row in current['pricing'] if row['included'])
