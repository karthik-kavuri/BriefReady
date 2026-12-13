import pytest

from app.services import ai, brief_document


def payload():
    return {'facts': {'features': [{'title': 'Website'}]},
            'requirements': [{'id': 'r1', 'category': 'confirmed'}],
            'changed_fact_keys': ['features']}


def document():
    return {'title': 'Client website', 'summary': '', 'sections': [
        {'key': 'scope', 'heading': 'Confirmed scope', 'paragraphs': ['Build the website.'],
         'bullets': [], 'status': 'confirmed', 'requirement_ids': ['r1'], 'evidence_refs': ['features']},
    ]}


def test_validated_document_renders_into_existing_editor_format(monkeypatch):
    monkeypatch.setattr(ai, '_call_provider', lambda *args, **kwargs: document())
    monkeypatch.setattr(ai, 'review_for_sharing', lambda *args: {'approved': True})
    generated = brief_document.generate(payload())
    rich, text = brief_document.render(generated)
    assert rich['type'] == 'doc'
    assert rich['content'][1]['attrs']['level'] == 2
    assert 'Build the website.' in text and 'r1' not in text


def test_excluded_evidence_cannot_support_confirmed_scope(monkeypatch):
    monkeypatch.setattr(ai, '_call_provider', lambda *args, **kwargs: document())
    inputs = payload()
    inputs['requirements'][0]['category'] = 'excluded'
    with pytest.raises(ValueError, match='excluded'):
        brief_document.generate(inputs)


def test_missing_confirmed_information_rejected(monkeypatch):
    monkeypatch.setattr(ai, '_call_provider', lambda *args, **kwargs: document())
    inputs = payload()
    inputs['requirements'].append({'id': 'r2', 'category': 'confirmed'})
    with pytest.raises(ValueError, match='omits'):
        brief_document.generate(inputs)


def test_semantic_quality_rejection_prevents_publication(monkeypatch):
    calls = []
    monkeypatch.setattr(ai, '_call_provider', lambda *args, **kwargs: calls.append(1) or document())
    monkeypatch.setattr(ai, 'review_for_sharing', lambda *args: {'approved': False})
    with pytest.raises(ValueError, match='quality'):
        brief_document.generate(payload())
    assert len(calls) == 2
