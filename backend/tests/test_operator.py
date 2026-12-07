import json
import secrets
import sqlite3
import time
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Event,Thread,current_thread
from contextlib import contextmanager
import pytest
from fastapi.testclient import TestClient
from verityops.core import Core
from verityops.errors import CoreError
from verityops.schemas import Settings,RunContext,digest
from verityops.auth import OperatorSettings
from verityops.operator_api import create_operator_app
from verityops import _sales

ORIGIN='http://127.0.0.1:8000'
SECRET='ab'*32
PARAMS={'lead_id':'lead-001','sku':'sku-001','quantity':2,'discount_bps':1000}
START={'agent_id':'sales-agent','task_type':'prepare_and_submit_quote','parameters':{'lead_id':'lead-001','sku':'sku-001','quantity':2,'requested_discount_bps':1000}}

class ManualCoordinator:
    def __init__(self,core):self.core=core;self.starts=[];self.resumes=[]
    def start(self,*args):self.starts.append(args)
    def resume(self,*args):self.resumes.append(args)
    def close(self):pass
    def drain(self):
        from verityops.coordinator import Coordinator
        for ctx,params in self.starts:Coordinator._workflow(self,ctx,params)
        self.starts.clear()
        results=[]
        for eid,aid in self.resumes:
            results.append(self.core.resume_action(RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=self.core.epoch),aid))
        self.resumes.clear()
        return results

@pytest.fixture
def api(tmp_path):
    settings=Settings(database_path=str(tmp_path/'operator.sqlite3'))
    Core(settings).initialize()
    app=create_operator_app(settings,OperatorSettings(SECRET),coordinator_factory=ManualCoordinator)
    with TestClient(app,base_url=ORIGIN) as client:
        client.headers['origin']=ORIGIN
        yield client,app

@pytest.fixture
def logged(api):
    client,app=api
    r=client.post('/api/v1/session',json={'bootstrap_secret':SECRET})
    assert r.status_code==201
    client.headers['x-csrf-token']=r.json()['csrf_token']
    return client,app

@pytest.fixture
def entries(monkeypatch):
    calls=[];orig=_sales._dispatch
    def observed(*args):calls.append(args[1]);return orig(*args)
    monkeypatch.setattr(_sales,'_dispatch',observed)
    return calls

def post(client,path,value,key=None):
    return client.post('/api/v1'+path,json=value,headers={'idempotency-key':key or str(uuid4())})

def pending(logged):
    c,app=logged
    r=post(c,'/executions',START)
    assert r.status_code==202,r.text
    eid=r.json()['execution_id'];app.state.coordinator.drain()
    detail=c.get('/api/v1/executions/'+eid).json()
    assert detail['status']=='waiting_approval',detail
    a=detail['pending_approval']
    return eid,a

def decide(c,a,choice='approve',key=None):
    return post(c,'/approvals/'+a['approval_id']+'/decision',{'decision':choice,'scope_digest':a['scope_digest']},key)

@pytest.mark.parametrize('path',['/agents','/executions','/policies','/security-events','/decisions/'+str(uuid4()),'/approvals/'+str(uuid4())])
def test_missing_auth(api,path):
    assert api[0].get('/api/v1'+path).status_code==401

def test_login_logout_cookie(api):
    c,app=api
    wrong=c.post('/api/v1/session',json={'bootstrap_secret':'secret-canary'})
    assert wrong.status_code==401 and 'secret-canary' not in wrong.text
    r=c.post('/api/v1/session',json={'bootstrap_secret':SECRET})
    cookie=r.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=strict' in cookie
    assert SECRET not in r.text
    c.headers['x-csrf-token']=r.json()['csrf_token']
    assert c.get('/api/v1/agents').status_code==200
    assert c.request('DELETE','/api/v1/session',content='{}',headers={'content-type':'application/json'}).status_code==204
    assert c.get('/api/v1/agents').status_code==401

def test_expired_session(logged):
    c,app=logged
    token=c.cookies['verityops_session'];csrf,_=app.state.sessions._sessions[token]
    app.state.sessions._sessions[token]=(csrf,time.monotonic()-1)
    assert c.get('/api/v1/executions').status_code==401

@pytest.mark.parametrize('header,value,status',[('x-csrf-token','bad',403),('origin','http://evil.test',403),('host','evil.test',403)])
def test_http_boundary(logged,header,value,status):
    c,app=logged
    r=c.post('/api/v1/executions',json=START,headers={header:value,'idempotency-key':str(uuid4())})
    assert r.status_code==status
    assert not app.state.coordinator.starts

def test_missing_origin_and_csrf(api,logged):
    c,_=logged
    del c.headers['origin']
    assert post(c,'/executions',START).status_code==403
    c.headers['origin']=ORIGIN;del c.headers['x-csrf-token']
    assert post(c,'/executions',START).status_code==403

@pytest.mark.parametrize('body,status',[
    ('{"bootstrap_secret":"x","bootstrap_secret":"y"}',400),
    ('{"bootstrap_secret":NaN}',400),
    ('x'*17000,413),
    ('{"bootstrap_secret":"x","extra":1}',422)])
def test_closed_login_body(api,body,status):
    r=api[0].post('/api/v1/session',content=body,headers={'content-type':'application/json'})
    assert r.status_code==status


