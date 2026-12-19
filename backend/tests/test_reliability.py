"""Local reliability regressions. Provider calls here are mocked."""
from sqlalchemy import text
import pytest
from app.db import SessionLocal
from app.models import AnalysisJob, Project


def test_semantic_write_rejects_newer_authority(client, project):
    from app.services.semantic_writes import prepare, StaleEvidence
    pid = project['id']
    with SessionLocal() as pending:
        prepare(pending, pending.get(Project, pid))
        with SessionLocal() as concurrent:
            concurrent.get(Project, pid).name = 'Newer owner edit'
            concurrent.commit()
        with pytest.raises(StaleEvidence):
            pending.info['semantic_write_guard'](pending)
    assert client.get('/api/projects/'+pid).json()['name'] == 'Newer owner edit'


def test_brief_rebuild_is_queued_and_survives_project_reload(client, project, monkeypatch):
    import json
    from app.models import BriefVersion
    from app.services import jobs, workspace

    pid = project["id"]
    started = []
    monkeypatch.setattr(jobs, "_start_worker", started.append)
    with SessionLocal() as db:
        draft = workspace.working_brief(db, db.get(Project, pid))
        draft.stale = False
        db.commit()
        draft_id = draft.id

    response = client.post(f"/api/projects/{pid}/brief/refresh")
    assert response.status_code == 202, response.text
    operation = response.json()["operation"]
    assert operation["kind"] == "refresh_brief"
    assert operation["status"] == "queued"
    assert started == [operation["id"]]

    with SessionLocal() as db:
        job = db.get(AnalysisJob, operation["id"])
        draft = db.get(BriefVersion, draft_id)
        assert json.loads(job.payload_json)["force"] is True
        assert draft.stale is True
    assert client.get(f"/api/projects/{pid}").json()["operation"]["id"] == operation["id"]
    # The stubbed worker never consumes this job. Keep startup recovery tests isolated.
    with SessionLocal() as db:
        db.delete(db.get(AnalysisJob, operation["id"]))
        db.commit()


def test_cancelled_semantic_worker_cannot_apply_late_result(client, project):
    from app.services.semantic_writes import prepare, StaleEvidence
    pid = project['id']
    with SessionLocal() as db:
        job = AnalysisJob(project_id=pid, kind='process_response', status='running')
        db.add(job); db.commit(); jid = job.id
    with SessionLocal() as pending:
        pending.info['active_job_id'] = jid
        prepare(pending, pending.get(Project, pid))
        with SessionLocal() as other:
            other.get(AnalysisJob, jid).status = 'failed'
            other.commit()
        with pytest.raises(StaleEvidence):
            pending.info['semantic_write_guard'](pending)


def test_semantic_review_does_not_hold_write_lock_during_provider(client, project, monkeypatch):
    from app.collaboration_models import CollaborationReview
    from app.routers import reviews
    from app.services import ai, client_decisions, collaboration
    pid = project['id']
    q = client.post(f'/api/projects/{pid}/questions', json={'text':'Who supplies the copy?'}).json()
    other = client.post('/api/projects', json={'name':'Independent project'}).json()['id']
    with SessionLocal() as db:
        row = CollaborationReview(project_id=pid, actor_id='test-author', actor_name='Test client', kind='answer',
            entity_id=q['id'], revision='', body='Our team supplies copy.', details={'question':q['text']})
        db.add(row); db.commit(); rid = row.id
    def interpret(db, project, submission, selected):
        with SessionLocal() as writer:
            writer.execute(text('PRAGMA busy_timeout=50'))
            writer.get(Project, other).name = 'Independent writer remained responsive'
            writer.commit()
        selected.status='answered'
    monkeypatch.setattr(ai, 'is_configured', lambda:True)
    monkeypatch.setattr(client_decisions, 'interpret', interpret)
    monkeypatch.setattr(reviews.jobs, 'refresh_existing_plan', lambda *a, **kw:None)
    with SessionLocal() as db:
        db.info['processing_client_review']=True
        p=db.get(Project,pid)
        result=reviews.decide(rid,reviews.Decision(decision='accept',confirmed=True),
                             (p,collaboration.owner_actor(p,db),None),db)
        assert result['status']=='accepted'
    assert client.get('/api/projects/'+other).json()['name']=='Independent writer remained responsive'


