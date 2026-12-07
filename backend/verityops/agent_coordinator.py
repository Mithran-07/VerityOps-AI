"""Single live graph coordinator. Approval still resumes through the existing gateway."""
import os
import json
from threading import Lock
from .coordinator import Coordinator
from .agent_runtime import AgentRuntime
from .agent_graph import SalesGraph
from .providers import UnavailableProviderStub, create_production_provider
from .errors import CoreError

class AgentCoordinator(Coordinator):
    def __init__(self, core, model=None, *, provider_id=None, model_id=None):
        # Explicitly disable framework cloud tracing; never accept environment callbacks.
        os.environ['LANGCHAIN_TRACING_V2']='false'
        os.environ['LANGSMITH_TRACING']='false'
        self.runtime=AgentRuntime(core)
        selected_provider=provider_id or os.environ.get('VERITYOPS_MODEL_PROVIDER','ollama-local')
        selected_model=model_id or os.environ.get('VERITYOPS_OLLAMA_MODEL','qwen2.5:3b-instruct')
        if model is not None:
            self.model=model
        else:
            try:
                self.model=create_production_provider(selected_provider,model_id=selected_model)
            except Exception:
                self.model=UnavailableProviderStub(selected_provider,selected_model)
        try:
            self.model.discover();self.model_available=True
        except Exception:self.model_available=False
        self.sales=SalesGraph(self.runtime,self.model)
        self._state_lock=Lock()
        self._begun=set()
        self._active_workers=set()
        self._trace_contexts={}
        super().__init__(core)

    def start(self,context,parameters):
        telemetry=getattr(self.core,'telemetry',None)
        if telemetry is not None:
            with self._state_lock:
                self._trace_contexts[context.execution_id]=telemetry.capture_context()
        return super().start(context,parameters)

    def _workflow(self,context,parameters):
        with self._state_lock:
            if context.execution_id in self._begun:return
            self._begun.add(context.execution_id)
            self._active_workers.add(context.execution_id)
            parent_ctx=self._trace_contexts.get(context.execution_id)
        telemetry=getattr(self.core,'telemetry',None)
        try:
            if not self.model_available:raise CoreError('MODEL_UNAVAILABLE')
            if telemetry is not None:
                with telemetry.use_context(parent_ctx):
                    with telemetry.span('agent.workflow',attributes={'verityops.execution_id':context.execution_id,'verityops.model_id':self.model.identifier}):
                        self.sales.start(context)
            else:
                self.sales.start(context)
        except Exception as e:
            self.runtime.fail(context,e.code if isinstance(e,CoreError) else 'MODEL_OUTPUT_INVALID')
        finally:
            with self._state_lock:
                self._active_workers.discard(context.execution_id)
            self._discard_if_terminal(context.execution_id)

    def _resume(self,eid,aid):
        ctx=self.runtime.context(eid)
        telemetry=getattr(self.core,'telemetry',None)
        with self._state_lock:
            self._active_workers.add(eid)
            parent_ctx=self._trace_contexts.pop(eid,None)
        try:
            if not self.sales.pending(eid,aid):
                # Missing volatile state is not permission to reconstruct an action.
                # Duplicate notifications for terminal runs leave their receipts untouched.
                self.runtime.fail(ctx,'RUN_NOT_ACTIVE')
                return
            def run_resume():
                result=self.core.resume_action(ctx,aid)
                if not self._admit_continuation(ctx,aid,result):return
                # Framework callbacks may run on another thread. Never invoke under F.
                self.sales.resume(eid,aid)
            if telemetry is not None:
                with telemetry.use_context(parent_ctx):
                    with telemetry.span('agent.workflow',attributes={'verityops.execution_id':eid,'verityops.action_id':aid}):
                        run_resume()
            else:
                run_resume()
        except Exception as e:
            self.runtime.fail(ctx,e.code if isinstance(e,CoreError) else 'MODEL_OUTPUT_INVALID')
        finally:
            with self._state_lock:
                self._active_workers.discard(eid)
            self._discard_if_terminal(eid)

    def _admit_continuation(self,ctx,aid,result):
        if result.kind!='executed':return False
        with self.core._serialized():
            if not self.core.ready:return False
            if result.effect!='ALLOW' or not result.receipt_id or result.action_id!=aid or result.audit_persisted is not True:
                self.core.mark_unready()
                return False
            try:
                with self.core.db.connection() as c:
                    row=c.execute("""SELECT a.args_json,t.resource_refs_json,q.quote_id
                        FROM tool_receipts t JOIN actions a ON a.action_id=t.action_id
                        JOIN decisions d ON d.decision_id=t.decision_id AND d.action_id=a.action_id
                        JOIN approvals p ON p.action_id=a.action_id AND p.approval_id=d.approval_id
                        JOIN executions e ON e.execution_id=a.execution_id
                        JOIN quotes q ON q.submitted_action_id=a.action_id AND q.execution_id=a.execution_id
                        WHERE t.receipt_id=? AND a.action_id=? AND a.execution_id=? AND e.agent_id=?
                          AND t.decision_id=? AND d.effect='ALLOW' AND a.status='succeeded'
                          AND t.tool_id='sales.submit_quote' AND a.tool_id=t.tool_id
                          AND p.status='consumed' AND p.consumed_decision_id=d.decision_id
                          AND q.status='submitted' AND q.agent_id=e.agent_id AND e.process_epoch=?""",
                        (result.receipt_id,aid,ctx.execution_id,ctx.agent_id,result.decision_id,ctx.process_epoch)).fetchone()
                valid=False
                if row:
                    try:valid=json.loads(row['args_json'])==json.loads(row['resource_refs_json'])=={'quote_id':row['quote_id']}
                    except (ValueError,TypeError):pass
                if valid:return True
            except Exception:pass
            # Missing or unreadable durable bindings cannot grant continuation.
            self.core.mark_unready()
            return False

    def resume(self,eid,aid):
        telemetry=getattr(self.core,'telemetry',None)
        if telemetry is not None:
            with self._state_lock:
                self._trace_contexts[eid]=telemetry.capture_context()
        self.pool.submit(self._resume,eid,aid)

    def _discard_if_terminal(self,eid):
        with self._state_lock:
            if eid in self._active_workers:
                return
        try:
            with self.core._serialized():
                try:
                    with self.core.db.connection() as c:
                        run=self.core._run(c,eid)
                        terminal=run['status'] not in ('running','waiting_approval','recovering')
                except Exception:
                    self.core.mark_unready()
                    return
            if run['stop_reason']=='MODEL_UNAVAILABLE':self.model_available=False
            if terminal:
                with self._state_lock:
                    if eid in self._active_workers:
                        return
                    self.sales.memory.delete_thread(eid)
                    self.core._instructions.pop(eid,None)
                    self.runtime._providers.pop(eid,None)
                    self._trace_contexts.pop(eid,None)
                    self._begun.discard(eid)
        except Exception:self.core.mark_unready()

    def _tick(self):
        while not self.stop.wait(.25):
            self.core.expire()
            with self._state_lock:
                begun_snapshot=tuple(self._begun)
            for eid in begun_snapshot:self._discard_if_terminal(eid)

    def close(self):
        super().close()
        with self._state_lock:
            for eid in tuple(self._begun):
                self.sales.memory.delete_thread(eid)
                self.core._instructions.pop(eid,None)
                self.runtime._providers.pop(eid,None)
                self._trace_contexts.pop(eid,None)
            self._trace_contexts.clear()
            self._begun.clear()
            self._active_workers.clear()