def test_approve_exact_once(logged,entries):
    c,app=logged;eid,a=pending(logged)
    assert 'sales.submit_quote' not in entries
    key=str(uuid4());first=decide(c,a,key=key)
    assert first.status_code==202,first.text
    assert first.json()['dispatch_status']=='not_dispatched'
    assert entries==['sales.get_lead','sales.create_quote_draft']
    assert decide(c,a,key=key).json()==first.json()
    assert len(app.state.coordinator.resumes)==1
    result=app.state.coordinator.drain()[0]
    assert result.kind=='executed',result
    assert entries.count('sales.submit_quote')==1
    assert decide(c,a,key=key).json()==first.json()
    assert decide(c,a).status_code==409
    again=app.state.core.resume_action(RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=app.state.core.epoch),a['action_id'])
    assert again.kind=='recorded_outcome' and entries.count('sales.submit_quote')==1
    detail=c.get('/api/v1/executions/'+eid).json()
    assert detail['status']=='completed' and detail['committed_mutation_count']==2
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT status FROM approvals').fetchone()[0]=='consumed'
        assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==3
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        decision=db.execute("SELECT * FROM decisions WHERE stage='resume'").fetchone()
        assert decision['effect']=='ALLOW'


def test_rejection(logged,entries):
    c,app=logged;eid,a=pending(logged)
    assert decide(c,a,'reject').status_code==200
    assert c.get('/api/v1/executions/'+eid).json()['status']=='blocked'
    assert not app.state.coordinator.resumes and 'sales.submit_quote' not in entries

@pytest.mark.parametrize('when',['accept','resume','timer'])
def test_expiry(logged,entries,when):
    c,app=logged;eid,a=pending(logged)
    if when=='resume':assert decide(c,a).status_code==202
    app.state.core._approval_deadlines[a['approval_id']]=time.monotonic()-1
    if when=='accept':assert decide(c,a).status_code==409
    elif when=='timer':app.state.core.expire()
    else:assert app.state.coordinator.drain()[0].kind=='denied'
    assert 'sales.submit_quote' not in entries
    assert c.get('/api/v1/approvals/'+a['approval_id']).json()['status']=='expired'

@pytest.mark.parametrize('change',['arguments','resource','policy','scope','manifest','schema'])
@pytest.mark.parametrize('when',['accept','resume'])
def test_stale_scope(logged,entries,change,when):
    c,app=logged;eid,a=pending(logged)
    if when=='resume':assert decide(c,a).status_code==202
    with app.state.core.db.transaction() as db:
        if change=='arguments':db.execute('UPDATE actions SET args_json=? WHERE action_id=?',(json.dumps({'quote_id':str(uuid4())}),a['action_id']))
        elif change=='resource':db.execute("UPDATE leads SET version=version+1 WHERE lead_id='lead-001'")
        elif change=='policy':
            p=dict(db.execute('SELECT * FROM policies').fetchone());content=json.loads(p['content_json']);content['policy_version']='sales-policy-v2'
            db.execute('UPDATE policies SET is_active=0')
            db.execute('INSERT INTO policies VALUES(?,1,?,?,?,1)',('sales-policy-v2',json.dumps(content),digest(content),p['created_at']))
        elif change=='scope':db.execute('UPDATE approvals SET scope_digest=?',('0'*64,))
        elif change=='manifest':db.execute('UPDATE executions SET manifest_digest=?',('0'*64,))
        else:db.execute('UPDATE actions SET tool_schema_version=2 WHERE action_id=?',(a['action_id'],))
    if when=='accept':assert decide(c,a).status_code==409
    else:assert app.state.coordinator.drain()[0].kind in ('denied','indeterminate')
    assert 'sales.submit_quote' not in entries


def test_client_mismatch_does_not_replace_scope(logged):
    c,app=logged;_,a=pending(logged)
    r=post(c,'/approvals/'+a['approval_id']+'/decision',{'decision':'approve','scope_digest':'0'*64})
    assert r.status_code==409
    assert c.get('/api/v1/approvals/'+a['approval_id']).json()['status']=='pending'
    assert decide(c,a).status_code==202

@pytest.mark.parametrize('when',['before_work','waiting','approved','committed'])
def test_cancel_ordering(logged,entries,when):
    c,app=logged
    if when=='before_work':
        eid=post(c,'/executions',START).json()['execution_id']
    else:
        eid,a=pending(logged)
        if when in ('approved','committed'):assert decide(c,a).status_code==202
        if when=='committed':assert app.state.coordinator.drain()[0].kind=='executed'
    r=post(c,'/executions/'+eid+'/cancel',{})
    assert r.status_code==(409 if when=='committed' else 200),r.text
    app.state.coordinator.drain()
    assert entries.count('sales.submit_quote')==(1 if when=='committed' else 0)
    detail=c.get('/api/v1/executions/'+eid).json()
    assert detail['status']==('completed' if when=='committed' else 'cancelled')
    if when!='before_work':assert detail['committed_mutation_count']>=1


