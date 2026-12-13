"""Regressions discovered in the final independent audit. No live provider calls."""
from app.services.extraction import validate_model_findings
from app.services import rules


def test_full_sentence_quote_does_not_hide_negation():
    source = 'Do not include online payments.'
    result, _ = validate_model_findings(source, [dict(
        title='Online payments', field='feature', category='confirmed', quote=source)])
    assert not any(f.category == 'confirmed' and f.field == 'feature' for f in result.findings)


def test_question_change_clears_stale_answer_even_with_shared_template(client, project):
    pid = project['id']
    q = client.post(f'/api/projects/{pid}/questions', json={'text':'Which provider should handle payments?'}).json()
    client.patch('/api/questions/'+q['id'], json={'answer':'Razorpay'})
    changed = client.patch('/api/questions/'+q['id'], json={'text':'Which provider should handle hosting?'}).json()
    assert changed['status'] == 'open'
    assert changed['answer'] == '' and changed['answer_response_id'] is None


def test_uncertain_design_does_not_auto_answer(client):
    p = client.post('/api/projects', json={'request_text':'Build a modern website.'}).json()
    out = client.post('/api/projects/'+p['id']+'/responses', json={'text':'Maybe use a white design, we have not decided.'}).json()
    assert not any(a['question_id'] == q['id'] for a in out['answered'] for q in p['questions'] if q['field']=='design_direction')


def test_nonwebsite_fallback_retains_explicit_project_objective():
    source = 'Build an internal machine-learning tool that predicts equipment failures from sensor readings. Deployment must remain on our local network.'
    ex = rules.extract(source)
    assert any(f.field=='feature' and f.category=='confirmed' and 'equipment' in f.quote for f in ex.findings)
    assert any(f.field=='hosting' and f.category=='confirmed' and 'local network' in f.quote for f in ex.findings)


def test_accepting_previously_conditional_feature_promotes_with_response_offsets(client):
    p = client.post('/api/projects', json={'request_text':'Build a website. We might add live chat later.'}).json()
    response = client.post('/api/projects/'+p['id']+'/responses', json={'text':'Add live chat now.'}).json()
    change = next(c for c in response['project']['scope_changes'] if c['feature_name']=='Live chat')
    applied = client.post('/api/scope-changes/'+change['id']+'/decision', json={'decision':'yes'}).json()['project']
    req = next(r for r in applied['requirements'] if r['title']=='Live chat' and r['status']=='active')
    assert req['category']=='confirmed'
    assert req['source_id']==response['response_id']
    assert 'Add live chat now.'[req['quote_start']:req['quote_end']]==req['quote']


def test_partial_content_is_not_complete_content_confirmation():
    ex = rules.extract('I will provide product photos but have not prepared descriptions.')
    assert any(f.field=='content_ownership' and f.category=='unclear' for f in ex.findings)
    assert any(f.field=='content_ownership' and 'photos' in f.value for f in ex.findings)


def test_conditional_questions_are_about_the_actual_decision():
    from app.services.questions import generate
    ex = rules.extract('Build a website. We might use Razorpay later. Live chat and an admin dashboard would be nice if the budget permits. I will provide photos but descriptions are not ready.')
    qs = generate(ex)
    assert not any('design' in q['text'].lower() for q in qs if q['field'] in {'payment_gateway','content_ownership','feature'})
    assert {q['requirement_title'] for q in qs if q['field']=='feature'} == {'Admin dashboard', 'Live chat', 'Online payments'}


def test_unrelated_feature_cannot_answer_conditional_question(client):
    p=client.post('/api/projects',json={'request_text':'Build a website. We might add live chat later.'}).json()
    q=next(q for q in p['questions'] if q['field']=='feature')
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Add Google login.'}).json()
    assert next(x for x in out['project']['questions'] if x['id']==q['id'])['status']=='open'


def test_answered_design_not_reopened_and_confirmed_budget_not_asked_again(client):
    p=client.post('/api/projects',json={'request_text':'Build a modern website. Budget INR 40,000.'}).json()
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Use a minimal white design.'}).json()['project']
    assert not any(q['field'] in {'design_direction','budget'} and q['status']=='open' for q in out['questions'])


def test_explicit_page_list_answers_without_invented_quote(client):
    p=client.post('/api/projects',json={'request_text':'Build a website.'}).json()
    source='The website should include a homepage, product catalogue and order confirmation page.'
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':source}).json()['project']
    q=next(q for q in out['questions'] if q['field']=='page_count')
    assert q['status']=='answered' and q['answer_quote'] in source
    assert any(d['text']=='Order confirmation page' for d in out['deliverables'])


