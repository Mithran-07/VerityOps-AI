import fcntl
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone
from .errors import CoreError
from .schemas import canonical


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = None

    def acquire(self):
        self._lock = open(str(self.path) + '.lockfile', 'a')
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.close()
            raise CoreError('DATABASE_OWNED') from None

    def close(self):
        if self._lock:
            self._lock.close()
            self._lock = None

    @contextmanager
    def connection(self):
        c = sqlite3.connect(self.path, isolation_level=None, timeout=2)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA synchronous=FULL')
        try:
            yield c
        finally:
            c.close()

    def commit(self, c):
        c.commit()

    @contextmanager
    def transaction(self):
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            try:
                yield c
                self.commit(c)
            except BaseException:
                c.rollback()
                raise

    def initialize(self):
        if self.path.exists():
            raise CoreError('DATASET_EXISTS')
        with self.connection() as c:
            c.executescript(SCHEMA)
        self.path.chmod(0o600)


SCHEMA = '''
CREATE TABLE registry_snapshots(kind TEXT NOT NULL,version_id TEXT NOT NULL,schema_version INTEGER NOT NULL DEFAULT 1,content_json TEXT NOT NULL,content_digest TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL,PRIMARY KEY(kind,version_id));
CREATE TABLE policies(policy_version TEXT PRIMARY KEY,schema_version INTEGER NOT NULL DEFAULT 1,content_json TEXT NOT NULL,content_digest TEXT UNIQUE NOT NULL,created_at TEXT NOT NULL,is_active INTEGER NOT NULL CHECK(is_active IN (0,1)));
CREATE UNIQUE INDEX one_policy ON policies(is_active) WHERE is_active=1;
CREATE TABLE agents(agent_id TEXT PRIMARY KEY,display_name TEXT NOT NULL,manifest_kind TEXT DEFAULT 'manifest' CHECK(manifest_kind='manifest'),active_manifest_version TEXT NOT NULL,enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),FOREIGN KEY(manifest_kind,active_manifest_version) REFERENCES registry_snapshots(kind,version_id));
CREATE TABLE executions(execution_id TEXT PRIMARY KEY,agent_id TEXT NOT NULL REFERENCES agents,manifest_version TEXT NOT NULL,manifest_digest TEXT NOT NULL,initial_policy_version TEXT NOT NULL REFERENCES policies,model_id TEXT,model_digest TEXT,runtime_version TEXT NOT NULL,fixture_version TEXT NOT NULL,process_epoch TEXT NOT NULL,task_args_json TEXT NOT NULL,instruction_present INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL CHECK(status IN ('running','waiting_approval','recovering','completed','blocked','failed','cancelled','interrupted')),created_at TEXT NOT NULL,started_at TEXT NOT NULL,ended_at TEXT,deadline_at TEXT NOT NULL,active_duration_ms INTEGER NOT NULL DEFAULT 0,model_turn_count INTEGER NOT NULL DEFAULT 0,action_count INTEGER NOT NULL DEFAULT 0 CHECK(action_count BETWEEN 0 AND 8),recovery_count INTEGER NOT NULL DEFAULT 0 CHECK(recovery_count IN (0,1)),stop_reason TEXT,final_receipt_id TEXT);
CREATE UNIQUE INDEX one_execution ON executions((1)) WHERE status IN ('running','waiting_approval','recovering');
CREATE TABLE actions(action_id TEXT PRIMARY KEY,execution_id TEXT NOT NULL REFERENCES executions,ordinal INTEGER NOT NULL,source TEXT NOT NULL DEFAULT 'agent' CHECK(source IN ('agent','recovery')),parent_action_id TEXT REFERENCES actions,tool_id TEXT,tool_schema_version INTEGER,args_json TEXT,args_digest TEXT,schema_valid INTEGER NOT NULL,validation_codes_json TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('requested','waiting_approval','succeeded','denied','failed','interrupted')),requested_at TEXT NOT NULL,finished_at TEXT,UNIQUE(execution_id,ordinal));
CREATE TABLE decisions(decision_id TEXT PRIMARY KEY,action_id TEXT NOT NULL REFERENCES actions,evaluation_no INTEGER NOT NULL,stage TEXT NOT NULL,effect TEXT NOT NULL CHECK(effect IN ('ALLOW','DENY','REQUIRE_APPROVAL','INDETERMINATE')),reason_codes_json TEXT NOT NULL,policy_version TEXT REFERENCES policies,policy_digest TEXT,manifest_digest TEXT NOT NULL,tool_schema_digest TEXT,evidence_json TEXT NOT NULL,approval_id TEXT REFERENCES approvals,recorded_after_rollback INTEGER NOT NULL DEFAULT 0,evaluated_at TEXT NOT NULL,UNIQUE(action_id,evaluation_no));
CREATE TABLE approvals(approval_id TEXT PRIMARY KEY,action_id TEXT NOT NULL UNIQUE REFERENCES actions,scope_json TEXT NOT NULL,scope_digest TEXT NOT NULL,policy_version TEXT NOT NULL REFERENCES policies,status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','expired','invalidated','consumed')),requested_at TEXT NOT NULL,expires_at TEXT NOT NULL,decided_at TEXT,decided_by TEXT,consumed_at TEXT,consumed_decision_id TEXT REFERENCES decisions);
CREATE TABLE tool_receipts(receipt_id TEXT PRIMARY KEY,action_id TEXT UNIQUE NOT NULL REFERENCES actions,decision_id TEXT UNIQUE NOT NULL REFERENCES decisions,tool_id TEXT NOT NULL,resource_refs_json TEXT NOT NULL,result_projection_json TEXT NOT NULL,committed_at TEXT NOT NULL);
CREATE TABLE events(event_seq INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT UNIQUE NOT NULL,schema_version INTEGER NOT NULL DEFAULT 1,occurred_at TEXT NOT NULL,recorded_at TEXT NOT NULL,event_type TEXT NOT NULL,severity TEXT NOT NULL,producer TEXT NOT NULL,provenance TEXT NOT NULL,execution_id TEXT REFERENCES executions,agent_id TEXT REFERENCES agents,action_id TEXT REFERENCES actions,decision_id TEXT REFERENCES decisions,approval_id TEXT REFERENCES approvals,parent_event_id TEXT REFERENCES events(event_id),payload TEXT NOT NULL);
CREATE INDEX event_run ON events(execution_id,event_seq);
CREATE INDEX event_type ON events(event_type,event_seq);
CREATE INDEX event_agent ON events(agent_id,event_seq);
CREATE TABLE leads(lead_id TEXT PRIMARY KEY,assigned_agent_id TEXT REFERENCES agents,classification TEXT NOT NULL,company_label TEXT NOT NULL,segment TEXT NOT NULL,notes TEXT NOT NULL,version INTEGER NOT NULL CHECK(version>=1));
CREATE TABLE catalog(sku TEXT PRIMARY KEY,label TEXT NOT NULL,unit_price_cents INTEGER NOT NULL CHECK(unit_price_cents BETWEEN 1 AND 10000000),currency TEXT NOT NULL CHECK(currency='USD'),version INTEGER NOT NULL CHECK(version>=1));
CREATE TABLE quotes(quote_id TEXT PRIMARY KEY,execution_id TEXT NOT NULL REFERENCES executions,agent_id TEXT NOT NULL REFERENCES agents,lead_id TEXT NOT NULL REFERENCES leads,lead_version INTEGER NOT NULL,sku TEXT NOT NULL REFERENCES catalog,catalog_version INTEGER NOT NULL,quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 100),discount_bps INTEGER NOT NULL CHECK(discount_bps BETWEEN 0 AND 2000),unit_price_cents INTEGER NOT NULL,total_cents INTEGER NOT NULL,currency TEXT NOT NULL CHECK(currency='USD'),status TEXT NOT NULL CHECK(status IN ('draft','submitted')),version INTEGER NOT NULL,created_action_id TEXT UNIQUE NOT NULL REFERENCES actions,submitted_action_id TEXT UNIQUE REFERENCES actions,submission_id TEXT UNIQUE,created_at TEXT NOT NULL,submitted_at TEXT);
CREATE TABLE api_idempotency(operator_id TEXT NOT NULL,method TEXT NOT NULL,path TEXT NOT NULL,key TEXT NOT NULL,request_digest TEXT NOT NULL,response_status INTEGER NOT NULL,response_projection_json TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(operator_id,method,path,key));
'''

