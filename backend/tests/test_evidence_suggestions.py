"""Suggestion boundaries and persistence; these provider fixtures are mocks."""
import json
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.main import app
from conftest import ensure_account
from app.models import Project, Requirement, RequestSnapshot, ClientResponse, Question, ScopeChange
from app.collaboration_models import ProjectMessage, ProjectActivity, ActivityComment
from app.services import ai, collaboration, suggestion_context
from app.suggestion_models import ProjectSuggestion


def setup(client, monkeypatch):
    monkeypatch.setattr(settings, 'collaboration_key', Fernet.generate_key().decode())
    response = client.post('/api/projects', json={'name': 'Evidence suggestion test'})
    assert response.status_code == 201, response.text
    pid = response.json()['id']
    client.post(f'/api/collaboration/owner/{pid}/group', json={'name': 'Team'})
    with SessionLocal() as db:
        db.add(RequestSnapshot(project_id=pid, seq=1, text='Build a clothing catalogue. No online payments.'))
        db.add_all([
            Requirement(project_id=pid, title='Clothing catalogue', field='feature', category='confirmed', quote='Build a clothing catalogue.'),
            Requirement(project_id=pid, title='Online payments', field='feature', category='excluded', quote='No online payments.'),
            Requirement(project_id=pid, title='Delivery deadline', field='deadline', category='unclear', quote=''),
        ]); db.commit()
    return pid


def viewer(client, pid, permissions):
    result = client.post(f'/api/projects/{pid}/members', json={'name': 'Client', 'password': 'suggestion-test-password',
                                                             'permissions': permissions}).json()
    browser = TestClient(app)
    ensure_account(browser, "client")
    cid = browser.post('/api/client/projects', json=result['credentials']).json()['id']
    return browser, cid, result['member']['id']


def answer_provider(captured=None):
    def provider(prompt, raw, name, schema, **kwargs):
        payload = json.loads(raw)
        if captured is not None: captured.append((name, payload))
        assert name in {'answer_suggestions', 'answer_suggestion_review'}
        return {'items': [{'question_id': q['question_id'], 'why': 'This identifies who prepares the catalogue copy.',
            'choices': [{'text': 'Our team will supply the descriptions.', 'tradeoff': 'Prepare them before content entry.',
                         'classification': 'confirmation'},
                        {'text': 'Please review copywriting as separate work.', 'tradeoff': 'Requires scope approval.',
                         'classification': 'scope_expansion'}]} for q in payload['questions']]}
    return provider


def workspace_provider(kind='question', classification='confirmation', captured=None):
    def provider(prompt, raw, name, schema, **kwargs):
        payload = json.loads(raw)
        if captured is not None: captured.append((name, payload))
        assert name in {'workspace_suggestions', 'workspace_suggestions_review'}
        source_id, source = next(iter(payload['context']['evidence'].items()))
        return {'items': [{'surface': 'requirements' if kind == 'question' else 'scope',
            'purpose': 'missing_decision' if kind == 'question' else 'scope_modification',
            'title': 'Copy ownership' if kind == 'question' else 'Optional reporting',
            'draft': 'Who will write the catalogue descriptions?' if kind == 'question' else 'Review reporting as a separate future addition.',
            'why': 'The catalogue needs content before launch.', 'classification': classification,
            'target_id': '', 'action': kind, 'feature_name': 'Reporting', 'scope_change': 'add',
            'evidence': [{'evidence_id': source_id, 'quote': source['text']}]}]}
    return provider


