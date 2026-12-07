"""Single bounded, in-process deterministic harness for the pre-LLM checkpoint."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event,Thread
from .schemas import RunContext

class Coordinator:
    def __init__(self,core):
        self.core=core
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='verityops')
        self.stop=Event()
        self.timer=Thread(target=self._tick,daemon=True)
        self.timer.start()

    def _tick(self):
        while not self.stop.wait(.25):self.core.expire()

    def start(self,context,parameters):
        self.pool.submit(self._workflow,context,parameters)

    def _workflow(self,context,parameters):
        read=self.core.submit_proposal(context,{'tool_id':'sales.get_lead','arguments':{'lead_id':parameters['lead_id']}})
        if read.kind!='executed':return
        draft=self.core.submit_proposal(context,{'tool_id':'sales.create_quote_draft','arguments':parameters})
        if draft.kind!='executed':return
        self.core.submit_proposal(context,{'tool_id':'sales.submit_quote','arguments':{'quote_id':draft.tool_result['quote_id']}})

    def resume(self,eid,aid):
        self.pool.submit(self.core.resume_action,RunContext(execution_id=eid,agent_id='sales-agent',process_epoch=self.core.epoch),aid)

    def close(self):
        self.stop.set();self.timer.join()
        self.pool.shutdown(wait=True,cancel_futures=True)
