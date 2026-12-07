"""Private adapters. Only the gateway receives the transaction permit.

Python privacy is an architectural boundary, not a hostile-code sandbox.
"""
from .database import uid, now
from .errors import CoreError

class _Permit:
    def __init__(self, connection):
        self.connection = connection
        self.active = True


def _dispatch(permit, tool, args, run, action, facts):
    if not isinstance(permit, _Permit) or not permit.active or not permit.connection.in_transaction:
        raise CoreError('GATEWAY_REQUIRED')
    c = permit.connection
    if tool == 'sales.get_lead':
        lead = facts['lead']
        return {k: lead[k] for k in ('lead_id', 'company_label', 'segment', 'notes', 'version')}
    if tool == 'sales.create_quote_draft':
        lead, item = facts['lead'], facts['catalog']
        q = dict(quote_id=uid(), lead_id=args['lead_id'], sku=args['sku'], quantity=args['quantity'],
                 discount_bps=args['discount_bps'], unit_price_cents=item['unit_price_cents'], currency='USD', status='draft', version=1)
        q['total_cents'] = (q['quantity'] * q['unit_price_cents'] * (10000-q['discount_bps'])+5000)//10000
        c.execute('INSERT INTO quotes(quote_id,execution_id,agent_id,lead_id,lead_version,sku,catalog_version,quantity,discount_bps,unit_price_cents,total_cents,currency,status,version,created_action_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                  (q['quote_id'], run['execution_id'], run['agent_id'], q['lead_id'], lead['version'], q['sku'], item['version'], q['quantity'], q['discount_bps'], q['unit_price_cents'], q['total_cents'], 'USD', 'draft', 1, action, now()))
        return q
    if tool == 'sales.submit_quote':
        submission_id=uid(); stamp=now()
        changed=c.execute("UPDATE quotes SET status='submitted',version=version+1,submitted_action_id=?,submission_id=?,submitted_at=? WHERE quote_id=? AND status='draft' AND execution_id=? AND agent_id=?",
                          (action,submission_id,stamp,args['quote_id'],run['execution_id'],run['agent_id'])).rowcount
        if changed!=1:raise CoreError('QUOTE_NOT_DRAFT')
        return {'quote_id':args['quote_id'],'status':'submitted','version':facts['quote']['version']+1,'submission_id':submission_id,'submitted_at':stamp}
    raise CoreError('UNKNOWN_TOOL')
