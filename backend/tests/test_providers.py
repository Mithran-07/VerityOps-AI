"""CP-A2 regression tests for StructuredInferenceProvider, OllamaProvider, and fixture safety."""
from __future__ import annotations

import ast
import http.client
import json
import socket
import time
from pathlib import Path
from threading import Event, Thread

import pytest
from fastapi.testclient import TestClient

from verityops import _sales
from verityops.agent_coordinator import AgentCoordinator
from verityops.agent_graph import SalesGraph
from verityops.agent_runtime import AgentRuntime
from verityops.auth import OperatorSettings
from verityops.core import Core
from verityops.errors import CoreError
from verityops.eval.fixture_provider import (
    DeterministicFixtureProvider,
    FixtureOutcome,
)
from verityops.local_model import OllamaModel, OllamaProvider, build_step_output_schema
from verityops.operator_api import create_operator_app
from verityops.providers import (
    MicrosoftFoundryProviderStub,
    StructuredInferenceProvider,
    StructuredInferenceRequest,
    UnavailableProviderStub,
    create_production_provider,
)
from verityops.schemas import ARGUMENTS, Settings, canonical

PARAMS = dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000)
SECRET = 'ef' * 32


@pytest.fixture
def core(tmp_path):
    c = Core(Settings(database_path=str(tmp_path / 'provider.sqlite3')))
    c.initialize()
    c.start()
    yield c
    c.close()


@pytest.fixture
def entries(monkeypatch):
    entered = []
    original = _sales._dispatch

    def observe(*args):
        entered.append(args[1])
        return original(*args)

    monkeypatch.setattr(_sales, '_dispatch', observe)
    return entered


def test_providers_satisfy_protocol_and_boundaries():
    ollama = OllamaProvider()
    fixture = DeterministicFixtureProvider()
    foundry = MicrosoftFoundryProviderStub()
    unavailable = UnavailableProviderStub('unknown')

    for p in (ollama, fixture, foundry, unavailable):
        assert isinstance(p, StructuredInferenceProvider)
        cap = p.capability()
        assert cap.provider_id == p.provider_id

    assert ollama.capability().network_mode == 'loopback_only'
    assert fixture.capability().network_mode == 'in_memory'
    assert foundry.capability().network_mode == 'disabled'
    assert foundry.capability().supports_strict_json_schema is True

    root = Path(__file__).parents[1] / 'verityops'
    for name in (
        'providers.py',
        'local_model.py',
        'agent_graph.py',
        'agent_runtime.py',
        'agent_coordinator.py',
        'operator_api.py',
        'telemetry.py',
        'app.py',
        '__main__.py',
    ):
        text = (root / name).read_text()
        assert '_sales' not in text, f'{name} must never reference _sales'
        assert 'fixture_provider' not in text, f'{name} must never reference test fixture providers'
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert 'eval' not in node.module.split('.'), f'{name} imported eval module'


def test_production_provider_factory_rejects_fixtures_and_unknowns_fail_closed():
    default = create_production_provider()
    assert isinstance(default, OllamaModel)
    assert default.provider_id == 'ollama-local'
    assert default.identifier == 'qwen2.5:3b-instruct'

    foundry = create_production_provider('microsoft-foundry', model_id='gpt-4o-mini')
    assert isinstance(foundry, MicrosoftFoundryProviderStub)
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        foundry.discover()
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        foundry.generate_structured_proposal(
            StructuredInferenceRequest(
                request_id='req-1',
                execution_id='exec-1',
                expected_tool_id='sales.get_lead',
                step_schema={},
                messages=({'role': 'user', 'content': '{}'},),
                timeout_seconds=1.0,
            )
        )

    for forbidden in ('deterministic-fixture', 'fixture', 'openai', 'silent-fallback'):
        with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
            create_production_provider(forbidden)


def test_coordinator_with_disabled_provider_rejects_runs_without_fallback(tmp_path):
    settings = Settings(database_path=str(tmp_path / 'stub-api.sqlite3'))
    Core(settings).initialize()
    app = create_operator_app(
        settings,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, provider_id='microsoft-foundry', model_id='gpt-4o-mini'),
    )
    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        client.headers['origin'] = 'http://127.0.0.1:8000'
        assert app.state.coordinator.model_available is False
        assert client.get('/api/v1/health').status_code == 503
        login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        client.headers['x-csrf-token'] = login.json()['csrf_token']
        assert client.get('/api/v1/agents').status_code == 200
        resp = client.post(
            '/api/v1/executions',
            json={
                'agent_id': 'sales-agent',
                'task_type': 'prepare_and_submit_quote',
                'parameters': dict(lead_id='lead-001', sku='sku-001', quantity=2, requested_discount_bps=1000),
            },
            headers={'idempotency-key': '00000000-0000-0000-0000-000000000002'},
        )
        assert resp.status_code == 503
        assert resp.json()['error']['code'] == 'MODEL_UNAVAILABLE'


