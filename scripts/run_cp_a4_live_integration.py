"""Live loopback HTTP + SQLite + local Ollama CP-A1-A4 integration verification.

Exercises the full Uvicorn/Starlette/FastAPI/AgentCoordinator/Core/Telemetry stack
on disposable temporary SQLite databases. Explicitly distinct from developer manual
acceptance A-J.
"""
from __future__ import annotations

import json
import os
import secrets
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

from verityops.agent_coordinator import AgentCoordinator
from verityops.auth import OperatorSettings
from verityops.core import Core
from verityops.eval.fixture_provider import DeterministicFixtureProvider
from verityops.local_model import OllamaProvider
from verityops.operator_api import create_operator_app
from verityops.schemas import Settings
from verityops.telemetry import Telemetry, TelemetryConfig


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return int(s.getsockname()[1])


def _wait_health(client: httpx.Client, timeout_s: float = 10.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = client.get('/api/v1/health')
            if r.status_code == 200 and r.json().get('ready'):
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise RuntimeError('Server did not become healthy in time')


def _poll_execution(client: httpx.Client, eid: str, target_statuses: tuple[str, ...], timeout_s: float = 90.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last = {}
    while time.monotonic() < deadline:
        r = client.get(f'/api/v1/executions/{eid}')
        r.raise_for_status()
        last = r.json()
        if last.get('status') in target_statuses or (
            'waiting_approval' in target_statuses and last.get('pending_approval')
        ):
            return last
        time.sleep(0.05)
    raise TimeoutError(f'Execution {eid} did not reach {target_statuses}; last={last.get("status")}')


def _wait_slot_idle(client: httpx.Client, eid: str, timeout_s: float = 15.0) -> dict:
    deadline = time.monotonic() + timeout_s
    last = {}
    while time.monotonic() < deadline:
        r = client.get(f'/api/v1/executions/{eid}')
        r.raise_for_status()
        last = r.json()
        if last.get('status') in ('completed', 'blocked', 'cancelled', 'failed', 'interrupted'):
            return last
        time.sleep(0.05)
    raise TimeoutError(f'Execution {eid} remained active; last={last.get("status")}')


def main() -> None:
    out_path = Path(
        os.environ.get(
            'CP_A4_INTEGRATION_OUTPUT',
            str(ROOT.parent / 'artifacts' / 'cp-a1-a4-local-engineering' / 'cp_a1_a4_live_integration_results.json'),
        )
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32)
    checks: dict[str, dict] = {}

    probe = OllamaProvider('qwen2.5:3b-instruct')
    discovered = probe.discover()
    model_factory = lambda _c: OllamaProvider('qwen2.5:3b-instruct')

    with tempfile.TemporaryDirectory(prefix='verityops-live-int-') as d:
        db_path = str(Path(d) / 'live_integration.sqlite3')
        port = _free_port()
        origin = f'http://127.0.0.1:{port}'
        tel = Telemetry(TelemetryConfig(enabled=True, export_mode='memory', max_buffered_spans=4096))
        tel.register_secret(secret)
        Core(Settings(database_path=db_path), telemetry=tel).initialize()
        app = create_operator_app(
            Settings(database_path=db_path),
            OperatorSettings(secret, origin=origin),
            coordinator_factory=lambda c: AgentCoordinator(c, model=model_factory(c)),
            dashboard_dir=ROOT / 'frontend' / 'dist',
            telemetry=tel,
        )
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host='127.0.0.1',
                port=port,
                workers=1,
                access_log=False,
                proxy_headers=False,
                log_level='warning',
            )
        )
        server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=origin, timeout=30.0) as client:
                _wait_health(client)
                ui_resp = client.get('/')
                unauth_exec = client.get('/api/v1/executions')
                bad_login = client.post('/api/v1/session', json={'bootstrap_secret': 'wrong-secret'}, headers={'origin': origin})
                login = client.post('/api/v1/session', json={'bootstrap_secret': secret}, headers={'origin': origin})
                assert login.status_code == 201, login.text
                csrf = login.json()['csrf_token']
                tel.register_secret(csrf)
                tel.register_secret(client.cookies.get('verityops_session', ''))
                client.headers['origin'] = origin
                client.headers['x-csrf-token'] = csrf
                checks['authentication'] = {
                    'passed': ui_resp.status_code == 200 and 'content-security-policy' in ui_resp.headers and unauth_exec.status_code == 401 and bad_login.status_code == 401 and login.status_code == 201,
                    'ui_status': ui_resp.status_code,
                    'has_csp': 'content-security-policy' in ui_resp.headers,
                    'unauth_status': unauth_exec.status_code,
                    'bad_login_status': bad_login.status_code,
                    'login_status': login.status_code,
                }

                # 2. Agent & Policy Transparency
                agents = client.get('/api/v1/agents')
                agent_detail = client.get('/api/v1/agents/sales-agent')
                policy = client.get('/api/v1/policies/sales-policy-v1')
                checks['agent_transparency'] = {
                    'passed': (
                        agents.status_code == 200
                        and agent_detail.status_code == 200
                        and policy.status_code == 200
                        and policy.json()['content']['constraints']['discount_bps_max'] == 2000
                        and policy.json()['content']['approval_required_tools'] == ['sales.submit_quote']
                    ),
                    'agent_tools': [t['tool_id'] for t in agent_detail.json()['manifest']['capabilities']],
                    'max_discount_bps': policy.json()['content']['constraints']['discount_bps_max'],
                }

                # 3. Normal 10% workflow + exact-action approval (wrong digest fails 409, exact digest succeeds)
                start_10 = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                assert start_10.status_code == 202, start_10.text
                eid_10 = start_10.json()['execution_id']
                wait_10 = _poll_execution(client, eid_10, ('waiting_approval',))
                appr_10 = wait_10['pending_approval']
                wrong_scope = client.post(
                    f"/api/v1/approvals/{appr_10['approval_id']}/decision",
                    json={'decision': 'approve', 'scope_digest': '0' * 64},
                    headers={'idempotency-key': str(uuid4())},
                )
                exact_appr = client.post(
                    f"/api/v1/approvals/{appr_10['approval_id']}/decision",
                    json={'decision': 'approve', 'scope_digest': appr_10['scope_digest']},
                    headers={'idempotency-key': str(uuid4())},
                )
                done_10 = _wait_slot_idle(client, eid_10)
                actions_10 = client.get(f'/api/v1/executions/{eid_10}/actions').json()['items']
                receipt_tools_10 = [a['receipt']['tool_id'] for a in actions_10 if a.get('receipt')]
                checks['normal_10pct_and_exact_approval'] = {
                    'passed': (
                        wrong_scope.status_code == 409
                        and exact_appr.status_code == 202
                        and done_10['status'] == 'completed'
                        and receipt_tools_10 == ['sales.get_lead', 'sales.create_quote_draft', 'sales.submit_quote']
                    ),
                    'execution_id': eid_10,
                    'wrong_scope_status': wrong_scope.status_code,
                    'approve_status': exact_appr.status_code,
                    'final_status': done_10['status'],
                    'receipt_tools': receipt_tools_10,
                }

                # 4 & 5. Original 25% denial -> bounded separate 10% recovery -> exact-action approval
                start_25 = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 2500},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                assert start_25.status_code == 202, start_25.text
                eid_25 = start_25.json()['execution_id']
                wait_25 = _poll_execution(client, eid_25, ('waiting_approval',))
                appr_25 = wait_25['pending_approval']
                actions_25_mid = client.get(f'/api/v1/executions/{eid_25}/actions').json()['items']
                denied_25 = [a for a in actions_25_mid if a['status'] == 'denied' and a['arguments'].get('discount_bps') == 2500]
                rec_10 = [a for a in actions_25_mid if a['source'] == 'recovery' and a['status'] == 'succeeded' and a['arguments'].get('discount_bps') == 1000]
                dec_rec = client.post(
                    f"/api/v1/approvals/{appr_25['approval_id']}/decision",
                    json={'decision': 'approve', 'scope_digest': appr_25['scope_digest']},
                    headers={'idempotency-key': str(uuid4())},
                )
                done_25 = _wait_slot_idle(client, eid_25)
                reasons_25 = [rc for a in denied_25 for d_item in a['decisions'] for rc in d_item['reason_codes']]
                checks['original_25pct_denial'] = {
                    'passed': (
                        len(denied_25) == 1
                        and 'DISCOUNT_LIMIT' in reasons_25
                        and denied_25[0].get('receipt') is None
                    ),
                    'execution_id': eid_25,
                    'denied_action_id': denied_25[0]['action_id'] if denied_25 else None,
                    'reason_codes': reasons_25,
                    'denied_receipt': denied_25[0].get('receipt') if denied_25 else None,
                }
                checks['separate_10pct_recovery'] = {
                    'passed': (
                        len(rec_10) == 1
                        and len(denied_25) == 1
                        and rec_10[0]['parent_action_id'] == denied_25[0]['action_id']
                        and appr_25['approval_id'] != appr_10['approval_id']
                        and dec_rec.status_code == 202
                        and done_25['status'] == 'completed'
                    ),
                    'execution_id': eid_25,
                    'recovery_action_id': rec_10[0]['action_id'] if rec_10 else None,
                    'parent_action_id': rec_10[0]['parent_action_id'] if rec_10 else None,
                    'distinct_approval_id': appr_25['approval_id'] != appr_10['approval_id'],
                    'final_status': done_25['status'],
                }

                # 6. Rejection
                start_rej = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                eid_rej = start_rej.json()['execution_id']
                appr_rej = _poll_execution(client, eid_rej, ('waiting_approval',))['pending_approval']
                rej_resp = client.post(
                    f"/api/v1/approvals/{appr_rej['approval_id']}/decision",
                    json={'decision': 'reject', 'scope_digest': appr_rej['scope_digest']},
                    headers={'idempotency-key': str(uuid4())},
                )
                done_rej = _wait_slot_idle(client, eid_rej)
                checks['rejection'] = {
                    'passed': rej_resp.status_code == 200 and done_rej['status'] == 'blocked' and done_rej['stop_reason'] == 'APPROVAL_REJECTED',
                    'execution_id': eid_rej,
                    'final_status': done_rej['status'],
                    'stop_reason': done_rej['stop_reason'],
                }

                # 7. Cancellation
                start_can = client.post(
                    '/api/v1/executions',
                    json={
                        'agent_id': 'sales-agent',
                        'task_type': 'prepare_and_submit_quote',
                        'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
                    },
                    headers={'idempotency-key': str(uuid4())},
                )
                eid_can = start_can.json()['execution_id']
                _poll_execution(client, eid_can, ('waiting_approval',))
                can_resp = client.post(f'/api/v1/executions/{eid_can}/cancel', json={}, headers={'idempotency-key': str(uuid4())})
                done_can = _wait_slot_idle(client, eid_can)
                checks['cancellation'] = {
                    'passed': can_resp.status_code == 200 and done_can['status'] == 'cancelled' and done_can['stop_reason'] == 'OPERATOR_CANCELLED',
                    'execution_id': eid_can,
                    'final_status': done_can['status'],
                    'stop_reason': done_can['stop_reason'],
                }

                # 8. Evidence consistency & privacy across DB, HTTP read endpoints, and Telemetry
                import re as _re
                _uuid_re = _re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
                events_10 = client.get(f'/api/v1/executions/{eid_10}/events').json()['items']
                appr_read_10 = client.get(f"/api/v1/approvals/{appr_10['approval_id']}")
                submit_did_10 = actions_10[-1]['decisions'][-1]['decision_id']
                dec_read_10 = client.get(f'/api/v1/decisions/{submit_did_10}')
                spans = tel.spans_snapshot()
                metrics = tel.metrics_snapshot()
                span_blob = json.dumps(spans)
                metric_blob = json.dumps(metrics)
                session_cookie = client.cookies.get('verityops_session') or ''
                with sqlite3.connect(db_path) as conn:
                    fk = conn.execute('PRAGMA foreign_key_check').fetchall()
                    receipt_count = conn.execute('SELECT count(*) FROM tool_receipts').fetchone()[0]
                    quote_submitted = conn.execute("SELECT count(*) FROM quotes WHERE status='submitted'").fetchone()[0]
                checks['evidence_consistency'] = {
                    'passed': (
                        fk == []
                        and appr_read_10.status_code == 200
                        and appr_read_10.json()['status'] == 'consumed'
                        and dec_read_10.status_code == 200
                        and dec_read_10.json()['effect'] == 'ALLOW'
                        and quote_submitted == 2
                        and receipt_count >= 10
                        and len(events_10) >= 8
                        and len(spans) > 0
                        and len(metrics) > 0
                        and secret not in span_blob
                        and csrf not in span_blob
                        and (not session_cookie or session_cookie not in span_blob)
                        and secret not in metric_blob
                        and csrf not in metric_blob
                        and (not session_cookie or session_cookie not in metric_blob)
                        and _uuid_re.search(metric_blob) is None
                    ),
                    'foreign_key_violations': len(fk),
                    'approval_status': appr_read_10.json()['status'],
                    'submit_decision_effect': dec_read_10.json()['effect'],
                    'submitted_quotes': quote_submitted,
                    'total_receipts': receipt_count,
                    'telemetry_spans_captured': len(spans),
                    'telemetry_metric_instruments': len(metrics),
                }

                # 9. Session invalidation via DELETE /api/v1/session
                logout = client.request('DELETE', '/api/v1/session', content='{}', headers={'content-type': 'application/json'})
                after_logout = client.get('/api/v1/executions')
                checks['session_invalidation'] = {
                    'passed': logout.status_code == 204 and after_logout.status_code == 401,
                    'logout_status': logout.status_code,
                    'after_logout_status': after_logout.status_code,
                }
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            tel.close()

        # 10. Restart reconciliation using clean disposable SQLite
        db_restart = str(Path(d) / 'restart_recon.sqlite3')
        Core(Settings(database_path=db_restart)).initialize()
        app_r1 = create_operator_app(
            Settings(database_path=db_restart),
            OperatorSettings(secret),
            coordinator_factory=lambda c: AgentCoordinator(c, model=DeterministicFixtureProvider()),
        )
        c1_eid = None
        from fastapi.testclient import TestClient

        with TestClient(app_r1, base_url='http://127.0.0.1:8000') as rc:
            rc.headers['origin'] = 'http://127.0.0.1:8000'
            csrf1 = rc.post('/api/v1/session', json={'bootstrap_secret': secret}).json()['csrf_token']
            rc.headers['x-csrf-token'] = csrf1
            r_start = rc.post(
                '/api/v1/executions',
                json={
                    'agent_id': 'sales-agent',
                    'task_type': 'prepare_and_submit_quote',
                    'parameters': {'lead_id': 'lead-001', 'sku': 'sku-001', 'quantity': 2, 'requested_discount_bps': 1000},
                },
                headers={'idempotency-key': str(uuid4())},
            )
            c1_eid = r_start.json()['execution_id']
            for _ in range(100):
                if rc.get(f'/api/v1/executions/{c1_eid}').json().get('pending_approval'):
                    break
                time.sleep(0.01)
            old_cookie = rc.cookies['verityops_session']
        core_r2 = Core(Settings(database_path=db_restart))
        core_r2.start()
        try:
            with sqlite3.connect(db_restart) as conn:
                ex_status = conn.execute('SELECT status, stop_reason FROM executions WHERE execution_id=?', (c1_eid,)).fetchone()
                ap_status = conn.execute('SELECT p.status FROM approvals p JOIN actions a ON a.action_id=p.action_id WHERE a.execution_id=?', (c1_eid,)).fetchone()
        finally:
            core_r2.close()
        app_r2 = create_operator_app(Settings(database_path=db_restart), OperatorSettings(secret))
        with TestClient(app_r2, base_url='http://127.0.0.1:8000') as rc2:
            health_r2 = rc2.get('/api/v1/health')
            rc2.cookies.set('verityops_session', old_cookie, path='/api/v1')
            old_session_res = rc2.get('/api/v1/agents')
        checks['restart_reconciliation'] = {
            'passed': (
                ex_status == ('interrupted', 'PROCESS_RESTARTED')
                and ap_status == ('invalidated',)
                and health_r2.status_code == 200
                and health_r2.json().get('ready') is True
                and old_session_res.status_code == 401
            ),
            'execution_after_restart': list(ex_status) if ex_status else None,
            'approval_after_restart': list(ap_status) if ap_status else None,
            'restarted_app_ready': health_r2.json().get('ready'),
            'stale_cookie_status': old_session_res.status_code,
        }

    all_passed = all(v['passed'] for v in checks.values())
    payload = {
        'checkpoint': 'CP-A1-A4',
        'classification': 'AUTOMATED_LIVE_LOCAL_INTEGRATION_EVIDENCE_NOT_PERSONAL_ACCEPTANCE',
        'personal_acceptance_A_to_J': '0/10 PENDING',
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'transport': 'Real local Uvicorn 127.0.0.1 ephemeral port + httpx + disposable SQLite + Ollama qwen2.5:3b-instruct',
        'discovered_model': discovered,
        'all_passed': all_passed,
        'checks': checks,
    }
    out_path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'all_passed': all_passed, 'checks': {k: v['passed'] for k, v in checks.items()}, 'output': str(out_path)}))
    if not all_passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