def test_start_idempotency_conflict_and_slot(logged):
    c,app=logged;key=str(uuid4())
    first=post(c,'/executions',START,key)
    assert post(c,'/executions',START,key).json()==first.json()
    assert len(app.state.coordinator.starts)==1
    changed={**START,'instruction_text':'different secret-canary'}
    assert post(c,'/executions',changed,key).status_code==409
    assert post(c,'/executions',START).status_code==409
    app.state.coordinator.drain()
    assert post(c,'/executions',START).status_code==409
    with app.state.core.db.connection() as db:assert 'different secret-canary' not in '\n'.join(db.iterdump())


def test_duplicate_approval_changed_choice(logged):
    c,app=logged;_,a=pending(logged);key=str(uuid4())
    assert decide(c,a,key=key).status_code==202
    assert decide(c,a,'reject',key).status_code==409
    assert len(app.state.coordinator.resumes)==1


def test_consumption_audit_failure_rolls_back(logged,entries):
    c,app=logged;_,a=pending(logged);assert decide(c,a).status_code==202
    with app.state.core.db.transaction() as db:
        db.execute("CREATE TRIGGER fail_consumption BEFORE UPDATE ON approvals WHEN NEW.status='consumed' BEGIN SELECT RAISE(ABORT,'secret-canary'); END")
    result=app.state.coordinator.drain()[0]
    assert result.kind=='execution_failed'
    assert entries.count('sales.submit_quote')==1 # authorized entry, rolled-back effect
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT status FROM quotes').fetchone()[0]=='draft'
        assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==2
        assert db.execute('SELECT status FROM approvals').fetchone()[0]=='invalidated'
        assert 'secret-canary' not in '\n'.join(str(tuple(r)) for table in ('events','decisions','actions','approvals','tool_receipts','executions') for r in db.execute(f'SELECT * FROM {table}'))


def test_endpoint_projections_and_pagination(logged):
    c,app=logged;eid,a=pending(logged)
    for path in ('/agents','/agents/sales-agent','/policies','/policies/sales-policy-v1','/executions','/executions/'+eid,'/approvals/'+a['approval_id'],'/security-events'):
        assert c.get('/api/v1'+path).status_code==200,path
    actions=c.get('/api/v1/executions/'+eid+'/actions?limit=1').json()
    assert len(actions['items'])==1 and actions['next_cursor']
    assert len(c.get('/api/v1/executions/'+eid+'/actions',params={'limit':'1','cursor':actions['next_cursor']}).json()['items'])==1
    did=actions['items'][0]['decisions'][0]['decision_id']
    assert c.get('/api/v1/decisions/'+did).status_code==200
    events=c.get('/api/v1/executions/'+eid+'/events').json()
    assert events['items'] and events['next_after_seq']>0
    assert c.get('/api/v1/agents?limit=101').status_code==422
    assert c.get('/api/v1/agents?limit=1&limit=2').status_code==422
    assert c.get('/api/v1/agents?extra=x').status_code==422
    assert c.post('/api/v1/tools',json={}).status_code==404


def test_restart_approvals_invalidated(logged,entries):
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    app.state.core.close()
    other=Core(app.state.core.settings);other.start()
    try:
        with other.db.connection() as db:
            assert db.execute('SELECT status FROM executions').fetchone()[0]=='interrupted'
            assert db.execute('SELECT status FROM approvals').fetchone()[0]=='invalidated'
            assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==2
        assert 'sales.submit_quote' not in entries
    finally:other.close()


def test_actual_coordinator_without_llm(tmp_path):
    settings=Settings(database_path=str(tmp_path/'real-worker.sqlite3'));Core(settings).initialize()
    app=create_operator_app(settings,OperatorSettings(SECRET))
    with TestClient(app,base_url=ORIGIN) as c:
        c.headers['origin']=ORIGIN
        login=c.post('/api/v1/session',json={'bootstrap_secret':SECRET})
        c.headers['x-csrf-token']=login.json()['csrf_token']
        eid=post(c,'/executions',START).json()['execution_id']
        deadline=time.monotonic()+3
        a=None
        while time.monotonic()<deadline:
            a=c.get('/api/v1/executions/'+eid).json().get('pending_approval')
            if a:break
            time.sleep(.01)
        assert a
        assert decide(c,a).status_code==202
        while time.monotonic()<deadline:
            status=c.get('/api/v1/executions/'+eid).json()['status']
            if status=='completed':break
            time.sleep(.01)
        assert status=='completed'


def test_cancel_between_request_commit_and_dispatch(logged,entries,monkeypatch):
    c,app=logged;core=app.state.core
    eid=post(c,'/executions',START).json()['execution_id']
    context=app.state.coordinator.starts.pop()[0]
    original=core.db.commit;cancelled=False
    def interleave(db):
        nonlocal cancelled
        original(db)
        if not cancelled and db.execute('SELECT count(*) FROM actions').fetchone()[0]:
            cancelled=True
            with core.mutation_scope(),core.db.transaction() as other:core.cancel_in(other,eid)
    monkeypatch.setattr(core.db,'commit',interleave)
    result=core.submit_proposal(context,{'tool_id':'sales.create_quote_draft','arguments':PARAMS})
    assert result.effect=='INDETERMINATE' and entries==[]
    with core.db.connection() as db:
        assert db.execute('SELECT status FROM executions').fetchone()[0]=='cancelled'
        assert db.execute('SELECT status FROM actions').fetchone()[0]=='denied'
        assert db.execute('SELECT count(*) FROM quotes').fetchone()[0]==0