def test_ollama_provider_digest_and_identity_guards(core, entries, monkeypatch):
    p = OllamaProvider()
    p.digest = 'a' * 64

    def shifted_digest(path, body=None, **kwargs):
        if path == 'tags':
            return {'models': [{'name': p.identifier, 'digest': 'b' * 64}]}
        raise AssertionError('chat should never execute on digest shift')

    monkeypatch.setattr(p, '_request', shifted_digest)
    req = StructuredInferenceRequest(
        request_id='r-digest',
        execution_id='e-1',
        expected_tool_id='sales.get_lead',
        step_schema=build_step_output_schema([{'role': 'user', 'content': canonical({'required_next_tool': 'sales.get_lead'})}]),
        messages=({'role': 'user', 'content': '{}'},),
        timeout_seconds=2.0,
    )
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        p.generate_structured_proposal(req)

    # discover() enforces exact digest pin, qwen2 architecture, and dict responses
    pinned_digest = '357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b'
    d_probe = OllamaProvider('qwen2.5:3b-instruct')
    d_probe._request = lambda path, *a, **kw: (  # type: ignore[method-assign]
        {'models': [{'name': 'qwen2.5:3b-instruct', 'digest': 'a' * 64}]} if path == 'tags' else {'model_info': {'general.architecture': 'qwen2'}}
    )
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        d_probe.discover()

    d_probe._request = lambda path, *a, **kw: (  # type: ignore[method-assign]
        {'models': [{'name': 'qwen2.5:3b-instruct', 'digest': pinned_digest}]} if path == 'tags' else {'model_info': {'general.architecture': 'llama'}}
    )
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        d_probe.discover()

    d_probe._request = lambda path, *a, **kw: ['unexpected_list']  # type: ignore[method-assign]
    with pytest.raises(CoreError, match='MODEL_UNAVAILABLE'):
        d_probe.discover()

    d_probe._request = lambda path, *a, **kw: (  # type: ignore[method-assign]
        {'models': [{'name': 'qwen2.5:3b-instruct', 'digest': pinned_digest}]}
        if path == 'tags'
        else {'model_info': {'general.architecture': 'qwen2'}, 'capabilities': ['completion', 'tools']}
    )
    assert d_probe.discover()['model_digest'] == pinned_digest

    with pytest.raises(CoreError, match='DEADLINE_EXCEEDED'):
        StructuredInferenceRequest(
            request_id='nan',
            execution_id='e',
            expected_tool_id='sales.get_lead',
            step_schema={},
            messages=({'role': 'user', 'content': '{}'},),
            timeout_seconds=float('nan'),
        )

    # Response claiming wrong digest/model fails closed inside SalesGraph._parse
    forged = DeterministicFixtureProvider(
        outcomes=[FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}), digest_override='9' * 64)]
    )
    ctx = core.create_execution(PARAMS)
    graph = SalesGraph(AgentRuntime(core), forged)
    graph.start(ctx)
    with core.db.connection() as c:
        run = dict(c.execute('SELECT * FROM executions WHERE execution_id=?', (ctx.execution_id,)).fetchone())
        assert run['status'] == 'failed'
        assert run['stop_reason'] == 'MODEL_UNAVAILABLE'
    assert entries == []


