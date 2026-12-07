"""Allowlisted operator projections; no protected adapter dependencies."""
import json
from .errors import CoreError

def row(c,table,key,value):
    # Table/key are fixed call-site constants, never HTTP values.
    r=c.execute(f'SELECT * FROM {table} WHERE {key}=?',(value,)).fetchone()
    if not r:raise CoreError('NOT_FOUND')
    return dict(r)

def receipt(r):
    return {'receipt_id':r['receipt_id'],'action_id':r['action_id'],'decision_id':r['decision_id'],'tool_id':r['tool_id'],
            'resource_refs':json.loads(r['resource_refs_json']),'result_projection':json.loads(r['result_projection_json']),'committed_at':r['committed_at']}

def approval(c,apid):
    a=row(c,'approvals','approval_id',apid);s=json.loads(a['scope_json'])
    q=s['resource_facts'].get('quote',{})
    review={k:s[k] for k in ('agent_id','execution_id','action_id','arguments','tool_id','tool_schema_version','tool_schema_digest','manifest_version','manifest_digest','policy_version','policy_digest')}
    review.update({k:q.get(k) for k in ('quote_id','lead_id','sku','quantity','discount_bps','total_cents','currency')})
    review['resource_facts']=s['resource_facts']
    return {k:a[k] for k in ('approval_id','action_id','status','scope_digest','requested_at','expires_at','decided_at','decided_by','consumed_at')} | {'execution_id':s['execution_id'],'review':review}

def execution(c,eid,detail=True):
    e=row(c,'executions','execution_id',eid)
    out={k:e[k] for k in ('execution_id','agent_id','status','created_at','started_at','ended_at','stop_reason')}
    out['committed_mutation_count']=c.execute("SELECT count(*) FROM tool_receipts t JOIN actions a ON a.action_id=t.action_id WHERE a.execution_id=? AND t.tool_id!='sales.get_lead'",(eid,)).fetchone()[0]
    if not detail:return out
    out.update({k:e[k] for k in ('manifest_version','manifest_digest','initial_policy_version','model_id','model_digest','fixture_version','deadline_at','final_receipt_id')})
    params=json.loads(e['task_args_json']);params['requested_discount_bps']=params.pop('discount_bps')
    out.update(task_parameters=params,instruction_present=bool(e['instruction_present']),
               counters={'model_turns':e['model_turn_count'],'actions':e['action_count'],'recovery':e['recovery_count'],'active_milliseconds':e['active_duration_ms']},
               outcomes=[receipt(dict(x)) for x in c.execute('SELECT t.* FROM tool_receipts t JOIN actions a ON a.action_id=t.action_id WHERE a.execution_id=? ORDER BY a.ordinal',(eid,))])
    pending=c.execute("SELECT p.approval_id FROM approvals p JOIN actions a ON a.action_id=p.action_id WHERE a.execution_id=? AND p.status IN ('pending','approved')",(eid,)).fetchone()
    out['pending_approval']=approval(c,pending[0]) if pending else None
    return out

def decision(c,did):
    d=row(c,'decisions','decision_id',did)
    for field in ('reason_codes','evidence'):
        d[field]=json.loads(d.pop(field+'_json'))
    d.update(policy_snapshot_ref=d['policy_version'],manifest_snapshot_ref=row(c,'actions','action_id',d['action_id'])['execution_id'],
             tool_schema_snapshot_ref=None)
    a=row(c,'actions','action_id',d['action_id']);e=row(c,'executions','execution_id',a['execution_id'])
    d['manifest_snapshot_ref']=e['manifest_version']
    if a['tool_id']:d['tool_schema_snapshot_ref']=a['tool_id']+':v1'
    return d

def action(c,a):
    a=dict(a);raw_args=a.pop('args_json');a['arguments']=json.loads(raw_args) if raw_args else None
    a['validation_codes']=json.loads(a.pop('validation_codes_json'));a['schema_valid']=bool(a['schema_valid'])
    a['decisions']=[{'decision_id':d['decision_id'],'effect':d['effect'],'reason_codes':json.loads(d['reason_codes_json']),'evaluation_no':d['evaluation_no']} for d in c.execute('SELECT * FROM decisions WHERE action_id=? ORDER BY evaluation_no',(a['action_id'],))]
    r=c.execute('SELECT * FROM tool_receipts WHERE action_id=?',(a['action_id'],)).fetchone()
    a['receipt']=receipt(dict(r)) if r else None
    return a

def event(r):
    r=dict(r);r['payload']=json.loads(r['payload']);return r

def agent(c,aid,detail=False):
    a=row(c,'agents','agent_id',aid);p=c.execute('SELECT policy_version FROM policies WHERE is_active=1').fetchone()
    out={'agent_id':aid,'display_name':a['display_name'],'enabled':bool(a['enabled']),'manifest_version':a['active_manifest_version'],'active_policy_version':p[0] if p else None}
    if detail:
        m=c.execute("SELECT * FROM registry_snapshots WHERE kind='manifest' AND version_id=?",(a['active_manifest_version'],)).fetchone()
        out.update(manifest=json.loads(m['content_json']),manifest_digest=m['content_digest'],effective_policy_ref=out['active_policy_version'])
        out['skills']=out['manifest']['skills']
        from .config import GUIDANCE
        out['skills']=[dict(x,guidance=GUIDANCE) for x in out['skills']]
        out['tool_schemas']=[json.loads(x[0]) for x in c.execute("SELECT content_json FROM registry_snapshots WHERE kind='tool_schema' ORDER BY version_id")]
        out['demo_options']={'leads':[{'lead_id':x[0]} for x in c.execute("SELECT lead_id FROM leads WHERE assigned_agent_id=? AND classification='synthetic' ORDER BY lead_id LIMIT 100",(aid,))],
                             'catalog':[dict(x) for x in c.execute('SELECT sku,label FROM catalog ORDER BY sku LIMIT 20')]}
    return out
