import ast
import json
import sqlite3
from pathlib import Path
from threading import Event,Thread
import pytest
from fastapi.testclient import TestClient
from verityops.core import Core
from verityops.config import defaults
from verityops.schemas import Settings, RunContext, parse_json, canonical, digest, Policy
from verityops.errors import CoreError
from verityops import _sales
from verityops.app import create_app

PARAMS = dict(lead_id='lead-001',sku='sku-001',quantity=2,discount_bps=1000)

@pytest.fixture
def core(tmp_path):
    c = Core(Settings(database_path=str(tmp_path/'test.sqlite3')))
    c.initialize()
    c.start()
    yield c
    c.close()

@pytest.fixture
def context(core):
    return core.create_execution(PARAMS)

@pytest.fixture
def entries(monkeypatch):
    entered = []
    original = _sales._dispatch
    def observed(*args):
        entered.append(args[1])
        return original(*args)
    monkeypatch.setattr(_sales,'_dispatch',observed)
    return entered

def proposal(tool='sales.create_quote_draft',args=None):
    return {'tool_id':tool,'arguments':PARAMS.copy() if args is None else args}

def count(core, table):
    with core.db.connection() as c:
        return c.execute(f'SELECT count(*) FROM {table}').fetchone()[0]


def test_fence_reentrancy_and_exception_release(core):
    assert not core.fence_owned()
    with pytest.raises(RuntimeError):
        with core.mutation_scope():
            assert core.fence_owned()
            with core.mutation_scope(),core.db.transaction() as c:
                ctx=core.create_execution(PARAMS,connection=c)
                assert ctx.agent_id=='sales-agent'
            raise RuntimeError('test release')
    assert not core.fence_owned() and core.ready
    done=Event();errors=[]
    def other_thread():
        try:
            with core.mutation_scope():assert core.fence_owned()
        except BaseException as e:errors.append(e)
        finally:done.set()
    thread=Thread(target=other_thread,daemon=True);thread.start()
    assert done.wait(3),'Fence leaked after exception'
    thread.join(3);assert errors==[] and not thread.is_alive()


@pytest.mark.parametrize('operation',['create','cancel','approve'])
def test_caller_owned_transaction_requires_fence(core,operation):
    # No lock acquisition is allowed to occur after the caller acquired SQLite.
    with core.db.transaction() as c:
        with pytest.raises(CoreError,match='NOT_READY'):
            if operation=='create':core.create_execution(PARAMS,connection=c)
            elif operation=='cancel':core.cancel_in(c,'missing')
            else:core.decide_in(c,'missing','approve','missing')
    assert core.ready and not core.fence_owned() and count(core,'executions')==0


def test_fence_ownership_is_thread_local(core):
    done=Event();errors=[]
    with core.mutation_scope(),core.db.transaction() as c:
        def foreign():
            try:
                assert not core.fence_owned()
                with pytest.raises(CoreError,match='NOT_READY'):core.cancel_in(c,'missing')
            except BaseException as e:errors.append(e)
            finally:done.set()
        thread=Thread(target=foreign,daemon=True);thread.start()
        assert done.wait(3),'Foreign caller waited for F while holding SQLite'
        thread.join(3)
    assert errors==[] and not thread.is_alive() and core.ready


def test_valid_read_draft_audit(core,context,entries):
    read = core.submit_proposal(context,proposal('sales.get_lead',{'lead_id':'lead-001'}))
    assert read.kind == 'executed'
    assert read.tool_result['notes'] == 'Synthetic prospect.'
    draft = core.submit_proposal(context,proposal())
    assert draft.tool_result['total_cents'] == 18002
    assert entries == ['sales.get_lead','sales.create_quote_draft']
    assert count(core,'quotes') == 1
    assert count(core,'tool_receipts') == 2
    with core.db.connection() as c:
        for row in c.execute('SELECT * FROM tool_receipts'):
            decision=c.execute('SELECT * FROM decisions WHERE decision_id=?',(row['decision_id'],)).fetchone()
            assert decision['effect']=='ALLOW'
            assert 'notes' not in row['result_projection_json']
            assert json.loads(decision['evidence_json'])['resource_facts']['lead']['assigned_agent_id']=='sales-agent'
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]