def test_full_owner_context_and_authoritative_revision_include_discussions_and_history(client, monkeypatch):
    pid = setup(client, monkeypatch)
    client.post(f'/api/projects/{pid}/questions', json={'text': 'Who writes descriptions?', 'field': 'content_ownership'})
    client.patch(f'/api/projects/{pid}/brief', json={'sections': {'rich_document_text': 'Current manually edited brief'}})
    with SessionLocal() as db:
        db.add(ClientResponse(project_id=pid, seq=1, text='Our team prepares the photos.'))
        activity = ProjectActivity(project_id=pid, actor_id='client', actor_name='Client', actor_role='Client', kind='discussion', description='Discuss content ownership.')
        db.add(activity); db.flush()
        db.add(ActivityComment(activity_id=activity.id, actor_id='client', actor_name='Client', actor_role='Client', body='Descriptions need review.'))
        db.add(ProjectMessage(project_id=pid, actor_id='client', actor_name='Client', actor_role='Client', request_id='context-message-unique', body='Keep checkout out of phase one.'))
        db.commit()
        p = db.get(Project, pid); context = suggestion_context.build(db, p, collaboration.owner_actor(p, db))
        data = context['data']
        assert data['original_request'].startswith('Build a clothing')
        assert {r['category'] for r in data['requirements']} == {'confirmed', 'excluded', 'unclear'}
        assert data['questions'] and data['replies'] and data['group_discussions'] and data['comments']
        assert data['brief']['text'] and data['plan'] is not None and data['history']
        first = context['revision']
        db.get(Project, pid).client_budget_paise = 3500000; db.commit()
        assert suggestion_context.build(db, p, collaboration.owner_actor(p, db))['revision'] != first


def test_client_generation_receives_all_questions_but_no_private_sources(client, monkeypatch):
    pid = setup(client, monkeypatch)
    private = client.post(f'/api/projects/{pid}/questions', json={'text': 'PRIVATE INTERNAL RISK'}).json()
    shared = client.post(f'/api/projects/{pid}/questions', json={'text': 'Who writes the catalogue copy?'}).json()
    client.post(f'/api/projects/{pid}/questions/share', json={'question_ids': [shared['id']], 'shared': True})
    with SessionLocal() as db:
        p = db.get(Project, pid); p.client_budget_paise = 98765400
        p.snapshots[0].text += ' PRIVATE ORIGINAL BUDGET.'
        db.add(ProjectMessage(project_id=pid, actor_id='owner', actor_name='Owner', actor_role='Owner',
                              request_id='private-message-unique', body='PRIVATE FINANCIAL DISCUSSION', visibility='budget'))
        db.commit()
    browser, cid, _ = viewer(client, pid, ['answer'])
    calls = []; monkeypatch.setattr(ai, '_call_provider', answer_provider(calls))
    result = browser.get(f'/api/collaboration/client/{cid}/suggestions')
    assert result.status_code == 200, result.text
    assert {row['question_id'] for row in result.json()['items']} == {shared['id']}
    for _, payload in calls:
        raw = json.dumps(payload)
        assert 'Who writes the catalogue copy?' in raw
        assert 'PRIVATE INTERNAL RISK' not in raw
        assert 'PRIVATE FINANCIAL DISCUSSION' not in raw and '98765400' not in raw
        assert payload['context']['requirements'] == [] and payload['context']['original_request'] is None
    assert browser.get(f'/api/collaboration/client/{cid}/suggestions?question_id={private["id"]}').status_code == 404
    browser.close()


def test_every_question_is_batched_and_reviewed_without_twenty_question_truncation(client, monkeypatch):
    pid = setup(client, monkeypatch)
    ids = [client.post(f'/api/projects/{pid}/questions', json={'text': f'Who supplies catalogue section {i}?'}).json()['id'] for i in range(23)]
    calls = []; monkeypatch.setattr(ai, '_call_provider', answer_provider(calls))
    result = client.get(f'/api/collaboration/owner/{pid}/suggestions')
    assert result.status_code == 200, result.text
    assert {row['question_id'] for row in result.json()['items']} == set(ids)
    assert len(calls) == 6 and sum(name == 'answer_suggestion_review' for name, _ in calls) == 3
    assert all(row['reviewed'] and len(row['options']) == 2 for row in result.json()['items'])


