# Independent Pre-Freeze Correctness Audit (`CP-A5–A8` PG Lab)

> **Overall Experimental Lab Verdict:** **`BLOCKED FOR FREEZE`** — **2 material correctness blockers** identified prior to any freeze/tag/integration.<br>
> **Scope Clarification:** Integrated **VerityOps AI `v0.2.0`** (`78b81334`, SQLite single-process runtime) is **unaffected** by these distributed PG worker findings.

---

## 1. Material Blockers Discovered Before Freeze

### Blocker 1 (`[HIGH]`) — Stale-Worker Lease Wipe & Readiness Bypass in `_reconcile_already_receipted_run`

- **Location (archived lab worktree):** `worker.py:278-311` (invoked at `worker.py:364`).
- **Root Cause:**
  1. Opens a `verityops_app` database transaction directly inside `DistributedWorker` instead of routing through `DistributedGateway`.
  2. Executes `UPDATE executions ... WHERE tenant_id = %s::uuid AND execution_id = %s::uuid AND fence_token = %s` without verifying matched `rowcount` / `RETURNING` when `fence_token` advanced.
  3. Unconditionally executes `UPDATE execution_leases SET lease_owner = NULL, lease_expires_at = NULL WHERE tenant_id = %s::uuid AND execution_id = %s::uuid` **without** `fence_token` or `lease_owner` predicates.
  4. Omits checks on `system_readiness`, `readiness_epoch_bound`, `tenants.status`, `deadline_at`, and `lease_expires_at > CLOCK_TIMESTAMP()`.
- **Consequence:** A paused stale worker holding `fence_token = F` resuming after lease expiry, takeover (`F+1`), or `close_readiness()` matches `0` rows on `executions` yet clears the active lease (`lease_owner = NULL`) belonging to the newer owner and marks `execution_jobs` `'done'`.
- **Why Sequential Tests Missed It:** Existing `test_receipt_first_restart_recovery_and_telemetry_isolation` (`worker` tests) ran sequentially without racing a newer lease owner.

---

### Blocker 2 (`[MEDIUM]`) — `fence_token` Desync & Job Overwrite in `_handle_uncertain_outcome`

- **Location (archived lab worktree):** `gateway.py:1124-1199`.
- **Root Cause:**
  1. Locks `executions` (`1128`) without checking terminal status prior to update.
  2. Executes `UPDATE executions ... WHERE ... AND status NOT IN ('completed', 'blocked', 'failed', 'cancelled')`, leaving `executions.fence_token` unchanged if `0` rows matched (e.g., concurrent `cancel_execution` committed first).
  3. Subsequently executes `UPDATE execution_leases SET fence_token = fence_token + 1`, forces `execution_jobs.status = 'dead'` (`last_error = 'COMMIT_OUTCOME_UNKNOWN'`), mutates `actions`/`approvals`, and appends `commit.outcome_unknown` even when `UPDATE executions` matched zero rows.
- **Required Mitigation:** Gate lease/job/event mutations strictly on `UPDATE executions ... RETURNING execution_id` succeeding.

---

## 2. Secondary Findings & Uncovered Paths Recorded

- **Finding 3 (`[MEDIUM]`):** `_invalidate_approval_locked` (`gateway.py:1746-1802`) omitted Check #8 `_pre_commit_clock_recheck` and re-loaded config inside an `AUDIT_UNAVAILABLE` error branch, risking rollback instead of persisting `INDETERMINATE` (no protected handler entered).
- **Low-Severity (`4` items):**
  1. `create_execution` idempotency guard (`gateway.py:245-249`) lacked explicit completed-response conflict assertion present in `decide_approval`.
  2. `resume_action` early return (`gateway.py:1513-1514`) on non-waiting action state left lease locked.
  3. Worker error / step-budget exits (`worker.py:413-428`) left active lease until TTL expiry reconciler pass.
  4. `claim_next_job` `LIMIT 16` scan cap (`migrations.py:537`) under high job contention + minor trigger/flag cleanups.
- **Test Gaps (`7` documented):** Reject path `decide_approval(decision_choice='reject')`, `IDEMPOTENCY_CONFLICT` digest mismatch, post-approval `APPROVAL_EXPIRED` / `APPROVAL_REUSED` inside `resume_action`, `COMMIT_ACK_LOST` in `resume_action`, sequential vs concurrent invocation of 13 fault injection paths inside `test_all_13_worker_failure_boundaries_preserve_correctness`, sequential test masking Blocker 1, and automatic `pytest.skip()` of `29` PG tests when Docker PG is absent.

---

## 3. Sound Controls Verified in the Same Audit

Despite Blockers 1 & 2 halting release/merge of the worker layer, the audit independently confirmed soundness of:
- Canonical `claim_next_job` lock order (`executions -> execution_leases -> execution_jobs` with `FOR UPDATE OF e SKIP LOCKED`)
- Scope v2 DB-column timestamp validation (`requested_at`, `expires_at`) and Check #8 pre-commit recheck on normal `_PgPermit` dispatch
- Multi-tenant `FORCE ROW LEVEL SECURITY`, composite `(tenant_id, ...)` foreign keys, `DISCARD ALL` pool hygiene, append-only `ERRCODE = '23514'` triggers, and `xid8`/`pg_snapshot_xmin` `audit_anchors` hashing
