"""Trusted graph/runtime facade: budget accounting, registry reads and safe evidence.

No model output can create execution identity or authorize a tool.
"""
import json
import time
import sqlite3
from functools import wraps
from datetime import datetime
from .database import event, now
from .errors import CoreError
from .lifecycle import ACTIVE
from .schemas import RunContext

def storage_guard(method):
    @wraps(method)
    def guarded(self,*args,**kwargs):
        with self.core._serialized():
            if not self.core.ready:raise CoreError('AUDIT_UNAVAILABLE')
            try:return method(self,*args,**kwargs)
            except sqlite3.Error:
                self.core.mark_unready()
                raise CoreError('AUDIT_UNAVAILABLE') from None
    return guarded

class AgentRuntime:
    def __init__(self, core):
        self.core = core
        self._providers = {}

    def context(self,eid):
        return RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=self.core.epoch)

    @storage_guard
    def assert_live(self,ctx):
        with self.core.db.connection() as c:return self.core._live(c,ctx)

    @storage_guard
    def prepare(self,ctx,model):
        with self.core.db.transaction() as c:
            run=self.core._live(c,ctx);_,manifest=self.core._configuration(c)
            if manifest.manifest_version!=run['manifest_version']:
                raise CoreError('REGISTRY_UNAVAILABLE')
            skill=c.execute("SELECT content_json FROM registry_snapshots WHERE kind='skill' AND version_id='prepare-sales-quote:v1'").fetchone()
            self._providers[ctx.execution_id]=getattr(model,'provider_id','ollama-local')
            c.execute('UPDATE executions SET model_id=?,model_digest=? WHERE execution_id=?',
                      (model.identifier,model.digest,ctx.execution_id))
            return {'task':json.loads(run['task_args_json']),'skill':json.loads(skill[0])['guidance'],
                    'instruction':self.core._instructions.get(ctx.execution_id,'')}

    @storage_guard
    def model_started(self,ctx):
        exhausted=False
        with self.core.db.transaction() as c:
            run=self.core._live(c,ctx)
            if run['model_turn_count']>=6 or run['action_count']>=8:
                self.core._end(c,run,'blocked','BUDGET_EXHAUSTED');exhausted=True
            else:
                c.execute('UPDATE executions SET model_turn_count=model_turn_count+1 WHERE execution_id=?',(ctx.execution_id,))
                event(c,'model.call_started',run,payload={'provider_id':self._providers.get(ctx.execution_id,'ollama-local'),
                                                        'model_id':run['model_id'],'model_digest':run['model_digest'],
                                                        'model_turn':run['model_turn_count']+1},producer='harness')
        if exhausted:raise CoreError('BUDGET_EXHAUSTED')
        active=300-(time.monotonic()-self.core._started[ctx.execution_id])
        wall=datetime.fromisoformat(run['deadline_at'].replace('Z','+00:00')).timestamp()-time.time()
        remaining=min(120,active,wall)
        if remaining<=0:raise CoreError('DEADLINE_EXCEEDED')
        return remaining

    @storage_guard
    def model_event(self,ctx,kind,started,reply=None,code=None):
        with self.core.db.transaction() as c:
            run=self.core._run(c,ctx.execution_id)
            if run['status'] not in ACTIVE:return
            payload={'duration_ms':int((time.monotonic()-started)*1000),
                     'provider_id':self._providers.get(ctx.execution_id,'ollama-local'),
                     'model_id':run['model_id']}
            if code:payload['error_code']=code
            if reply:payload.update(prompt_tokens=reply.prompt_tokens,output_tokens=reply.output_tokens)
            event(c,kind,run,payload=payload,producer='harness')

    def fail(self,ctx,code,blocked=False):
        ended_status=None
        with self.core._serialized():
            if not self.core.ready:return
            try:
                with self.core.db.transaction() as c:
                    run=self.core._run(c,ctx.execution_id)
                    if run['status'] in ACTIVE:
                        target='blocked' if blocked else 'failed'
                        self.core._end(c,run,target,code)
                        event(c,'runtime.guard_failed',run,payload={'reason_code':code},producer='harness')
                        ended_status=target
            except Exception:self.core.mark_unready()
        if ended_status is not None:
            tel=getattr(self.core,'telemetry',None)
            if tel is not None:
                tel.add_counter('execution_completed',1,{'outcome':ended_status,'reason_code':code})
                tel.emit_instant_span('execution.complete',attributes={'verityops.execution_id':ctx.execution_id,'verityops.execution_status':ended_status,'verityops.reason_code':code})

    @storage_guard
    def output_omitted(self,ctx,count):
        with self.core.db.transaction() as c:
            run=self.core._run(c,ctx.execution_id)
            if run['status'] not in ACTIVE:return
            event(c,'agent.output_omitted',run,payload={'content_omitted':True,'character_count':count},
                  provenance='agent_generated',producer='harness')

    def finish(self,ctx):
        with self.core._serialized():
            if not self.core.ready:return False
            return self._finish_ready(ctx)

    @storage_guard
    def _finish_ready(self,ctx):
        with self.core.db.connection() as c:
            run=self.core._run(c,ctx.execution_id)
            if run['status']=='completed' and run['final_receipt_id']:
                found=c.execute("SELECT 1 FROM tool_receipts t JOIN actions a ON a.action_id=t.action_id JOIN quotes q ON q.submitted_action_id=a.action_id WHERE t.receipt_id=? AND a.execution_id=? AND t.tool_id='sales.submit_quote' AND q.status='submitted'",(run['final_receipt_id'],ctx.execution_id)).fetchone()
                if found:return True
            active=run['status'] in ACTIVE
        if active:self.fail(ctx,'GOAL_UNFULFILLED',blocked=True)
        return False

    def proposal(self,ctx,proposal,parent=None):
        return self.core.submit_proposal(ctx,proposal,recovery_parent_action_id=parent)

    @storage_guard
    def recovery_arguments(self,ctx,aid):
        with self.core.db.connection() as c:
            run=self.core._run(c,ctx.execution_id)
            if run['status']!='recovering':raise CoreError('RUN_NOT_ACTIVE')
            row=c.execute("SELECT args_json FROM actions WHERE action_id=? AND execution_id=? AND status='denied'",(aid,ctx.execution_id)).fetchone()
            if not row:raise CoreError('RUN_NOT_ACTIVE')
            return dict(json.loads(row[0]),discount_bps=1000)
