import pytest
import json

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


def test_brief_explains_reviewed_ambiguity_until_it_is_resolved(monkeypatch):
    monkeypatch.setattr(ai, '_call_provider', lambda *args, **kwargs: document())
    monkeypatch.setattr(ai, 'review_for_sharing', lambda *args: {'approved': True})
    inputs = payload()
    reason = 'The client asked for a modern design without specifying a visual style or references.'
    inputs['facts']['open_requirements'] = [
        {'title': 'Visual style', 'category': 'unclear', 'origin': 'ai_reviewed', 'explanation': reason},
        {'title': 'Unreviewed finding', 'category': 'unclear', 'origin': 'llm', 'explanation': 'Unverified.'},
    ]

    generated = brief_document.generate(inputs)
    _, text = brief_document.render(generated)
    assert f'- Visual style — {reason}' in text
    assert 'Unreviewed finding' not in text

    inputs['existing_document'] = generated
    inputs['facts']['open_requirements'] = []
    inputs['changed_fact_keys'] = ['open_requirements']
    _, updated_text = brief_document.render(brief_document.generate(inputs))
    assert 'Unclear requirements' not in updated_text
    assert 'Build the website.' in updated_text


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


def test_document_reference_retry_supplies_the_allowed_fact_keys(monkeypatch):
    calls = []
    def provider(system, raw, *args, **kwargs):
        data = json.loads(raw)
        calls.append(data)
        assert data['allowed_evidence_refs'] == ['features']
        result = document()
        if len(calls) == 1:
            result['sections'][0]['evidence_refs'] = ['requirements.r1']
        else:
            assert 'features' in data['correction_feedback']
        return result
    monkeypatch.setattr(ai, '_call_provider', provider)
    monkeypatch.setattr(ai, 'review_for_sharing', lambda *args: {'approved': True})
    assert brief_document.generate(payload())['sections'][0]['evidence_refs'] == ['features']
    assert len(calls) == 2


def test_stable_requirement_aliases_round_trip_without_relaxing_coverage(monkeypatch):
    calls=[]
    def provider(system,raw,*args,**kwargs):
        data=json.loads(raw);calls.append(data)
        assert data['requirements'][0]['id']=='REQ-01'
        assert data['required_requirement_ids']==['REQ-01']
        result=document()
        result['sections'][0]['requirement_ids']=[] if len(calls)==1 else ['REQ-01']
        if len(calls)>1: assert 'REQ-01' in data['correction_feedback']
        return result
    monkeypatch.setattr(ai,'_call_provider',provider)
    monkeypatch.setattr(ai,'review_for_sharing',lambda *args:{'approved':True})
    result=brief_document.generate(payload())
    assert result['sections'][0]['requirement_ids']==['r1']
    assert len(calls)==2


def test_provider_schema_constrains_reference_namespaces_and_server_still_rejects_invalid_refs(monkeypatch):
    seen=[]
    def provider(system,raw,name,schema,**kwargs):
        refs=schema['$defs']['DocumentSection']['properties']
        assert refs['evidence_refs']['items']['enum']==['features']
        assert refs['requirement_ids']['items']['enum']==['REQ-01']
        seen.append(1)
        result=document();result['sections'][0]['evidence_refs']=['invented-key']
        return result
    monkeypatch.setattr(ai,'_call_provider',provider)
    with pytest.raises(ValueError,match='valid evidence references'):
        brief_document.generate(payload())
    assert len(seen)==2


def test_incomplete_incremental_update_retries_as_full_document(monkeypatch):
    calls = []

    def provider(system, raw, *args, **kwargs):
        supplied = json.loads(raw)
        calls.append(supplied)
        result = document()
        result["sections"][0]["requirement_ids"] = ["REQ-02"] if len(calls) == 1 else ["REQ-01", "REQ-02"]
        return result

    monkeypatch.setattr(ai, "_call_provider", provider)
    monkeypatch.setattr(ai, "review_for_sharing", lambda *args: {"approved": True})
    data = payload()
    data["facts"]["budget"] = "INR 10,000"
    data["requirements"].append({"id": "r2", "category": "confirmed"})
    data["existing_document"] = document()
    assert brief_document.generate(data)["sections"][0]["requirement_ids"] == ["r1", "r2"]
    assert len(calls) == 2
    assert calls[0]["existing_document"]["sections"]
    assert not calls[1]["existing_document"]["sections"]
    assert calls[1]["instruction"].startswith("Return a complete replacement brief")