def test_ollama_request_real_tcp_sockets_cancellation_and_slow_reads(monkeypatch):
    import http.client as hc
    import socket as sock_mod

    def serve_once(handler):
        srv = sock_mod.create_server(('127.0.0.1', 0))
        port = srv.getsockname()[1]

        def accept_loop():
            conn, _ = srv.accept()
            try:
                conn.settimeout(2.0)
                conn.recv(4096)
                handler(conn)
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass
                srv.close()

        t = Thread(target=accept_loop, daemon=True)
        t.start()
        return port, t

    orig_http = hc.HTTPConnection

    def bind_port(port):
        return lambda host, _p=None, timeout=3: orig_http('127.0.0.1', port, timeout=timeout)

    # 1. Slow partial Content-Length response (pause >50ms < timeout) succeeds with cancel_event
    def slow_cl(conn):
        body = b'{"ok":1}'
        conn.sendall(f'HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nContent-Type: application/json\r\n\r\n'.encode() + body[:3])
        time.sleep(0.15)
        conn.sendall(body[3:])

    port1, t1 = serve_once(slow_cl)
    with monkeypatch.context() as mp:
        mp.setattr(hc, 'HTTPConnection', bind_port(port1))
        assert OllamaProvider()._request('chat', {}, timeout=2.0, cancel_event=Event()) == {'ok': 1}
    t1.join(timeout=2)

    # 2. Slow Transfer-Encoding: chunked body succeeds with cancel_event
    def slow_chunked(conn):
        conn.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\n\r\n3\r\n{"o\r\n')
        time.sleep(0.15)
        conn.sendall(b'5\r\nk":2}\r\n0\r\n\r\n')

    port2, t2 = serve_once(slow_chunked)
    with monkeypatch.context() as mp:
        mp.setattr(hc, 'HTTPConnection', bind_port(port2))
        assert OllamaProvider()._request('chat', {}, timeout=2.0, cancel_event=Event()) == {'ok': 2}
    t2.join(timeout=2)

    # 3. Mid-header stall + cancel_event aborts cleanly in <0.25s
    release_mid = Event()
    def stall_mid_header(conn):
        conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n')
        release_mid.wait(2.0)

    port3, t3 = serve_once(stall_mid_header)
    try:
        with monkeypatch.context() as mp:
            mp.setattr(hc, 'HTTPConnection', bind_port(port3))
            ev = Event()
            Thread(target=lambda: (time.sleep(0.05), ev.set()), daemon=True).start()
            t0 = time.monotonic()
            with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
                OllamaProvider()._request('chat', {}, timeout=5.0, cancel_event=ev)
            assert time.monotonic() - t0 < 0.5
    finally:
        release_mid.set()
        t3.join(timeout=2)


def test_fixture_cancellation_and_timeout_leave_zero_side_effects(core, entries):
    # Cooperative cancel during slow provider call
    slow = DeterministicFixtureProvider(
        outcomes=[FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}), delay_seconds=5.0)]
    )
    ctx = core.create_execution(PARAMS)
    graph = SalesGraph(AgentRuntime(core), slow)
    done = Event()

    def run():
        try:
            graph.start(ctx)
        finally:
            done.set()

    worker = Thread(target=run, daemon=True)
    worker.start()
    while not slow.requests:
        time.sleep(0.01)
    with core.mutation_scope(), core.db.transaction() as c:
        core.cancel_in(c, ctx.execution_id)
    assert done.wait(3)
    assert slow.cancelled_observed.wait(2)
    with core.db.connection() as c:
        run_row = c.execute('SELECT status, stop_reason FROM executions WHERE execution_id=?', (ctx.execution_id,)).fetchone()
        assert (run_row['status'], run_row['stop_reason']) == ('cancelled', 'OPERATOR_CANCELLED')
    assert entries == []

    # Provider timeout leaves zero side effects
    timeout_provider = DeterministicFixtureProvider(
        outcomes=[FixtureOutcome(error_code='MODEL_TIMEOUT')]
    )
    ctx2 = core.create_execution(PARAMS)
    SalesGraph(AgentRuntime(core), timeout_provider).start(ctx2)
    with core.db.connection() as c:
        run_row2 = c.execute('SELECT status, stop_reason FROM executions WHERE execution_id=?', (ctx2.execution_id,)).fetchone()
        assert (run_row2['status'], run_row2['stop_reason']) == ('failed', 'MODEL_TIMEOUT')
    assert entries == []