def test_duplicate_workers_only_execute_once(client, project, monkeypatch):
    import json, threading, time
    from app.services import jobs, workspace
    pid=project['id']
    with SessionLocal() as db:
        row=AnalysisJob(project_id=pid,kind='process_response',status='queued',payload_json=json.dumps({'text':'Our copy is ready.'}))
        db.add(row);db.commit();jid=row.id
    entered=threading.Event();release=threading.Event();calls=[]
    def slow(*args,**kwargs):
        calls.append(1);entered.set();release.wait(3);return {}
    monkeypatch.setattr(workspace,'process_response',slow)
    monkeypatch.setattr(jobs,'refresh_existing_plan',lambda *a,**kw:None)
    worker=threading.Thread(target=jobs._run_job,args=(jid,));worker.start()
    assert entered.wait(2)
    jobs._run_job(jid)
    release.set();worker.join(3)
    assert calls==[1]
    with SessionLocal() as db: assert db.get(AnalysisJob,jid).status=='done'


def test_restart_recovers_already_committed_review_without_reinterpreting(client, project, monkeypatch):
    import json
    from app.collaboration_models import CollaborationReview
    from app.services import jobs, client_decisions
    pid=project['id']
    with SessionLocal() as db:
        review=CollaborationReview(project_id=pid,actor_id='test-author',actor_name='Client',kind='answer',
            entity_id='',revision='',body='Our copy is ready.',status='accepted',details={})
        db.add(review);db.flush()
        row=AnalysisJob(project_id=pid,kind='process_review',status='running',payload_json=json.dumps({'review_id':review.id}))
        db.add(row);db.commit();jid=row.id
    queued=[]
    monkeypatch.setattr(jobs,'_start_worker',queued.append)
    monkeypatch.setattr(jobs,'refresh_existing_plan',lambda *a,**kw:None)
    monkeypatch.setattr(client_decisions,'interpret',lambda *a:pytest.fail('Accepted review must not be reinterpreted'))
    with SessionLocal() as db: jobs.fail_interrupted_jobs_on_startup(db)
    assert queued==[jid]
    jobs._run_job(jid)
    with SessionLocal() as db: assert db.get(AnalysisJob,jid).status=='done'


def test_transient_provider_backoff_preserves_request_and_permanent_quota_is_not_retried(monkeypatch):
    import httpx
    from app.services import provider_transport as transport
    delays=[];requests=[]
    monkeypatch.setattr(transport,'sleep',delays.append)
    def handler(request):
        requests.append(request.content)
        return httpx.Response(429,headers={'Retry-After':'3'},json={'error':{'code':'rate_limit'}}) if len(requests)==1 else httpx.Response(200,json={'ok':True})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result=transport.post(client,'https://provider.invalid/test',headers={},json={'model':'unchanged','data':'same'})
    assert result.status_code==200 and delays==[3] and requests[0]==requests[1]
    requests.clear()
    def quota(request):
        requests.append(1);return httpx.Response(429,json={'error':{'code':'insufficient_quota'}})
    with httpx.Client(transport=httpx.MockTransport(quota)) as client:
        assert transport.post(client,'https://provider.invalid/test',headers={},json={}).status_code==429
    assert requests==[1]


def test_retry_retains_interrupted_intake_input_and_enforces_ownership(client, project, monkeypatch):
    import json
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services import jobs
    pid=project['id'];text_value='Build a library reservation application.'
    with SessionLocal() as db:
        row=AnalysisJob(project_id=pid,kind='analyze_request',status='failed',stage='failed',
                        payload_json=json.dumps({'text':text_value}),error='Interrupted')
        db.add(row);db.commit();jid=row.id
    started=[];monkeypatch.setattr(jobs,'_start_worker',started.append)
    with TestClient(app) as outsider:
        assert outsider.post(f'/api/projects/{pid}/operations/{jid}/retry').status_code==401
    r=client.post(f'/api/projects/{pid}/operations/{jid}/retry')
    assert r.status_code==202
    assert started==[jid]
    assert client.post(f'/api/projects/{pid}/operations/{jid}/retry').status_code==202
    assert started==[jid]
    with SessionLocal() as db:
        row=db.get(AnalysisJob,jid);assert json.loads(row.payload_json)['text']==text_value
        assert len(json.loads(row.payload_json)['retry_history'])==1


