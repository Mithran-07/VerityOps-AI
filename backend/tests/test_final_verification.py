"""C7 storage-contention regression: a real SQLite lock, not a mocked error."""
import time

from verityops import _sales
from verityops.core import Core
from verityops.schemas import Settings


def test_busy_database_fails_closed_then_restart_interrupts_without_replay(tmp_path, monkeypatch):
    settings = Settings(database_path=str(tmp_path / 'busy.sqlite3'))
    core = Core(settings)
    core.initialize()
    core.start()
    context = core.create_execution(dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000))
    entries = []
    original = _sales._dispatch

    def observe(*args):
        entries.append(args[1])
        return original(*args)

    monkeypatch.setattr(_sales, '_dispatch', observe)
    try:
        with core.db.connection() as lock:
            lock.execute('BEGIN IMMEDIATE')
            started = time.monotonic()
            result = core.submit_proposal(context, {'tool_id':'sales.create_quote_draft',
                'arguments':dict(lead_id='lead-001', sku='sku-001', quantity=2, discount_bps=1000)})
            elapsed = time.monotonic() - started
            assert result.kind == 'indeterminate' and result.effect == 'INDETERMINATE'
            assert result.audit_persisted is False
            assert entries == [] and core.ready is False
            # Two bounded 2s attempts: request transaction and best-effort failure audit.
            assert 3.5 <= elapsed < 8
            lock.rollback()
        with core.db.connection() as c:
            assert c.execute('SELECT count(*) FROM quotes').fetchone()[0] == 0
            assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0] == 0
            assert c.execute('SELECT status FROM executions').fetchone()[0] == 'running'
        # Storage recovery alone never enables dispatch or replays the uncertain request.
        assert core.submit_proposal(context, {}).kind == 'indeterminate'
    finally:
        core.close()
    restarted = Core(settings)
    try:
        restarted.start()
        with restarted.db.connection() as c:
            run = c.execute('SELECT * FROM executions').fetchone()
            assert run['status'] == 'interrupted' and run['ended_at']
            assert run['stop_reason'] == 'PROCESS_RESTARTED'
            assert c.execute('SELECT count(*) FROM tool_receipts').fetchone()[0] == 0
            assert c.execute('SELECT count(*) FROM actions').fetchone()[0] == 0
        assert entries == []
    finally:
        restarted.close()


def test_verify_mvp_seed_acquires_mutation_fence_and_populates_fixtures(tmp_path):
    from scripts.verify_mvp import rows, seed

    database = tmp_path / 'verify_mvp_seed.sqlite3'
    seed(database)
    assert rows(database, 'SELECT count(*) AS n FROM leads')[0]['n'] == 100
    assert rows(database, 'SELECT count(*) AS n FROM catalog')[0]['n'] == 20
    assert rows(database, "SELECT count(*) AS n FROM executions WHERE status='cancelled' AND stop_reason='OPERATOR_CANCELLED'")[0]['n'] == 1000
    assert rows(database, 'SELECT count(*) AS n FROM tool_receipts')[0]['n'] == 0