def test_concurrent_duplicate_commands(logged,entries):
    c,app=logged;key=str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:post(c,'/executions',START,key),range(2)))
    assert all(r.status_code==202 for r in results)
    assert results[0].json()==results[1].json() and len(app.state.coordinator.starts)==1
    app.state.coordinator.drain()
    eid=results[0].json()['execution_id'];a=c.get('/api/v1/executions/'+eid).json()['pending_approval']
    key=str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:decide(c,a,key=key),range(2)))
    assert all(r.status_code==202 for r in results)
    assert results[0].json()==results[1].json() and len(app.state.coordinator.resumes)==1
    app.state.coordinator.drain()
    assert entries.count('sales.submit_quote')==1


def test_commit_wins_concurrent_cancel(logged,entries,monkeypatch):
    from threading import Event
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    inside=Event();release=Event();original=_sales._dispatch
    def hold(*args):
        if args[1]=='sales.submit_quote':
            inside.set();assert release.wait(2)
        return original(*args)
    monkeypatch.setattr(_sales,'_dispatch',hold)
    with ThreadPoolExecutor(max_workers=2) as pool:
        resume=pool.submit(app.state.coordinator.drain)
        assert inside.wait(2)
        cancellation=pool.submit(post,c,'/executions/'+eid+'/cancel',{})
        release.set()
        assert resume.result()[0].kind=='executed'
        assert cancellation.result().status_code==409
    assert c.get('/api/v1/executions/'+eid).json()['status']=='completed'
    assert entries.count('sales.submit_quote')==1


def test_changed_assignment_hard_deny_after_approval(logged,entries):
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    with app.state.core.db.transaction() as db:db.execute("UPDATE leads SET assigned_agent_id=NULL WHERE lead_id='lead-001'")
    result=app.state.coordinator.drain()[0]
    assert result.reason_codes==('LEAD_NOT_ASSIGNED',)
    assert 'sales.submit_quote' not in entries


def test_session_restart_and_idempotent_start_replay(logged):
    c,app=logged;key=str(uuid4());first=post(c,'/executions',START,key)
    old_cookie=c.cookies['verityops_session']
    settings=app.state.core.settings;app.state.core.close()
    other=create_operator_app(settings,OperatorSettings(SECRET),coordinator_factory=ManualCoordinator)
    with TestClient(other,base_url=ORIGIN) as new:
        new.headers['origin']=ORIGIN;new.cookies.set('verityops_session',old_cookie,path='/api/v1')
        assert new.get('/api/v1/agents').status_code==401
        response=new.post('/api/v1/session',json={'bootstrap_secret':SECRET})
        new.headers['x-csrf-token']=response.json()['csrf_token']
        replay=post(new,'/executions',START,key)
        assert replay.status_code==202 and replay.json()==first.json()
        assert other.state.coordinator.starts==[]
        assert new.get('/api/v1/executions/'+first.json()['execution_id']).json()['status']=='interrupted'


def test_resume_expiry_after_entry_rolls_back(logged,entries,monkeypatch):
    c,app=logged;_,a=pending(logged);assert decide(c,a).status_code==202
    original=_sales._dispatch
    def expired(*args):
        output=original(*args)
        if args[1]=='sales.submit_quote':app.state.core._approval_deadlines[a['approval_id']]=time.monotonic()-1
        return output
    monkeypatch.setattr(_sales,'_dispatch',expired)
    result=app.state.coordinator.drain()[0]
    assert result.kind=='execution_failed' and result.effect=='ALLOW'
    assert entries.count('sales.submit_quote')==1
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT status FROM quotes').fetchone()[0]=='draft'
        assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==2
        assert db.execute("SELECT status FROM actions WHERE action_id=?",(a['action_id'],)).fetchone()[0]=='failed'


@pytest.mark.parametrize('failure',['receipt','decision','completion','consumed_event'])
def test_submission_atomic_failure_points(logged,entries,failure):
    c,app=logged;_,a=pending(logged);assert decide(c,a).status_code==202
    clauses={
        'receipt':"CREATE TRIGGER fail BEFORE INSERT ON tool_receipts WHEN NEW.tool_id='sales.submit_quote' BEGIN SELECT RAISE(ABORT,'injected'); END",
        'decision':"CREATE TRIGGER fail BEFORE INSERT ON decisions WHEN NEW.stage='resume' BEGIN SELECT RAISE(ABORT,'injected'); END",
        'completion':"CREATE TRIGGER fail BEFORE INSERT ON events WHEN NEW.event_type='tool.completed' BEGIN SELECT RAISE(ABORT,'injected'); END",
        'consumed_event':"CREATE TRIGGER fail BEFORE INSERT ON events WHEN NEW.event_type='approval.consumed' BEGIN SELECT RAISE(ABORT,'injected'); END"}
    with app.state.core.db.transaction() as db:db.execute(clauses[failure])
    result=app.state.coordinator.drain()[0]
    assert result.kind==('indeterminate' if failure=='decision' else 'execution_failed')
    assert entries.count('sales.submit_quote')==(0 if failure=='decision' else 1)
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT status FROM quotes').fetchone()[0]=='draft'
        assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==2
        assert db.execute('SELECT status FROM approvals').fetchone()[0]!='consumed'


