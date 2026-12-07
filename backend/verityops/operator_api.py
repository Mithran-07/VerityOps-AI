"""Authenticated local API. Records intent; never imports protected adapters."""
import base64
import hashlib
import hmac
import json
import re
import sqlite3
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from uuid import UUID
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse,Response
from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool
from .auth import Sessions,OperatorSettings
from .core import Core
from .coordinator import Coordinator
from .database import uid,event,now
from .schemas import Settings,canonical,parse_json
from .operator_schemas import Login,StartRequest,ApprovalChoice,Empty
from .errors import CoreError
from . import views

STATUS={'NOT_FOUND':404,'UNAUTHENTICATED':401,'CSRF_REJECTED':403,'NOT_READY':503,
        'FACTS_UNAVAILABLE':422,'EXECUTION_ACTIVE':409,'TERMINAL_EXECUTION':409,
        'APPROVAL_STALE':409,'APPROVAL_ALREADY_DECIDED':409,'APPROVAL_EXPIRED':409,
        'IDEMPOTENCY_CONFLICT':409,'INVALID_ARGUMENTS':422}


EVENT_TYPES=set("execution.started execution.status_changed model.call_started model.call_completed model.call_failed agent.output_omitted action.requested action.rejected authorization.decided approval.requested approval.decided approval.expired approval.invalidated approval.consumed tool.started tool.completed tool.failed recovery.proposed recovery.exhausted security.request_rejected runtime.guard_failed runtime.started runtime.reconciled".split())
REASON_CODES=set("ALLOWED UNKNOWN_TOOL INVALID_ARGUMENTS NOT_DECLARED NO_GRANT LEAD_NOT_ASSIGNED RESOURCE_NOT_SYNTHETIC QUOTE_SCOPE_MISMATCH QUOTE_NOT_DRAFT DISCOUNT_LIMIT QUANTITY_LIMIT APPROVAL_REQUIRED APPROVAL_REJECTED APPROVAL_EXPIRED APPROVAL_STALE APPROVAL_REUSED RUN_NOT_ACTIVE BUDGET_EXHAUSTED FACTS_UNAVAILABLE POLICY_UNAVAILABLE REGISTRY_UNAVAILABLE AUDIT_UNAVAILABLE MODEL_UNAVAILABLE MODEL_OUTPUT_INVALID TOOL_FAILED PROCESS_RESTARTED OPERATOR_CANCELLED GOAL_UNFULFILLED DEADLINE_EXCEEDED RESOURCE_CHANGED COMMIT_OUTCOME_UNKNOWN SCHEDULING_FAILED MODEL_TIMEOUT CONTEXT_OVERFLOW OUTPUT_OVERFLOW UNAUTHENTICATED CSRF_REJECTED ORIGIN_REJECTED HOST_REJECTED REQUEST_REJECTED CONTENT_TYPE PAYLOAD_TOO_LARGE INVALID_JSON NOT_READY SERVICE_UNAVAILABLE NOT_FOUND TERMINAL_EXECUTION APPROVAL_ALREADY_DECIDED IDEMPOTENCY_CONFLICT".split())


def error(code,status=None,details=None):
    return JSONResponse({'error':{'code':code,'message':'Request could not be accepted.','request_id':uid(),'details':details or {}}},status_code=status or STATUS.get(code,503),headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})


def identifier(value):
    try:
        if str(UUID(value))!=value:raise ValueError()
    except (ValueError,TypeError):raise CoreError('INVALID_ARGUMENTS') from None
    return value


_ALLOWED_HTTP_METHODS = frozenset({'GET', 'HEAD', 'POST', 'DELETE'})
_EXACT_ROUTES = frozenset({'/', '/api/v1/health', '/api/v1/session', '/api/v1/executions', '/api/v1/agents', '/api/v1/policies', '/api/v1/security-events'})
_ITEM_ROUTES = {
    ('executions', 5): '/api/v1/executions/{id}',
    ('decisions', 5): '/api/v1/decisions/{id}',
    ('approvals', 5): '/api/v1/approvals/{id}',
    ('agents', 5): '/api/v1/agents/{id}',
    ('policies', 5): '/api/v1/policies/{id}',
}
_SUB_ROUTES = {
    ('executions', 'cancel'): '/api/v1/executions/{id}/cancel',
    ('executions', 'actions'): '/api/v1/executions/{id}/actions',
    ('executions', 'events'): '/api/v1/executions/{id}/events',
    ('approvals', 'decision'): '/api/v1/approvals/{id}/decision',
}