def test_a_different_reply_cannot_be_silently_dropped_while_another_is_processing(client,project,monkeypatch):
    import json
    from app.services import jobs
    pid=project['id'];monkeypatch.setattr(jobs,'_start_worker',lambda *a:None)
    with SessionLocal() as db:
        db.add(AnalysisJob(project_id=pid,kind='process_response',status='queued',payload_json=json.dumps({'text':'Use cash on delivery.'})));db.commit()
    same=client.post(f'/api/projects/{pid}/responses?async=true',json={'text':'Use cash on delivery.'})
    different=client.post(f'/api/projects/{pid}/responses?async=true',json={'text':'Use Stripe instead.'})
    assert same.status_code==202
    assert different.status_code==409


def test_private_model_validation_details_never_become_public_job_errors(client,project,monkeypatch):
    from app.services import jobs,workspace
    pid=project['id']
    with SessionLocal() as db:
        row=AnalysisJob(project_id=pid,kind='process_response',status='queued',payload_json='{"text":"hello"}')
        db.add(row);db.commit();jid=row.id
    def invalid(*a,**kw):raise ValueError('private-client-output-and-secret')
    monkeypatch.setattr(workspace,'process_response',invalid)
    jobs._run_job(jid)
    with SessionLocal() as db:
        row=db.get(AnalysisJob,jid);assert row.status=='failed'
        assert 'private-client-output' not in row.error
    assert 'private-client-output' not in str(client.get('/api/projects/'+pid).json())


def test_new_evidence_can_update_an_existing_generated_task_without_losing_unrelated_work():
    from app.agents.project_planner import merge_plan
    from test_round_three import task, proposed
    before=proposed(task('deploy','website'),task('catalogue','website'))
    update=task('deploy','website',title='Configure the confirmed hosting platform',source_ids=['website','hosting'])
    context={'existing':before.model_dump(),'sources':{'website':{},'hosting':{}},'target':['hosting'],'evidence_revision':'new'}
    after=merge_plan(context,proposed(update))
    assert after.tasks[0].source_ids==['website','hosting']
    assert after.tasks[1]==before.tasks[1]


def test_planner_semantic_review_receives_approved_changes_budget_and_context(monkeypatch):
    import json
    from app.agents.planner_quality import review_plan
    from app.services import ai
    from test_round_three import proposed,task
    payload={'sources':{'scope':{'title':'Feature'}},'exclusions':[],'pending':[],'decisions':[],
        'approved_changes':[{'id':'accepted','feature':'Feature'}],
        'budget':{'currency':'INR','agreed_minor':4000000},'context':[{'title':'Client-owned content'}],
        'request':'Original brief','provenance':{'scope':{'scope_ids':['accepted']}}}
    def provider(system,raw,*a,**kw):
        data=json.loads(raw)
        assert data['approved_changes']==payload['approved_changes']
        assert data['budget']==payload['budget']
        assert data['provenance']==payload['provenance']
        assert 'titled item' in system
        return {'approved':True,'violations':[]}
    monkeypatch.setattr(ai,'_call_provider',provider)
    assert review_plan(payload,proposed(task('implementation','scope'))).approved


def test_resume_after_response_commit_does_not_apply_it_again(client,project,monkeypatch):
    import json
    from app.models import ClientResponse
    from app.services import jobs,workspace
    pid=project['id']
    with SessionLocal() as db:
        job=AnalysisJob(project_id=pid,kind='process_response',status='queued',payload_json='{"text":"We supply copy."}')
        db.add(job);db.flush();jid=job.id
        response=ClientResponse(project_id=pid,seq=1,text='We supply copy.',analysis_json=json.dumps({'job_id':jid}))
        db.add(response);db.commit()
    monkeypatch.setattr(workspace,'process_response',lambda *a,**kw:pytest.fail('Committed response must not be applied twice'))
    monkeypatch.setattr(workspace,'refresh_brief',lambda *a,**kw:None)
    monkeypatch.setattr(jobs,'refresh_existing_plan',lambda *a,**kw:None)
    jobs._run_job(jid)
    with SessionLocal() as db:
        assert db.get(AnalysisJob,jid).status=='done'
        assert len(db.get(Project,pid).responses)==1