def test_auth_and_input_canaries_never_persist(api,caplog):
    c,app=api;canary='private-input-canary'
    assert c.post('/api/v1/session',json={'bootstrap_secret':canary}).status_code==401
    login=c.post('/api/v1/session',json={'bootstrap_secret':SECRET})
    c.headers['x-csrf-token']=login.json()['csrf_token']
    assert post(c,'/executions',{**START,'instruction_text':canary}).status_code==202
    with app.state.core.db.connection() as db:
        dump='\n'.join(db.iterdump())
        assert canary not in dump and SECRET not in dump and login.json()['csrf_token'] not in dump
    assert canary not in caplog.text and SECRET not in caplog.text
    assert c.get('/api/v1/security-events').json()['items']


@pytest.mark.parametrize('phase',['before_commit','after_commit'])
def test_process_crash_reconciliation(tmp_path,phase):
    import os
    import subprocess
    import sys
    from pathlib import Path
    settings=Settings(database_path=str(tmp_path/'crash.sqlite3'))
    Core(settings).initialize()
    script='''
import os,sys
from verityops.core import Core
from verityops.schemas import Settings
core=Core(Settings(database_path=sys.argv[1]));core.start()
args=dict(lead_id='lead-001',sku='sku-001',quantity=2,discount_bps=1000)
context=core.create_execution(args)
original=core.db.commit
phase=sys.argv[2]
def crash(c):
    has_receipt=c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]>0
    if has_receipt and phase=='before_commit':os._exit(37)
    original(c)
    if has_receipt and phase=='after_commit':os._exit(38)
core.db.commit=crash
core.submit_proposal(context,dict(tool_id='sales.create_quote_draft',arguments=args))
os._exit(99)
'''
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).parents[1]))
    completed=subprocess.run([sys.executable,'-c',script,settings.database_path,phase],env=env,capture_output=True,timeout=10)
    assert completed.returncode==(37 if phase=='before_commit' else 38),completed.stderr.decode()
    core=Core(settings);core.start()
    try:
        with core.db.connection() as db:
            expected=0 if phase=='before_commit' else 1
            assert db.execute('SELECT count(*) FROM quotes').fetchone()[0]==expected
            assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==expected
            assert db.execute('SELECT status FROM executions').fetchone()[0]=='interrupted'
            if expected:
                assert db.execute('SELECT effect FROM decisions').fetchone()[0]=='ALLOW'
                assert db.execute('SELECT status FROM actions').fetchone()[0]=='succeeded'
            else:assert db.execute('SELECT status FROM actions').fetchone()[0]=='interrupted'
    finally:core.close()


def test_resume_lost_commit_ack_does_not_repeat(logged,entries,monkeypatch):
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    core=app.state.core;original=core.db.commit
    def lose(db):
        original(db)
        if db.execute("SELECT count(*) FROM approvals WHERE status='consumed'").fetchone()[0]:
            raise sqlite3.OperationalError('ack lost')
    monkeypatch.setattr(core.db,'commit',lose)
    result=app.state.coordinator.drain()[0]
    assert result.kind=='outcome_unknown' and not core.ready
    with core.db.connection() as db:
        assert db.execute('SELECT status FROM quotes').fetchone()[0]=='submitted'
        assert db.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==3
        assert db.execute('SELECT status FROM approvals').fetchone()[0]=='consumed'
    again=core.resume_action(RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=core.epoch),a['action_id'])
    assert again.kind=='indeterminate' and entries.count('sales.submit_quote')==1


def test_idempotency_atomic_with_failed_start_record(logged):
    c,app=logged
    with app.state.core.db.transaction() as db:
        db.execute("CREATE TRIGGER fail_idempotency BEFORE INSERT ON api_idempotency BEGIN SELECT RAISE(ABORT,'injected'); END")
    assert post(c,'/executions',START).status_code==503
    assert app.state.coordinator.starts==[]
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT count(*) FROM executions').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM api_idempotency').fetchone()[0]==0


def test_replay_authentication_and_csrf_rechecked(logged):
    c,app=logged;key=str(uuid4());assert post(c,'/executions',START,key).status_code==202
    del c.headers['x-csrf-token']
    assert post(c,'/executions',START,key).status_code==403
    c.cookies.clear()
    assert post(c,'/executions',START,key).status_code==401


def test_resume_context_cannot_mutate_another_run(logged,entries):
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    core=app.state.core
    wrong=RunContext(execution_id=eid,agent_id='different-agent',process_epoch=core.epoch)
    assert core.resume_action(wrong,a['action_id']).kind=='indeterminate'
    with core.db.connection() as db:
        assert db.execute('SELECT status FROM executions').fetchone()[0]=='waiting_approval'
        assert db.execute('SELECT status FROM approvals').fetchone()[0]=='approved'
    assert 'sales.submit_quote' not in entries


def test_read_surfaces_do_not_disclose_raw_notes(logged):
    c,app=logged;eid,a=pending(logged)
    for path in ('/executions/'+eid,'/executions/'+eid+'/actions','/executions/'+eid+'/events','/approvals/'+a['approval_id']):
        response=c.get('/api/v1'+path)
        assert response.status_code==200
        assert 'Synthetic prospect.' not in response.text and SECRET not in response.text