def _normalize_method(method: str) -> str:
    return method if method in _ALLOWED_HTTP_METHODS else 'OTHER'


def _normalize_route(path: str) -> str:
    if path in _EXACT_ROUTES:
        return path
    if path.startswith('/assets/'):
        return '/assets/{asset}'
    parts = path.split('/')
    if len(parts) == 5 and parts[:3] == ['', 'api', 'v1'] and (parts[3], 5) in _ITEM_ROUTES:
        return _ITEM_ROUTES[(parts[3], 5)]
    if len(parts) == 6 and parts[:3] == ['', 'api', 'v1'] and (parts[3], parts[5]) in _SUB_ROUTES:
        return _SUB_ROUTES[(parts[3], parts[5])]
    return 'unmatched'


def create_operator_app(settings:Settings,operator:OperatorSettings,*,coordinator_factory=Coordinator,dashboard_dir=None,telemetry=None):
    core=Core(settings,telemetry=telemetry);sessions=Sessions(operator)
    core.telemetry.register_secret(operator.bootstrap_secret)

    @asynccontextmanager
    async def lifespan(app):
        try:await run_in_threadpool(core.start)
        except CoreError:pass
        coordinator=await run_in_threadpool(coordinator_factory,core)
        app.state.coordinator=coordinator
        try:yield
        finally:
            await run_in_threadpool(coordinator.close)
            sessions.clear()
            await run_in_threadpool(core.close)

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.state.core=core;app.state.sessions=sessions
    host=urlsplit(operator.origin).netloc
    dashboard = None
    if dashboard_dir is not None:
        from pathlib import Path
        dashboard = Path(dashboard_dir).resolve()
        if not (dashboard / 'index.html').is_file() or not (dashboard / 'assets').is_dir():
            raise CoreError('INVALID_DASHBOARD_CONFIGURATION')
        from fastapi.responses import FileResponse
        from starlette.staticfiles import StaticFiles
        @app.get('/')
        def dashboard_index():
            return FileResponse(dashboard / 'index.html')
        app.mount('/assets', StaticFiles(directory=dashboard / 'assets', follow_symlink=False), name='dashboard-assets')

    def reject_sync(code,status=None):
        with core._serialized():
            if core.ready:
                try:
                    with core.db.transaction() as c:
                        event(c,'security.request_rejected',payload={'reason_code':code},producer='operator_api')
                except Exception:
                    core.mark_unready()
        return error(code,status)

    async def reject(code,status=None):
        # Never block the ASGI event-loop thread on a threading.RLock or SQLite.
        return await run_in_threadpool(reject_sync,code,status)

    @app.middleware('http')
    async def boundary(request,call_next):
        req_t0=time.monotonic()
        norm_method=_normalize_method(request.method)
        norm_route=_normalize_route(request.scope.get('path',''))
        parent_ctx=core.telemetry.extract_traceparent(request.headers.get('traceparent'))
        status_code=500
        try:
            with core.telemetry.span('http.request',attributes={'http.request.method':norm_method,'http.route':norm_route},parent_context=parent_ctx) as sp:
                # Exact host/port; do not trust forwarded headers.
                for name in ('host','origin','x-csrf-token','content-type','idempotency-key','cookie'):
                    if len(request.headers.getlist(name))>1:
                        resp=await reject('REQUEST_REJECTED',403)
                        status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                        return resp
                if request.headers.get('host')!=host:
                    resp=await reject('HOST_REJECTED',403)
                    status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                    return resp
                # No endpoint needs byte ranges. Reject before FileResponse can parse
                # attacker-controlled multi-ranges (Starlette CVE-2025-62727).
                if 'range' in request.headers:
                    resp=await reject('REQUEST_REJECTED',416)
                    status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                    return resp
                # Use the raw ASGI path before URL reconstruction. Only absolute paths
                # can be routed here; never derive public-route eligibility from a
                # malformed relative request target (CVE-2026-54282).
                if not request.scope.get('path','').startswith('/'):
                    resp=await reject('REQUEST_REJECTED',400)
                    status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                    return resp
                mutation=request.method not in ('GET','HEAD')
                if mutation and request.headers.get('origin')!=operator.origin:
                    resp=await reject('ORIGIN_REJECTED',403)
                    status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                    return resp
                if request.headers.get('origin') and request.headers['origin']!=operator.origin:
                    resp=await reject('ORIGIN_REJECTED',403)
                    status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                    return resp
                public=(request.url.path=='/api/v1/health' and request.method=='GET') or (request.url.path=='/api/v1/session' and request.method=='POST')
                public = public or (dashboard is not None and request.method=='GET' and (request.url.path=='/' or request.url.path.startswith('/assets/')))
                if not public:
                    sessions.check(request.cookies.get('verityops_session'),request.headers.get('x-csrf-token'),mutation)
                    if not core.ready:raise CoreError('NOT_READY')
                if mutation:
                    if request.headers.get('content-type','').split(';')[0].strip()!='application/json':
                        resp=await reject('CONTENT_TYPE',415)
                        status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                        return resp
                    body=bytearray()
                    async for chunk in request.stream():
                        body.extend(chunk)
                        if len(body)>16384:
                            resp=await reject('PAYLOAD_TOO_LARGE',413)
                            status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                            return resp
                    request._body=bytes(body)
                    try:
                        value=parse_json(bytes(body).decode('utf-8'))
                        canonical(value).encode('utf-8')
                    except (ValueError,UnicodeError):
                        resp=await reject('INVALID_JSON',400)
                        status_code=resp.status_code;core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                        return resp
                    request.state.body=value
                response=await call_next(request)
                status_code=response.status_code
                core.telemetry.set_attributes(sp,{'http.response.status_code':status_code})
                response.headers['Cache-Control']='no-store'
                response.headers['X-Content-Type-Options']='nosniff'
                response.headers['Referrer-Policy']='no-referrer'
                response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
                return response
        except CoreError as e:
            resp=await reject(e.code);status_code=resp.status_code;return resp
        except (ValidationError,ValueError,TypeError):
            resp=await reject('INVALID_ARGUMENTS',422);status_code=resp.status_code;return resp
        except Exception:
            await run_in_threadpool(core.mark_unready)
            resp=await reject('SERVICE_UNAVAILABLE',503);status_code=resp.status_code;return resp
        finally:
            core.telemetry.record_histogram('http_request_duration_ms',(time.monotonic()-req_t0)*1000.0,{'method':norm_method,'route':norm_route,'status_class':f'{status_code//100}xx'})

    @app.exception_handler(CoreError)
    async def core_error(request,e):return await reject(e.code)
    @app.exception_handler(sqlite3.Error)
    async def storage_error(request,e):
        await run_in_threadpool(core.mark_unready)
        return error('SERVICE_UNAVAILABLE',503)
    @app.exception_handler(HTTPException)
    async def http_error(request,e):return await reject('NOT_FOUND' if e.status_code==404 else 'REQUEST_REJECTED',e.status_code)
    @app.exception_handler(ValueError)
    async def value_error(request,e):return await reject('INVALID_ARGUMENTS',422)

    def query(request,allowed=()):
        pairs=list(request.query_params.multi_items())
        if len(pairs)!=len(dict(pairs)) or set(dict(pairs))-set(allowed):raise CoreError('INVALID_ARGUMENTS')
        return dict(pairs)

    def body(request,schema):
        query(request)
        try:return schema.model_validate(request.state.body)
        except (ValidationError,ValueError):raise CoreError('INVALID_ARGUMENTS') from None

    def _mutate_with_replay(request,value,operation):
        with core.mutation_scope():
            try:return mutate_in(request,value,operation)
            except (CoreError,ValidationError,ValueError,TypeError):raise
            except Exception:
                core.mark_unready()
                raise

    def mutate(request,value,operation):
        return _mutate_with_replay(request,value,operation)[0]

    def mutate_in(request,value,operation):
        if not core.ready:raise CoreError('NOT_READY')
        key=identifier(request.headers.get('idempotency-key'))
        fp=sessions.fingerprint(request.method,request.url.path,value)
        notify=None
        try:
            with core.db.transaction() as c:
                old=c.execute('SELECT * FROM api_idempotency WHERE operator_id=? AND method=? AND path=? AND key=?',('local-operator',request.method,request.url.path,key)).fetchone()
                if old:
                    if not hmac.compare_digest(old['request_digest'],fp):raise CoreError('IDEMPOTENCY_CONFLICT')
                    return JSONResponse(json.loads(old['response_projection_json']),status_code=old['response_status']),True
                status,result,notify=operation(c)
                if status<400 and not core.ready:raise CoreError('NOT_READY')
                c.execute('INSERT INTO api_idempotency VALUES(?,?,?,?,?,?,?,?)',('local-operator',request.method,request.url.path,key,fp,status,canonical(result),now()))
        except sqlite3.IntegrityError as e:
            # The one-active-run index is the authoritative concurrency guard.
            if 'executions' in str(e) or 'one_execution' in str(e):raise CoreError('EXECUTION_ACTIVE') from None
            core.mark_unready();raise
        if notify:
            try:
                kind,args=notify
                getattr(app.state.coordinator,kind)(*args)
            except Exception:
                if core.ready:
                    with core.db.transaction() as c:
                        run=core._run(c,args[0].execution_id if kind=='start' else args[0])
                        if run['status'] in ('running','waiting_approval','recovering'):core._end(c,run,'failed','SCHEDULING_FAILED')
        return JSONResponse(result,status_code=status),False

    @app.get('/api/v1/health')
    def health(request:Request):
        query(request)
        ready=core.ready and getattr(app.state.coordinator,'model_available',True)
        return JSONResponse({'service':'verityops-ai','ready':ready},status_code=200 if ready else 503)

    @app.post('/api/v1/session')
    def login(request:Request):
        value=body(request,Login)
        with core.mutation_scope():
            token,response=sessions.login(value.bootstrap_secret)
        core.telemetry.register_secret(token)
        core.telemetry.register_secret(response['csrf_token'])
        result=JSONResponse(response,status_code=201)
        result.set_cookie('verityops_session',token,max_age=28800,httponly=True,secure=operator.origin.startswith('https:'),samesite='strict',path='/api/v1')
        return result

    @app.delete('/api/v1/session')
    def logout(request:Request):
        body(request,Empty)
        with core.mutation_scope():sessions.logout(request.cookies.get('verityops_session'))
        result=Response(status_code=204);result.delete_cookie('verityops_session',path='/api/v1',httponly=True,samesite='strict',secure=operator.origin.startswith('https:'))
        return result

    @app.post('/api/v1/executions')
    def start(request:Request):
        value=body(request,StartRequest)
        if sessions.contains_credentials(value.instruction_text):raise CoreError('INVALID_ARGUMENTS')
        created_eid={'eid':None}
        def operation(c):
            if not getattr(app.state.coordinator,'model_available',True):raise CoreError('MODEL_UNAVAILABLE')
            params=value.parameters.model_dump();params['discount_bps']=params.pop('requested_discount_bps')
            ctx=core.create_execution(params,connection=c,instruction_present=bool(value.instruction_text),instruction_text=value.instruction_text)
            created_eid['eid']=ctx.execution_id
            return 202,views.execution(c,ctx.execution_id),('start',(ctx,params))
        resp,replayed=_mutate_with_replay(request,value.model_dump(),operation)
        if not replayed and resp.status_code==202 and created_eid['eid']:
            core.telemetry.emit_instant_span('execution.create',attributes={'verityops.execution_id':created_eid['eid'],'verityops.execution_status':'running'})
        return resp

    @app.post('/api/v1/executions/{eid}/cancel')
    def cancel(eid:str,request:Request):
        identifier(eid);value=body(request,Empty)
        def operation(c):
            core.cancel_in(c,eid)
            return 200,views.execution(c,eid),None
        resp,replayed=_mutate_with_replay(request,value.model_dump(),operation)
        if not replayed and resp.status_code==200:
            core.telemetry.add_counter('execution_cancelled',1,{'reason_code':'OPERATOR_CANCELLED'})
            core.telemetry.emit_instant_span('execution.complete',attributes={'verityops.execution_id':eid,'verityops.execution_status':'cancelled','verityops.reason_code':'OPERATOR_CANCELLED'})
        return resp

    @app.post('/api/v1/approvals/{apid}/decision')
    def decide(apid:str,request:Request):
        identifier(apid);value=body(request,ApprovalChoice)
        def operation(c):
            status,response,resume=core.decide_in(c,apid,value.decision,value.scope_digest)
            if 'error' in response:response['error']['request_id']=uid()
            return status,response,('resume',resume) if resume else None
        resp,replayed=_mutate_with_replay(request,value.model_dump(),operation)
        if not replayed and resp.status_code in (200,202):
            core.telemetry.emit_instant_span('operator.decision',attributes={'verityops.approval_id':apid,'verityops.outcome':value.decision})
        return resp

    def page(request,items,extra=()):
        q=query(request,('limit','cursor',*extra));limit=integer(q.get('limit','50'),1,100)
        binding=hashlib.sha256(canonical({'path':request.url.path,'filters':{k:v for k,v in q.items() if k!='cursor'}}).encode()).hexdigest()
        offset=0
        if 'cursor' in q:
            try:
                if len(q['cursor'])>1024:raise ValueError()
                raw=base64.urlsafe_b64decode(q['cursor'].encode());data,signature=raw.rsplit(b'.',1)
                if not hmac.compare_digest(hmac.digest(bytes.fromhex(operator.bootstrap_secret),data,'sha256').hex().encode(),signature):raise ValueError()
                cursor=json.loads(data)
                if cursor['binding']!=binding or type(cursor['offset']) is not int or cursor['offset']<0:raise ValueError()
                offset=cursor['offset']
            except Exception:raise CoreError('INVALID_ARGUMENTS') from None
        selected=items[offset:offset+limit];next_cursor=None
        if offset+limit<len(items):
            data=canonical({'binding':binding,'offset':offset+limit}).encode()
            next_cursor=base64.urlsafe_b64encode(data+b'.'+hmac.digest(bytes.fromhex(operator.bootstrap_secret),data,'sha256').hex().encode()).decode()
        return {'items':selected,'next_cursor':next_cursor}

    def integer(value,low,high):
        if not value.isascii() or not value.isdecimal() or not low<=int(value)<=high:raise CoreError('INVALID_ARGUMENTS')
        return int(value)

    @app.get('/api/v1/agents')
    def agents(request:Request):
        with core.db.connection() as c:return page(request,[views.agent(c,x[0]) for x in c.execute('SELECT agent_id FROM agents ORDER BY agent_id')])

    @app.get('/api/v1/agents/{aid}')
    def agent(aid:str,request:Request):
        query(request)
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',aid):raise CoreError('INVALID_ARGUMENTS')
        with core.db.connection() as c:return views.agent(c,aid,True)

    @app.get('/api/v1/executions')
    def executions(request:Request):
        q=query(request,('status','agent_id','limit','cursor'))
        if q.get('status') and q['status'] not in ('running','waiting_approval','recovering','completed','blocked','failed','cancelled','interrupted'):raise CoreError('INVALID_ARGUMENTS')
        if q.get('agent_id') and q['agent_id']!='sales-agent':raise CoreError('INVALID_ARGUMENTS')
        with core.db.connection() as c:
            rows=c.execute('SELECT execution_id FROM executions WHERE (? IS NULL OR status=?) AND (? IS NULL OR agent_id=?) ORDER BY created_at DESC,execution_id DESC',(q.get('status'),q.get('status'),q.get('agent_id'),q.get('agent_id'))).fetchall()
            return page(request,[views.execution(c,x[0],False) for x in rows],('status','agent_id'))

    @app.get('/api/v1/executions/{eid}')
    def execution(eid:str,request:Request):
        query(request);identifier(eid)
        with core.db.connection() as c:return views.execution(c,eid)

    @app.get('/api/v1/executions/{eid}/actions')
    def actions(eid:str,request:Request):
        identifier(eid)
        with core.db.connection() as c:
            views.row(c,'executions','execution_id',eid)
            return page(request,[views.action(c,x) for x in c.execute('SELECT * FROM actions WHERE execution_id=? ORDER BY ordinal',(eid,))])

    @app.get('/api/v1/decisions/{did}')
    def decision(did:str,request:Request):
        identifier(did);query(request)
        with core.db.connection() as c:return views.decision(c,did)

    @app.get('/api/v1/approvals/{apid}')
    def approval(apid:str,request:Request):
        identifier(apid);query(request)
        with core.db.connection() as c:return views.approval(c,apid)

    @app.get('/api/v1/policies')
    def policies(request:Request):
        with core.db.connection() as c:return page(request,[{k:(bool(x[k]) if k=='is_active' else x[k]) for k in ('policy_version','content_digest','is_active','created_at')} for x in c.execute('SELECT * FROM policies ORDER BY created_at DESC,policy_version DESC')])

    @app.get('/api/v1/policies/{version}')
    def policy(version:str,request:Request):
        query(request)
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}',version):raise CoreError('INVALID_ARGUMENTS')
        with core.db.connection() as c:
            p=views.row(c,'policies','policy_version',version)
            p['content']=json.loads(p.pop('content_json'));p['is_active']=bool(p['is_active']);return p

    def events(request,eid=None):
        allowed=('after_seq','limit') if eid else ('after_seq','limit','agent_id','execution_id','event_type','reason_code')
        q=query(request,allowed);after=integer(q.get('after_seq','0'),0,2**63-1);limit=integer(q.get('limit','50'),1,100)
        if q.get('execution_id'):identifier(q['execution_id'])
        if q.get('agent_id') and q['agent_id']!='sales-agent':raise CoreError('INVALID_ARGUMENTS')
        with core.db.connection() as c:
            if eid:views.row(c,'executions','execution_id',eid)
            rows=c.execute('SELECT * FROM events WHERE event_seq>? ORDER BY event_seq',(after,)).fetchall()
            types=EVENT_TYPES
            if q.get('event_type') and q['event_type'] not in types:raise CoreError('INVALID_ARGUMENTS')
            if q.get('reason_code') and q['reason_code'] not in REASON_CODES:raise CoreError('INVALID_ARGUMENTS')
            items=[];last=after;position=-1
            for position,r in enumerate(rows):
                last=r['event_seq'];e=views.event(r);payload=e['payload']
                if eid and e['execution_id']!=eid:continue
                if not eid:
                    security=(e['event_type'].startswith('approval.') or e['event_type'] in ('security.request_rejected','runtime.guard_failed','recovery.proposed','recovery.exhausted') or (e['event_type']=='authorization.decided' and payload.get('effect')!='ALLOW'))
                    if not security:continue
                    if any(q.get(k) and e[k]!=q[k] for k in ('agent_id','execution_id','event_type')):continue
                    if q.get('reason_code') and q['reason_code'] not in payload.get('reason_codes',[payload.get('reason_code')]):continue
                items.append(e)
                if len(items)==limit:break
            return {'items':items,'next_after_seq':last,'has_more':position+1<len(rows)}

    @app.get('/api/v1/executions/{eid}/events')
    def execution_events(eid:str,request:Request):identifier(eid);return events(request,eid)
    @app.get('/api/v1/security-events')
    def security_events(request:Request):return events(request)

    return app
