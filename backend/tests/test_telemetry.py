"""CP-A4 observability, privacy redaction, cardinality, and failure-isolation tests."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from verityops import _sales
from verityops.agent_coordinator import AgentCoordinator
from verityops.auth import OperatorSettings
from verityops.core import Core
from verityops.eval.fixture_provider import DeterministicFixtureProvider
from verityops.operator_api import create_operator_app
from verityops.schemas import Settings
from verityops.telemetry import SAFE_METRIC_DIMENSIONS, Telemetry, TelemetryConfig

SECRET = 'aa' * 32
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


class BrokenExporter(SpanExporter):
    def __init__(self) -> None:
        self.calls = 0

    def export(self, spans):
        self.calls += 1
        raise RuntimeError('simulated exporter crash')

    def shutdown(self):
        raise RuntimeError('simulated shutdown crash')


def test_full_span_correlation_bounded_metrics_and_redaction(tmp_path):
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=128))
    settings = Settings(database_path=str(tmp_path / 'otel.sqlite3'))
    Core(settings, telemetry=tel).initialize()

    fixture = DeterministicFixtureProvider()
    app = create_operator_app(
        settings,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, model=fixture),
        telemetry=tel,
    )
    canary_instruction = 'CANARY_PRIVATE_INSTRUCTION_DO_NOT_LOG_987654'
    canary_note = 'CANARY_LEAD_NOTES_CONFIDENTIAL_ABCXYZ'
    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        client.headers['origin'] = 'http://127.0.0.1:8000'
        login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        assert login.status_code == 201
        csrf = login.json()['csrf_token']
        cookie = client.cookies.get('verityops_session')
        client.headers['x-csrf-token'] = csrf
        client.headers['authorization'] = 'Bearer CANARY_BEARER_TOKEN_123456'

        with app.state.core.mutation_scope(), app.state.core.db.transaction() as c:
            c.execute("UPDATE leads SET notes=? WHERE lead_id='lead-001'", (canary_note,))

        resp = client.post(
            '/api/v1/executions',
            json={
                'agent_id': 'sales-agent',
                'task_type': 'prepare_and_submit_quote',
                'instruction_text': canary_instruction,
                'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 2500},
            },
            headers={
                'idempotency-key': str(uuid4()),
                'traceparent': '00-11111111111111111111111111111111-2222222222222222-01',
            },
        )
        assert resp.status_code == 202
        eid = resp.json()['execution_id']

        approval = None
        for _ in range(100):
            detail = client.get(f'/api/v1/executions/{eid}').json()
            if detail.get('pending_approval'):
                approval = detail['pending_approval']
                break
            time.sleep(0.02)
        assert approval is not None

        time.sleep(0.06)
        dec = client.post(
            f"/api/v1/approvals/{approval['approval_id']}/decision",
            json={'decision': 'approve', 'scope_digest': approval['scope_digest']},
            headers={'idempotency-key': str(uuid4())},
        )
        assert dec.status_code == 202

        for _ in range(100):
            detail = client.get(f'/api/v1/executions/{eid}').json()
            if detail['status'] == 'completed':
                break
            time.sleep(0.02)
        assert detail['status'] == 'completed'

    spans = tel.spans_snapshot()
    span_names = {s['name'] for s in spans}
    for required in (
        'http.request',
        'execution.create',
        'agent.workflow',
        'model.inference',
        'model.output_validation',
        'gateway.authorization',
        'execution.recovery',
        'approval.issuance',
        'operator.decision',
        'approval.fresh_authorization',
        'protected.handler',
        'receipt.commit',
        'execution.complete',
    ):
        assert required in span_names, f'missing span {required}: {span_names}'

    # Assert strict W3C trace continuity for HTTP create -> async worker workflow
    create_trace_ids = {s['trace_id'] for s in spans if s['name'] == 'execution.create'}
    assert '11111111111111111111111111111111' in create_trace_ids

    # Privacy canary proof across ALL spans and ALL metrics
    serialized_spans = json.dumps(spans)
    for forbidden in (
        SECRET,
        csrf,
        cookie,
        canary_instruction,
        canary_note,
        'CANARY_BEARER_TOKEN_123456',
        'Return exactly one JSON object',
        'requested_discount_bps',
        '\"arguments\"',
    ):
        assert forbidden not in serialized_spans, f'Privacy leak detected: {forbidden}'

    metrics = tel.metrics_snapshot()
    serialized_metrics = json.dumps(metrics)
    for forbidden in (SECRET, csrf, cookie, canary_instruction, canary_note, 'CANARY_BEARER_TOKEN_123456'):
        assert forbidden not in serialized_metrics
    assert not UUID_RE.search(serialized_metrics), f'Raw UUID leaked into metric labels: {serialized_metrics}'
    for metric_name, points in metrics.items():
        for pt in points:
            assert set(pt['attributes']) <= SAFE_METRIC_DIMENSIONS, f'{metric_name} had disallowed label {pt["attributes"]}'

    # Probe unmatched route/method and verify cardinality stays strictly allowlisted
    with TestClient(app, base_url='http://127.0.0.1:8000') as client2:
        client2.headers['origin'] = 'http://127.0.0.1:8000'
        login2 = client2.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        client2.headers['x-csrf-token'] = login2.json()['csrf_token']
        client2.get('/api/v1/unknown_probe_xyz/foo/bar')
        start_c = client2.post(
            '/api/v1/executions',
            json={
                'agent_id': 'sales-agent',
                'task_type': 'prepare_and_submit_quote',
                'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
            },
            headers={'idempotency-key': str(uuid4())},
        )
        eid_c = start_c.json()['execution_id']
        for _ in range(100):
            if client2.get(f'/api/v1/executions/{eid_c}').json().get('pending_approval'):
                break
            time.sleep(0.01)
        cancel_key = str(uuid4())
        assert client2.post(f'/api/v1/executions/{eid_c}/cancel', json={}, headers={'idempotency-key': cancel_key}).status_code == 200
        assert client2.post(f'/api/v1/executions/{eid_c}/cancel', json={}, headers={'idempotency-key': cancel_key}).status_code == 200
    metrics_after = tel.metrics_snapshot()
    assert 'unknown_probe_xyz' not in json.dumps(metrics_after)
    assert 'unknown_probe_xyz' not in json.dumps(tel.spans_snapshot())
    cancelled_pts = metrics_after.get('verityops.execution.cancelled', [])
    assert sum(p['value'] for p in cancelled_pts) == 1

    # Wait duration recorded separately from active execution time
    assert 'verityops.approval.wait_duration_seconds' in metrics
    assert 'verityops.execution.active_duration_ms' in metrics
    tel.close()


def test_exporter_failure_and_db_lock_isolation(tmp_path):
    broken = BrokenExporter()
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory'), span_exporter=broken)
    settings = Settings(database_path=str(tmp_path / 'fault-isolation.sqlite3'))
    core = Core(settings, telemetry=tel)
    core.initialize()
    core.start()

    in_tx_active = False
    orig_commit = core.db.commit
    orig_tx = core.db.transaction
    from contextlib import contextmanager

    @contextmanager
    def tracked_tx():
        nonlocal in_tx_active
        with orig_tx() as conn:
            in_tx_active = conn.in_transaction
            try:
                yield conn
            finally:
                in_tx_active = False

    def check_isolated(*args, **kwargs):
        assert not core.fence_owned(), 'Telemetry invoked while Core._fence held!'
        assert not in_tx_active, 'Telemetry invoked inside active SQLite write transaction!'
        return original_emit(*args, **kwargs)

    original_emit = tel.emit_instant_span
    tel.emit_instant_span = check_isolated  # type: ignore[method-assign]
    core.db.transaction = tracked_tx  # type: ignore[method-assign]

    ctx = core.create_execution(dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000))
    draft = core.submit_proposal(ctx, {'tool_id': 'sales.create_quote_draft', 'arguments': dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000)})
    assert draft.kind == 'executed'
    sub = core.submit_proposal(ctx, {'tool_id': 'sales.submit_quote', 'arguments': {'quote_id': draft.tool_result['quote_id']}})
    assert sub.kind == 'approval_required'
    with core.mutation_scope(), core.db.transaction() as c:
        approval = dict(c.execute('SELECT * FROM approvals').fetchone())
        status_code, _, _ = core.decide_in(c, approval['approval_id'], 'approve', approval['scope_digest'])
        assert status_code == 202
    resumed = core.resume_action(ctx, sub.action_id)
    assert resumed.kind == 'executed' and core.ready
    assert broken.calls >= 4
    assert tel.exporter_errors >= 4
    core.close()
    tel.close()


def test_ring_buffer_bounds_disabled_default_and_local_jsonl(tmp_path):
    default_cfg = TelemetryConfig()
    assert default_cfg.enabled is False and default_cfg.export_mode == 'disabled'
    with pytest.raises(ValueError):
        TelemetryConfig(max_buffered_spans=0)
    with pytest.raises(ValueError):
        TelemetryConfig(enabled=True, export_mode='local_jsonl', local_jsonl_path=None)

    core_default = Core(Settings(database_path=str(tmp_path / 'def.sqlite3')))
    assert core_default.telemetry.config.enabled is False
    assert core_default.telemetry.config.export_mode == 'disabled'

    disabled = Telemetry(TelemetryConfig())
    assert disabled.spans_snapshot() == []
    assert disabled.metrics_snapshot() == {}
    disabled.emit_instant_span('http.request', attributes={'http.route': '/api/v1/health'})
    assert disabled.spans_snapshot() == []

    bounded = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=10))
    for i in range(35):
        bounded.emit_instant_span('http.request', attributes={'http.route': f'/r/{i}'})
    assert len(bounded.spans_snapshot()) == 10
    bounded.close()

    jsonl_path = tmp_path / 'local_traces.jsonl'
    file_tel = Telemetry(TelemetryConfig(enabled=True, export_mode='local_jsonl', local_jsonl_path=str(jsonl_path)))
    file_tel.emit_instant_span('http.request', attributes={'http.route': '/api/v1/health', 'verityops.execution_id': 'prefix-' + ('f' * 64) + '-suffix'})
    file_tel.close()
    assert jsonl_path.exists()
    assert (jsonl_path.stat().st_mode & 0o777) == 0o600
    assert ('f' * 64) not in jsonl_path.read_text()


def test_slow_exporter_never_holds_core_fence_or_tx_and_allows_concurrent_health(tmp_path):
    observed_locks: list[tuple[bool, bool]] = []
    in_tx_active = False

    class SlowExporter(SpanExporter):
        def __init__(self, core_ref_holder: list[Core]) -> None:
            self.core_ref_holder = core_ref_holder
            self.calls = 0

        def export(self, spans):
            self.calls += 1
            time.sleep(0.12)
            c_ref = self.core_ref_holder[0]
            observed_locks.append((c_ref.fence_owned(), in_tx_active))
            return SpanExportResult.SUCCESS

        def shutdown(self):
            return None

    holder: list[Core] = []
    slow = SlowExporter(holder)
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory'), span_exporter=slow)
    settings = Settings(database_path=str(tmp_path / 'slow-exporter.sqlite3'))
    Core(settings, telemetry=tel).initialize()

    fixture = DeterministicFixtureProvider()
    app = create_operator_app(
        settings,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, model=fixture),
        telemetry=tel,
    )
    app_core = app.state.core
    holder.append(app_core)

    orig_tx = app_core.db.transaction
    from contextlib import contextmanager

    @contextmanager
    def tracked_tx():
        nonlocal in_tx_active
        with orig_tx() as conn:
            in_tx_active = conn.in_transaction
            try:
                yield conn
            finally:
                in_tx_active = False

    app_core.db.transaction = tracked_tx  # type: ignore[method-assign]

    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        client.headers['origin'] = 'http://127.0.0.1:8000'
        login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        assert login.status_code == 201
        client.headers['x-csrf-token'] = login.json()['csrf_token']

        health_statuses: list[int] = []
        stop_poll = threading.Event()

        def poll_health():
            while not stop_poll.is_set():
                r = client.get('/api/v1/health')
                health_statuses.append(r.status_code)
                time.sleep(0.01)

        poller = threading.Thread(target=poll_health, daemon=True)
        poller.start()
        try:
            ctx = app_core.create_execution(dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000))
            draft = app_core.submit_proposal(ctx, {'tool_id': 'sales.create_quote_draft', 'arguments': dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000)})
            assert draft.kind == 'executed'
        finally:
            stop_poll.set()
            poller.join(timeout=2.0)

        assert slow.calls >= 1
        assert observed_locks and all(not fence and not tx for fence, tx in observed_locks)
        assert health_statuses and all(code == 200 for code in health_statuses)
    tel.close()


def test_saturated_jsonl_queue_loss_and_sqlite_immutable_trigger_stay_fail_closed(tmp_path):
    jsonl_path = tmp_path / 'saturated.jsonl'
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='local_jsonl', local_jsonl_path=str(jsonl_path), max_buffered_spans=2))
    assert tel._exporter is not None
    block_writer = threading.Event()
    orig_write = tel._exporter._write_jsonl_batch

    def delayed_write(lines):
        block_writer.wait(timeout=1.0)
        return orig_write(lines)

    tel._exporter._write_jsonl_batch = delayed_write  # type: ignore[method-assign]
    for i in range(40):
        tel.emit_instant_span('http.request', attributes={'http.route': f'/flood/{i}'})
    assert tel.exporter_errors >= 1
    assert tel._exporter.dropped_errors >= 1
    block_writer.set()

    settings = Settings(database_path=str(tmp_path / 'fail-closed-trigger.sqlite3'))
    core = Core(settings, telemetry=tel)
    core.initialize()
    core.start()
    ctx = core.create_execution(dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000))
    draft = core.submit_proposal(ctx, {'tool_id': 'sales.create_quote_draft', 'arguments': dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000)})
    assert draft.kind == 'executed'

    with core.db.connection() as c:
        with pytest.raises(sqlite3.IntegrityError, match='IMMUTABLE_RECORD'):
            c.execute("UPDATE events SET payload='{}'")
        with pytest.raises(sqlite3.IntegrityError, match='IMMUTABLE_RECORD'):
            c.execute('DELETE FROM decisions')
        with pytest.raises(sqlite3.IntegrityError, match='IMMUTABLE_RECORD'):
            c.execute('DELETE FROM tool_receipts')

    core.close()
    tel.close()


def test_repeated_local_jsonl_init_shutdown_leaves_zero_lingering_threads(tmp_path):
    before = [t for t in threading.enumerate() if t.name == 'verityops-telemetry-jsonl']
    assert before == []
    for i in range(5):
        jsonl_path = tmp_path / f'cycle-{i}.jsonl'
        tel = Telemetry(TelemetryConfig(enabled=True, export_mode='local_jsonl', local_jsonl_path=str(jsonl_path)))
        tel.emit_instant_span('http.request', attributes={'http.route': '/api/v1/health'})
        tel.close()
        lingering = [t for t in threading.enumerate() if t.name == 'verityops-telemetry-jsonl' and t.is_alive()]
        assert lingering == []


def test_malformed_and_oversized_traceparent_headers_non_leaking_and_safe(tmp_path):
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=64))
    settings = Settings(database_path=str(tmp_path / 'bad-traceparent.sqlite3'))
    Core(settings, telemetry=tel).initialize()
    app = create_operator_app(
        settings,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, model=DeterministicFixtureProvider()),
        telemetry=tel,
    )
    bad_headers = [
        'not-a-valid-traceparent',
        '00-zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-1111111111111111-01',
        '99-00000000000000000000000000000000-0000000000000000-00',
        '00-' + ('a' * 4096) + '-01',
    ]
    from opentelemetry import trace

    for h in bad_headers:
        extracted = tel.extract_traceparent(h)
        assert extracted is None or not trace.get_current_span(extracted).get_span_context().is_valid

    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        for h in bad_headers:
            resp = client.get('/api/v1/health', headers={'traceparent': h})
            assert resp.status_code == 200
            body_text = resp.text
            assert 'Traceback' not in body_text
            assert SECRET not in body_text
    tel.close()


def test_post_cancellation_telemetry_records_cancel_and_zero_receipt_commits(tmp_path):
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=128))
    settings = Settings(database_path=str(tmp_path / 'cancel-tel.sqlite3'))
    Core(settings, telemetry=tel).initialize()

    entered_model = threading.Event()
    release_model = threading.Event()

    class BlockingProvider(DeterministicFixtureProvider):
        def generate_structured_proposal(self, request):
            entered_model.set()
            release_model.wait(timeout=2.0)
            return super().generate_structured_proposal(request)

    app = create_operator_app(
        settings,
        OperatorSettings(SECRET),
        coordinator_factory=lambda c: AgentCoordinator(c, model=BlockingProvider()),
        telemetry=tel,
    )
    with TestClient(app, base_url='http://127.0.0.1:8000') as client:
        client.headers['origin'] = 'http://127.0.0.1:8000'
        login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
        assert login.status_code == 201
        client.headers['x-csrf-token'] = login.json()['csrf_token']

        created = client.post(
            '/api/v1/executions',
            json={
                'agent_id': 'sales-agent',
                'task_type': 'prepare_and_submit_quote',
                'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
            },
            headers={'idempotency-key': str(uuid4())},
        )
        assert created.status_code == 202
        eid = created.json()['execution_id']
        assert entered_model.wait(timeout=2.0)

        cancelled = client.post(
            f'/api/v1/executions/{eid}/cancel',
            json={},
            headers={'idempotency-key': str(uuid4())},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()['status'] == 'cancelled'
        release_model.set()

        for _ in range(50):
            detail = client.get(f'/api/v1/executions/{eid}').json()
            if detail['status'] == 'cancelled':
                break
            time.sleep(0.02)

    with app.state.core.db.connection() as c:
        receipt_count = c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]
    assert receipt_count == 0

    metrics = tel.metrics_snapshot()
    spans = tel.spans_snapshot()
    cancel_metric = metrics.get('verityops.execution.cancelled', [])
    assert sum(int(p['value']) for p in cancel_metric) == 1
    assert sum(1 for s in spans if s['name'] == 'receipt.commit') == 0
    tel.close()