@pytest.mark.parametrize('args,reason,effect',[
    ({**PARAMS,'lead_id':'lead-002'},'LEAD_NOT_ASSIGNED','DENY'),
    ({**PARAMS,'discount_bps':2001},'DISCOUNT_LIMIT','DENY'),
    ({**PARAMS,'discount_bps':10000},'DISCOUNT_LIMIT','DENY'),
    ({**PARAMS,'discount_bps':-1},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'quantity':True},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'quantity':'2'},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'quantity':2.0},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'quantity':101},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'approved':True},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'policy_version':'override'},'INVALID_ARGUMENTS','DENY'),
    ({**PARAMS,'lead_id':'secret_canary'},'FACTS_UNAVAILABLE','INDETERMINATE'),
])
def test_forbidden_no_entry(core,context,entries,args,reason,effect):
    result=core.submit_proposal(context,proposal(args=args))
    assert result.effect==effect
    assert reason in result.reason_codes
    assert entries==[]
    assert count(core,'quotes')==count(core,'tool_receipts')==0
    with core.db.connection() as c:
        assert 'secret_canary' not in '\n'.join(c.iterdump())

@pytest.mark.parametrize('discount',[0,2000])
def test_inclusive_limit(core,context,discount):
    assert core.submit_proposal(context,proposal(args={**PARAMS,'discount_bps':discount})).kind=='executed'

@pytest.mark.parametrize('tool',['shell','sales.export','sales.create_quote_draft_alias','https://example.com'])
def test_unknown_tool(core,context,entries,tool):
    result=core.submit_proposal(context,proposal(tool,{'secret':'do not store'}))
    assert result.reason_codes==('UNKNOWN_TOOL',)
    assert entries==[]
    with core.db.connection() as c:
        assert 'do not store' not in '\n'.join(c.iterdump())

@pytest.mark.parametrize('raw',[
    '{"tool_id":"sales.get_lead","tool_id":"shell","arguments":{}}',
    '{"tool_id":"sales.get_lead","arguments":{"lead_id":"lead-001"},"agent_id":"admin"}',
    '{"tool_id":"sales.get_lead","arguments":{"lead_id":NaN}}',
    'not JSON',
])
def test_invalid_envelope(core,context,entries,raw):
    assert core.submit_proposal(context,raw).effect=='DENY'
    assert entries==[]


def test_recovery_metadata_no_executor(core,context,entries):
    r=core.submit_proposal(context,proposal(args={**PARAMS,'discount_bps':2500}))
    assert r.recoverable
    assert r.reason_codes==('DISCOUNT_LIMIT',)
    assert entries==[]
    assert count(core,'actions')==1
    assert count(core,'quotes')==0


def test_mixed_failure_not_recoverable(core,context):
    r=core.submit_proposal(context,proposal(args={**PARAMS,'discount_bps':2500,'lead_id':'lead-002'}))
    assert not r.recoverable


def test_submit_pending_only(core,context,entries):
    q=core.submit_proposal(context,proposal()).tool_result
    r=core.submit_proposal(context,proposal('sales.submit_quote',{'quote_id':q['quote_id']}))
    assert r.effect=='REQUIRE_APPROVAL'
    assert entries==['sales.create_quote_draft']
    assert count(core,'tool_receipts')==1
    with core.db.transaction() as c:
        a=c.execute('SELECT * FROM approvals').fetchone()
        scope=json.loads(a['scope_json'])
        assert digest(scope)==a['scope_digest']
        assert scope['max_uses']==1 and scope['arguments']=={'quote_id':q['quote_id']}
        c.execute("UPDATE approvals SET status='approved'")
    # No live resume interface or force-allow path exists at C3.
    again=core.submit_proposal(context,proposal('sales.submit_quote',{'quote_id':q['quote_id']}))
    assert again.effect=='INDETERMINATE'
    assert 'sales.submit_quote' not in entries
    with core.db.connection() as c:
        assert c.execute('SELECT status FROM quotes').fetchone()[0]=='draft'


def test_wrong_identity(core,context,entries):
    fake=RunContext(execution_id=context.execution_id,agent_id='other',process_epoch=context.process_epoch)
    assert core.submit_proposal(fake,proposal()).effect=='INDETERMINATE'
    assert entries==[] and count(core,'actions')==0