def test_source_changes_replace_drafts_but_preserve_old_provenance(client, monkeypatch):
    pid = setup(client, monkeypatch)
    q = client.post(f'/api/projects/{pid}/questions', json={'text': 'Who writes descriptions?'}).json()
    monkeypatch.setattr(ai, '_call_provider', answer_provider())
    first = client.get(f'/api/collaboration/owner/{pid}/suggestions').json()
    with SessionLocal() as db:
        db.get(Project, pid).client_budget_paise = 3500000; db.commit()
    second = client.get(f'/api/collaboration/owner/{pid}/suggestions').json()
    assert first['revision'] != second['revision']
    stale_id = first['items'][0]['options'][0]['id']
    assert client.post(f'/api/projects/{pid}/suggestions/{stale_id}/actions', json={'action':'use'}).status_code == 409
    with SessionLocal() as db:
        assert db.get(ProjectSuggestion, stale_id).revision == first['revision']
        assert db.get(Question, q['id']).answer == ''


def test_scope_expansion_is_only_a_pending_proposal_and_retries_do_not_duplicate(client, monkeypatch):
    pid = setup(client, monkeypatch)
    monkeypatch.setattr(ai, '_call_provider', workspace_provider('scope', 'scope_expansion'))
    data = client.get(f'/api/projects/{pid}/suggestions?surface=scope').json()
    item = data['items'][0]; base = f'/api/projects/{pid}/suggestions/{item["id"]}/actions'
    first = client.post(base, json={'action':'scope'}); assert first.status_code == 200, first.text
    second = client.post(base, json={'action':'scope'}); assert second.json()['entity_id'] == first.json()['entity_id']
    with SessionLocal() as db:
        changes = db.scalars(select(ScopeChange).where(ScopeChange.project_id == pid)).all()
        assert len(changes) == 1 and changes[0].decision == 'pending' and not changes[0].applied
        assert not db.get(Project, pid).pricing


def test_question_draft_is_editable_private_and_idempotent(client, monkeypatch):
    pid = setup(client, monkeypatch); monkeypatch.setattr(ai, '_call_provider', workspace_provider())
    response = client.get(f'/api/projects/{pid}/suggestions?surface=requirements')
    assert response.status_code == 200, response.text
    item = response.json()['items'][0]; endpoint = f'/api/projects/{pid}/suggestions/{item["id"]}/actions'
    result = client.post(endpoint, json={'action':'question','text':'Will your team write product descriptions?'}).json()
    assert client.post(endpoint, json={'action':'question'}).json()['entity_id'] == result['entity_id']
    with SessionLocal() as db:
        row = db.get(Question, result['entity_id'])
        assert row.text == 'Will your team write product descriptions?' and not row.shared


def test_invalid_source_quote_fails_without_mutating_project(client, monkeypatch):
    pid = setup(client, monkeypatch)
    baseline = workspace_provider()
    def invalid(*args, **kwargs):
        result = baseline(*args, **kwargs); result['items'][0]['evidence'][0]['quote'] = 'Invented client commitment'
        return result
    monkeypatch.setattr(ai, '_call_provider', invalid)
    assert client.get(f'/api/projects/{pid}/suggestions?surface=requirements').status_code == 503
    with SessionLocal() as db:
        assert not db.scalars(select(ProjectSuggestion).where(ProjectSuggestion.project_id == pid)).all()


def test_newer_state_during_review_cannot_publish_old_suggestions(client, monkeypatch):
    pid = setup(client, monkeypatch); original = workspace_provider()
    def changing(prompt, payload, name, schema, **kwargs):
        if name.endswith('_review'):
            with SessionLocal() as other:
                requirement = other.scalar(select(Requirement).where(
                    Requirement.project_id == pid, Requirement.title == "Clothing catalogue"))
                requirement.value = "Use the updated catalogue details."; other.commit()
        return original(prompt, payload, name, schema, **kwargs)
    monkeypatch.setattr(ai, '_call_provider', changing)
    assert client.get(f'/api/projects/{pid}/suggestions?surface=requirements').status_code == 409