@pytest.mark.parametrize('path',[
    '/security-events?reason_code=INVENTED_PERMISSION',
    '/security-events?event_type=made.up',
    '/policies/'+('a'*97),
    '/agents/BadAgentID',
    '/agents?cursor=bad',
    '/executions?status=unknown',
])
def test_invalid_read_filters_and_identifiers(logged,path):
    assert logged[0].get('/api/v1'+path).status_code==422


def test_valid_unobserved_event_type_and_filtered_cursor(logged):
    c,app=logged;pending(logged)
    response=c.get('/api/v1/security-events?event_type=recovery.exhausted').json()
    assert response['items']==[] and response['next_after_seq']>0
    following=c.get('/api/v1/security-events',params={'event_type':'recovery.exhausted','after_seq':response['next_after_seq']}).json()
    assert following['items']==[] and following['next_after_seq']==response['next_after_seq']


def test_bad_host_origin_and_body_errors_are_sanitized_and_audited(logged):
    c,app=logged
    assert c.get('/api/v1/agents',headers={'host':'secret-canary.invalid'}).status_code==403
    assert c.post('/api/v1/executions',content='secret-canary-body',headers={'content-type':'application/json'}).status_code==400
    with app.state.core.db.connection() as db:
        rows=db.execute("SELECT payload FROM events WHERE event_type='security.request_rejected'").fetchall()
        assert len(rows)>=2
        assert 'secret-canary' not in str([r[0] for r in rows])


def test_cli_serve_is_loopback_only_without_starting_server(monkeypatch,tmp_path):
    import sys
    import uvicorn
    from verityops.__main__ import main
    calls=[]
    monkeypatch.setenv('VERITYOPS_OPERATOR_SECRET',SECRET)
    monkeypatch.setattr(sys,'argv',['verityops','serve','--database',str(tmp_path/'unused.sqlite3')])
    monkeypatch.setattr(uvicorn,'run',lambda *args,**kwargs:calls.append(kwargs))
    main()
    assert calls==[{'host':'127.0.0.1','port':8000,'workers':1,'access_log':False,'proxy_headers':False,'log_level':'warning'}]
    assert not (tmp_path/'unused.sqlite3').exists()


def test_missing_scope_facts_is_indeterminate_not_allow(logged,entries):
    c,app=logged;_,a=pending(logged);assert decide(c,a).status_code==202
    # Missing facts are represented via a controlled resolver failure; FK integrity remains intact.
    original=app.state.core._facts
    def missing(*args):
        facts=original(*args);facts.pop('lead',None);return facts
    app.state.core._facts=missing
    result=app.state.coordinator.drain()[0]
    assert result.kind=='indeterminate' and result.effect=='INDETERMINATE'
    assert result.reason_codes==('FACTS_UNAVAILABLE',)
    assert 'sales.submit_quote' not in entries


def test_duplicate_resume_is_serialized(logged,entries):
    c,app=logged;eid,a=pending(logged);assert decide(c,a).status_code==202
    core=app.state.core;ctx=RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=core.epoch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:core.resume_action(ctx,a['action_id']),range(2)))
    assert sorted(r.kind for r in results)==['executed','recorded_outcome']
    assert entries.count('sales.submit_quote')==1


def test_key_is_scoped_to_concrete_resource_path(logged):
    c,app=logged;eid,a=pending(logged);key=str(uuid4())
    assert decide(c,a,'reject',key).status_code==200
    other=post(c,'/executions',START).json()['execution_id'];app.state.coordinator.drain()
    b=c.get('/api/v1/executions/'+other).json()['pending_approval']
    assert decide(c,b,'reject',key).status_code==200
    with app.state.core.db.connection() as db:
        assert db.execute('SELECT count(*) FROM api_idempotency WHERE key=?',(key,)).fetchone()[0]==2


def test_secure_cookie_for_https_origin(tmp_path):
    settings=Settings(database_path=str(tmp_path/'https.sqlite3'));Core(settings).initialize()
    origin='https://127.0.0.1:8000'
    app=create_operator_app(settings,OperatorSettings(SECRET,origin),coordinator_factory=ManualCoordinator)
    with TestClient(app,base_url=origin) as client:
        response=client.post('/api/v1/session',json={'bootstrap_secret':SECRET},headers={'origin':origin})
        assert response.status_code==201
        assert 'secure' in response.headers['set-cookie'].lower()


def test_no_policy_edit_or_generic_dispatch(logged):
    c,app=logged
    assert c.post('/api/v1/policies/sales-policy-v1',json={'default_effect':'ALLOW'}).status_code==405
    assert c.post('/api/v1/tools/execute',json={'tool_id':'sales.submit_quote'}).status_code==404
    with app.state.core.db.connection() as db:
        policy=json.loads(db.execute('SELECT content_json FROM policies').fetchone()[0])
        assert policy['default_effect']=='DENY'


def test_terminal_cancel_replay_and_immutability(logged):
    c,app=logged;eid,_=pending(logged);key=str(uuid4())
    first=post(c,'/executions/'+eid+'/cancel',{},key)
    assert first.status_code==200
    assert post(c,'/executions/'+eid+'/cancel',{},key).json()==first.json()
    assert post(c,'/executions/'+eid+'/cancel',{}).status_code==409
    assert c.get('/api/v1/executions/'+eid).json()['status']=='cancelled'