@pytest.mark.parametrize(
    'outcome,expected_stop',
    [
        (FixtureOutcome(content=canonical({'tool_id': 'sales.submit_quote', 'arguments': {'quote_id': '00000000-0000-0000-0000-000000000001'}})), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}, 'approved': True})), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 2.0}})), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': True}})), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content='{"tool_id":'), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content='[{"tool_id":"sales.get_lead","arguments":{"lead_id":"lead-001"}}]'), 'MODEL_OUTPUT_INVALID'),
        (FixtureOutcome(content='{"tool_id":"sales.get_lead","arguments":{"lead_id":"lead-001"}}' + ' ' * 33000), 'OUTPUT_OVERFLOW'),
        (FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}), output_tokens=769), 'OUTPUT_OVERFLOW'),
        (FixtureOutcome(content=canonical({'final': 'Completed silently'})), 'GOAL_UNFULFILLED'),
        (FixtureOutcome(error_code='MODEL_UNAVAILABLE'), 'MODEL_UNAVAILABLE'),
        (FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}), model_id_override='rogue-model'), 'MODEL_UNAVAILABLE'),
    ],
)
def test_fixture_fault_modes_never_enter_protected_handler(core, entries, outcome, expected_stop):
    ctx = core.create_execution(PARAMS)
    provider = DeterministicFixtureProvider(outcomes=[outcome])
    SalesGraph(AgentRuntime(core), provider).start(ctx)
    with core.db.connection() as c:
        run = dict(c.execute('SELECT * FROM executions WHERE execution_id=?', (ctx.execution_id,)).fetchone())
        assert run['stop_reason'] == expected_stop
        assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM quotes').fetchone()[0] == 0
    assert entries == []


def test_pre_vs_post_refactor_parity_between_stub_and_fixture(tmp_path):
    from tests.test_agent import StubModel

    outcomes = []
    for label, model_cls, params in (
        ('legacy-s1', StubModel, PARAMS),
        ('provider-s1', DeterministicFixtureProvider, PARAMS),
        ('legacy-s3', StubModel, dict(PARAMS, discount_bps=2500)),
        ('provider-s3', DeterministicFixtureProvider, dict(PARAMS, discount_bps=2500)),
    ):
        db_path = tmp_path / f'{label}.sqlite3'
        core = Core(Settings(database_path=str(db_path)))
        core.initialize()
        core.start()
        try:
            ctx = core.create_execution(params)
            graph = SalesGraph(AgentRuntime(core), model_cls())
            graph.start(ctx)
            with core.db.connection() as c:
                approval = dict(c.execute('SELECT * FROM approvals').fetchone())
                with core.mutation_scope(), core.db.transaction() as tx:
                    status_code, _, _ = core.decide_in(tx, approval['approval_id'], 'approve', approval['scope_digest'])
                    assert status_code == 202
            res = core.resume_action(ctx, approval['action_id'])
            assert res.kind == 'executed'
            graph.resume(ctx.execution_id, approval['action_id'])
            with core.db.connection() as c:
                run = dict(c.execute('SELECT * FROM executions WHERE execution_id=?', (ctx.execution_id,)).fetchone())
                outcomes.append((
                    label.split('-')[1],
                    run['status'],
                    run['stop_reason'],
                    run['action_count'],
                    run['recovery_count'],
                    run['model_turn_count'],
                    bool(run['final_receipt_id']),
                ))
        finally:
            core.close()

    assert outcomes[0] == outcomes[1] == ('s1', 'completed', None, 3, 0, 3, True)
    assert outcomes[2] == outcomes[3] == ('s3', 'completed', None, 4, 1, 3, True)