def test_suggestions_cannot_cross_memberships_or_owner_boundary(client, monkeypatch):
    pid = setup(client, monkeypatch)
    q = client.post(f'/api/projects/{pid}/questions', json={'text':'Who supplies the text?'}).json()
    client.post(f'/api/projects/{pid}/questions/share', json={'question_ids':[q['id']],'shared':True})
    a, aid, _ = viewer(client,pid,['answer']); b, bid, _ = viewer(client,pid,['answer'])
    monkeypatch.setattr(ai, '_call_provider', answer_provider())
    item = a.get(f'/api/collaboration/client/{aid}/suggestions').json()['items'][0]['options'][0]
    assert b.post(f'/api/collaboration/client/{bid}/suggestion-items/{item["id"]}/actions',json={'action':'use'}).status_code == 404
    assert a.get(f'/api/projects/{pid}/suggestions').status_code == 403
    a.close(); b.close()


def test_reversal_changes_invalidate_old_generation_and_include_exact_impact(client, monkeypatch):
    pid = setup(client, monkeypatch)
    base = f'/api/projects/{pid}'
    client.put(base + '/budget', json={'budget_inr': '40000'})
    rows = client.get(base + '/history').json()
    revision = next(row for row in rows if 'costs' in row['sections'])
    captured = []
    monkeypatch.setattr(ai, '_call_provider', workspace_provider(captured=captured))
    before = client.get(base + '/suggestions/context').json()['revision']
    result = client.get(base + f'/suggestions?surface=reversal&target_id={revision["id"]}&operation=revert')
    assert result.status_code == 200, result.text
    assert all(row['focus']['operation'] == 'revert' and 'impact' in row['focus'] for _, row in captured)
    preview = client.get(base + f'/history/{revision["id"]}/preview').json()
    response = client.post(base + f'/history/{revision["id"]}', json={
        'operation':'revert','reason':'Withdraw the budget decision','confirmed':True,
        'current_revision':preview['current_revision']})
    assert response.status_code == 200, response.text
    after = client.get(base + '/suggestions/context').json()['revision']
    assert before != after
    with SessionLocal() as db:
        p = db.get(Project,pid)
        context = suggestion_context.build(db,p,collaboration.owner_actor(p,db))['data']
        assert any(row['operation'] == 'revert' for row in context['history'])
        assert p.client_budget_paise is None


def test_focused_review_repairs_bad_citation_before_any_draft_is_stored(client, monkeypatch):
    pid = setup(client, monkeypatch)
    calls = []
    original = workspace_provider()
    def provider(prompt, raw, name, schema, **kwargs):
        payload = json.loads(raw); calls.append(name)
        output = original(prompt,raw,name,schema,**kwargs)
        if 'validation_feedback' not in payload:
            output['items'][0]['evidence'][0]['quote'] = 'Invented evidence'
        return output
    monkeypatch.setattr(ai,'_call_provider',provider)
    result = client.get(f'/api/projects/{pid}/suggestions?surface=requirements')
    assert result.status_code == 200, result.text
    assert calls == ['workspace_suggestions','workspace_suggestions_review','workspace_suggestions_review']
    assert len(result.json()['items']) == 1


def test_permission_revocation_during_review_does_not_return_client_suggestions(client, monkeypatch):
    from app.collaboration_models import ProjectMember
    pid = setup(client,monkeypatch)
    q = client.post(f'/api/projects/{pid}/questions',json={'text':'Who provides descriptions?'}).json()
    client.post(f'/api/projects/{pid}/questions/share',json={'question_ids':[q['id']],'shared':True})
    browser,cid,mid = viewer(client,pid,['answer'])
    original = answer_provider()
    def provider(prompt,raw,name,schema,**kwargs):
        result = original(prompt,raw,name,schema,**kwargs)
        if name == 'answer_suggestion_review':
            with SessionLocal() as db:
                member = db.get(ProjectMember,mid); member.permissions = []; db.commit()
        return result
    monkeypatch.setattr(ai, 'is_configured', lambda: True)
    monkeypatch.setattr(ai,'_call_provider',provider)
    result = browser.get(f'/api/collaboration/client/{cid}/suggestions')
    assert result.status_code in {403,409}
    with SessionLocal() as db:
        assert not db.scalars(select(ProjectSuggestion).where(ProjectSuggestion.project_id==pid)).all()


