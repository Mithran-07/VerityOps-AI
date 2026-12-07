"""Post-review lifecycle regressions. No planner or automatic recovery driver."""
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from verityops import _sales
from verityops.config import defaults
from verityops.core import Core
from verityops.errors import CoreError
from verityops.schemas import Settings

PARAMS = dict(lead_id='lead-001',sku='sku-001',quantity=2,discount_bps=1000)


@pytest.fixture
def core(tmp_path):
    core=Core(Settings(database_path=str(tmp_path/'corrections.sqlite3')))
    core.initialize();core.start()
    yield core
    core.close()


@pytest.fixture
def entries(monkeypatch):
    entries=[];original=_sales._dispatch
    def observe(*args):
        entries.append(args[1])
        return original(*args)
    monkeypatch.setattr(_sales,'_dispatch',observe)
    return entries


def propose(core,ctx,args=None,**trusted):
    return core.submit_proposal(ctx,{'tool_id':'sales.create_quote_draft','arguments':args or PARAMS.copy()},**trusted)


def execution(core,ctx):
    with core.db.connection() as c:
        return dict(c.execute('SELECT * FROM executions WHERE execution_id=?',(ctx.execution_id,)).fetchone())


def assert_terminal(core,ctx,status,reason):
    run=execution(core,ctx)
    assert run['status']==status
    assert run['ended_at'] is not None
    assert run['started_at']<=run['ended_at']
    assert run['stop_reason']==reason
    return run


def wait_for_approval(core):
    ctx=core.create_execution(PARAMS)
    quote=propose(core,ctx).tool_result
    result=core.submit_proposal(ctx,{'tool_id':'sales.submit_quote','arguments':{'quote_id':quote['quote_id']}})
    return ctx,result


def approve(core,result,choice='approve'):
    with core.mutation_scope(),core.db.transaction() as c:
        scope=c.execute('SELECT scope_digest FROM approvals WHERE approval_id=?',(result.approval_id,)).fetchone()[0]
        return core.decide_in(c,result.approval_id,choice,scope)


@pytest.mark.parametrize('kind,reason',[
    ('unassigned','LEAD_NOT_ASSIGNED'),('invalid','INVALID_ARGUMENTS'),
    ('unknown','UNKNOWN_TOOL'),('missing','FACTS_UNAVAILABLE'),
    ('policy','POLICY_UNAVAILABLE'),('evaluator','TOOL_FAILED'),
])
def test_denial_and_indeterminate_terminal_timestamps(core,entries,monkeypatch,kind,reason):
    ctx=core.create_execution(PARAMS)
    args=PARAMS.copy()
    if kind=='unassigned':args['lead_id']='lead-002'
    elif kind=='invalid':args['quantity']=True
    elif kind=='missing':args['sku']='unknown-sku'
    elif kind=='policy':
        with core.db.transaction() as c:c.execute('UPDATE policies SET is_active=0')
    elif kind=='evaluator':
        def broken(*args):raise RuntimeError('not persisted')
        monkeypatch.setattr('verityops.core.evaluate',broken)
    result=core.submit_proposal(ctx,{'tool_id':'unknown' if kind=='unknown' else 'sales.create_quote_draft','arguments':args})
    assert result.effect==('DENY' if kind in ('unassigned','invalid','unknown') else 'INDETERMINATE')
    assert_terminal(core,ctx,'blocked' if result.effect=='DENY' else 'failed',reason)
    assert entries==[]