def test_pending_resume_cannot_self_approve(logged,entries):
    c,app=logged;eid,a=pending(logged)
    result=app.state.core.resume_action(RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=app.state.core.epoch),a['action_id'])
    assert result.effect=='REQUIRE_APPROVAL' and result.kind=='approval_required'
    assert 'sales.submit_quote' not in entries
    assert c.get('/api/v1/approvals/'+a['approval_id']).json()['status']=='pending'


@pytest.mark.parametrize('field,value',[
    ('agent_id','other'),('execution_id',str(uuid4())),('action_id',str(uuid4())),
    ('process_epoch',str(uuid4())),('tool_id','sales.get_lead'),('max_uses',2),
    ('tool_schema_digest','0'*64),('policy_digest','0'*64),('manifest_digest','0'*64),
    ('issued_at','2099-01-01T00:00:00.000Z'),('extra_permission',True),
])
def test_each_scope_binding_recomputed(logged,entries,field,value):
    c,app=logged;_,a=pending(logged)
    with app.state.core.db.transaction() as db:
        scope=json.loads(db.execute('SELECT scope_json FROM approvals').fetchone()[0])
        scope[field]=value
        changed=digest(scope)
        db.execute('UPDATE approvals SET scope_json=?,scope_digest=?',(json.dumps(scope),changed))
    # Even a digest-consistent substituted scope is not a grant: trusted facts must match.
    a['scope_digest']=changed
    assert decide(c,a).status_code==409
    assert 'sales.submit_quote' not in entries


def test_approved_flag_without_operator_decision_is_not_permission(logged,entries):
    c,app=logged;eid,a=pending(logged)
    with app.state.core.db.transaction() as db:
        db.execute("UPDATE approvals SET status='approved' WHERE approval_id=?",(a['approval_id'],))
    result=app.state.core.resume_action(RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=app.state.core.epoch),a['action_id'])
    assert result.effect=='DENY' and result.reason_codes==('APPROVAL_STALE',)
    assert 'sales.submit_quote' not in entries
    with app.state.core.db.connection() as db:assert db.execute('SELECT status FROM quotes').fetchone()[0]=='draft'