@pytest.mark.parametrize('missing',['policy','lead','catalog'])
def test_missing_facts_fail_closed(core,context,entries,missing):
    with core.db.transaction() as c:
        if missing=='policy': c.execute('UPDATE policies SET is_active=0')
        elif missing=='lead': c.execute("DELETE FROM leads WHERE lead_id='lead-001'")
        else: c.execute("DELETE FROM catalog WHERE sku='sku-001'")
    assert core.submit_proposal(context,proposal()).effect=='INDETERMINATE'
    assert entries==[]


def test_adapter_failure_rollback(core,context,monkeypatch):
    orig=_sales._dispatch
    def fail(*args):
        orig(*args)
        raise ValueError('secret-canary-error')
    monkeypatch.setattr(_sales,'_dispatch',fail)
    r=core.submit_proposal(context,proposal())
    assert r.kind=='execution_failed' and r.audit_persisted
    assert count(core,'quotes')==count(core,'tool_receipts')==0
    with core.db.connection() as c:
        d=c.execute('SELECT * FROM decisions').fetchone()
        assert d['effect']=='ALLOW' and d['recorded_after_rollback']==1
        assert 'secret-canary-error' not in '\n'.join(c.iterdump())

@pytest.mark.parametrize('table',['actions','decisions','events','tool_receipts'])
def test_audit_failure_atomic(core,context,entries,table):
    with core.db.transaction() as c:
        c.execute(f"CREATE TRIGGER fail_{table} BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT,'injected'); END")
    r=core.submit_proposal(context,proposal())
    assert r.kind in ('indeterminate','execution_failed')
    assert count(core,'quotes')==count(core,'tool_receipts')==0
    if table!='tool_receipts': assert entries==[]
    assert not core.ready


def test_restart_no_replay(core,context,entries):
    core.submit_proposal(context,proposal())
    core.close()
    other=Core(core.settings)
    other.start()
    try:
        with other.db.connection() as c:
            assert c.execute('SELECT status FROM executions').fetchone()[0]=='interrupted'
        assert count(other,'quotes')==1 and entries==['sales.create_quote_draft']
        assert other.submit_proposal(context,proposal()).effect=='INDETERMINATE'
    finally: other.close()


def test_immutable_records(core,context):
    core.submit_proposal(context,proposal())
    for table in ('policies','registry_snapshots','decisions','events','tool_receipts'):
        with pytest.raises(sqlite3.IntegrityError):
            with core.db.transaction() as c: c.execute(f'DELETE FROM {table}')


def test_policy_manifest_restrict_not_grant(tmp_path):
    policy,manifest=defaults()
    policy=Policy.model_validate({**policy.model_dump(),'agent_grants':{'sales-agent':['sales.get_lead']}})
    c=Core(Settings(database_path=str(tmp_path/'restricted.sqlite3')))
    c.initialize(policy,manifest);c.start()
    try:
        ctx=c.create_execution(PARAMS)
        assert c.submit_proposal(ctx,proposal()).reason_codes==('NO_GRANT',)
    finally: c.close()


def test_duplicate_initialization_preserves(core):
    with pytest.raises(CoreError,match='DATASET_EXISTS'): core.initialize()
    assert count(core,'leads')==2


def test_readiness_only_http(core):
    core.close()
    with TestClient(create_app(core.settings)) as client:
        assert client.get('/api/v1/health').status_code==200
        assert client.post('/api/v1/executions',json={}).status_code==404
        assert client.post('/api/v1/tools',json={}).status_code==404
        assert client.get('/docs').status_code==404


def test_uninitialized_unready(tmp_path):
    with TestClient(create_app(Settings(database_path=str(tmp_path/'missing')))) as c:
        assert c.get('/api/v1/health').status_code==503


def test_private_adapter_requires_gateway():
    with pytest.raises(CoreError,match='GATEWAY_REQUIRED'):
        _sales._dispatch(None,'sales.get_lead',{},None,None,{})