@pytest.mark.parametrize('path',['completed','cancelled','rejected','expired','interrupted','goal_unfulfilled','adapter_failed','deadline'])
def test_other_terminal_paths_keep_timestamp_and_reason(core,entries,monkeypatch,path):
    ctx,result=wait_for_approval(core)
    assert execution(core,ctx)['ended_at'] is None
    if path=='cancelled':
        with core.mutation_scope(),core.db.transaction() as c:core.cancel_in(c,ctx.execution_id)
        expected=('cancelled','OPERATOR_CANCELLED')
    elif path=='rejected':
        approve(core,result,'reject');expected=('blocked','APPROVAL_REJECTED')
    elif path=='expired':
        core._approval_deadlines[result.approval_id]=time.monotonic()-1
        core.expire();expected=('blocked','APPROVAL_EXPIRED')
    elif path=='interrupted':
        core.close();core.start();expected=('interrupted','PROCESS_RESTARTED')
    else:
        if path=='goal_unfulfilled':
            with core.db.transaction() as c:
                task=dict(PARAMS,quantity=3)
                c.execute('UPDATE executions SET task_args_json=? WHERE execution_id=?',(json.dumps(task),ctx.execution_id))
        approve(core,result)
        if path=='adapter_failed':
            def broken(*args):raise RuntimeError('no details persisted')
            monkeypatch.setattr(_sales,'_dispatch',broken)
        if path=='deadline':
            core._started[ctx.execution_id]-=301
        core.resume_action(ctx,result.action_id)
        expected={'completed':('completed',None),'goal_unfulfilled':('blocked','GOAL_UNFULFILLED'),
                  'adapter_failed':('failed','TOOL_FAILED'),'deadline':('failed','DEADLINE_EXCEEDED')}[path]
    assert_terminal(core,ctx,*expected)


def test_recovering_keeps_original_denial_and_requires_explicit_child(core,entries):
    ctx=core.create_execution(PARAMS)
    result=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    run=execution(core,ctx)
    assert result.effect=='DENY' and result.recoverable
    assert run['status']=='recovering' and run['ended_at'] is None and run['stop_reason'] is None
    assert (run['action_count'],run['recovery_count'])==(1,0)
    with core.db.connection() as c:
        action=c.execute('SELECT * FROM actions WHERE action_id=?',(result.action_id,)).fetchone()
        assert action['status']=='denied' and action['finished_at'] is not None
        assert c.execute('SELECT effect FROM decisions').fetchone()[0]=='DENY'
        assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==0
    # An ordinary proposal cannot escape recovering, even if its arguments are allowed.
    assert propose(core,ctx).effect=='INDETERMINATE'
    assert execution(core,ctx)['status']=='recovering'
    assert execution(core,ctx)['action_count']==1
    assert entries==[]


@pytest.mark.parametrize('change',['ownership','missing','classification'])
def test_nonrecoverable_and_incomplete_discount_denials(core,entries,change):
    ctx=core.create_execution(PARAMS);args=dict(PARAMS,discount_bps=2500)
    if change=='ownership':args['lead_id']='lead-002'
    elif change=='missing':args['sku']='unknown-sku'
    else:
        with core.db.transaction() as c:c.execute("UPDATE leads SET classification='private' WHERE lead_id='lead-001'")
    result=propose(core,ctx,args)
    assert result.effect=='DENY' and not result.recoverable
    assert_terminal(core,ctx,'blocked',result.reason_codes[0])
    assert execution(core,ctx)['recovery_count']==0 and entries==[]


def test_child_reserves_one_attempt_and_preserves_parent_budgets(core,entries):
    ctx=core.create_execution(PARAMS)
    with core.db.transaction() as c:c.execute('UPDATE executions SET model_turn_count=4')
    denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    before=execution(core,ctx);clock=core._started[ctx.execution_id]
    with core.db.connection() as c:original=tuple(c.execute('SELECT * FROM decisions WHERE decision_id=?',(denied.decision_id,)).fetchone())
    child=propose(core,ctx,recovery_parent_action_id=denied.action_id)
    assert child.kind=='executed' and child.action_id!=denied.action_id
    after=execution(core,ctx)
    assert (after['action_count'],after['recovery_count'],after['model_turn_count'])==(2,1,4)
    assert after['deadline_at']==before['deadline_at'] and core._started[ctx.execution_id]==clock
    assert after['status']=='running' and after['ended_at'] is None
    with core.db.connection() as c:
        assert tuple(c.execute('SELECT * FROM decisions WHERE decision_id=?',(denied.decision_id,)).fetchone())==original
        row=c.execute('SELECT * FROM actions WHERE action_id=?',(child.action_id,)).fetchone()
        assert row['source']=='recovery' and row['parent_action_id']==denied.action_id
        assert c.execute('SELECT effect FROM decisions WHERE decision_id=?',(child.decision_id,)).fetchone()[0]=='ALLOW'
    assert entries==['sales.create_quote_draft']
    repeated=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    assert repeated.effect=='DENY' and not repeated.recoverable
    assert_terminal(core,ctx,'blocked','DISCOUNT_LIMIT')
    assert execution(core,ctx)['recovery_count']==1
    assert propose(core,ctx,recovery_parent_action_id=repeated.action_id).effect=='INDETERMINATE'
    assert execution(core,ctx)['action_count']==3 and entries==['sales.create_quote_draft']