def test_disabled_ai_provides_evidence_bound_client_drafts_without_changing_answers(client,monkeypatch):
    pid=setup(client,monkeypatch)
    q=client.post(f'/api/projects/{pid}/questions',json={'text':'Who supplies descriptions?'}).json()
    client.post(f'/api/projects/{pid}/questions/share',json={'question_ids':[q['id']],'shared':True})
    monkeypatch.setattr(settings,'ai_enabled',False)
    for endpoint in [f'/api/collaboration/owner/{pid}/suggestions',f'/api/projects/{pid}/suggestions?surface=requirements']:
        assert client.get(endpoint).status_code==503
    browser,cid,_=viewer(client,pid,['answer'])
    result=browser.get(f'/api/collaboration/client/{cid}/suggestions')
    assert result.status_code==200,result.text
    draft=result.json()['items'][0]
    assert draft['question_id']==q['id']
    assert "does not confirm this yet" in draft['alternatives'][0]
    assert draft['options'][0]['classification']=='confirmation'
    assert draft['options'][0]['evidence'][0]['quote']==q['text']
    with SessionLocal() as db:
        assert db.get(Question,q['id']).status=='open'
        assert db.scalars(select(ProjectSuggestion).where(
            ProjectSuggestion.project_id==pid,ProjectSuggestion.surface=='answers')).all()
        assert not db.scalars(select(ClientResponse).where(ClientResponse.project_id==pid)).all()
        assert not db.scalars(select(ProjectActivity).where(
            ProjectActivity.project_id==pid,ProjectActivity.kind=='suggestion_reviewed')).all()


def test_client_cannot_ignore_automatically_provided_answer_suggestions(client,monkeypatch):
    pid=setup(client,monkeypatch)
    question=client.post(f'/api/projects/{pid}/questions',json={'text':'Who supplies descriptions?'}).json()
    client.post(f'/api/projects/{pid}/questions/share',json={'question_ids':[question['id']],'shared':True})
    browser,cid,_=viewer(client,pid,['answer'])
    monkeypatch.setattr(ai,'_call_provider',answer_provider())
    endpoint=f'/api/collaboration/client/{cid}/suggestions'
    suggestions=browser.get(endpoint)
    assert suggestions.status_code==200,suggestions.text
    option=suggestions.json()['items'][0]['options'][0]
    assert browser.post(
        f'/api/collaboration/client/{cid}/suggestion-items/{option["id"]}/actions',
        json={'action':'ignore'}).status_code==403
    assert browser.get(endpoint).json()['items'][0]['options']
    with SessionLocal() as db:
        assert db.get(Question,question['id']).status=='open'


def test_suggestion_drafts_preserve_approved_document_and_manual_prices(client,monkeypatch):
    from app.models import BriefVersion,PricingFeature
    pid=setup(client,monkeypatch)
    with SessionLocal() as db:
        db.add(BriefVersion(project_id=pid,version_no=1,status='approved',content='{"title":"Approved scope remains"}'))
        db.add(PricingFeature(project_id=pid,name='Catalogue',price_paise=1234567,origin='manual',included=True))
        db.commit()
    monkeypatch.setattr(ai,'_call_provider',workspace_provider('scope','scope_expansion'))
    result=client.get(f'/api/projects/{pid}/suggestions?surface=scope')
    assert result.status_code==200,result.text
    identifier=result.json()['items'][0]['id']
    assert client.post(f'/api/projects/{pid}/suggestions/{identifier}/actions',json={'action':'scope'}).status_code==200
    with SessionLocal() as db:
        p=db.get(Project,pid)
        assert p.briefs[0].status=='approved' and p.briefs[0].sections['title']=='Approved scope remains'
        assert p.pricing[0].price_paise==1234567 and p.pricing[0].origin=='manual'