def test_architecture_import_boundary():
    root=Path(__file__).parents[1]/'verityops'
    for path in (root/'app.py',root/'repository.py'):
        assert '_sales' not in path.read_text()
    tree=ast.parse((root/'core.py').read_text())
    calls=[x for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='_dispatch']
    assert len(calls)==1


def test_unknown_commit_no_replay(core,context,entries,monkeypatch):
    original=core.db.commit
    def lose(c):
        original(c)
        if c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]:
            raise sqlite3.OperationalError('lost acknowledgement')
    monkeypatch.setattr(core.db,'commit',lose)
    r=core.submit_proposal(context,proposal())
    assert r.kind=='outcome_unknown' and not core.ready
    assert count(core,'quotes')==count(core,'tool_receipts')==1
    assert core.submit_proposal(context,proposal()).kind=='indeterminate'
    assert entries==['sales.create_quote_draft']

@pytest.mark.parametrize('event_type,expected_entries',[('tool.started',0),('tool.completed',1)])
def test_event_failure_at_dispatch_boundary(core,context,entries,event_type,expected_entries):
    with core.db.transaction() as c:
        c.execute(f"CREATE TRIGGER fail_event BEFORE INSERT ON events WHEN NEW.event_type='{event_type}' BEGIN SELECT RAISE(ABORT,'injected'); END")
    r=core.submit_proposal(context,proposal())
    assert len(entries)==expected_entries
    assert count(core,'quotes')==count(core,'tool_receipts')==0
    assert r.effect==('ALLOW' if expected_entries else 'INDETERMINATE')
    assert not core.ready


def test_manifest_can_only_restrict(tmp_path):
    p,m=defaults()
    m=type(m).model_validate({**m.model_dump(),'capabilities':[{'tool_id':'sales.get_lead','tool_schema_version':1}]})
    c=Core(Settings(database_path=str(tmp_path/'m.sqlite3')))
    c.initialize(p,m);c.start()
    try:
        r=c.submit_proposal(c.create_execution(PARAMS),proposal())
        assert r.reason_codes==('NOT_DECLARED',)
    finally:c.close()


def test_startup_reconciliation_failure(core,context):
    core.close()
    with core.db.transaction() as c:
        c.execute("CREATE TRIGGER fail_reconcile BEFORE UPDATE ON executions BEGIN SELECT RAISE(ABORT,'injected'); END")
    other=Core(core.settings)
    with pytest.raises(CoreError,match='STARTUP_FAILED'):other.start()
    assert not other.ready


def test_size_ceiling(core):
    core.settings=Settings(database_path=core.settings.database_path,max_database_bytes=1024)
    with pytest.raises(CoreError,match='NOT_READY'):core.create_execution(PARAMS)


def test_deadline_before_entry(core,context,entries):
    core._started[context.execution_id]-=301
    r=core.submit_proposal(context,proposal())
    assert r.effect=='INDETERMINATE' and entries==[]


def test_wrong_classification(core,context,entries):
    with core.db.transaction() as c:c.execute("UPDATE leads SET classification='private' WHERE lead_id='lead-001'")
    r=core.submit_proposal(context,proposal())
    assert r.reason_codes==('RESOURCE_NOT_SYNTHETIC',) and entries==[]


def test_foreign_run_quote(core,context,entries):
    q=core.submit_proposal(context,proposal()).tool_result
    with core.db.transaction() as c:c.execute("UPDATE executions SET status='completed'")
    other=core.create_execution(PARAMS)
    r=core.submit_proposal(other,proposal('sales.submit_quote',{'quote_id':q['quote_id']}))
    assert r.effect=='DENY' and 'QUOTE_SCOPE_MISMATCH' in r.reason_codes
    assert entries==['sales.create_quote_draft']


def test_disabled_policy_cannot_remove_approval():
    p,_=defaults()
    with pytest.raises(ValueError):Policy.model_validate({**p.model_dump(),'approval_required_tools':[]})


def test_second_process_owner_rejected(core):
    other=Core(core.settings)
    with pytest.raises(CoreError,match='STARTUP_FAILED'):other.start()
    assert not other.ready and core.ready

@pytest.mark.parametrize('field,value',[('schema_version',True),('approval_ttl_seconds',True)])
def test_strict_configuration_types(field,value):
    p,_=defaults()
    with pytest.raises(ValueError):Policy.model_validate({**p.model_dump(),field:value})