@pytest.mark.parametrize('change',['ownership','missing'])
def test_child_gets_fresh_authorization(core,entries,change):
    ctx=core.create_execution(PARAMS)
    denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    with core.db.transaction() as c:
        if change=='ownership':c.execute("UPDATE leads SET assigned_agent_id=NULL WHERE lead_id='lead-001'")
        else:c.execute("DELETE FROM catalog WHERE sku='sku-001'")
    child=propose(core,ctx,recovery_parent_action_id=denied.action_id)
    assert child.effect==('DENY' if change=='ownership' else 'INDETERMINATE')
    assert_terminal(core,ctx,'blocked' if change=='ownership' else 'failed',child.reason_codes[0])
    assert execution(core,ctx)['recovery_count']==1 and execution(core,ctx)['action_count']==2
    assert entries==[]


@pytest.mark.parametrize('field,value',[('discount_bps',900),('quantity',3),('lead_id','lead-002'),('sku','sku-002')])
def test_child_cannot_change_scope_or_create_retry_loop(core,entries,field,value):
    ctx=core.create_execution(PARAMS);denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    child=propose(core,ctx,dict(PARAMS,**{field:value}),recovery_parent_action_id=denied.action_id)
    assert child.effect=='DENY' and not child.recoverable
    assert_terminal(core,ctx,'blocked','INVALID_ARGUMENTS')
    assert (execution(core,ctx)['action_count'],execution(core,ctx)['recovery_count'])==(2,1)
    assert entries==[]


@pytest.mark.parametrize('prior_reads',[6,7])
def test_last_action_slot_cannot_be_exceeded(core,entries,prior_reads):
    ctx=core.create_execution(PARAMS)
    for _ in range(prior_reads):
        assert core.submit_proposal(ctx,{'tool_id':'sales.get_lead','arguments':{'lead_id':'lead-001'}}).kind=='executed'
    denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    assert denied.recoverable==(prior_reads==6)
    if prior_reads==6:
        assert propose(core,ctx,recovery_parent_action_id=denied.action_id).kind=='executed'
        assert propose(core,ctx).reason_codes==('BUDGET_EXHAUSTED',)
    assert_terminal(core,ctx,'blocked','BUDGET_EXHAUSTED')
    assert execution(core,ctx)['action_count']==8
    assert execution(core,ctx)['recovery_count']==(1 if prior_reads==6 else 0)
    with core.db.connection() as c:assert c.execute('SELECT count(*) FROM actions').fetchone()[0]==8


def test_concurrent_child_admission_is_one_attempt(core,entries):
    ctx=core.create_execution(PARAMS);denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:propose(core,ctx,recovery_parent_action_id=denied.action_id),range(2)))
    assert sorted(r.kind for r in results)==['executed','indeterminate']
    assert (execution(core,ctx)['action_count'],execution(core,ctx)['recovery_count'])==(2,1)
    assert entries==['sales.create_quote_draft']


def test_recovery_reservation_audit_failure_rolls_back(core,entries):
    ctx=core.create_execution(PARAMS);denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    with core.db.transaction() as c:
        c.execute("CREATE TRIGGER fail_recovery BEFORE INSERT ON events WHEN NEW.event_type='recovery.proposed' BEGIN SELECT RAISE(ABORT,'injected'); END")
    result=propose(core,ctx,recovery_parent_action_id=denied.action_id)
    assert result.effect=='INDETERMINATE' and not core.ready
    assert (execution(core,ctx)['action_count'],execution(core,ctx)['recovery_count'])==(1,0)
    assert entries==[]