def test_answer_citation_failure_gets_one_focused_ai_repair(client,monkeypatch):
    pid=setup(client,monkeypatch)
    client.post(f'/api/projects/{pid}/questions',json={'text':'Who supplies descriptions?'})
    original=answer_provider();calls=[]
    def provider(prompt,raw,name,schema,**kwargs):
        payload=json.loads(raw);calls.append(name)
        output=original(prompt,raw,name,schema,**kwargs)
        for item in output['items']:
            for choice in item['choices']:
                source=next(iter(payload['context']['evidence']))
                choice['evidence']=[{'evidence_id':source,'quote':payload['context']['evidence'][source]['text'] if 'validation_feedback' in payload else 'A quote absent from all project sources'}]
        return output
    monkeypatch.setattr(ai,'_call_provider',provider)
    result=client.get(f'/api/collaboration/owner/{pid}/suggestions')
    assert result.status_code==200,result.text
    assert calls==['answer_suggestions','answer_suggestion_review','answer_suggestion_review']


def test_task_recommendations_require_confirmed_sources_and_acyclic_dependencies():
    from app.services.suggestions import _validate_item
    from app.agents.suggestion_contracts import WorkspaceSuggestion
    context={'evidence':{'E1':{'entity_id':'task-a','text':'Catalogue','label':'Catalogue','kind':'task','authority':'implementation'}},
        'requirements':[],'conflicts':[],'questions':[], 'plan':{'source_labels':{'req-1':'Catalogue'},
            'phases':[{'id':'phase-1'}],'deliverables':[{'id':'deliverable-1'}],
            'tasks':[{'id':'task-a','dependencies':[]},{'id':'task-b','dependencies':['task-a']}]}}
    data={'surface':'planner','purpose':'dependency_resolution','title':'Catalogue dependencies','draft':'Review the build order.',
        'why':'Avoid blocking catalogue delivery.','classification':'technical','target_id':'task-a','action':'task',
        'evidence':[{'evidence_id':'E1','quote':'Catalogue'}],
        'task':{'title':'Build catalogue','phase_id':'phase-1','deliverable_id':'deliverable-1','source_ids':['req-1'],
                'dependencies':['task-b'],'acceptance_criteria':['Catalogue is usable.']}}
    with pytest.raises(ai.AIUnavailable,match='dependency cycle'):
        _validate_item(WorkspaceSuggestion.model_validate(data),context)
    data['task']['dependencies']=[];data['task']['source_ids']=['excluded-requirement']
    with pytest.raises(ai.AIUnavailable,match='confirmed implementation evidence'):
        _validate_item(WorkspaceSuggestion.model_validate(data),context)
    data['task']['source_ids']=['req-1']
    assert _validate_item(WorkspaceSuggestion.model_validate(data),context)['task']['source_ids']==['req-1']


def test_one_rejected_card_cannot_hide_other_valid_workspace_suggestions(client,monkeypatch):
    from app.collaboration_models import CollaborationAIResult
    pid=setup(client,monkeypatch);original=workspace_provider()
    def provider(prompt,raw,name,schema,**kwargs):
        output=original(prompt,raw,name,schema,**kwargs)
        rejected={**output['items'][0], 'title':'Unsupported recommendation',
                  'evidence':[{'evidence_id':'E0001','quote':'This quote never appeared'}]}
        output['items'].append(rejected)
        return output
    monkeypatch.setattr(ai,'_call_provider',provider)
    result=client.get(f'/api/projects/{pid}/suggestions?surface=requirements')
    assert result.status_code==200,result.text
    assert [row['title'] for row in result.json()['items']]==['Copy ownership']
    with SessionLocal() as db:
        receipt=db.scalar(select(CollaborationAIResult).where(CollaborationAIResult.project_id==pid,
            CollaborationAIResult.task=='suggestion_validation'))
        assert receipt.result['accepted_count']==1 and len(receipt.result['rejected'])==1
        assert 'rejected' not in result.json()