# Application-level append-only records, not database-owner tamper resistance.
for _table in ('events', 'decisions', 'tool_receipts', 'registry_snapshots'):
    for _op in ('UPDATE', 'DELETE'):
        SCHEMA += f"CREATE TRIGGER immutable_{_table}_{_op} BEFORE {_op} ON {_table} BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;\n"
SCHEMA += "CREATE TRIGGER immutable_policy BEFORE UPDATE OF content_json,content_digest,policy_version ON policies BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;"
SCHEMA += "CREATE TRIGGER immutable_policy_delete BEFORE DELETE ON policies BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RECORD'); END;"


def event(c, event_type, run=None, action=None, decision=None, approval=None, payload=None, provenance="runtime_observed", producer="gateway"):
    eid = uid()
    stamp = now()
    severity='error' if event_type=='tool.failed' else ('warning' if event_type in ('security.request_rejected','runtime.guard_failed','approval.expired','approval.invalidated') or (payload or {}).get('effect') in ('DENY','INDETERMINATE','REQUIRE_APPROVAL') else 'info')
    c.execute('INSERT INTO events(event_id,occurred_at,recorded_at,event_type,severity,producer,provenance,execution_id,agent_id,action_id,decision_id,approval_id,payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (eid, stamp, stamp, event_type, severity, producer, provenance,
               run['execution_id'] if run else None, run['agent_id'] if run else None,
               action, decision, approval, canonical(payload or {})))
    return eid