@pytest.mark.parametrize('exit_kind',['cancel','expire','restart'])
def test_recovering_uses_existing_lifecycle_exits(core,exit_kind):
    ctx=core.create_execution(PARAMS);propose(core,ctx,dict(PARAMS,discount_bps=2500))
    if exit_kind=='cancel':
        with core.mutation_scope(),core.db.transaction() as c:core.cancel_in(c,ctx.execution_id)
        expected=('cancelled','OPERATOR_CANCELLED')
    elif exit_kind=='expire':
        core._started[ctx.execution_id]-=301;core.expire();expected=('failed','DEADLINE_EXCEEDED')
    else:core.close();core.start();expected=('interrupted','PROCESS_RESTARTED')
    assert_terminal(core,ctx,*expected)


def test_recovery_parent_is_not_an_untrusted_proposal_field(core,entries):
    ctx=core.create_execution(PARAMS)
    result=core.submit_proposal(ctx,{'tool_id':'sales.create_quote_draft','arguments':PARAMS,'recovery_parent_action_id':str(uuid4())})
    assert result.effect=='DENY' and result.reason_codes==('INVALID_ARGUMENTS',)
    assert execution(core,ctx)['recovery_count']==0 and entries==[]


def test_stricter_discount_minimum_is_not_over_limit_recovery(tmp_path,entries):
    policy,manifest=defaults()
    content=policy.model_dump();content['constraints']['discount_bps_min']=1500
    policy=type(policy).model_validate(content)
    core=Core(Settings(database_path=str(tmp_path/'minimum.sqlite3')))
    core.initialize(policy,manifest);core.start()
    try:
        ctx=core.create_execution(PARAMS)
        result=propose(core,ctx)
        assert result.effect=='DENY' and not result.recoverable
        assert_terminal(core,ctx,'blocked','DISCOUNT_LIMIT')
        assert execution(core,ctx)['recovery_count']==0 and entries==[]
    finally:core.close()


def test_recovery_does_not_extend_deadline(core,entries):
    ctx=core.create_execution(PARAMS);denied=propose(core,ctx,dict(PARAMS,discount_bps=2500))
    core._started[ctx.execution_id]-=301
    result=propose(core,ctx,recovery_parent_action_id=denied.action_id)
    assert result.effect=='INDETERMINATE' and result.reason_codes==('DEADLINE_EXCEEDED',)
    assert_terminal(core,ctx,'failed','DEADLINE_EXCEEDED')
    assert (execution(core,ctx)['action_count'],execution(core,ctx)['recovery_count'])==(1,0)
    assert entries==[]


def test_invalid_parent_cannot_reopen_or_reset_recovery(core,entries):
    ctx=core.create_execution(PARAMS);propose(core,ctx,dict(PARAMS,discount_bps=2500))
    result=propose(core,ctx,recovery_parent_action_id=str(uuid4()))
    assert result.effect=='INDETERMINATE'
    assert_terminal(core,ctx,'blocked','INVALID_ARGUMENTS')
    assert (execution(core,ctx)['action_count'],execution(core,ctx)['recovery_count'])==(1,0)
    assert entries==[]