def test_deferring_existing_scope_is_independent_modification(client):
    p=client.post('/api/projects',json={'request_text':'Build a website with Google login.'}).json()
    before=p['totals']['total_paise']
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Keep Google login for later.'}).json()['project']
    change=next(c for c in out['scope_changes'] if c['change_type']=='modify')
    assert out['totals']['total_paise']==before
    out=client.post('/api/scope-changes/'+change['id']+'/decision',json={'decision':'yes'}).json()['project']
    assert not any(r['title']=='Google login' and r['category']=='confirmed' and r['status']=='active' for r in out['requirements'])
    assert not next(r for r in out['pricing'] if r['name']=='Google login')['included']


def test_domain_paraphrases_survive_semantic_gate():
    from app.services.evidence import supports_claim
    assert supports_claim('ML failure prediction tool','feature','', 'Build a machine-learning tool that predicts equipment failures.')
    assert supports_claim('Historical data available','other','', 'We have historical data')
    assert supports_claim('Evaluation metric undecided','acceptance_criteria','', 'we have not decided which evaluation metric to use')


def test_tentative_facts_cannot_become_binding_values():
    ex=rules.extract('Build a website. Maybe budget INR 40,000. We might finish within 30 days. Maybe 5 pages.')
    assert ex.budget_paise is None and ex.deadline_text=='' and ex.page_count is None
    assert not any(f.category=='confirmed' and f.field in {'budget','deadline','page_count'} for f in ex.findings)


def test_acceptance_evidence_offsets_ignore_leading_spaces():
    source='Build a website. Done when all agreed tests pass.'
    ex=rules.extract(source)
    assert all(source[f.start:f.end]==f.quote for f in ex.findings if f.quote)


def test_all_child_resources_enforce_ownership(client):
    from fastapi.testclient import TestClient
    from app.main import app
    p=client.post('/api/projects',json={'request_text':'Build a website with Google login. Budget INR 40,000.'}).json()
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Add live chat. Budget INR 35,000.'}).json()
    version=client.post('/api/projects/'+p['id']+'/brief/approve',json={'note':'test only'}).json()['version']['id']
    resources=[('questions',p['questions'][0]['id'],{'text':'What is your launch date?'}),('pricing',p['pricing'][0]['id'],{'price_inr':10}),('requirements',p['requirements'][0]['id'],{'title':'Changed'}),('deliverables',p['deliverables'][0]['id'],{'done':True})]
    with TestClient(app) as stranger:
        for kind,rid,payload in resources:
            assert stranger.patch(f'/api/{kind}/{rid}',json=payload).status_code==404
            assert stranger.delete(f'/api/{kind}/{rid}').status_code==404
        assert stranger.delete('/api/responses/'+out['response_id']).status_code==404
        assert stranger.post('/api/conflicts/'+out['project']['conflicts'][0]['id']+'/resolve',json={'choice':'accept_new'}).status_code==404
        assert stranger.post('/api/scope-changes/'+out['project']['scope_changes'][0]['id']+'/decision',json={'decision':'yes'}).status_code==404
        for suffix in [f'versions/{version}',f'versions/{version}/compare']:
            assert stranger.get('/api/projects/'+p['id']+'/'+suffix).status_code==404
        for suffix,payload in [('brief',{'sections':{'overview':'changed'}}),('budget',{'budget_inr':10})]:
            method=stranger.patch if suffix=='brief' else stranger.put
            assert method('/api/projects/'+p['id']+'/'+suffix,json=payload).status_code==404
        assert stranger.post('/api/projects/'+p['id']+f'/versions/{version}/restore').status_code==404


def test_blank_questions_and_prices_rejected(client, project):
    assert client.post('/api/projects/'+project['id']+'/questions',json={'text':'   '}).status_code==422
    assert client.post('/api/projects/'+project['id']+'/pricing',json={'name':'   ','price_inr':100}).status_code==422


def test_large_budget_conflict_preserves_exact_amount_and_updates_answer(client):
    p=client.post('/api/projects',json={'request_text':'Build a website. Budget INR 200,000.'}).json()
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Budget INR 144,444.50.'}).json()['project']
    c=next(c for c in out['conflicts'] if c['field']=='budget')
    client.post('/api/conflicts/'+c['id']+'/resolve',json={'choice':'accept_new'})
    current=client.get('/api/projects/'+p['id']).json()
    assert current['budget_paise']==14444450


def test_all_conditional_features_appear_in_brief_and_approval_answers_question(client):
    p=client.post('/api/projects',json={'request_text':'Build a website. Live chat and an admin dashboard would be nice if the budget permits.'}).json()
    assert {'Live chat','Admin dashboard'} <= set(p['brief']['sections']['outstanding_decisions'])
    out=client.post('/api/projects/'+p['id']+'/responses',json={'text':'Add live chat now.'}).json()['project']
    c=next(c for c in out['scope_changes'] if c['feature_name']=='Live chat')
    out=client.post('/api/scope-changes/'+c['id']+'/decision',json={'decision':'yes'}).json()['project']
    assert not any(q['field']=='feature' and 'Live chat' in q['text'] and q['status']=='open' for q in out['questions'])