def test_financial_edits_queue_and_coalesce_document_work(client,project,monkeypatch):
    from app.models import RequestSnapshot,PricingFeature
    from app.services import jobs,ai
    pid=project['id']
    with SessionLocal() as db:
        db.add(RequestSnapshot(project_id=pid,seq=1,text='Build a catalogue website.'))
        estimate=PricingFeature(project_id=pid,name='Catalogue',price_paise=10000)
        db.add(estimate);db.commit();rid=estimate.id
    started=[];monkeypatch.setattr(jobs,'_start_worker',started.append)
    monkeypatch.setattr(ai,'is_configured',lambda:True)
    for amount in [200,300]:
        result=client.patch('/api/pricing/'+rid,json={'price_inr':amount})
        assert result.status_code==200,result.text
    with SessionLocal() as db:
        queued=db.query(AnalysisJob).filter_by(project_id=pid).all()
        assert len(queued)==1 and queued[0].kind=='refresh_brief'
        assert len(started)==1
        assert db.get(PricingFeature,rid).price_paise==30000


def test_scope_mapping_cannot_replace_the_requested_item_with_a_shared_quote_sibling(client,project,monkeypatch):
    from app.models import Requirement
    from app.agents import collaboration_intelligence as intelligence
    from app.agents.scope_reconciliation import reconcile
    from types import SimpleNamespace
    text_value='Please add order tracking so customers can check delivery status.'
    candidate={'title':'Order tracking requested','kind':'add','quote':text_value,'source_id':'s1','description':'Requested addition'}
    calls=[]
    def semantic(db,p,stage,data):
        calls.append(stage)
        if stage=='scope_reconciliation':
            return {'decisions':[{'finding_id':'F1','feature_name':'Order tracking','change_type':'add','requirement_id':'R1'}]}
        assert stage=='scope_reference_review'
        return {'decisions':[{'finding_id':'F1','feature_name':'Order tracking','change_type':'add','requirement_id':'',
            'reference_matches_item':True,'source_quote':text_value}]}
    monkeypatch.setattr(intelligence,'run',semantic)
    with SessionLocal() as db:
        p=db.get(Project,project['id'])
        row=Requirement(project_id=p.id,title='Online payments',field='feature',category='excluded',
                        quote='No payments or order tracking in phase one.')
        db.add(row);db.commit()
        output=reconcile(db,p,[candidate],[row],[{'id':'s1','body':text_value}])
    assert calls==['scope_reconciliation','scope_reference_review']
    assert output[0]['title']=='Order tracking' and output[0]['kind']=='add'


def test_reply_write_survives_concurrent_plan_refresh(client, project):
    import json
    from app.services.semantic_writes import prepare

    pid = project["id"]
    with SessionLocal() as reply:
        prepare(reply, reply.get(Project, pid))
        with SessionLocal() as planner:
            planner.get(Project, pid).plan_json = json.dumps({
                "version": 2, "evidence_revision": "new-plan", "phases": [], "tasks": [], "deliverables": [],
            })
            planner.commit()
        reply.info["semantic_write_guard"](reply)


def test_concurrent_pool_diagnostics_keep_connections_usable(tmp_path, monkeypatch, caplog):
    import logging
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app import db

    monkeypatch.setattr(db.settings, "database_url", f"sqlite:///{tmp_path / 'pool.db'}")
    caplog.set_level(logging.DEBUG, logger=db.log.name)
    engine = db._make_engine()
    barrier = Barrier(10)

    def query(_):
        with engine.connect() as connection:
            barrier.wait(timeout=10)
            return connection.exec_driver_sql("SELECT 1").scalar_one()

    try:
        with ThreadPoolExecutor(max_workers=10) as workers:
            assert list(workers.map(query, range(20))) == [1] * 20
        assert engine.pool.checkedout() == 0
        assert "DBPOOL outstanding=10" in caplog.text
    finally:
        engine.dispose()