@pytest.mark.parametrize('scenario',[
    'create_active','create_terminal','proposal','resume','expire','api_cancel','api_approve','api_start',
])
@pytest.mark.parametrize('repetition',range(3))
def test_readiness_fence_races(logged,monkeypatch,scenario,repetition):
    client,app=logged;eid,approval=pending(logged);core=app.state.core
    ctx=RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=core.epoch)
    api=scenario.startswith('api_')
    if not api:assert decide(client,approval).status_code==202
    with core.db.transaction() as c:
        if api:
            c.execute("CREATE TRIGGER fail_guard BEFORE INSERT ON events WHEN NEW.event_type='runtime.guard_failed' BEGIN SELECT RAISE(ABORT,'isolated'); END")
        elif scenario!='create_terminal':
            c.execute("CREATE TRIGGER fail_reconstruction BEFORE INSERT ON decisions WHEN NEW.stage='failure_reconstruction' BEGIN SELECT RAISE(ABORT,'isolated'); END")
    a_entered=Event();b_waiting=Event();a_done=Event();results={};entries=[];fault_reached=[]
    original_connection=core.db.connection;original_dispatch=_sales._dispatch
    original_live=core._live;original_commit=core.db.commit
    def boundary():
        if current_thread().name=='request-A' or b_waiting.is_set():return
        assert core.ready
        b_waiting.set()
    class Proxy:
        def __init__(self,c):self.c=c
        def __getattr__(self,k):return getattr(self.c,k)
        def execute(self,sql,*args):
            if current_thread().name!='request-A' and sql.strip().upper()=='BEGIN IMMEDIATE':
                # On the old implementation, pause B after its readiness check.
                if not b_waiting.is_set():boundary()
                assert a_done.wait(10)
            return self.c.execute(sql,*args)
    @contextmanager
    def connection():
        with original_connection() as c:yield Proxy(c)
    if hasattr(core,'_serialized'):
        original_serialized=core._serialized
        @contextmanager
        def serialized():
            # New implementation: B waits at F, before it can acquire SQLite.
            boundary()
            with original_serialized():yield
        monkeypatch.setattr(core,'_serialized',serialized)
    def live(*args,**kwargs):
        if api and current_thread().name=='request-A' and not a_entered.is_set():
            a_entered.set();assert b_waiting.wait(10)
            fault_reached.append(True)
        return original_live(*args,**kwargs)
    def dispatch(permit,tool,args,run,aid,facts):
        effect=permit.connection.execute('SELECT effect FROM decisions WHERE action_id=? ORDER BY evaluation_no DESC',(aid,)).fetchone()[0]
        entries.append((current_thread().name,tool,effect,core.ready))
        output=original_dispatch(permit,tool,args,run,aid,facts)
        if current_thread().name=='request-A':
            a_entered.set();assert b_waiting.wait(10)
            fault_reached.append(True);raise RuntimeError('isolated')
        return output
    def commit(c):
        if scenario=='create_terminal' and current_thread().name=='request-A' and c.execute("SELECT count(*) FROM decisions WHERE stage='failure_reconstruction'").fetchone()[0]:
            original_commit(c);raise sqlite3.OperationalError('isolated reconstruction acknowledgement loss')
        original_commit(c)
    def request_a():
        try:
            result=(core.submit_proposal(ctx,{'tool_id':'sales.get_lead','arguments':{'lead_id':'lead-001'}}) if api else core.resume_action(ctx,approval['action_id']))
            results['A']=result
            with core.db.connection() as c:results['before_B']=tuple(c.iterdump())
            if scenario=='expire':core._approval_deadlines[approval['approval_id']]=0
        except BaseException as e:results['A_exception']=e
        finally:a_done.set()
    def request_b():
        try:
            if scenario.startswith('create'):results['B']=core.create_execution(PARAMS)
            elif scenario=='proposal':results['B']=core.submit_proposal(ctx,{'tool_id':'sales.get_lead','arguments':{'lead_id':'lead-001'}})
            elif scenario=='resume':results['B']=core.resume_action(ctx,approval['action_id'])
            elif scenario=='expire':results['B']=core.expire()
            elif scenario=='api_cancel':results['B']=post(client,'/executions/'+eid+'/cancel',{})
            elif scenario=='api_approve':results['B']=decide(client,approval)
            else:results['B']=post(client,'/executions',START)
        except BaseException as e:results['B_exception']=e
    monkeypatch.setattr(core.db,'connection',connection)
    monkeypatch.setattr(core,'_live',live)
    monkeypatch.setattr(core.db,'commit',commit)
    monkeypatch.setattr(_sales,'_dispatch',dispatch)
    a=Thread(target=request_a,name='request-A',daemon=True);b=Thread(target=request_b,name='request-B',daemon=True)
    a.start()
    try:
        assert a_entered.wait(10)
        b.start();a.join(10);b.join(10)
        assert not a.is_alive() and not b.is_alive(),'Deadlock at readiness/SQLite boundary'
        assert 'A_exception' not in results,results.get('A_exception')
        assert fault_reached==[True] and b_waiting.is_set()
        assert not core.ready and results['A'].audit_persisted is False
        assert entries==([] if api else [('request-A','sales.submit_quote','ALLOW',True)])
        if scenario.startswith('create'):
            assert isinstance(results.get('B_exception'),CoreError) and results['B_exception'].code=='NOT_READY'
        elif scenario in ('proposal','resume'):
            assert 'B_exception' not in results
            assert results['B'].kind=='indeterminate' and results['B'].audit_persisted is False
        elif api:
            assert 'B_exception' not in results
            assert results['B'].status_code==503 and results['B'].json()['error']['code']=='NOT_READY'
        else:assert results['B'] is None
        with core.db.connection() as c:assert tuple(c.iterdump())==results['before_B'],'Late ordinary mutation crossed the readiness fence'
        assert len(app.state.coordinator.resumes)==(0 if api else 1)
    finally:
        a_done.set()
        # Events, never sleeps, release a failed harness before fixture teardown.
        b_waiting.set();a.join(10)
        if b.ident is not None:b.join(10)


@pytest.mark.parametrize('failure',['rejection','sqlite','unexpected'])
def test_async_failure_paths_do_not_block_event_loop(logged,monkeypatch,failure):
    from threading import get_ident
    from verityops import views
    client,app=logged;core=app.state.core
    loop_thread=client.portal.call(get_ident);owner=get_ident()
    waiting=Event();health_done=Event();errors=[];responses={};loop_acquisitions=[]
    original=core._serialized
    @contextmanager
    def serialized():
        if get_ident()==loop_thread:
            loop_acquisitions.append(True)
            raise AssertionError('Blocking thread fence acquired on ASGI loop')
        if get_ident()!=owner:waiting.set()
        with original():yield
    monkeypatch.setattr(core,'_serialized',serialized)
    if failure!='rejection':
        def broken(*args,**kwargs):
            if failure=='sqlite':raise sqlite3.OperationalError('isolated')
            raise RuntimeError('isolated')
        monkeypatch.setattr(views,'agent',broken)
    def request_failure():
        try:
            responses['failure']=client.get('/api/v1/agents/sales-agent',headers={'host':'bad.example'} if failure=='rejection' else {})
        except BaseException as e:errors.append(e)
    def health():
        try:responses['health']=client.get('/api/v1/health')
        except BaseException as e:errors.append(e)
        finally:health_done.set()
    bad=Thread(target=request_failure,daemon=True);heartbeat=Thread(target=health,daemon=True)
    try:
        with core.mutation_scope():
            bad.start();assert waiting.wait(3),'Failure path did not reach worker fence'
            heartbeat.start();assert health_done.wait(3),'Contended thread lock blocked event loop'
            assert responses['health'].status_code==200
            assert loop_acquisitions==[]
    finally:
        if bad.ident is not None:bad.join(5)
        if heartbeat.ident is not None:heartbeat.join(5)
    assert errors==[] and not bad.is_alive() and not heartbeat.is_alive()
    assert responses['failure'].status_code==(403 if failure=='rejection' else 503)
    assert core.ready is (failure=='rejection')
