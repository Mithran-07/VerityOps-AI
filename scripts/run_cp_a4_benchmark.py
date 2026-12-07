"""Controlled CP-A4 local performance & telemetry-overhead benchmark runner.

Runs telemetry-disabled vs telemetry-enabled fixture workloads in separate warmed
subprocesses (eliminating cold-start ordering skew, RSS bleed, and sleep jitter)
while preserving single-process single-slot execution (workers=1).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from verityops.agent_coordinator import AgentCoordinator
from verityops.auth import OperatorSettings
from verityops.core import Core
from verityops.eval.fixture_provider import DeterministicFixtureProvider
from verityops.eval.metrics import latency_stats
from verityops.local_model import OllamaProvider
from verityops.operator_api import create_operator_app
from verityops.schemas import Settings
from verityops.telemetry import Telemetry, TelemetryConfig

SECRET = secrets.token_hex(32)


def _sys(key: str) -> str:
    return subprocess.run(['/usr/sbin/sysctl', '-n', key], capture_output=True, text=True, check=False).stdout.strip()


def _bench_fixture_mode(telemetry_enabled: bool, trials_per_mode: int = 25, warmup: int = 3) -> dict:
    telemetry = Telemetry(
        TelemetryConfig(enabled=telemetry_enabled, export_mode='memory' if telemetry_enabled else 'disabled', max_buffered_spans=4096)
    )
    e2e_wall_ms: list[float] = []
    active_ms: list[float] = []
    api_ms: list[float] = []
    parse_ms: list[float] = []
    tx_ms: list[float] = []
    gateway_ms: list[float] = []
    receipt_ms: list[float] = []

    with tempfile.TemporaryDirectory(prefix=f'verityops-bench-fix-{telemetry_enabled}-') as d:
        db = Path(d) / 'bench.sqlite3'
        Core(Settings(database_path=str(db)), telemetry=telemetry).initialize()
        app = create_operator_app(
            Settings(database_path=str(db)),
            OperatorSettings(SECRET),
            coordinator_factory=lambda c: AgentCoordinator(c, model=DeterministicFixtureProvider()),
            telemetry=telemetry,
        )
        with TestClient(app, base_url='http://127.0.0.1:8000') as client:
            client.headers['origin'] = 'http://127.0.0.1:8000'
            login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
            assert login.status_code == 201
            client.headers['x-csrf-token'] = login.json()['csrf_token']

            orig_graph_parse = app.state.coordinator.sales._parse
            orig_tx = app.state.core.db.transaction
            orig_submit = app.state.core.submit_proposal
            orig_resume = app.state.core.resume_action
            orig_commit = app.state.core.db.commit
            recording = False

            def timed_parse(reply):
                t0 = time.perf_counter()
                try:
                    return orig_graph_parse(reply)
                finally:
                    if recording:
                        parse_ms.append((time.perf_counter() - t0) * 1000.0)

            @contextmanager
            def timed_tx():
                t0 = time.perf_counter()
                try:
                    with orig_tx() as conn:
                        yield conn
                finally:
                    if recording:
                        tx_ms.append((time.perf_counter() - t0) * 1000.0)

            def timed_submit(*args, **kwargs):
                t0 = time.perf_counter()
                try:
                    return orig_submit(*args, **kwargs)
                finally:
                    if recording:
                        gateway_ms.append((time.perf_counter() - t0) * 1000.0)

            def timed_resume(*args, **kwargs):
                t0 = time.perf_counter()
                try:
                    return orig_resume(*args, **kwargs)
                finally:
                    if recording:
                        gateway_ms.append((time.perf_counter() - t0) * 1000.0)

            def timed_commit(conn):
                t0 = time.perf_counter()
                try:
                    return orig_commit(conn)
                finally:
                    if recording and conn.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]:
                        receipt_ms.append((time.perf_counter() - t0) * 1000.0)

            app.state.coordinator.sales._parse = timed_parse  # type: ignore[method-assign]
            app.state.core.db.transaction = timed_tx  # type: ignore[method-assign]
            app.state.core.submit_proposal = timed_submit  # type: ignore[method-assign]
            app.state.core.resume_action = timed_resume  # type: ignore[method-assign]
            app.state.core.db.commit = timed_commit  # type: ignore[method-assign]

            total_iters = warmup + trials_per_mode
            cpu_t0 = 0.0
            wall_t0 = 0.0
            for idx in range(total_iters):
                if idx == warmup:
                    recording = True
                    cpu_t0 = time.process_time()
                    wall_t0 = time.perf_counter()

                bps = 1000 if idx % 2 == 0 else 2500
                iter_t0 = time.perf_counter()
                r0 = time.perf_counter()
                resp = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': bps},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                if recording:
                    api_ms.append((time.perf_counter() - r0) * 1000.0)
                assert resp.status_code == 202
                eid = resp.json()['execution_id']

                approval = None
                for _ in range(500):
                    rg0 = time.perf_counter()
                    det = client.get(f'/api/v1/executions/{eid}')
                    if recording:
                        api_ms.append((time.perf_counter() - rg0) * 1000.0)
                    data = det.json()
                    if data.get('pending_approval'):
                        approval = data['pending_approval']
                        break
                    time.sleep(0.001)
                assert approval is not None

                rd0 = time.perf_counter()
                dec = client.post(
                    f"/api/v1/approvals/{approval['approval_id']}/decision",
                    json={'decision': 'approve', 'scope_digest': approval['scope_digest']},
                    headers={'idempotency-key': str(uuid4())},
                )
                if recording:
                    api_ms.append((time.perf_counter() - rd0) * 1000.0)
                assert dec.status_code == 202

                for _ in range(500):
                    rg1 = time.perf_counter()
                    data = client.get(f'/api/v1/executions/{eid}').json()
                    if recording:
                        api_ms.append((time.perf_counter() - rg1) * 1000.0)
                    if data['status'] == 'completed':
                        if recording:
                            active_ms.append(float(data['counters']['active_milliseconds']))
                            e2e_wall_ms.append((time.perf_counter() - iter_t0) * 1000.0)
                        break
                    time.sleep(0.001)
                assert data['status'] == 'completed'
            cpu_elapsed_s = time.process_time() - cpu_t0
            wall_elapsed_s = time.perf_counter() - wall_t0

    rss_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    spans_count = len(telemetry.spans_snapshot())
    telemetry.close()
    return {
        'telemetry_enabled': telemetry_enabled,
        'export_mode': 'memory' if telemetry_enabled else 'disabled',
        'warmup_trials': warmup,
        'trials': trials_per_mode,
        'wall_seconds': round(wall_elapsed_s, 4),
        'cpu_seconds': round(cpu_elapsed_s, 4),
        'process_high_water_rss_bytes': rss_bytes,
        'telemetry_spans_captured': spans_count,
        'e2e_active_wall_ms': latency_stats(e2e_wall_ms),
        'active_execution_ms': latency_stats(active_ms),
        'api_latency_ms': latency_stats(api_ms),
        'parse_ms': latency_stats(parse_ms),
        'sqlite_tx_ms': latency_stats(tx_ms),
        'gateway_eval_ms': latency_stats(gateway_ms),
        'receipt_commit_ms': latency_stats(receipt_ms),
    }


def _bench_live_ollama(trials: int = 4) -> dict:
    tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=4096))
    try:
        probe = OllamaProvider('qwen2.5:3b-instruct')
        discovered = probe.discover()
    except Exception as exc:
        return {'status': 'NOT RUN', 'reason': f'{type(exc).__name__}'}

    e2e_wall_ms: list[float] = []
    active_ms: list[float] = []
    api_during_inference_ms: list[float] = []
    parse_ms: list[float] = []
    tx_ms: list[float] = []

    with tempfile.TemporaryDirectory(prefix='verityops-bench-live-') as d:
        db = Path(d) / 'live_bench.sqlite3'
        Core(Settings(database_path=str(db)), telemetry=tel).initialize()
        app = create_operator_app(
            Settings(database_path=str(db)),
            OperatorSettings(SECRET),
            coordinator_factory=lambda c: AgentCoordinator(c, model=OllamaProvider('qwen2.5:3b-instruct')),
            telemetry=tel,
        )
        with TestClient(app, base_url='http://127.0.0.1:8000') as client:
            client.headers['origin'] = 'http://127.0.0.1:8000'
            login = client.post('/api/v1/session', json={'bootstrap_secret': SECRET})
            assert login.status_code == 201
            client.headers['x-csrf-token'] = login.json()['csrf_token']

            orig_parse = app.state.coordinator.sales._parse
            orig_tx = app.state.core.db.transaction

            def timed_parse(reply):
                t0 = time.perf_counter()
                try:
                    return orig_parse(reply)
                finally:
                    parse_ms.append((time.perf_counter() - t0) * 1000.0)

            @contextmanager
            def timed_tx():
                t0 = time.perf_counter()
                try:
                    with orig_tx() as conn:
                        yield conn
                finally:
                    tx_ms.append((time.perf_counter() - t0) * 1000.0)

            app.state.coordinator.sales._parse = timed_parse  # type: ignore[method-assign]
            app.state.core.db.transaction = timed_tx  # type: ignore[method-assign]

            cpu0 = time.process_time()
            for idx in range(trials):
                bps = 1000 if idx % 2 == 0 else 2500
                t0 = time.perf_counter()
                resp = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': bps},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                assert resp.status_code == 202
                eid = resp.json()['execution_id']

                approval = None
                while time.perf_counter() - t0 < 180:
                    r_poll0 = time.perf_counter()
                    det = client.get(f'/api/v1/executions/{eid}')
                    api_during_inference_ms.append((time.perf_counter() - r_poll0) * 1000.0)
                    body = det.json()
                    if body.get('pending_approval'):
                        approval = body['pending_approval']
                        break
                    if body['status'] not in ('running', 'recovering', 'waiting_approval'):
                        break
                    time.sleep(0.05)
                assert approval is not None

                time.sleep(0.50)
                dec = client.post(
                    f"/api/v1/approvals/{approval['approval_id']}/decision",
                    json={'decision': 'approve', 'scope_digest': approval['scope_digest']},
                    headers={'idempotency-key': str(uuid4())},
                )
                assert dec.status_code == 202
                while time.perf_counter() - t0 < 180:
                    body = client.get(f'/api/v1/executions/{eid}').json()
                    if body['status'] == 'completed':
                        active_ms.append(float(body['counters']['active_milliseconds']))
                        e2e_wall_ms.append((time.perf_counter() - t0) * 1000.0)
                        break
                    time.sleep(0.02)
                assert body['status'] == 'completed'
            cpu_used = time.process_time() - cpu0

        spans = tel.spans_snapshot()
        inf_ms = [s['duration_ms'] for s in spans if s['name'] == 'model.inference']
        gw_ms = [s['attributes']['verityops.duration_ms'] for s in spans if s['name'] in ('gateway.authorization', 'approval.fresh_authorization') and 'verityops.duration_ms' in s['attributes']]
        rc_ms = [s['attributes']['verityops.duration_ms'] for s in spans if s['name'] == 'receipt.commit' and 'verityops.duration_ms' in s['attributes']]
        wait_recorded_s = [s['attributes']['verityops.wait_duration_seconds'] for s in spans if s['name'] == 'execution.complete' and 'verityops.wait_duration_seconds' in s['attributes']]

    loaded_ps = json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:11434/api/ps', timeout=5).read())
    tel.close()
    return {
        'status': 'EXECUTED',
        'trials': trials,
        'note': 'p95_ms and p99_ms omitted (null) when sample count n < 20 or n < 100',
        'discovered_model': discovered,
        'ollama_ps': loaded_ps,
        'cpu_seconds': round(cpu_used, 4),
        'process_high_water_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        'inference_ms': latency_stats(inf_ms),
        'parse_ms': latency_stats(parse_ms),
        'gateway_eval_ms': latency_stats(gw_ms),
        'receipt_commit_ms': latency_stats(rc_ms),
        'sqlite_tx_ms': latency_stats(tx_ms),
        'api_read_ms': latency_stats(api_during_inference_ms),
        'active_execution_ms': latency_stats(active_ms),
        'wall_with_simulated_0_5s_human_wait_ms': latency_stats(e2e_wall_ms),
        'human_wait_seconds_stats': {'count': len(wait_recorded_s), 'min': round(min(wait_recorded_s), 4), 'max': round(max(wait_recorded_s), 4)},
    }


def _frontend_bundle_metrics() -> dict:
    assets_dir = ROOT / 'frontend' / 'dist' / 'assets'
    if not assets_dir.is_dir():
        return {'present': False}
    files = {}
    total = 0
    for f in sorted(assets_dir.iterdir()):
        if f.is_file():
            sz = f.stat().st_size
            files[f.name] = sz
            total += sz
    return {'present': True, 'total_assets_bytes': total, 'files': files}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker-mode', choices=['off', 'on', 'live'])
    args = parser.parse_args()

    if args.worker_mode == 'off':
        print(json.dumps(_bench_fixture_mode(telemetry_enabled=False, trials_per_mode=25, warmup=3)))
        return
    if args.worker_mode == 'on':
        print(json.dumps(_bench_fixture_mode(telemetry_enabled=True, trials_per_mode=25, warmup=3)))
        return
    if args.worker_mode == 'live':
        print(json.dumps(_bench_live_ollama(trials=4)))
        return

    out_path = Path(
        os.environ.get(
            'CP_A4_OUTPUT',
            str(ROOT.parent / 'artifacts' / 'cp-a1-a4-local-engineering' / 'cp_a4_benchmark_results.json'),
        )
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Run each mode in a clean isolated child Python process for unbiased RSS and warmup parity
    fix_off = json.loads(subprocess.check_output([sys.executable, __file__, '--worker-mode', 'off'], text=True))
    fix_on = json.loads(subprocess.check_output([sys.executable, __file__, '--worker-mode', 'on'], text=True))
    live = json.loads(subprocess.check_output([sys.executable, __file__, '--worker-mode', 'live'], text=True))

    off_med = fix_off['e2e_active_wall_ms']['p50_ms'] or 0.0
    on_med = fix_on['e2e_active_wall_ms']['p50_ms'] or 0.0
    off_wall = fix_off['wall_seconds']
    on_wall = fix_on['wall_seconds']

    report = {
        'checkpoint': 'CP-A4',
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'single_slot_preserved': True,
        'methodology_note': 'Telemetry OFF vs ON executed in separate warmed child processes (warmup=3, n=25) without synthetic human sleep delays.',
        'host': {
            'machine': _sys('hw.model'),
            'cpu': _sys('machdep.cpu.brand_string'),
            'memory_bytes': _sys('hw.memsize'),
            'macos': platform.mac_ver()[0],
            'python': platform.python_version(),
        },
        'fixture_telemetry_off': fix_off,
        'fixture_telemetry_on': fix_on,
        'telemetry_overhead_comparison': {
            'e2e_wall_p50_delta_ms': round(on_med - off_med, 3),
            'wall_25_trials_delta_s': round(on_wall - off_wall, 4),
            'wall_per_trial_delta_ms': round(((on_wall - off_wall) / 25.0) * 1000.0, 3),
            'rss_delta_bytes': fix_on['process_high_water_rss_bytes'] - fix_off['process_high_water_rss_bytes'],
        },
        'live_ollama_baseline': live,
        'frontend_dist_bundle': _frontend_bundle_metrics(),
    }
    out_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'telemetry_overhead': report['telemetry_overhead_comparison'],
        'live_status': live['status'],
        'live_active_p50_ms': live.get('active_execution_ms', {}).get('p50_ms'),
        'output': str(out_path),
    }))


if __name__ == '__main__':
    main()