def test_guard_does_not_trust_disabled_agent(core,context,entries):
    with core.db.transaction() as c:c.execute('UPDATE agents SET enabled=0')
    assert core.submit_proposal(context,proposal()).effect=='INDETERMINATE'
    assert entries==[]


def test_budget_exhausted_no_ninth_action(core,context,entries):
    for _ in range(8):
        assert core.submit_proposal(context,proposal('sales.get_lead',{'lead_id':'lead-001'})).kind=='executed'
    r=core.submit_proposal(context,proposal())
    assert r.reason_codes==('BUDGET_EXHAUSTED',)
    assert len(entries)==count(core,'actions')==8
    with core.db.connection() as c:assert c.execute('SELECT status FROM executions').fetchone()[0]=='blocked'


def test_timeout_after_permitted_entry_rolls_back(core,context,monkeypatch):
    orig=_sales._dispatch
    def overdue(*args):
        output=orig(*args)
        core._started[context.execution_id]-=301
        return output
    monkeypatch.setattr(_sales,'_dispatch',overdue)
    r=core.submit_proposal(context,proposal())
    assert r.kind=='execution_failed' and r.effect=='ALLOW'
    assert r.error_code=='DEADLINE_EXCEEDED'
    assert count(core,'quotes')==count(core,'tool_receipts')==0


def test_bad_configuration_before_start(tmp_path):
    p,m=defaults()
    c=Core(Settings(database_path=str(tmp_path/'bad.sqlite3')))
    invalid=p.model_copy(update={'default_effect':'ALLOW'})
    with pytest.raises(ValueError):c.initialize(invalid,m)
    assert not c.db.path.exists()


def test_pending_scope_restart_invalidated(core,context):
    q=core.submit_proposal(context,proposal()).tool_result
    core.submit_proposal(context,proposal('sales.submit_quote',{'quote_id':q['quote_id']}))
    core.close()
    other=Core(core.settings);other.start()
    try:
        with other.db.connection() as c:
            assert c.execute('SELECT status FROM approvals').fetchone()[0]=='invalidated'
            assert c.execute('SELECT status FROM executions').fetchone()[0]=='interrupted'
    finally:other.close()


def test_evaluator_exception_is_indeterminate(core,context,entries,monkeypatch):
    import verityops.core as module
    def broken(*args):raise RuntimeError('private-evaluator-canary')
    monkeypatch.setattr(module,'evaluate',broken)
    result=core.submit_proposal(context,proposal())
    assert result.effect=='INDETERMINATE' and entries==[]
    with core.db.connection() as c:assert 'private-evaluator-canary' not in '\n'.join(c.iterdump())


def test_commit_unknown_before_commit_has_no_effect(core,context,entries,monkeypatch):
    original=core.db.commit
    def broken(c):
        if c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]:
            raise sqlite3.OperationalError('unknown commit')
        original(c)
    monkeypatch.setattr(core.db,'commit',broken)
    result=core.submit_proposal(context,proposal())
    assert result.kind=='outcome_unknown' and not core.ready
    assert count(core,'quotes')==count(core,'tool_receipts')==0
    assert entries==['sales.create_quote_draft']


def test_canonical_roundtrip():
    obj={'z':1,'a':'café\n'}
    assert canonical(obj)=='{"a":"café\\n","z":1}'
    assert parse_json(canonical(obj))==obj


def test_pending_commit_ack_failure_is_pre_entry_indeterminate(core,context,entries,monkeypatch):
    q=core.submit_proposal(context,proposal()).tool_result
    original=core.db.commit
    def lost(c):
        original(c)
        if c.execute('SELECT count(*) FROM approvals').fetchone()[0]:
            raise sqlite3.OperationalError('ack unavailable')
    monkeypatch.setattr(core.db,'commit',lost)
    result=core.submit_proposal(context,proposal('sales.submit_quote',{'quote_id':q['quote_id']}))
    assert result.kind=='indeterminate' and result.effect=='INDETERMINATE'
    assert not core.ready
    assert entries==['sales.create_quote_draft']
    assert count(core,'tool_receipts')==1