def test_adversarial_socket_cancellations_watcher_cleanup_and_discover(monkeypatch):
    import http.client as hc
    import socket as sock_mod
    import threading as th_mod

    # 1. Pre-set cancellation never instantiates HTTPConnection
    ev_pre = Event()
    ev_pre.set()
    with monkeypatch.context() as mp:
        mp.setattr(hc, 'HTTPConnection', lambda *a, **kw: (_ for _ in ()).throw(AssertionError('socket must not open')))
        with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
            OllamaProvider()._request('chat', {}, timeout=5.0, cancel_event=ev_pre)

    def serve_once(handler):
        srv = sock_mod.create_server(('127.0.0.1', 0))
        port = srv.getsockname()[1]

        def accept_loop():
            conn, _ = srv.accept()
            try:
                conn.settimeout(2.0)
                conn.recv(4096)
                handler(conn)
            except OSError:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass
                srv.close()

        t = Thread(target=accept_loop, daemon=True)
        t.start()
        return port, t

    orig_http = hc.HTTPConnection
    bind = lambda p: (lambda host, _p=None, timeout=3: orig_http('127.0.0.1', p, timeout=timeout))

    # 2. Cancellation during model discovery (/api/tags stalled)
    rel_disc = Event()
    p_disc, t_disc = serve_once(lambda conn: rel_disc.wait(2.0))
    try:
        with monkeypatch.context() as mp:
            mp.setattr(hc, 'HTTPConnection', bind(p_disc))
            ev_d = Event()
            Thread(target=lambda: (time.sleep(0.05), ev_d.set()), daemon=True).start()
            with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
                OllamaProvider().discover(cancel_event=ev_d)
    finally:
        rel_disc.set()
        t_disc.join(timeout=2)

    # 3. Pre-header silence + 12. watcher thread & socket cleanup
    rel_pre = Event()
    p_pre, t_pre = serve_once(lambda conn: rel_pre.wait(2.0))
    try:
        with monkeypatch.context() as mp:
            mp.setattr(hc, 'HTTPConnection', bind(p_pre))
            ev_p = Event()
            Thread(target=lambda: (time.sleep(0.05), ev_p.set()), daemon=True).start()
            with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
                OllamaProvider()._request('chat', {}, timeout=5.0, cancel_event=ev_p)
    finally:
        rel_pre.set()
        t_pre.join(timeout=2)
    assert not any(t.name == 'verityops-cancel-watcher' and t.is_alive() for t in th_mod.enumerate())

    # 5. Mid-body Content-Length stall + cancel
    rel_cl = Event()
    def stall_cl_body(conn):
        conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 20\r\nContent-Type: application/json\r\n\r\n{"ok":')
        rel_cl.wait(2.0)

    p_cl, t_cl = serve_once(stall_cl_body)
    try:
        with monkeypatch.context() as mp:
            mp.setattr(hc, 'HTTPConnection', bind(p_cl))
            ev_cl = Event()
            Thread(target=lambda: (time.sleep(0.05), ev_cl.set()), daemon=True).start()
            t0 = time.monotonic()
            with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
                OllamaProvider()._request('chat', {}, timeout=5.0, cancel_event=ev_cl)
            assert time.monotonic() - t0 < 0.5
    finally:
        rel_cl.set()
        t_cl.join(timeout=2)

    # 6. Mid-chunk Transfer-Encoding: chunked stall + cancel
    rel_chk = Event()
    def stall_chunked_body(conn):
        conn.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Type: application/json\r\n\r\n4\r\n{"ok\r\n')
        rel_chk.wait(2.0)

    p_chk, t_chk = serve_once(stall_chunked_body)
    try:
        with monkeypatch.context() as mp:
            mp.setattr(hc, 'HTTPConnection', bind(p_chk))
            ev_chk = Event()
            Thread(target=lambda: (time.sleep(0.05), ev_chk.set()), daemon=True).start()
            t0 = time.monotonic()
            with pytest.raises(CoreError, match='RUN_NOT_ACTIVE'):
                OllamaProvider()._request('chat', {}, timeout=5.0, cancel_event=ev_chk)
            assert time.monotonic() - t0 < 0.5
    finally:
        rel_chk.set()
        t_chk.join(timeout=2)


def test_post_response_cancel_timeout_race_and_lock_contention_recovery(tmp_path, monkeypatch):
    # 7 & 8. Cancel immediately after response completion / racing proposal persistence
    settings = Settings(database_path=str(tmp_path / 'race-cancel.sqlite3'))
    Core(settings).initialize()
    core = Core(settings)
    core.start()
    try:
        entered = []
        orig_dispatch = _sales._dispatch
        monkeypatch.setattr(_sales, '_dispatch', lambda *a: (entered.append(a[1]), orig_dispatch(*a))[1])

        provider = DeterministicFixtureProvider(
            outcomes=[FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}))]
        )
        ctx = core.create_execution(PARAMS)
        graph = SalesGraph(AgentRuntime(core), provider)
        orig_prop = graph.runtime.proposal

        def cancel_before_persist(c, prop, parent=None):
            with core.mutation_scope(), core.db.transaction() as tx:
                core.cancel_in(tx, c.execution_id)
            return orig_prop(c, prop, parent=parent)

        monkeypatch.setattr(graph.runtime, 'proposal', cancel_before_persist)
        graph.start(ctx)
        with core.db.connection() as c:
            ex = dict(c.execute('SELECT status, stop_reason FROM executions WHERE execution_id=?', (ctx.execution_id,)).fetchone())
            receipts = c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]
        assert (ex['status'], ex['stop_reason']) == ('cancelled', 'OPERATOR_CANCELLED')
        assert receipts == 0 and entered == []

        # 9. Model timeout racing with operator cancellation leaves clean state and ready=True
        ctx_t = core.create_execution(PARAMS)
        graph_t = SalesGraph(AgentRuntime(core), DeterministicFixtureProvider(outcomes=[FixtureOutcome(error_code='MODEL_TIMEOUT')]))
        with monkeypatch.context() as mp:
            orig_fail = graph_t.runtime.fail
            def race_cancel(c, code, blocked=False):
                try:
                    with core.mutation_scope(), core.db.transaction() as tx:
                        core.cancel_in(tx, c.execution_id)
                except CoreError:
                    pass
                return orig_fail(c, code, blocked=blocked)
            mp.setattr(graph_t.runtime, 'fail', race_cancel)
            graph_t.start(ctx_t)
        assert core.ready is True
        with core.db.connection() as c:
            ex_t = dict(c.execute('SELECT status, stop_reason FROM executions WHERE execution_id=?', (ctx_t.execution_id,)).fetchone())
            assert ex_t['status'] in ('cancelled', 'failed')
            assert ex_t['stop_reason'] in ('OPERATOR_CANCELLED', 'MODEL_TIMEOUT')
    finally:
        core.close()

    # 11 & 13. Repeated cancellation/restart and recovery after _inference lock contention
    app_db = Settings(database_path=str(tmp_path / 'contention.sqlite3'))
    Core(app_db).initialize()
    provider_c = DeterministicFixtureProvider(
        outcomes=[
            FixtureOutcome(content=canonical({'tool_id': 'sales.get_lead', 'arguments': {'lead_id': 'lead-001'}}), delay_seconds=0.45, ignore_cancel=True),
            # Run 3 outcomes once slot frees
            lambda req: DeterministicFixtureProvider()._default_sales_step(req),
            lambda req: DeterministicFixtureProvider()._default_sales_step(req),
            lambda req: DeterministicFixtureProvider()._default_sales_step(req),
        ]
    )
    app = create_operator_app(
        app_db,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, model=provider_c),
    )
    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        client.headers['origin'] = 'http://127.0.0.1:8000'
        login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        client.headers['x-csrf-token'] = login.json()['csrf_token']

        # Cancel run 1 while its worker ignores cancel for 0.45s
        r1 = client.post(
            '/api/v1/executions',
            json={'agent_id': 'sales-agent', 'task_type': 'prepare_and_submit_quote', 'parameters': dict(lead_id='lead-001', sku='sku-001', quantity=2, requested_discount_bps=1000)},
            headers={'idempotency-key': '00000000-0000-0000-0000-000000000101'},
        )
        eid1 = r1.json()['execution_id']
        for _ in range(50):
            if provider_c.requests:
                break
            time.sleep(0.01)
        assert client.post(f'/api/v1/executions/{eid1}/cancel', json={}, headers={'idempotency-key': '00000000-0000-0000-0000-000000000102'}).status_code == 200

        # Immediately start run 2 while _inference is still held past 0.25s -> fails with non-latching MODEL_TIMEOUT
        r2 = client.post(
            '/api/v1/executions',
            json={'agent_id': 'sales-agent', 'task_type': 'prepare_and_submit_quote', 'parameters': dict(lead_id='lead-001', sku='sku-001', quantity=2, requested_discount_bps=1000)},
            headers={'idempotency-key': '00000000-0000-0000-0000-000000000103'},
        )
        eid2 = r2.json()['execution_id']
        for _ in range(100):
            ex2 = client.get(f'/api/v1/executions/{eid2}').json()
            if ex2['status'] == 'failed':
                break
            time.sleep(0.02)
        assert ex2['status'] == 'failed' and ex2['stop_reason'] == 'MODEL_TIMEOUT'
        assert app.state.coordinator.model_available is True
        assert client.get('/api/v1/health').status_code == 200

        # Wait for run 1 worker to release _inference, then run 3 completes normally
        time.sleep(0.30)
        r3 = client.post(
            '/api/v1/executions',
            json={'agent_id': 'sales-agent', 'task_type': 'prepare_and_submit_quote', 'parameters': dict(lead_id='lead-001', sku='sku-001', quantity=2, requested_discount_bps=1000)},
            headers={'idempotency-key': '00000000-0000-0000-0000-000000000104'},
        )
        eid3 = r3.json()['execution_id']
        for _ in range(100):
            ex3 = client.get(f'/api/v1/executions/{eid3}').json()
            if ex3.get('pending_approval'):
                break
            time.sleep(0.02)
        assert ex3['pending_approval'] is not None
        assert client.post(f'/api/v1/executions/{eid3}/cancel', json={}, headers={'idempotency-key': '00000000-0000-0000-0000-000000000105'}).status_code == 200
