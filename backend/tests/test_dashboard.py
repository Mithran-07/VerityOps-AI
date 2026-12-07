"""Static dashboard and exact development-origin integration; gateway is unchanged."""
from pathlib import Path
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from verityops.auth import OperatorSettings
from verityops.core import Core
from verityops.errors import CoreError
from verityops.operator_api import create_operator_app
from verityops.schemas import Settings

SECRET='cd'*32
ORIGIN='http://127.0.0.1:8000'

class IdleCoordinator:
    def __init__(self,core):self.core=core
    def close(self):pass

@pytest.fixture
def dashboard(tmp_path):
    root=tmp_path/'dist';(root/'assets').mkdir(parents=True)
    (root/'index.html').write_text('<!doctype html><title>VerityOps AI</title>')
    (root/'assets'/'app.js').write_text('/* synthetic test asset */')
    (tmp_path/'private.txt').write_text('do not serve')
    return root

def app_for(tmp_path,root,origin=ORIGIN):
    settings=Settings(database_path=str(tmp_path/'dashboard.sqlite3'))
    Core(settings).initialize()
    return create_operator_app(settings,OperatorSettings(SECRET,origin),coordinator_factory=IdleCoordinator,dashboard_dir=root)

def test_public_shell_never_makes_operator_data_public(tmp_path,dashboard):
    app=app_for(tmp_path,dashboard)
    with TestClient(app,base_url=ORIGIN) as client:
        for path in ('/','/assets/app.js'):
            result=client.get(path);assert result.status_code==200
            assert "script-src 'self'" in result.headers['content-security-policy']
            assert "'unsafe-inline'" not in result.headers['content-security-policy']
            assert result.headers['cache-control']=='no-store'
        for path in ('/api/v1/agents','/api/v1/executions','/private.txt','/docs'):
            assert client.get(path).status_code==401
        assert client.get('/',headers={'host':'evil.example'}).status_code==403
        assert client.get('/assets/app.js',headers={'origin':'http://evil.example'}).status_code==403
        assert client.post('/',json={},headers={'origin':ORIGIN}).status_code==401

def test_assets_cannot_escape_the_built_directory(tmp_path,dashboard):
    (dashboard/'assets'/'leak.txt').symlink_to(tmp_path/'private.txt')
    app=app_for(tmp_path,dashboard)
    with TestClient(app,base_url=ORIGIN) as client:
        for path in ('/assets/leak.txt','/assets/%2e%2e/private.txt','/assets/does-not-exist.js'):
            result=client.get(path);assert result.status_code in (401,404)
            assert 'do not serve' not in result.text

def test_unbuilt_dashboard_fails_configuration(tmp_path):
    with pytest.raises(CoreError,match='INVALID_DASHBOARD_CONFIGURATION'):
        create_operator_app(Settings(database_path=str(tmp_path/'none.sqlite3')),OperatorSettings(SECRET),dashboard_dir=tmp_path)

def test_development_proxy_origin_is_exact_not_a_second_trusted_origin(tmp_path):
    origin='http://127.0.0.1:5173';app=app_for(tmp_path,None,origin)
    with TestClient(app,base_url=origin) as client:
        assert client.post('/api/v1/session',json={'bootstrap_secret':SECRET},headers={'origin':ORIGIN}).status_code==403
        assert client.get('/api/v1/health',headers={'host':'127.0.0.1:8000'}).status_code==403
        result=client.post('/api/v1/session',json={'bootstrap_secret':SECRET},headers={'origin':origin})
        assert result.status_code==201
        assert client.get('/api/v1/agents').status_code==200
        result=client.post('/api/v1/executions',json={},headers={'origin':origin,'idempotency-key':str(uuid4())})
        assert result.status_code==403 and result.json()['error']['code']=='CSRF_REJECTED'

def test_security_feed_includes_real_recovery_proposal(tmp_path):
    app=app_for(tmp_path,None)
    with TestClient(app,base_url=ORIGIN) as client:
        login=client.post('/api/v1/session',json={'bootstrap_secret':SECRET},headers={'origin':ORIGIN});assert login.status_code==201
        core=app.state.core
        args=dict(lead_id='lead-001',sku='sku-001',quantity=2,discount_bps=2500)
        context=core.create_execution(args)
        denied=core.submit_proposal(context,{'tool_id':'sales.create_quote_draft','arguments':args})
        assert denied.effect=='DENY' and denied.recoverable
        recovered=core.submit_proposal(context,{'tool_id':'sales.create_quote_draft','arguments':dict(args,discount_bps=1000)},recovery_parent_action_id=denied.action_id)
        assert recovered.kind=='executed'
        result=client.get('/api/v1/security-events',params={'event_type':'recovery.proposed','execution_id':context.execution_id})
        assert result.status_code==200
        assert [e['event_type'] for e in result.json()['items']]==['recovery.proposed']
        assert result.json()['items'][0]['execution_id']==context.execution_id

@pytest.mark.parametrize('path', ['/', '/assets/app.js'])
@pytest.mark.parametrize('value', ['bytes=0-1', 'bytes='+','.join(['0-1']*1000)])
def test_ranges_rejected_before_vulnerable_file_response(tmp_path,dashboard,monkeypatch,path,value):
    from starlette.responses import FileResponse
    calls=[]
    original=FileResponse._parse_range_header
    def observed(*args):
        calls.append(True)
        return original(*args)
    monkeypatch.setattr(FileResponse,'_parse_range_header',staticmethod(observed))
    app=app_for(tmp_path,dashboard)
    with TestClient(app,base_url=ORIGIN) as client:
        result=client.get(path,headers={'Range':value})
        assert result.status_code==416
        assert result.json()['error']['code']=='REQUEST_REJECTED'
        assert calls==[]
        assert value not in result.text
        assert client.get(path).status_code==200
        assert client.get('/api/v1/agents').status_code==401
        with app.state.core.db.connection() as c:
            assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]==0
            assert value not in '\n'.join(c.iterdump())

def test_nonabsolute_asgi_path_rejected_before_url_based_public_check(tmp_path,dashboard):
    app=app_for(tmp_path,dashboard)
    async def malformed(scope,receive,send):
        if scope['type']=='http':scope={**scope,'path':'api/v1/agents','raw_path':b'api/v1/agents'}
        await app(scope,receive,send)
    with TestClient(malformed,base_url=ORIGIN) as client:
        result=client.get('/')
        assert result.status_code==400
        assert result.json()['error']['code']=='REQUEST_REJECTED'
