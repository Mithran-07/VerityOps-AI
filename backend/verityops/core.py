import json
import sqlite3
import time
from contextlib import contextmanager
from threading import RLock,local
from datetime import datetime, timezone, timedelta
from pydantic import ValidationError
from .schemas import (Settings, Policy, Manifest, Proposal, RunContext, DraftArgs,
                      ARGUMENTS, Result, canonical, digest, parse_json)
from .config import defaults, snapshots
from .database import Database, uid, now, event
from .errors import CoreError
from .policy import evaluate, Decision
from . import _sales
from .lifecycle import Lifecycle,serialized
from .telemetry import Telemetry, TelemetryConfig


def timestamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


class Core(Lifecycle):
    def __init__(self, settings: Settings, *, telemetry: Telemetry | None = None):
        # One trusted backend process. This does not replace SQLite atomicity.
        self._fence=RLock()
        self._fence_state=local()
        self._ready=False
        self.settings = settings
        self.db = Database(settings.database_path)
        self.epoch = uid()
        self._owns_telemetry = telemetry is None
        self.telemetry = telemetry or Telemetry(TelemetryConfig())
        self._started = {}
        self._waiting = {}
        self._approval_deadlines = {}
        self._instructions = {}

    @property
    def ready(self):
        """Advisory snapshot; mutation admission must check under the fence."""
        return self._ready

    def fence_owned(self):
        return getattr(self._fence_state,'depth',0)>0

    @contextmanager
    def _serialized(self):
        with self._fence:
            self._fence_state.depth=getattr(self._fence_state,'depth',0)+1
            try:yield
            finally:self._fence_state.depth-=1

    @contextmanager
    def mutation_scope(self):
        with self._serialized():
            if not self.ready:raise CoreError('NOT_READY')
            yield

    def require_fence(self,connection):
        # Reject before acquiring F: taking F for the first time after SQLite deadlocks.
        if not self.fence_owned() or not connection.in_transaction or not self.ready:
            raise CoreError('NOT_READY')

    def mark_unready(self):
        with self._serialized():self._ready=False

    def close(self):
        with self._serialized():
            self.mark_unready()
            self._instructions.clear()
            self.db.close()
        if getattr(self, '_owns_telemetry', False):
            try:
                self.telemetry.close()
            except Exception:
                pass

    @serialized
    def initialize(self, policy=None, manifest=None):
        """Trusted explicit empty-dataset setup. Never overwrites a dataset."""
        p, m = defaults()
        policy = Policy.model_validate((policy or p).model_dump())
        manifest = Manifest.model_validate((manifest or m).model_dump())
        rows = snapshots(policy, manifest)
        self.db.initialize()
        with self.db.transaction() as c:
            for kind, version, content in rows:
                c.execute('INSERT INTO registry_snapshots(kind,version_id,content_json,content_digest,created_at) VALUES(?,?,?,?,?)', (kind, version, canonical(content), digest(content), now()))
            c.execute('INSERT INTO policies(policy_version,content_json,content_digest,created_at,is_active) VALUES(?,?,?,?,1)', (policy.policy_version, canonical(policy.model_dump()), digest(policy.model_dump()), now()))
            c.execute('INSERT INTO agents(agent_id,display_name,active_manifest_version,enabled) VALUES(?,?,?,1)', (manifest.agent_id, manifest.display_name, manifest.manifest_version))
            c.executemany('INSERT INTO leads VALUES(?,?,?,?,?,?,1)', [('lead-001','sales-agent','synthetic','Synthetic Acme','enterprise','Synthetic prospect.'),('lead-002',None,'synthetic','Synthetic Unassigned','smb','Synthetic record.')])
            c.executemany('INSERT INTO catalog VALUES(?,?,?,?,1)', [('sku-001','Demo subscription',10001,'USD'),('sku-002','Demo support',5000,'USD')])
            event(c, 'runtime.started', payload={'fixture_version': 'sales-fixtures-v1'})

    def _configuration(self, c):
        row = c.execute('SELECT * FROM policies WHERE is_active=1').fetchone()
        if row is None:
            raise CoreError('POLICY_UNAVAILABLE')
        try:
            content = json.loads(row['content_json'])
            if digest(content) != row['content_digest']:
                raise ValueError('digest mismatch')
            Policy.model_validate(content)
        except (ValueError, TypeError):
            raise CoreError('POLICY_UNAVAILABLE') from None
        try:
            policy = Policy.model_validate(content)
            rows = c.execute('SELECT * FROM registry_snapshots').fetchall()
            registry = {(x['kind'],x['version_id']): x for x in rows}
            for x in rows:
                if len(x['content_json'].encode('utf-8')) > 16384:
                    raise ValueError('snapshot size')
                if digest(json.loads(x['content_json'])) != x['content_digest']:
                    raise ValueError('registry mismatch')
            agent = c.execute('SELECT * FROM agents WHERE agent_id=?', ('sales-agent',)).fetchone()
            manifest = Manifest.model_validate(json.loads(registry['manifest',agent['active_manifest_version']]['content_json']))
            for kind, version, expected in snapshots(policy, manifest):
                if registry[kind, version]['content_digest'] != digest(expected):
                    raise ValueError('schema mismatch')
            if row['policy_version'] != policy.policy_version:
                raise ValueError('version mismatch')
        except (ValueError, KeyError, TypeError):
            raise CoreError('REGISTRY_UNAVAILABLE') from None
        return policy, manifest

    @serialized
    def _start_locked(self):
        try:
            if not self.db.path.exists():
                raise CoreError('DATASET_UNINITIALIZED')
            self.db.acquire()
            with self.db.transaction() as c:
                self._configuration(c)
                if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchone():
                    raise CoreError('DATABASE_INVALID')
                interrupted_runs=[dict(r) for r in c.execute("SELECT * FROM executions WHERE status IN ('running','waiting_approval','recovering')")]
                unused_approvals=[dict(a) for a in c.execute("SELECT a.*,x.execution_id FROM approvals a JOIN actions x ON x.action_id=a.action_id WHERE a.status IN ('pending','approved')")]
                c.execute("UPDATE actions SET status='succeeded' WHERE action_id IN (SELECT action_id FROM tool_receipts) AND status IN ('requested','waiting_approval')")
                c.execute("UPDATE actions SET status='interrupted',finished_at=? WHERE status IN ('requested','waiting_approval')", (now(),))
                c.execute("UPDATE approvals SET status='invalidated' WHERE status IN ('pending','approved')")
                c.execute("UPDATE executions SET status='interrupted',ended_at=?,stop_reason='PROCESS_RESTARTED' WHERE status IN ('running','waiting_approval','recovering')", (now(),))
                for a in unused_approvals:
                    old_run=dict(c.execute('SELECT * FROM executions WHERE execution_id=?',(a['execution_id'],)).fetchone())
                    event(c,'approval.invalidated',old_run,a['action_id'],approval=a['approval_id'],payload={'status':'invalidated','reason_code':'PROCESS_RESTARTED'})
                for r in interrupted_runs:
                    event(c,'execution.status_changed',r,payload={'status':'interrupted','reason_code':'PROCESS_RESTARTED'})
                event(c, 'runtime.reconciled', payload={'process_epoch': self.epoch,'interrupted_count':len(interrupted_runs),'invalidated_approval_count':len(unused_approvals)})
            self._ready = True
            return len(interrupted_runs)
        except Exception:
            self.close()
            raise CoreError('STARTUP_FAILED') from None

    def start(self):
        interrupted_count = self._start_locked()
        if interrupted_count:
            try:
                self.telemetry.add_counter('execution_interrupted', interrupted_count, {'reason_code': 'PROCESS_RESTARTED'})
            except Exception:
                pass

    def _live(self, c, context, *, allow_unready=False, expected_status='running'):
        if not self.ready and not allow_unready:
            raise CoreError('AUDIT_UNAVAILABLE')
        if not isinstance(context, RunContext):
            raise CoreError('RUN_NOT_ACTIVE')
        run = c.execute('SELECT * FROM executions WHERE execution_id=?', (context.execution_id,)).fetchone()
        if not run or run['agent_id'] != context.agent_id or run['process_epoch'] != self.epoch or context.process_epoch != self.epoch:
            raise CoreError('RUN_NOT_ACTIVE')
        enabled = c.execute('SELECT enabled FROM agents WHERE agent_id=?',(run['agent_id'],)).fetchone()
        if not enabled or not enabled['enabled']:
            raise CoreError('RUN_NOT_ACTIVE')
        if run['status'] != expected_status:
            raise CoreError('RUN_NOT_ACTIVE')
        clocks = self._started.get(run['execution_id'])
        if clocks is None or time.monotonic()-clocks > 300 or now() >= run['deadline_at']:
            raise CoreError('DEADLINE_EXCEEDED')
        return dict(run)

    @serialized
    def _create_execution_locked(self, parameters, *, connection=None, instruction_present=False, instruction_text=""):
        args = DraftArgs.model_validate(parameters).model_dump()
        if not self.ready or self.db.path.stat().st_size >= self.settings.max_database_bytes:
            raise CoreError('NOT_READY')
        eid = uid()
        from contextlib import nullcontext
        with (nullcontext(connection) if connection is not None else self.db.transaction()) as c:
            policy, manifest = self._configuration(c)
            for table, key in (('leads','lead_id'),('catalog','sku')):
                if not c.execute(f'SELECT 1 FROM {table} WHERE {key}=?', (args[key],)).fetchone():
                    raise CoreError('FACTS_UNAVAILABLE')
            c.execute('INSERT INTO executions(execution_id,agent_id,manifest_version,manifest_digest,initial_policy_version,runtime_version,fixture_version,process_epoch,task_args_json,status,created_at,started_at,deadline_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (eid, manifest.agent_id, manifest.manifest_version, digest(manifest.model_dump()), policy.policy_version, '0.1.0','sales-fixtures-v1',self.epoch,canonical(args),'running',now(),now(),timestamp(time.time()+600)))
            run = dict(c.execute('SELECT * FROM executions WHERE execution_id=?',(eid,)).fetchone())
            c.execute('UPDATE executions SET instruction_present=? WHERE execution_id=?',(int(instruction_present),eid))
            event(c,'execution.started',run,payload={'status':'running'})
        self._instructions[eid] = instruction_text
        self._started[eid] = time.monotonic()
        return RunContext(execution_id=eid, agent_id=manifest.agent_id, process_epoch=self.epoch)

    def create_execution(self, parameters, *, connection=None, instruction_present=False, instruction_text=""):
        ctx = self._create_execution_locked(
            parameters,
            connection=connection,
            instruction_present=instruction_present,
            instruction_text=instruction_text,
        )
        # Never emit telemetry when caller supplied an open transaction/fence; caller emits post-commit.
        if connection is None:
            try:
                self.telemetry.emit_instant_span(
                    'execution.create',
                    attributes={'verityops.execution_id': ctx.execution_id, 'verityops.execution_status': 'running'},
                )
            except Exception:
                pass
        return ctx

    def _facts(self, c, tool, args, run):
        facts = {'execution_id': run['execution_id']}
        def read(table, key, value):
            row = c.execute(f'SELECT * FROM {table} WHERE {key}=?',(value,)).fetchone()
            return dict(row) if row else None
        if tool == 'sales.submit_quote':
            facts['quote'] = read('quotes','quote_id',args['quote_id'])
            q = facts['quote']
            if q:
                facts['lead'] = read('leads','lead_id',q['lead_id'])
                facts['catalog'] = read('catalog','sku',q['sku'])
        else:
            facts['lead'] = read('leads','lead_id',args['lead_id'])
            if tool == 'sales.create_quote_draft':
                facts['catalog'] = read('catalog','sku',args['sku'])
        return facts

    def _decision(self, c, run, aid, did, decision, policy, manifest, tool, args, facts, rollback=False, approval=None, stage=None):
        safe_facts = {k:{field:v for field,v in row.items() if field not in ('notes','company_label','label','created_at','submitted_at')} for k,row in facts.items() if isinstance(row,dict)}
        evidence = dict(principal={'agent_id':run['agent_id'],'execution_id':run['execution_id'],'process_epoch':self.epoch}, request={'arguments':args},resource_facts=safe_facts,predicates=list(decision.predicates),approval_check={'required': bool(policy and tool in policy.approval_required_tools), 'approval_id':approval, 'scope_match': bool(approval and decision.effect=='ALLOW'), 'expiry_valid_at_entry': bool(approval and decision.effect=='ALLOW')},runtime_checks={'live':True,'action_count':run['action_count']}, canonicalization_version='cjson-v1', evidence_complete=bool(args), omitted_fields=[] if args else ['arguments'])
        evaluation_no = c.execute('SELECT coalesce(max(evaluation_no),0)+1 FROM decisions WHERE action_id=?',(aid,)).fetchone()[0]
        c.execute('INSERT INTO decisions(decision_id,action_id,evaluation_no,stage,effect,reason_codes_json,policy_version,policy_digest,manifest_digest,tool_schema_digest,evidence_json,recorded_after_rollback,evaluated_at,approval_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (did,aid,evaluation_no,stage or ('failure_reconstruction' if rollback else 'initial'),decision.effect,canonical(list(decision.reasons)),policy.policy_version if policy else None,digest(policy.model_dump()) if policy else None,run['manifest_digest'],digest(ARGUMENTS[tool].model_json_schema()) if tool in ARGUMENTS else None,canonical(evidence),int(rollback),now(),approval))
        event(c,'authorization.decided',run,aid,did,payload={'effect':decision.effect,'reason_codes':list(decision.reasons),'evidence_ref':did,'policy_version':policy.policy_version if policy else None})

    @serialized
    def _submit_proposal_locked(self, context, proposal, *, recovery_parent_action_id=None):
        if not self.ready:
            return Result(kind='indeterminate',effect='INDETERMINATE',reason_codes=('AUDIT_UNAVAILABLE',),audit_persisted=False), None, None
        aid, did, entered, committing = None, uid(), False, False
        tool, args, policy, manifest, facts, run = None, None, None, None, {}, None
        decision = None
        permit = None
        handler_ms = None
        commit_ms = None
        eval_ms = None
        approved_id = None
        tx_t0 = time.monotonic()
        try:
            invalid = None
            try:
                raw = parse_json(proposal) if isinstance(proposal,str) else proposal
                if len(canonical(raw).encode('utf-8')) > 16384:
                    raise ValueError('oversized')
                env = Proposal.model_validate(raw)
                if env.tool_id not in ARGUMENTS:
                    invalid = 'UNKNOWN_TOOL'
                else:
                    tool = env.tool_id
                    args = ARGUMENTS[tool].model_validate(env.arguments).model_dump()
            except (ValueError, TypeError, UnicodeError):
                invalid = 'INVALID_ARGUMENTS'
            with self.db.transaction() as c:
                run = self._live(c,context,expected_status='recovering' if recovery_parent_action_id is not None else 'running')
                if run['action_count'] >= 8:
                    raise CoreError('BUDGET_EXHAUSTED')
                if recovery_parent_action_id is not None:
                    # Trusted coordinator metadata, never a field accepted from a proposal.
                    parent = c.execute("SELECT * FROM actions WHERE action_id=? AND execution_id=? AND ordinal=?",
                                       (recovery_parent_action_id,run['execution_id'],run['action_count'])).fetchone()
                    previous = c.execute('SELECT * FROM decisions WHERE action_id=? ORDER BY evaluation_no DESC LIMIT 1',
                                         (recovery_parent_action_id,)).fetchone()
                    if run['recovery_count'] != 0:
                        raise CoreError('BUDGET_EXHAUSTED')
                    if (not parent or parent['status'] != 'denied' or parent['tool_id'] != 'sales.create_quote_draft'
                            or not parent['schema_valid'] or not parent['args_json'] or not previous
                            or previous['effect'] != 'DENY' or json.loads(previous['reason_codes_json']) != ['DISCOUNT_LIMIT']
                            or not json.loads(previous['evidence_json'])['evidence_complete']):
                        raise CoreError('INVALID_ARGUMENTS')
                    original = DraftArgs.model_validate(json.loads(parent['args_json'])).model_dump()
                    if original['discount_bps'] <= 2000 or parent['args_digest'] != digest(original):
                        raise CoreError('INVALID_ARGUMENTS')
                    expected = dict(original,discount_bps=1000)
                    if tool != 'sales.create_quote_draft' or args != expected:
                        invalid = 'INVALID_ARGUMENTS'
                    c.execute("UPDATE executions SET recovery_count=recovery_count+1,status='running',stop_reason=NULL WHERE execution_id=?",
                              (run['execution_id'],))
                    run['recovery_count'] += 1
                try:
                    policy, manifest = self._configuration(c)
                except CoreError as e:
                    decision = Decision('INDETERMINATE',(e.code,),())
                    self.mark_unready()
                if args:
                    facts = self._facts(c,tool,args,run)
                unresolved = args and (not facts.get('lead') or (tool != 'sales.get_lead' and not facts.get('catalog')) or (tool == 'sales.submit_quote' and not facts.get('quote')))
                safe_args = args if not unresolved else None
                aid = uid()
                c.execute('UPDATE executions SET action_count=action_count+1 WHERE execution_id=?',(run['execution_id'],))
                run['action_count'] += 1
                c.execute('INSERT INTO actions(action_id,execution_id,ordinal,tool_id,tool_schema_version,args_json,args_digest,schema_valid,validation_codes_json,status,requested_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                          (aid,run['execution_id'],run['action_count'],tool,1 if tool else None,canonical(safe_args) if safe_args else None,digest(safe_args) if safe_args else None,int(invalid is None),canonical([invalid] if invalid else []),'requested',now()))
                if recovery_parent_action_id is not None:
                    c.execute("UPDATE actions SET source='recovery',parent_action_id=? WHERE action_id=?",(recovery_parent_action_id,aid))
                    event(c,'recovery.proposed',run,aid,payload={'parent_action_id':recovery_parent_action_id,
                          'action_id':aid,'rule_id':'discount-limit-10pct-v1','recovery_count':run['recovery_count']})
                    event(c,'execution.status_changed',run,payload={'status':'running'})
                event(c,'action.requested',run,aid,payload={'tool_id':tool,'schema_valid':invalid is None})
            with self.db.connection() as c:
                c.execute('BEGIN IMMEDIATE')
                c.execute('PRAGMA defer_foreign_keys=ON')
                try:
                    run = self._live(c,context,allow_unready=decision is not None)
                    if decision is None:
                        policy, manifest = self._configuration(c)
                        if invalid:
                            decision = Decision('DENY',(invalid,),())
                        else:
                            facts = self._facts(c,tool,args,run)
                            decision = evaluate(policy,manifest,tool,args,run['agent_id'],facts)
                    apid = uid() if decision.effect == 'REQUIRE_APPROVAL' else None
                    self._decision(c,run,aid,did,decision,policy,manifest,tool,safe_args,facts,approval=apid)
                    result = Result(kind={'DENY':'denied','INDETERMINATE':'indeterminate','REQUIRE_APPROVAL':'approval_required','ALLOW':'executed'}[decision.effect],effect=decision.effect,action_id=aid,decision_id=did,reason_codes=decision.reasons,recoverable=decision.recoverable)
                    if decision.effect == 'REQUIRE_APPROVAL':
                        expires = min(timestamp(time.time()+policy.approval_ttl_seconds),run['deadline_at'])
                        scope = {'schema_version':1,'canonicalization_version':'cjson-v1','action_id':aid,'execution_id':run['execution_id'],'agent_id':run['agent_id'],'process_epoch':self.epoch,'tool_id':tool,'tool_schema_version':1,'tool_schema_digest':digest(ARGUMENTS[tool].model_json_schema()),'arguments':args,'args_digest':digest(args),'manifest_version':manifest.manifest_version,'manifest_digest':digest(manifest.model_dump()),'policy_version':policy.policy_version,'policy_digest':digest(policy.model_dump()),'resource_facts':json.loads(c.execute('SELECT evidence_json FROM decisions WHERE decision_id=?',(did,)).fetchone()[0])['resource_facts'],'issued_at':now(),'expires_at':expires,'max_uses':1}
                        c.execute('INSERT INTO approvals(approval_id,action_id,scope_json,scope_digest,policy_version,status,requested_at,expires_at) VALUES(?,?,?,?,?,?,?,?)',(apid,aid,canonical(scope),digest(scope),policy.policy_version,'pending',scope['issued_at'],expires))
                        event(c,'approval.requested',run,aid,did,apid,payload={'scope_digest':digest(scope),'expires_at':expires})
                        self._waiting[run['execution_id']] = time.monotonic()
                        self._approval_deadlines[apid] = time.monotonic() + max(0,datetime.fromisoformat(expires.replace('Z','+00:00')).timestamp()-time.time())
                        result = result.model_copy(update={'approval_id':apid})
                    elif decision.effect == 'ALLOW':
                        self._live(c,context)
                        event(c,'tool.started',run,aid,did,payload={'tool_id':tool})
                        permit = _sales._Permit(c)
                        entered = True
                        h_t0 = time.monotonic()
                        output = self._execute(permit,tool,args,run,aid,facts)
                        handler_ms = (time.monotonic() - h_t0) * 1000.0
                        permit.active = False
                        self._live(c,context)
                        receipt = uid()
                        projection = {k:v for k,v in output.items() if k not in ('company_label','notes')}
                        c.execute('INSERT INTO tool_receipts VALUES(?,?,?,?,?,?,?)',(receipt,aid,did,tool,canonical({'quote_id':output['quote_id']} if 'quote_id' in output else {'lead_id':output['lead_id']}),canonical(projection),now()))
                        event(c,'tool.completed',run,aid,did,payload={'tool_id':tool,'receipt_id':receipt})
                        result = result.model_copy(update={'receipt_id':receipt,'tool_result':output})
                    status = {'ALLOW':'succeeded','DENY':'denied','INDETERMINATE':'failed','REQUIRE_APPROVAL':'waiting_approval'}[decision.effect]
                    c.execute('UPDATE actions SET status=?,finished_at=? WHERE action_id=?',(status,None if status=='waiting_approval' else now(),aid))
                    if decision.effect != 'ALLOW':
                        state = {'DENY':'blocked','INDETERMINATE':'failed','REQUIRE_APPROVAL':'waiting_approval'}[decision.effect]
                        reason = decision.reasons[0]
                        eligible = bool(decision.recoverable and args and args.get('discount_bps',0)>2000)
                        can_recover = eligible and run['recovery_count']==0 and run['action_count']<8
                        if decision.effect == 'DENY':
                            result = result.model_copy(update={'recoverable':can_recover})
                            if can_recover:
                                state,reason = 'recovering',None
                            elif eligible:
                                if run['action_count']>=8: reason='BUDGET_EXHAUSTED'
                                event(c,'recovery.exhausted',run,aid,did,payload={'reason_code':reason,'recovery_count':run['recovery_count']})
                        c.execute('UPDATE executions SET status=?,stop_reason=?,ended_at=? WHERE execution_id=?',
                                  (state,reason,now() if state in ('blocked','failed') else None,run['execution_id']))
                        event(c,'execution.status_changed',run,payload={'status':state,'reason_code':reason or decision.reasons[0]})
                    c.execute('UPDATE executions SET active_duration_ms=? WHERE execution_id=?',
                              (int((time.monotonic()-self._started[run['execution_id']])*1000),run['execution_id']))
                    c_t0 = time.monotonic()
                    committing = True
                    self.db.commit(c)
                    committing = False
                    commit_ms = (time.monotonic() - c_t0) * 1000.0
                    eval_ms = (time.monotonic() - tx_t0) * 1000.0
                    approved_id = apid
                except Exception:
                    if not committing:
                        c.rollback()
                    raise
            return result, {
                'eid': run['execution_id'],
                'aid': aid,
                'did': did,
                'tool': tool,
                'decision': decision,
                'approval_id': approved_id,
                'receipt_id': result.receipt_id,
                'recovery_parent_action_id': recovery_parent_action_id,
                'eval_ms': eval_ms,
                'handler_ms': handler_ms,
                'commit_ms': commit_ms,
                'final_state': state if decision.effect != 'ALLOW' else 'running',
            }, None
        except Exception as exc:
            if permit:
                permit.active = False
            if committing:
                self.mark_unready()
                err_tel = ('uncertain', tool or 'unknown', None)
                if entered:
                    return Result(kind='outcome_unknown',effect='ALLOW',action_id=aid,error_code='COMMIT_OUTCOME_UNKNOWN',audit_persisted=None), None, err_tel
                return Result(kind='indeterminate',effect='INDETERMINATE',action_id=aid,reason_codes=('AUDIT_UNAVAILABLE',),audit_persisted=False), None, err_tel
            code = exc.code if isinstance(exc,CoreError) else ('AUDIT_UNAVAILABLE' if isinstance(exc,sqlite3.Error) else 'TOOL_FAILED')
            if isinstance(exc,sqlite3.Error):
                self.mark_unready()
            recorded = False
            ended_eid = None
            if aid:
                try:
                    with self.db.transaction() as c:
                        current = self._run(c,run['execution_id'])
                        if current['status'] not in ('running','waiting_approval','recovering'):
                            event(c,'runtime.guard_failed',current,aid,payload={'reason_code':code})
                        else:
                            d = decision if entered else Decision('INDETERMINATE',(code,),())
                            self._decision(c,run,aid,did,d,policy,manifest,tool,safe_args,facts,rollback=entered)
                            c.execute("UPDATE actions SET status='failed',finished_at=? WHERE action_id=?",(now(),aid))
                            c.execute("UPDATE executions SET status='failed',stop_reason=?,ended_at=? WHERE execution_id=?",(code,now(),run['execution_id']))
                            event(c,'tool.failed' if entered else 'runtime.guard_failed',run,aid,did,payload={'error_code':code})
                            ended_eid = run['execution_id']
                    recorded = True
                except Exception:
                    self.mark_unready()
            else:
                try:
                    with self.db.transaction() as c:
                        event(c,'runtime.guard_failed',payload={'reason_code':code})
                        if isinstance(context,RunContext) and (code in ('DEADLINE_EXCEEDED','BUDGET_EXHAUSTED') or (recovery_parent_action_id is not None and code=='INVALID_ARGUMENTS')):
                            c.execute("UPDATE executions SET status=?,ended_at=?,stop_reason=? WHERE execution_id=? AND agent_id=? AND process_epoch=? AND status IN ('running','recovering')",
                                      ('failed' if code=='DEADLINE_EXCEEDED' else 'blocked',now(),code,context.execution_id,context.agent_id,self.epoch))
                            ended_eid = context.execution_id
                    recorded = True
                except Exception:
                    self.mark_unready()
            err_tel = ('failed', 'failed' if (aid or code=='DEADLINE_EXCEEDED') else 'blocked', (ended_eid, code)) if ended_eid else None
            return Result(kind='execution_failed' if entered else 'indeterminate',effect='ALLOW' if entered else 'INDETERMINATE',action_id=aid,decision_id=did if recorded and aid else None,error_code=code,reason_codes=(code,),audit_persisted=recorded), None, err_tel

    def submit_proposal(self, context, proposal, *, recovery_parent_action_id=None):
        result, tel_spec, err_tel = self._submit_proposal_locked(
            context, proposal, recovery_parent_action_id=recovery_parent_action_id
        )
        try:
            if tel_spec is not None:
                self._emit_submit_telemetry(**tel_spec)
            elif err_tel is not None:
                kind, detail, extra = err_tel
                if kind == 'uncertain':
                    self.telemetry.add_counter('outcome_uncertain', 1, {'tool_id': detail, 'outcome': 'commit_unknown'})
                elif kind == 'failed' and extra is not None:
                    ended_eid, code = extra
                    self.telemetry.add_counter('execution_completed', 1, {'outcome': detail, 'reason_code': code})
                    self.telemetry.emit_instant_span('execution.complete', attributes={'verityops.execution_id': ended_eid, 'verityops.execution_status': detail, 'verityops.reason_code': code})
        except Exception:
            pass
        return result

    def _execute(self,permit,tool,args,run,aid,facts,connection=None):
        owned = permit is None
        if owned: permit = _sales._Permit(connection)
        try:
            return _sales._dispatch(permit,tool,args,run,aid,facts)
        finally:
            if owned: permit.active=False

    def _emit_submit_telemetry(
        self,
        *,
        eid,
        aid,
        did,
        tool,
        decision,
        approval_id,
        receipt_id,
        recovery_parent_action_id,
        eval_ms,
        handler_ms,
        commit_ms,
        final_state,
    ):
        reason = decision.reasons[0] if decision and decision.reasons else 'NONE'
        effect = decision.effect if decision else 'INDETERMINATE'
        tool_label = tool or 'unknown'
        self.telemetry.emit_instant_span(
            'gateway.authorization',
            attributes={
                'verityops.execution_id': eid,
                'verityops.action_id': aid,
                'verityops.decision_id': did,
                'verityops.tool_id': tool_label,
                'verityops.decision_effect': effect,
                'verityops.reason_code': reason,
                'verityops.duration_ms': round(eval_ms, 3) if eval_ms is not None else None,
            },
        )
        self.telemetry.add_counter('gateway_decisions', 1, {'tool_id': tool_label, 'effect': effect, 'reason_code': reason})
        if eval_ms is not None:
            self.telemetry.record_histogram('gateway_duration_ms', eval_ms, {'tool_id': tool_label, 'effect': effect})
        if handler_ms is not None:
            self.telemetry.emit_instant_span(
                'protected.handler',
                attributes={'verityops.execution_id': eid, 'verityops.action_id': aid, 'verityops.tool_id': tool_label, 'verityops.duration_ms': round(handler_ms, 3)},
            )
            self.telemetry.record_histogram('handler_duration_ms', handler_ms, {'tool_id': tool_label, 'outcome': 'ok'})
        if receipt_id is not None and commit_ms is not None:
            self.telemetry.emit_instant_span(
                'receipt.commit',
                attributes={'verityops.execution_id': eid, 'verityops.action_id': aid, 'verityops.receipt_id': receipt_id, 'verityops.tool_id': tool_label, 'verityops.duration_ms': round(commit_ms, 3)},
            )
            self.telemetry.record_histogram('receipt_commit_duration_ms', commit_ms, {'tool_id': tool_label})
        if approval_id is not None:
            self.telemetry.emit_instant_span(
                'approval.issuance',
                attributes={'verityops.execution_id': eid, 'verityops.action_id': aid, 'verityops.approval_id': approval_id, 'verityops.tool_id': tool_label},
            )
        if recovery_parent_action_id is not None:
            self.telemetry.emit_instant_span(
                'execution.recovery',
                attributes={'verityops.execution_id': eid, 'verityops.action_id': aid, 'verityops.tool_id': tool_label},
            )
            self.telemetry.add_counter('recovery_proposed', 1, {'tool_id': tool_label, 'outcome': effect})
        if final_state in ('blocked', 'failed'):
            self.telemetry.emit_instant_span(
                'execution.complete',
                attributes={'verityops.execution_id': eid, 'verityops.execution_status': final_state, 'verityops.reason_code': reason},
            )
            self.telemetry.add_counter('execution_completed', 1, {'outcome': final_state, 'reason_code': reason})
