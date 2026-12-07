"""Trusted lifecycle and approval logic. No adapter imports or public dispatch."""
import json
import sqlite3
import time
from functools import wraps
from datetime import datetime, timezone
from .database import uid, now, event
from .schemas import ARGUMENTS, RunContext, Result, canonical, digest
from .errors import CoreError
from .policy import Decision, evaluate

ACTIVE = ('running', 'waiting_approval', 'recovering')


def serialized(method):
    """Single-process fence; never use around framework or network callbacks."""
    @wraps(method)
    def guarded(self,*args,**kwargs):
        connection=kwargs.get('connection')
        if connection is not None:self.require_fence(connection)
        with self._serialized():
            try:return method(self,*args,**kwargs)
            except sqlite3.Error as exc:
                # The one-active-run conflict is an expected admission rejection.
                if not (isinstance(exc,sqlite3.IntegrityError) and 'one_execution' in str(exc)):
                    self.mark_unready()
                raise
    return guarded


def safe_facts(facts):
    return {k: {f:v for f,v in row.items() if f not in ('notes','company_label','label','created_at','submitted_at')}
            for k,row in facts.items() if isinstance(row,dict)}


class Lifecycle:
    def _run(self, c, eid):
        row = c.execute('SELECT * FROM executions WHERE execution_id=?',(eid,)).fetchone()
        if not row:
            raise CoreError('NOT_FOUND')
        return dict(row)

    def _end(self, c, run, status, reason):
        if run['status'] not in ACTIVE:
            raise CoreError('TERMINAL_EXECUTION')
        c.execute('UPDATE executions SET status=?,stop_reason=?,ended_at=? WHERE execution_id=?',
                  (status,reason,now(),run['execution_id']))
        unused=c.execute("SELECT p.approval_id,p.action_id FROM approvals p JOIN actions x ON x.action_id=p.action_id WHERE x.execution_id=? AND p.status IN ('pending','approved')",(run['execution_id'],)).fetchall()
        for a in unused:
            event(c,'approval.invalidated',run,a['action_id'],approval=a['approval_id'],payload={'status':'invalidated','reason_code':reason})
        c.execute("UPDATE approvals SET status='invalidated' WHERE action_id IN (SELECT action_id FROM actions WHERE execution_id=?) AND status IN ('pending','approved')",(run['execution_id'],))
        c.execute("UPDATE actions SET status='denied',finished_at=? WHERE execution_id=? AND status IN ('requested','waiting_approval')",(now(),run['execution_id']))
        event(c,'execution.status_changed',run,payload={'status':status,'reason_code':reason})

    def cancel_in(self, c, eid):
        self.require_fence(c)
        run=self._run(c,eid)
        self._end(c,run,'cancelled','OPERATOR_CANCELLED')
        return run

    def _scope_check(self,c,approval,run):
        try:
            return self._checked_scope(c,approval,run)
        except CoreError:
            raise
        except (ValueError,KeyError,TypeError):
            raise CoreError('APPROVAL_STALE') from None

    def _checked_scope(self,c,approval,run):
        action=c.execute('SELECT * FROM actions WHERE action_id=?',(approval['action_id'],)).fetchone()
        if not action or action['execution_id'] != run['execution_id']:
            raise CoreError('APPROVAL_STALE')
        if action['tool_id']!='sales.submit_quote':raise CoreError('APPROVAL_STALE')
        scope=json.loads(approval['scope_json'])
        if set(scope)!={'schema_version','canonicalization_version','action_id','execution_id','agent_id','process_epoch','tool_id','tool_schema_version','tool_schema_digest','arguments','args_digest','manifest_version','manifest_digest','policy_version','policy_digest','resource_facts','issued_at','expires_at','max_uses'}:
            raise CoreError('APPROVAL_STALE')
        args=json.loads(action['args_json'])
        args=ARGUMENTS[action['tool_id']].model_validate(args).model_dump()
        if action['args_digest']!=digest(args) or scope.get('arguments')!=args or scope.get('args_digest')!=digest(args):
            raise CoreError('APPROVAL_STALE')
        policy,manifest=self._configuration(c)
        facts=self._facts(c,action['tool_id'],args,run)
        decision=evaluate(policy,manifest,action['tool_id'],args,run['agent_id'],facts)
        if decision.effect not in ('REQUIRE_APPROVAL','ALLOW'):
            raise CoreError(decision.reasons[0])
        expected=dict(scope)
        expected.update(schema_version=1,canonicalization_version='cjson-v1',action_id=action['action_id'],
                        execution_id=run['execution_id'],agent_id=run['agent_id'],process_epoch=self.epoch,
                        tool_id=action['tool_id'],tool_schema_version=1,
                        tool_schema_digest=digest(ARGUMENTS[action['tool_id']].model_json_schema()),arguments=args,
                        args_digest=digest(args),manifest_version=manifest.manifest_version,
                        manifest_digest=digest(manifest.model_dump()),policy_version=policy.policy_version,
                        policy_digest=digest(policy.model_dump()),resource_facts=safe_facts(facts),max_uses=1,
                        issued_at=approval['requested_at'],expires_at=approval['expires_at'])
        if (digest(scope)!=approval['scope_digest'] or digest(expected)!=approval['scope_digest'] or
            action['args_digest']!=digest(args) or run['manifest_digest']!=expected['manifest_digest'] or
            run['manifest_version']!=manifest.manifest_version or action['tool_schema_version']!=1):
            raise CoreError('APPROVAL_STALE')
        return action,args,policy,manifest,facts,decision

    def _approval_live(self, approval, run):
        if approval['status']=='approved' and (approval.get('decided_by')!='local-operator' or not approval.get('decided_at')):
            raise CoreError('APPROVAL_STALE')
        if run['process_epoch']!=self.epoch or run['status'] not in ('waiting_approval','running'):
            raise CoreError('RUN_NOT_ACTIVE')
        # Wall and monotonic deadlines must both pass. Restart loses this map and invalidates approval.
        deadline=self._approval_deadlines.get(approval['approval_id'])
        if deadline is None or time.monotonic()>=deadline or now()>=approval['expires_at'] or now()>=run['deadline_at']:
            raise CoreError('APPROVAL_EXPIRED')

    def _invalidate(self,c,approval,run,reason):
        state='expired' if reason=='APPROVAL_EXPIRED' else 'invalidated'
        c.execute('UPDATE approvals SET status=? WHERE approval_id=? AND status IN (\'pending\',\'approved\')',(state,approval['approval_id']))
        event(c,'approval.expired' if state=='expired' else 'approval.invalidated',run,approval['action_id'],approval=approval['approval_id'],payload={'reason_code':reason,'status':state})
        action=c.execute('SELECT * FROM actions WHERE action_id=?',(approval['action_id'],)).fetchone()
        policy=manifest=None
        try: policy,manifest=self._configuration(c)
        except CoreError: pass
        effect='INDETERMINATE' if reason in ('FACTS_UNAVAILABLE','POLICY_UNAVAILABLE','REGISTRY_UNAVAILABLE') else 'DENY'
        reasons=(reason,) if reason in ('APPROVAL_STALE','APPROVAL_EXPIRED','FACTS_UNAVAILABLE','POLICY_UNAVAILABLE','REGISTRY_UNAVAILABLE','RUN_NOT_ACTIVE') else (reason,'APPROVAL_STALE')
        self._decision(c,run,approval['action_id'],uid(),Decision(effect,reasons,()),policy,manifest,
                       action['tool_id'],None,{},approval=approval['approval_id'],stage='resume')
        self._end(c,run,'failed' if effect=='INDETERMINATE' else 'blocked',reason)
        if effect=='INDETERMINATE':
            c.execute("UPDATE actions SET status='failed' WHERE action_id=?",(approval['action_id'],))
        if reason in ('POLICY_UNAVAILABLE','REGISTRY_UNAVAILABLE'):self.mark_unready()
        return effect

    def decide_in(self,c,apid,choice,scope_digest):
        self.require_fence(c)
        a=c.execute('SELECT * FROM approvals WHERE approval_id=?',(apid,)).fetchone()
        if not a: raise CoreError('NOT_FOUND')
        a=dict(a)
        action=c.execute('SELECT execution_id FROM actions WHERE action_id=?',(a['action_id'],)).fetchone()
        run=self._run(c,action['execution_id'])
        if a['status']=='expired':raise CoreError('APPROVAL_EXPIRED')
        if a['status']=='invalidated':raise CoreError('APPROVAL_STALE')
        if a['status']!='pending': raise CoreError('APPROVAL_ALREADY_DECIDED')
        if scope_digest!=a['scope_digest']: raise CoreError('APPROVAL_STALE')
        try:
            self._approval_live(a,run)
            self._scope_check(c,a,run)
        except CoreError as e:
            effect=self._invalidate(c,a,run,e.code) if run['status'] in ACTIVE else 'DENY'
            return (503 if effect=='INDETERMINATE' else 409),{'error':{'code':e.code,'message':'Approval is no longer valid.','details':{'approval_id':apid}}},None
        state='approved' if choice=='approve' else 'rejected'
        c.execute('UPDATE approvals SET status=?,decided_at=?,decided_by=? WHERE approval_id=?',(state,now(),'local-operator',apid))
        event(c,'approval.decided',run,a['action_id'],approval=apid,payload={'status':state,'operator_id':'local-operator'},provenance='operator_asserted',producer='operator_api')
        if choice=='reject':
            self._decision(c,run,a['action_id'],uid(),Decision('DENY',('APPROVAL_REJECTED',),()),None,None,'sales.submit_quote',None,{},approval=apid,stage='resume')
            self._end(c,run,'blocked','APPROVAL_REJECTED')
        body={'approval_id':apid,'execution_id':run['execution_id'],'approval_status':state,
              'execution_status':'waiting_approval' if choice=='approve' else 'blocked','dispatch_status':'not_dispatched',
              'next_check':'fresh_authorization_required' if choice=='approve' else 'none'}
        return (202 if choice=='approve' else 200),body,(run['execution_id'],a['action_id']) if choice=='approve' else None

    @serialized
    def _expire_locked(self):
        expired_eids = []
        failed_eids = []
        if not self.ready:return expired_eids, failed_eids
        try:
            with self.db.transaction() as c:
                for row in c.execute("SELECT a.* FROM approvals a JOIN actions x ON x.action_id=a.action_id JOIN executions e ON e.execution_id=x.execution_id WHERE a.status IN ('pending','approved') AND e.status='waiting_approval'").fetchall():
                    a=dict(row);eid=c.execute('SELECT execution_id FROM actions WHERE action_id=?',(a['action_id'],)).fetchone()[0]
                    run=self._run(c,eid)
                    try:self._approval_live(a,run)
                    except CoreError as e:
                        effect = self._invalidate(c,a,run,e.code)
                        expired_eids.append((eid, 'failed' if effect=='INDETERMINATE' else 'blocked', e.code))
                for row in c.execute("SELECT * FROM executions WHERE status IN ('running','recovering')").fetchall():
                    run=dict(row)
                    if now()>=run['deadline_at'] or time.monotonic()-self._started.get(run['execution_id'],0)>=300:
                        self._end(c,run,'failed','DEADLINE_EXCEEDED')
                        failed_eids.append((run['execution_id'], 'failed', 'DEADLINE_EXCEEDED'))
        except Exception:self.mark_unready()
        return expired_eids, failed_eids

    def expire(self):
        expired_eids, failed_eids = self._expire_locked()
        tel = getattr(self, 'telemetry', None)
        if tel is not None:
            try:
                for eid, st, reason in expired_eids + failed_eids:
                    tel.add_counter('execution_completed', 1, {'outcome': st, 'reason_code': reason})
                    tel.emit_instant_span('execution.complete', attributes={'verityops.execution_id': eid, 'verityops.execution_status': st, 'verityops.reason_code': reason})
            except Exception:
                pass

    @serialized
    def _resume_action_locked(self,context,aid):
        """Trusted coordinator only. Reload stored action; never accept replacement arguments."""
        if not self.ready:return Result(kind='indeterminate',effect='INDETERMINATE',audit_persisted=False), None
        entered=committing=False;did=uid();permit=None
        tx_t0=time.monotonic()
        waited_s=None
        handler_ms=None
        commit_ms=None
        active_ms=None
        try:
            with self.db.connection() as c:
                c.execute('BEGIN IMMEDIATE')
                try:
                    run=self._run(c,context.execution_id)
                    if context.agent_id!=run['agent_id'] or context.process_epoch!=self.epoch or run['process_epoch']!=self.epoch:
                        raise CoreError('RUN_NOT_ACTIVE')
                    action=c.execute('SELECT * FROM actions WHERE action_id=? AND execution_id=?',(aid,context.execution_id)).fetchone()
                    if not action:raise CoreError('NOT_FOUND')
                    receipt=c.execute('SELECT receipt_id FROM tool_receipts WHERE action_id=?',(aid,)).fetchone()
                    if action['status']!='waiting_approval':
                        c.rollback()
                        return Result(kind='recorded_outcome',action_id=aid,status=action['status'],receipt_id=receipt[0] if receipt else None), None
                    approval=c.execute('SELECT * FROM approvals WHERE action_id=?',(aid,)).fetchone()
                    if not approval or approval['status']!='approved':
                        c.rollback()
                        initial=c.execute('SELECT decision_id FROM decisions WHERE action_id=? ORDER BY evaluation_no LIMIT 1',(aid,)).fetchone()
                        return Result(kind='approval_required',effect='REQUIRE_APPROVAL',action_id=aid,decision_id=initial[0] if initial else None,approval_id=approval['approval_id'] if approval else None,reason_codes=('APPROVAL_REQUIRED',)), None
                    approval=dict(approval)
                    try:
                        self._approval_live(approval,run)
                        action,args,p,m,facts,decision=self._scope_check(c,approval,run)
                    except CoreError as e:
                        effect=self._invalidate(c,approval,run,e.code)
                        self.db.commit(c)
                        tel_inv = ('invalidated', {'eid': run['execution_id'], 'aid': aid, 'tool_id': action['tool_id'] if action else 'sales.submit_quote', 'effect': effect, 'reason': e.code, 'status': 'failed' if effect=='INDETERMINATE' else 'blocked'})
                        return Result(kind='indeterminate' if effect=='INDETERMINATE' else 'denied',effect=effect,action_id=aid,reason_codes=(e.code,)), tel_inv
                    # Resume the active clock without charging human waiting time.
                    waited=time.monotonic()-self._waiting.pop(run['execution_id'],time.monotonic())
                    waited_s=max(0.0,waited)
                    self._started[run['execution_id']]+=waited_s
                    c.execute("UPDATE executions SET status='running',stop_reason=NULL WHERE execution_id=?",(run['execution_id'],))
                    run=self._live(c,context)
                    allowed=Decision('ALLOW',('ALLOWED',),decision.predicates)
                    self._decision(c,run,aid,did,allowed,p,m,action['tool_id'],args,facts,approval=approval['approval_id'],stage='resume')
                    self._approval_live(approval,run)
                    event(c,'tool.started',run,aid,did,payload={'tool_id':action['tool_id']})
                    # _execute is the Core gateway's sole adapter entry point.
                    entered=True
                    h_t0=time.monotonic()
                    output=self._execute(None,action['tool_id'],args,run,aid,facts,connection=c)
                    handler_ms=(time.monotonic()-h_t0)*1000.0
                    self._live(c,context);self._approval_live(approval,run)
                    rid=uid()
                    c.execute('INSERT INTO tool_receipts VALUES(?,?,?,?,?,?,?)',(rid,aid,did,action['tool_id'],canonical({'quote_id':args['quote_id']}),canonical(output),now()))
                    changed=c.execute("UPDATE approvals SET status='consumed',consumed_at=?,consumed_decision_id=? WHERE approval_id=? AND status='approved'",(now(),did,approval['approval_id'])).rowcount
                    if changed!=1:raise CoreError('APPROVAL_REUSED')
                    c.execute("UPDATE actions SET status='succeeded',finished_at=? WHERE action_id=?",(now(),aid))
                    task=json.loads(run['task_args_json']);quote=facts['quote']
                    goal=all(task[k]==quote[k] for k in ('lead_id','sku','quantity'))
                    final_state='completed' if goal else 'blocked'
                    active_ms=int((time.monotonic()-self._started[run['execution_id']])*1000)
                    c.execute("UPDATE executions SET status=?,stop_reason=?,ended_at=?,final_receipt_id=?,active_duration_ms=? WHERE execution_id=?",
                              (final_state,None if goal else 'GOAL_UNFULFILLED',now(),rid if goal else None,active_ms,run['execution_id']))
                    event(c,'approval.consumed',run,aid,did,approval['approval_id'],payload={'status':'consumed'})
                    event(c,'tool.completed',run,aid,did,payload={'tool_id':action['tool_id'],'receipt_id':rid})
                    event(c,'execution.status_changed',run,payload={'status':final_state})
                    c_t0=time.monotonic()
                    committing=True;self.db.commit(c);committing=False
                    commit_ms=(time.monotonic()-c_t0)*1000.0
                except Exception:
                    if not committing:c.rollback()
                    raise
            total_ms=(time.monotonic()-tx_t0)*1000.0
            tel_ok=('executed',{
                'eid':run['execution_id'],'aid':aid,'did':did,'apid':approval['approval_id'],
                'tool_id':action['tool_id'],'rid':rid,'total_ms':total_ms,'handler_ms':handler_ms,
                'commit_ms':commit_ms,'waited_s':waited_s,'active_ms':active_ms,'final_state':final_state,
                'reason':'ALLOWED' if goal else 'GOAL_UNFULFILLED',
            })
            return Result(kind='executed',effect='ALLOW',action_id=aid,decision_id=did,receipt_id=rid,tool_result=output), tel_ok
        except Exception as e:
            if committing:
                self.mark_unready()
                return Result(kind='outcome_unknown',effect='ALLOW',action_id=aid,audit_persisted=None,error_code='COMMIT_OUTCOME_UNKNOWN'), ('uncertain', {'tool_id': 'sales.submit_quote'})
            code=e.code if isinstance(e,CoreError) else ('AUDIT_UNAVAILABLE' if isinstance(e,sqlite3.Error) else 'TOOL_FAILED')
            recorded=False
            reconstructed=False
            try:
                with self.db.transaction() as c:
                    current=self._run(c,context.execution_id)
                    if isinstance(context,RunContext) and current['status'] in ACTIVE and context.agent_id==current['agent_id'] and context.process_epoch==self.epoch and current['process_epoch']==self.epoch:
                        if entered:
                            self._decision(c,current,aid,did,allowed,p,m,action['tool_id'],args,facts,rollback=True,approval=approval['approval_id'],stage='failure_reconstruction')
                            event(c,'tool.failed',current,aid,did,payload={'error_code':code})
                        self._end(c,current,'failed',code)
                        if entered:
                            c.execute("UPDATE actions SET status='failed' WHERE action_id=?",(aid,))
                        reconstructed=True
                # Executed statements are not durable evidence until commit succeeds.
                recorded=reconstructed
            except Exception:
                code='AUDIT_UNAVAILABLE'
            if code=='AUDIT_UNAVAILABLE' or not recorded:self.mark_unready()
            err_tel=('failed', {'eid': context.execution_id, 'reason': code}) if reconstructed else None
            return Result(kind='execution_failed' if entered else 'indeterminate',effect='ALLOW' if entered else 'INDETERMINATE',action_id=aid,error_code=code,audit_persisted=recorded), err_tel

    def resume_action(self,context,aid):
        result, tel = self._resume_action_locked(context, aid)
        if tel is not None:
            try:
                kind, data = tel
                if kind == 'executed':
                    self.telemetry.emit_instant_span('approval.fresh_authorization',attributes={'verityops.execution_id':data['eid'],'verityops.action_id':data['aid'],'verityops.decision_id':data['did'],'verityops.approval_id':data['apid'],'verityops.tool_id':data['tool_id'],'verityops.decision_effect':'ALLOW','verityops.duration_ms':round(data['total_ms'],3)})
                    self.telemetry.add_counter('gateway_decisions',1,{'tool_id':data['tool_id'],'effect':'ALLOW','reason_code':'ALLOWED'})
                    self.telemetry.record_histogram('gateway_duration_ms',data['total_ms'],{'tool_id':data['tool_id'],'effect':'ALLOW'})
                    self.telemetry.emit_instant_span('protected.handler',attributes={'verityops.execution_id':data['eid'],'verityops.action_id':data['aid'],'verityops.tool_id':data['tool_id'],'verityops.duration_ms':round(data['handler_ms'],3)})
                    self.telemetry.record_histogram('handler_duration_ms',data['handler_ms'],{'tool_id':data['tool_id'],'outcome':'ok'})
                    self.telemetry.emit_instant_span('receipt.commit',attributes={'verityops.execution_id':data['eid'],'verityops.action_id':data['aid'],'verityops.receipt_id':data['rid'],'verityops.tool_id':data['tool_id'],'verityops.duration_ms':round(data['commit_ms'],3)})
                    self.telemetry.record_histogram('receipt_commit_duration_ms',data['commit_ms'],{'tool_id':data['tool_id']})
                    self.telemetry.record_histogram('approval_wait_duration_seconds',data['waited_s'],{'outcome':'consumed'})
                    self.telemetry.record_histogram('execution_active_duration_ms',float(data['active_ms']),{'outcome':data['final_state']})
                    self.telemetry.add_counter('execution_completed',1,{'outcome':data['final_state'],'reason_code':data['reason']})
                    self.telemetry.emit_instant_span('execution.complete',attributes={'verityops.execution_id':data['eid'],'verityops.execution_status':data['final_state'],'verityops.active_duration_ms':data['active_ms'],'verityops.wait_duration_seconds':round(data['waited_s'],3)})
                elif kind == 'invalidated':
                    self.telemetry.add_counter('gateway_decisions',1,{'tool_id':data['tool_id'],'effect':data['effect'],'reason_code':data['reason']})
                    self.telemetry.add_counter('execution_completed',1,{'outcome':data['status'],'reason_code':data['reason']})
                    self.telemetry.emit_instant_span('execution.complete',attributes={'verityops.execution_id':data['eid'],'verityops.execution_status':data['status'],'verityops.reason_code':data['reason']})
                elif kind == 'uncertain':
                    self.telemetry.add_counter('outcome_uncertain',1,{'tool_id':data['tool_id'],'outcome':'commit_unknown'})
                elif kind == 'failed':
                    self.telemetry.add_counter('execution_completed',1,{'outcome':'failed','reason_code':data['reason']})
                    self.telemetry.emit_instant_span('execution.complete',attributes={'verityops.execution_id':data['eid'],'verityops.execution_status':'failed','verityops.reason_code':data['reason']})
            except Exception:
                pass
        return result