def test_ignored_answers_stay_hidden_without_erasing_the_question(client,monkeypatch):
    pid=setup(client,monkeypatch)
    q=client.post(f'/api/projects/{pid}/questions',json={'text':'Who writes descriptions?'}).json()
    monkeypatch.setattr(ai,'_call_provider',answer_provider())
    endpoint=f'/api/collaboration/owner/{pid}/suggestions'
    first=client.get(endpoint).json()
    for item in first['items'][0]['options']:
        assert client.post(f'/api/projects/{pid}/suggestions/{item["id"]}/actions',json={'action':'ignore'}).status_code==200
    second=client.get(endpoint).json()
    assert second['revision']==first['revision'] and second['items']==[]
    with SessionLocal() as db:
        assert db.get(Question,q['id']).status=='open' and not db.get(Question,q['id']).answer


def test_free_purpose_labels_do_not_block_safe_notes_or_require_task_fields():
    from app.agents.suggestion_contracts import WorkspaceSuggestion
    data={'surface':'conflicts','purpose':'budget_conflict_review','title':'Review budget','draft':'Review the two different budget statements.',
        'why':'Both statements need a client decision.','classification':'confirmation','action':'conflict','target_id':'conflict-1',
        'evidence':[{'evidence_id':'CONFLICT-1','quote':'Budget statements differ.'}],'task':{}}
    item=WorkspaceSuggestion.model_validate(data)
    assert item.purpose=='budget_conflict_review' and item.task is None
    data['action']='task'
    with pytest.raises(ValueError):WorkspaceSuggestion.model_validate(data)


def test_edited_client_answer_keeps_generation_provenance_and_applies_immediately(client,monkeypatch):
    from app.collaboration_models import CollaborationReview
    pid=setup(client,monkeypatch)
    q=client.post(f'/api/projects/{pid}/questions',json={'text':'Who writes descriptions?'}).json()
    client.post(f'/api/projects/{pid}/questions/share',json={'question_ids':[q['id']],'shared':True})
    browser,cid,_=viewer(client,pid,['answer'])
    monkeypatch.setattr(ai,'_call_provider',answer_provider())
    data=browser.get(f'/api/collaboration/client/{cid}/suggestions').json()
    option=data['items'][0]['options'][0]
    submitted=browser.post(f'/api/collaboration/client/{cid}/reviews',json={
        'kind':'answer','entity_id':q['id'],'body':'Our editor will prepare every product description.',
        'source_suggestion_id':option['id']})
    assert submitted.status_code==201,submitted.text
    with SessionLocal() as db:
        review=db.get(CollaborationReview,submitted.json()['id'])
        source=db.get(ProjectSuggestion,option['id'])
        assert review.status=='accepted' and review.details['source_suggestion_id']==source.id
        assert review.details['suggestion_revision']==data['revision']
        assert source.status=='used' and source.entity_id==review.id and source.edited_text==review.body
        assert db.get(Question,q['id']).status=='answered'
        assert db.get(Question,q['id']).answer==review.body


def test_focused_task_union_branches_keep_the_complete_suggestion_contract(client,monkeypatch):
    pid=setup(client,monkeypatch)
    with SessionLocal() as db:
        p=db.get(Project,pid)
        requirement=next(row for row in p.requirements if row.category=='confirmed')
        p.plan_json=json.dumps({'phases':[{'id':'phase'}],'deliverables':[{'id':'delivery','title':'Catalogue','source_ids':[requirement.id]}],
            'tasks':[{'id':'target-task','title':'Build catalogue','description':'Implement catalogue.','phase_id':'phase',
                      'deliverable_id':'delivery','priority':'medium','dependencies':[],'steps':[],'done':False,'source_ids':[requirement.id]}]})
        # Phase needs a real title, just as a normal saved plan does.
        plan=json.loads(p.plan_json);plan['phases'][0]['title']='Build';p.plan_json=json.dumps(plan);db.commit()
    def provider(prompt,raw,name,schema,**kwargs):
        payload=json.loads(raw)
        contract=schema['$defs']['WorkspaceSuggestion']
        required=set(contract['required'])
        for branch in contract['oneOf']:
            assert required<=set(branch['required'])
            assert set(contract['properties'])<=set(branch['properties'])
        eid,source=next(iter(payload['context']['evidence'].items()))
        return {'items':[{'surface':'planner','purpose':'dependency_review','title':'Review catalogue readiness',
            'draft':'Review the available catalogue content before starting.','why':'The catalogue needs its source content.',
            'classification':'confirmation','target_id':'target-task','action':'note',
            'evidence':[{'evidence_id':eid,'quote':source['text']}]}]}
    monkeypatch.setattr(ai,'_call_provider',provider)
    result=client.get(f'/api/projects/{pid}/suggestions?surface=planner&target_id=target-task')
    assert result.status_code==200,result.text
    assert result.json()['items'][0]['action']=='note'