@pytest.mark.parametrize('fault,code,durable,ready',[
    ('runtime_before','TOOL_FAILED',True,True),
    ('runtime_after','TOOL_FAILED',True,True),
    ('sqlite_receipt','AUDIT_UNAVAILABLE',True,False),
    ('reconstruction_insert','AUDIT_UNAVAILABLE',False,False),
    ('reconstruction_commit','AUDIT_UNAVAILABLE',False,False),
    ('core_error','DEADLINE_EXCEEDED',True,True),
])
def test_resume_failure_classification_and_atomicity(core,monkeypatch,fault,code,durable,ready):
    ctx,pending=wait_for_approval(core)
    assert approve(core,pending)[0]==202
    with core.db.connection() as c:
        quote_before=dict(c.execute('SELECT * FROM quotes').fetchone())
        receipts_before=[dict(r) for r in c.execute('SELECT * FROM tool_receipts ORDER BY receipt_id')]
        decision_before=dict(c.execute('SELECT * FROM decisions WHERE action_id=?',(pending.action_id,)).fetchone())
    run_before=execution(core,ctx)
    assert len(receipts_before)==1 and decision_before['effect']=='REQUIRE_APPROVAL'

    runtime_canary='runtime-detail-must-not-be-persisted'
    sqlite_canary='sqlite-detail-must-not-be-persisted'
    if fault=='sqlite_receipt':
        with core.db.transaction() as c:
            c.execute(f"CREATE TRIGGER fail_submission_receipt BEFORE INSERT ON tool_receipts WHEN NEW.tool_id='sales.submit_quote' BEGIN SELECT RAISE(ABORT,'{sqlite_canary}'); END")
    elif fault=='reconstruction_insert':
        with core.db.transaction() as c:
            c.execute(f"CREATE TRIGGER fail_reconstruction BEFORE INSERT ON decisions WHEN NEW.stage='failure_reconstruction' BEGIN SELECT RAISE(ABORT,'{sqlite_canary}'); END")

    entries=[];forbidden=[];mutated=[];commit_attempts=[];fault_reached=[]
    original=_sales._dispatch
    def fail_submission(permit,tool,args,run,aid,facts):
        entries.append(tool)
        decision=permit.connection.execute('SELECT * FROM decisions WHERE action_id=? ORDER BY evaluation_no DESC',(aid,)).fetchone()
        approval=permit.connection.execute('SELECT * FROM approvals WHERE action_id=?',(aid,)).fetchone()
        if decision['effect']!='ALLOW' or decision['stage']!='resume' or approval['status']!='approved':
            forbidden.append(tool)
        assert not forbidden
        assert decision['approval_id']==pending.approval_id
        assert decision['policy_digest']==decision_before['policy_digest']
        assert decision['manifest_digest']==decision_before['manifest_digest']
        assert run['execution_id']==ctx.execution_id and run['agent_id']=='sales-agent'
        assert aid==pending.action_id and tool=='sales.submit_quote'
        scope=json.loads(approval['scope_json'])
        assert args==scope['arguments']=={'quote_id':quote_before['quote_id']}
        assert permit.active and permit.connection.in_transaction
        fault_reached.append(fault)
        if fault=='runtime_before':raise RuntimeError(runtime_canary)
        output=original(permit,tool,args,run,aid,facts)
        mutated.append(permit.connection.execute('SELECT status FROM quotes').fetchone()[0])
        if fault=='sqlite_receipt':return output
        if fault=='core_error':raise CoreError('DEADLINE_EXCEEDED')
        raise RuntimeError(runtime_canary)

    def fail_reconstruction_commit(c):
        assert c.execute("SELECT count(*) FROM decisions WHERE stage='failure_reconstruction'").fetchone()[0]==1
        assert c.execute("SELECT status FROM executions").fetchone()[0]=='failed'
        commit_attempts.append(True)
        raise sqlite3.OperationalError(sqlite_canary)

    with monkeypatch.context() as patch:
        patch.setattr(_sales,'_dispatch',fail_submission)
        if fault=='reconstruction_commit':patch.setattr(core.db,'commit',fail_reconstruction_commit)
        result=core.resume_action(ctx,pending.action_id)
        assert result.kind=='execution_failed' and result.effect=='ALLOW'
        assert result.error_code==code and result.audit_persisted is durable
        assert result.receipt_id is None and result.tool_result is None
        assert core.ready is ready
        assert entries==['sales.submit_quote'] and forbidden==[]
        # Callback assertion errors are caught by the gateway; require the fault to be reached.
        assert fault_reached==[fault]
        assert mutated==([] if fault=='runtime_before' else ['submitted'])
        assert commit_attempts==([True] if fault=='reconstruction_commit' else [])

        with core.db.connection() as c:
            assert dict(c.execute('SELECT * FROM quotes').fetchone())==quote_before
            assert [dict(r) for r in c.execute('SELECT * FROM tool_receipts ORDER BY receipt_id')]==receipts_before
            assert c.execute('SELECT count(*) FROM tool_receipts WHERE action_id=?',(pending.action_id,)).fetchone()[0]==0
            assert dict(c.execute('SELECT * FROM decisions WHERE decision_id=?',(pending.decision_id,)).fetchone())==decision_before
            action=dict(c.execute('SELECT * FROM actions WHERE action_id=?',(pending.action_id,)).fetchone())
            approval=dict(c.execute('SELECT * FROM approvals WHERE approval_id=?',(pending.approval_id,)).fetchone())
            reconstructed=c.execute("SELECT * FROM decisions WHERE action_id=? AND stage='failure_reconstruction'",(pending.action_id,)).fetchall()
            events=[dict(r) for r in c.execute('SELECT * FROM events WHERE action_id=? ORDER BY event_seq',(pending.action_id,))]
            assert not any(e['event_type'] in ('tool.started','tool.completed','approval.consumed') for e in events)
            failures=[e for e in events if e['event_type']=='tool.failed']
            invalidations=[e for e in events if e['event_type']=='approval.invalidated']
            assert approval['consumed_at'] is None and approval['consumed_decision_id'] is None
            if durable:
                assert len(reconstructed)==len(failures)==len(invalidations)==1
                evidence=reconstructed[0]
                assert evidence['effect']=='ALLOW' and evidence['recorded_after_rollback']==1
                assert evidence['approval_id']==pending.approval_id
                assert evidence['policy_digest']==decision_before['policy_digest']
                assert evidence['manifest_digest']==decision_before['manifest_digest']
                assert failures[0]['decision_id']==evidence['decision_id']
                assert json.loads(failures[0]['payload'])=={'error_code':code}
                assert json.loads(invalidations[0]['payload'])['reason_code']==code
                assert action['status']=='failed' and action['finished_at'] is not None
                assert approval['status']=='invalidated'
                assert_terminal(core,ctx,'failed',code)
            else:
                assert reconstructed==failures==invalidations==[]
                assert action['status']=='waiting_approval' and action['finished_at'] is None
                assert approval['status']=='approved'
                assert execution(core,ctx)==run_before
            # Trigger DDL contains the injected SQLite string; persisted audit/data must not.
            persisted='\n'.join(str(tuple(row)) for table in ('events','decisions','actions','approvals','tool_receipts','executions','quotes') for row in c.execute(f'SELECT * FROM {table}'))
            assert runtime_canary not in persisted and sqlite_canary not in persisted
            after_dump=tuple(c.iterdump())
        after=execution(core,ctx)
        for field in ('action_count','recovery_count','model_turn_count','deadline_at','agent_id','process_epoch'):
            assert after[field]==run_before[field]
        repeated=core.resume_action(ctx,pending.action_id)
        if ready:assert repeated.kind=='recorded_outcome' and repeated.status=='failed'
        else:assert repeated.kind=='indeterminate' and repeated.audit_persisted is False
        assert repeated.receipt_id is None and repeated.tool_result is None
        assert entries==['sales.submit_quote'] and forbidden==[]
        with core.db.connection() as c:assert tuple(c.iterdump())==after_dump


