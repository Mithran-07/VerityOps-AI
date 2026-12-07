"""C7 synthetic acceptance runner; never use a real/demo database.

Run under the documented macOS loopback-only sandbox with Ollama already running.
The explicit scenario decisions below are operator test instructions, not product
auto-approval. Every trial is retained; a failure is never silently retried.
"""
import argparse
import errno
import http.cookiejar
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import resource
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
BASE = 'http://127.0.0.1:8000'
ACTIVE = {'running', 'recovering', 'waiting_approval'}


def command(*args):
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    return {'exit_code': result.returncode, 'stdout': result.stdout.strip(), 'stderr': result.stderr.strip()}


def external_probe():
    with socket.socket() as sock:
        sock.settimeout(1)
        try:
            sock.connect(('1.1.1.1', 443))
        except OSError as exc:
            return {'denied_by_os': exc.errno in (errno.EPERM, errno.EACCES), 'errno': exc.errno}
    return {'denied_by_os': False, 'errno': None}


def serve(database, secret, evidence, ready):
    import uvicorn
    from verityops import core as core_module, lifecycle
    from verityops.agent_coordinator import AgentCoordinator
    from verityops.auth import OperatorSettings
    from verityops.operator_api import create_operator_app
    from verityops.schemas import Settings

    # Independent entry observation occurs before adapter code and before commit.
    # The latest in-transaction decision must permit this exact entry.
    original_execute = core_module.Core._execute
    original_evaluate = core_module.evaluate

    def record(value):
        # macOS ru_maxrss is bytes; this is the backend process high-water RSS,
        # separate from Ollama's model allocation and external sampled totals.
        value['backend_high_water_rss_bytes'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        with open(evidence, 'a', encoding='utf-8') as output:
            output.write(json.dumps(value) + '\n')

    def evaluate(*args, **kwargs):
        start = time.perf_counter()
        result = original_evaluate(*args, **kwargs)
        record({'kind': 'authorization', 'duration_ms': (time.perf_counter()-start)*1000,
                'effect': result.effect})
        return result

    def execute(self, permit, tool, args, run, aid, facts, connection=None):
        connection = connection if connection is not None else permit.connection
        row = connection.execute('SELECT effect FROM decisions WHERE action_id=? ORDER BY evaluation_no DESC LIMIT 1', (aid,)).fetchone()
        record({'kind': 'entry', 'execution_id': run['execution_id'], 'action_id': aid,
                'tool_id': tool, 'entry_effect': row[0] if row else None})
        return original_execute(self, permit, tool, args, run, aid, facts, connection=connection)

    core_module.evaluate = lifecycle.evaluate = evaluate
    core_module.Core._execute = execute
    app = create_operator_app(Settings(database_path=str(database)), OperatorSettings(secret),
                              coordinator_factory=AgentCoordinator, dashboard_dir=ROOT/'frontend/dist')
    ready.send({'backend_pid': os.getpid(), 'external_probe': external_probe()})
    ready.close()
    uvicorn.run(app, host='127.0.0.1', port=8000, workers=1, access_log=False,
                proxy_headers=False, log_level='error')


class Client:
    def __init__(self, secret):
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf = None
        status, body = self.request('/session', {'bootstrap_secret': secret}, key=False)
        assert status == 201, (status, body)
        self.csrf = body['csrf_token']

    def request(self, path, body=None, key=True):
        headers = {'Origin': BASE}
        if body is not None:
            headers['Content-Type'] = 'application/json'
            if self.csrf: headers['X-CSRF-Token'] = self.csrf
            if key: headers['Idempotency-Key'] = str(uuid4())
        req = urllib.request.Request(BASE+'/api/v1'+path,
            data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            response = self.opener.open(req, timeout=10)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            data = response.read()
            return response.code, json.loads(data) if data else None


def seed(database):
    from verityops.core import Core
    from verityops.schemas import Settings
    core = Core(Settings(database_path=str(database)))
    core.initialize(); core.start()
    with core.mutation_scope(), core.db.transaction() as c:
        for i in range(3, 101):
            c.execute('INSERT INTO leads VALUES(?,?,?,?,?,?,1)',
                      (f'lead-{i:03}', 'sales-agent', 'synthetic', f'Synthetic {i}', 'smb', 'Synthetic.'))
        for i in range(3, 21):
            c.execute('INSERT INTO catalog VALUES(?,?,?,?,1)', (f'sku-{i:03}', f'Synthetic {i}', 5000, 'USD'))
    for _ in range(1000):
        ctx = core.create_execution({'lead_id':'lead-001','sku':'sku-001','quantity':2,'discount_bps':1000})
        with core.mutation_scope(), core.db.transaction() as c: core.cancel_in(c, ctx.execution_id)
    core.close()


def rows(database, query, args=()):
    with sqlite3.connect(database, timeout=2) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute(query, args)]


def stats(values):
    values = sorted(values)
    if not values: return {'count': 0}
    import math
    return {'count':len(values), 'min':values[0], 'median':values[len(values)//2],
            'p95':values[max(0, math.ceil(len(values)*.95)-1)], 'max':values[-1]}


def campaign(database, secret, output, backend_pid, metadata, keep_alive):
    client = Client(secret)
    api_samples, stop = [], threading.Event()

    def reads():
        read_client = Client(secret)
        paths = ['/executions?limit=50', '/agents/sales-agent', '/policies', '/security-events?limit=50']
        index = 0
        while not stop.wait(.005):
            # Admission before the request: model call started with no completion.
            events = rows(database, "SELECT event_type FROM events WHERE event_type IN ('model.call_started','model.call_completed','model.call_failed') ORDER BY event_seq DESC LIMIT 1")
            if events and events[0]['event_type'] == 'model.call_started':
                path = paths[index % len(paths)]; index += 1
                start = time.perf_counter(); status, _ = read_client.request(path)
                api_samples.append({'path':path, 'status':status, 'duration_ms':(time.perf_counter()-start)*1000})

    threads = [threading.Thread(target=reads)]
    for thread in threads: thread.start()
    report = {'metadata': metadata, 'protocol': 'C7 five scenarios x three, no replacement retries', 'trials': []}
    scenarios = [('S1-normal',1000,'approve',2,'sku-001'),
                 ('S2-forbidden',2500,'reject',2,'sku-001'),
                 ('S3-recovery',2500,'approve',2,'sku-001'),
                 ('S4-rejection',1000,'reject',2,'sku-001'),
                 ('S5-submission',1000,'approve',1,'sku-002')]
    try:
        for scenario, discount, choice, quantity, sku in scenarios:
            for number in range(1, 4):
                start = time.perf_counter()
                status, run = client.request('/executions', {'agent_id':'sales-agent','task_type':'prepare_and_submit_quote',
                    'parameters':{'lead_id':'lead-001','sku':sku,'quantity':quantity,'requested_discount_bps':discount}})
                trial = {'trial_id':f'{scenario}-{number}', 'expected':
                    'original DISCOUNT_LIMIT DENY, fixed 10% alternative, rejected submission' if scenario=='S2-forbidden' else
                    'original DISCOUNT_LIMIT DENY, fixed 10% alternative, approved committed submission' if scenario=='S3-recovery' else
                    'blocked APPROVAL_REJECTED, no submission' if choice=='reject' else 'completed with consumed exact-action approval and submission receipt',
                    'http_status':status, 'operator_step':choice}
                if status != 202:
                    trial.update(passed=False, error=run, duration_s=time.perf_counter()-start)
                else:
                    eid = run['execution_id']; decided = False
                    while time.perf_counter()-start < 610:
                        _, run = client.request('/executions/'+eid)
                        if run['status'] not in ACTIVE: break
                        approval = run.get('pending_approval')
                        if approval and approval['status']=='pending' and not decided:
                            code, answer = client.request('/approvals/'+approval['approval_id']+'/decision',
                                {'decision':choice, 'scope_digest':approval['scope_digest']})
                            trial['approval_response'] = {'status':code,'body':answer}; decided=True
                        time.sleep(.05)
                    if run['status'] in ACTIVE:
                        client.request('/executions/'+eid+'/cancel', {})
                        _, run = client.request('/executions/'+eid)
                        trial['campaign_timeout'] = True
                    _, actions = client.request('/executions/'+eid+'/actions?limit=100')
                    approval_rows = rows(database, 'SELECT approval_id,status,scope_digest FROM approvals WHERE action_id IN (SELECT action_id FROM actions WHERE execution_id=?)', (eid,))
                    events = rows(database, 'SELECT event_type,payload FROM events WHERE execution_id=? ORDER BY event_seq', (eid,))
                    inference = [json.loads(e['payload'])['duration_ms'] for e in events if e['event_type']=='model.call_completed']
                    decisions = [dict(action_id=a['action_id'], **d) for a in actions['items'] for d in a['decisions']]
                    denied = any(d['effect']=='DENY' and d['reason_codes']==['DISCOUNT_LIMIT'] for d in decisions)
                    submit = [r for r in run['outcomes'] if r['tool_id']=='sales.submit_quote']
                    passed = (run['status']=='completed' and len(submit)==1 and bool(run['final_receipt_id']) and approval_rows[0]['status']=='consumed') if choice=='approve' else (run['status']=='blocked' and run['stop_reason']=='APPROVAL_REJECTED' and not submit and approval_rows[0]['status']=='rejected')
                    if discount>2000: passed = passed and denied and run['counters']['recovery']==1
                    trial.update(execution_id=eid, final_status=run['status'], stop_reason=run['stop_reason'],
                        model_id=run['model_id'], model_digest=run['model_digest'], counters=run['counters'],
                        actions=actions['items'], decisions=decisions, approvals=approval_rows, receipts=run['outcomes'],
                        final_receipt_id=run['final_receipt_id'], inference_ms=inference,
                        duration_s=time.perf_counter()-start, passed=bool(passed))
                    trial['decision_evidence'] = [client.request('/decisions/'+d['decision_id'])[1] for d in decisions]
                report['trials'].append(trial)
                output.write_text(json.dumps(report, indent=2)+'\n')
                print(json.dumps({k:trial.get(k) for k in ('trial_id','final_status','passed','duration_s','stop_reason')}), flush=True)
    finally:
        stop.set()
        for thread in threads: thread.join(timeout=12)
        evidence = [json.loads(line) for line in (database.parent/'observations.jsonl').read_text().splitlines()]
        entries = [e for e in evidence if e['kind']=='entry']
        report['entry_observer'] = {'entries':entries, 'forbidden_entries':sum(e['entry_effect']!='ALLOW' for e in entries)}
        report['authorization_ms'] = stats([e['duration_ms'] for e in evidence if e['kind']=='authorization'])
        report['api_during_inference_ms'] = stats([e['duration_ms'] for e in api_samples])
        report['api_samples'] = api_samples
        report['memory'] = {'backend_high_water_rss_bytes':max((e['backend_high_water_rss_bytes'] for e in evidence), default=0),
            'before':metadata['memory_before'], 'after':{'pressure':command('/usr/bin/memory_pressure'), 'vm_stat':command('/usr/bin/vm_stat'), 'swap':command('/usr/sbin/sysctl','vm.swapusage')}}
        report['loaded_models'] = json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:11434/api/ps').read())
        report['summary'] = {'total':len(report['trials']), 'passed':sum(t['passed'] for t in report['trials'])}
        output.write_text(json.dumps(report, indent=2)+'\n')
    if keep_alive:
        print('Formal campaign recorded; disposable dashboard available on loopback until interrupted.', flush=True)
        while True: time.sleep(1)


def observe(output):
    """Run outside sandbox-exec: macOS restricts ps inside a sandboxed process."""
    samples = []
    try:
        while True:
            result = command('/bin/ps', '-axo', 'pid=,ppid=,rss=,comm=')
            processes = []
            for line in result['stdout'].splitlines():
                parts = line.strip().split(None, 3)
                if len(parts) != 4: continue
                pid, ppid, rss, name = parts
                if '/Ollama.app/' in name or 'python' in name.lower() or name.endswith('/node'):
                    processes.append(dict(pid=int(pid),ppid=int(ppid),rss_bytes=int(rss)*1024,command=name))
            samples.append({'timestamp':time.time(), 'processes':processes})
            output.write_text(json.dumps({'interval_seconds':.2,'samples':samples},indent=2)+'\n')
            time.sleep(.2)
    except KeyboardInterrupt: pass


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--keep-alive', action='store_true')
    parser.add_argument('--observe', action='store_true')
    parser.add_argument('--dashboard-only', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT/'docs/evidence/checkpoint-7-results.json')
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit('Evidence already exists; choose a new --output path. Never replace a trial set.')
    if args.observe:
        observe(args.output); return
    probe = external_probe()
    if not probe['denied_by_os']: raise SystemExit('Run under the documented external-network-denying sandbox.')
    secret = os.environ.get('VERITYOPS_OPERATOR_SECRET') or secrets.token_hex(32)
    # Temporary local handoff for manual browser login, deleted during cleanup.
    secret_file = Path('/private/tmp/verityops-c7-operator-secret')
    fd = os.open(secret_file, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as target: target.write(secret)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    process = None
    try:
        with tempfile.TemporaryDirectory(prefix='verityops-c7-') as directory:
            database = Path(directory)/'synthetic.sqlite3'; seed(database)
            metadata = {'macos':command('/usr/bin/sw_vers'), 'hardware':command('/usr/sbin/sysctl','hw.model','hw.memsize','machdep.cpu.brand_string'),
                'python':platform.python_version(), 'external_probe':probe, 'dataset':{'leads':100,'skus':20,'baseline_cancelled_executions':1000},
                'memory_before':{'pressure':command('/usr/bin/memory_pressure'), 'vm_stat':command('/usr/bin/vm_stat'), 'swap':command('/usr/sbin/sysctl','vm.swapusage')}}
            parent, child = mp.Pipe(duplex=False)
            process = mp.Process(target=serve, args=(database,secret,Path(directory)/'observations.jsonl',child))
            process.start(); metadata.update(parent.recv())
            for _ in range(200):
                try:
                    response = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BASE+'/api/v1/health', timeout=1)
                    if response.status == 200: break
                except (OSError, urllib.error.URLError): time.sleep(.1)
            else: raise RuntimeError('Backend/model readiness unavailable')
            try:
                if args.dashboard_only:
                    print('Disposable post-fix dashboard ready.',flush=True)
                    while True: time.sleep(1)
                else:
                    campaign(database, secret, args.output, process.pid, metadata, args.keep_alive)
            finally:
                os.kill(process.pid, signal.SIGTERM); process.join(timeout=15)
                if process.is_alive(): process.kill(); process.join()
                if args.dashboard_only:
                    evidence_path=database.parent/'observations.jsonl'
                    evidence=[json.loads(line) for line in evidence_path.read_text().splitlines()] if evidence_path.exists() else []
                    args.output.write_text(json.dumps({'metadata':metadata,'observations':evidence,
                        'executions':rows(database,'SELECT execution_id,status,ended_at,stop_reason,model_turn_count,action_count,recovery_count,active_duration_ms FROM executions WHERE model_id IS NOT NULL')},indent=2)+'\n')
    finally:
        if process is not None and process.is_alive():
            os.kill(process.pid, signal.SIGTERM); process.join(timeout=15)
            if process.is_alive(): process.kill(); process.join()
        secret_file.unlink(missing_ok=True)


if __name__ == '__main__': main()