def test_progressive_answer_batches_respect_visibility_and_cache(client, monkeypatch):
    pid = setup(client, monkeypatch)
    ids = [client.post(f"/api/projects/{pid}/questions", json={
        "text": f"Who prepares catalogue section {i}?"
    }).json()["id"] for i in range(4)]
    client.post(f"/api/projects/{pid}/questions/share", json={"question_ids": ids[:3], "shared": True})
    browser, cid, _ = viewer(client, pid, ["answer"])
    endpoint = f"/api/collaboration/client/{cid}/suggestions"
    calls = []
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    monkeypatch.setattr(ai, "_call_provider", answer_provider(calls))
    try:
        assert browser.get(endpoint, params={"targets": [ids[0], ids[3]]}).status_code == 404
        assert browser.get(endpoint, params={"targets": ids * 3}).status_code == 422
        assert browser.get(endpoint, params={"targets": ids[:1], "question_id": ids[1]}).status_code == 422
        assert not calls
        for batch in (ids[:1], ids[1:3]):
            result = browser.get(endpoint, params={"targets": batch}).json()
            assert {item["question_id"] for item in result["items"]} == set(batch)
            assert all(item["reviewed"] for item in result["items"])
            assert browser.get(endpoint, params={"targets": batch}).json() == result
        assert [name for name, _ in calls] == ["answer_suggestions", "answer_suggestion_review"] * 2
    finally:
        browser.close()


def test_answer_review_records_actual_backup_and_reuses_verified_result(client, monkeypatch):
    from app.models import AgentRun, AgentStep
    pid = setup(client, monkeypatch)
    client.post(f"/api/projects/{pid}/questions", json={"text": "Who writes the catalogue copy?"})
    monkeypatch.setattr(settings, "ai_provider", "adaption")
    monkeypatch.setattr(settings, "adaption_model", "primary")
    monkeypatch.setattr(settings, "adaption_review_model", "")
    monkeypatch.setattr(settings, "adaption_fallback_model", "backup")
    monkeypatch.setattr(ai, "is_configured", lambda: True)
    calls = []

    def provider(prompt, raw, name, schema, max_tokens, *, model):
        calls.append(model)
        if model == "primary":
            raise ai.AIUnavailable("Synthetic timeout", retry_with_model=True)
        return answer_provider()(prompt, raw, name, schema)

    monkeypatch.setattr(ai, "_call_provider_once", provider)
    url = f"/api/collaboration/owner/{pid}/suggestions"
    result = client.get(url)
    assert result.status_code == 200
    assert client.get(url).json() == result.json()
    assert calls == ["primary", "backup"] * 2
    with SessionLocal() as db:
        runs = db.scalars(select(AgentRun).where(AgentRun.project_id == pid, AgentRun.intent == "collaboration")).all()
        assert sorted(run.fallback_count for run in runs) == [0, 0, 1, 1]
        assert sorted(run.llm_calls for run in runs) == [0, 0, 2, 2]
        steps = db.scalars(select(AgentStep).where(AgentStep.run_id.in_([run.id for run in runs]))).all()
        assert all(step.model_used == "backup" for step in steps)
        assert all(row.model == "backup" for row in db.scalars(
            select(ProjectSuggestion).where(ProjectSuggestion.project_id == pid)))