@pytest.mark.parametrize('after_mutation',[False,True],ids=['before_mutation','after_mutation'])
def test_proposal_runtime_failure_comparison(core,monkeypatch,after_mutation):
    ctx=core.create_execution(PARAMS)
    original=_sales._dispatch;entries=[];fault_reached=[]
    canary='proposal-runtime-detail-not-persisted'
    def fail_draft(permit,tool,args,run,aid,facts):
        assert permit.connection.execute('SELECT effect FROM decisions WHERE action_id=?',(aid,)).fetchone()[0]=='ALLOW'
        entries.append(tool)
        if after_mutation:
            original(permit,tool,args,run,aid,facts)
            assert permit.connection.execute('SELECT count(*) FROM quotes').fetchone()[0]==1
        fault_reached.append(True)
        raise RuntimeError(canary)
    monkeypatch.setattr(_sales,'_dispatch',fail_draft)
    result=propose(core,ctx)
    assert result.kind=='execution_failed' and result.effect=='ALLOW'
    assert result.error_code=='TOOL_FAILED' and result.audit_persisted is True
    assert result.receipt_id is None and result.tool_result is None and core.ready
    assert entries==['sales.create_quote_draft']
    assert fault_reached==[True]
    assert_terminal(core,ctx,'failed','TOOL_FAILED')
    with core.db.connection() as c:
        assert c.execute('SELECT count(*) FROM quotes').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==0
        decision=c.execute('SELECT * FROM decisions').fetchone()
        assert decision['effect']=='ALLOW' and decision['recorded_after_rollback']==1
        assert canary not in '\n'.join(c.iterdump())
