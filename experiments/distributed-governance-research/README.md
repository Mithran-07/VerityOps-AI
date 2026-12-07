# Distributed Governance & Concurrency Research (`CP-A5–A8` — Experimental Only)

> [!WARNING]
> **ISOLATION NOTICE:** This directory contains **research findings, benchmark summaries, architecture diagrams, and an independent correctness audit** from a separate experimental PostgreSQL 16.15 worktree (`feat/distributed-governance-lab`).<br>
> - **NOT merged or integrated** into VerityOps AI `v0.2.0` (which runs cleanly on SQLite single-process `127.0.0.1:8000`).<br>
> - **NOT packaged, committed as production runtime code, or tagged** — source files and patches remain intentionally excluded from this branch.<br>
> - **BLOCKED before any freeze** due to **two material concurrency blockers** discovered during the independent post-implementation audit (see [`INDEPENDENT_CORRECTNESS_AUDIT.md`](INDEPENDENT_CORRECTNESS_AUDIT.md)).

---

## 1. Why This Research Exists

VerityOps AI `v0.2.0` intentionally enforces a **single-process, single-slot** boundary (`RLock` + `fcntl.flock` + SQLite `BEGIN IMMEDIATE` + in-RAM `InMemorySaver`). The `CP-A5–A8` experimental laboratory investigated what changes when scaling governance across:
- Multiple OS worker processes claiming tasks concurrently (`execution_jobs` queue with PostgreSQL `FOR UPDATE OF e SKIP LOCKED`)
- Multi-tenant database isolation (`FORCE ROW LEVEL SECURITY`, composite `(tenant_id, ...)` foreign keys, least-privilege PG roles `verityops_app`, `verityops_worker`, `verityops_sys`, `verityops_anchor`)
- Monotonic fencing tokens (`fence_token`), lease TTL expiry + Check #8 (`_pre_commit_clock_recheck` before lease clearing and WAL `COMMIT`)
- Tamper-evident `xid8` / `pg_snapshot_xmin` batch audit anchoring (`audit_anchors` SHA-256 chain)

![Distributed PostgreSQL 16.15 Experimental Laboratory Architecture](diagrams/01-distributed-pg-lab.png)

---

## 2. Three-Tier Boundary Between Integrated App & Research

| Tier | Scope | Implementation State | Release Readiness |
| :--- | :--- | :--- | :--- |
| **Integrated App (`v0.2.0`)** | Single-process FastAPI + React 19 UI + SQLite (`13` tables) + Ollama/fixture adapter + OTel + eval harness | Historical local milestone `v0.2.0-advanced-local-candidate` (`78b81334`), **`424` passing automated checks** | Local research MVP; awaiting manual A–J acceptance |
| **Isolated PG Lab (`CP-A5–A8`)** | Standalone experimental `PostgreSQL 16.15` migrations (`20` tables), workers, fault tests & benchmarks | Archived outside this repo branch; **unmerged & untagged** | **`BLOCKED`** (`2` material concurrency blockers + missing HTTP/UI wiring) |
| **Future Cloud Design (`CP-A0` / `CP-A5D`)** | Threat models, Azure ACA / Foundry / KMS / WORM specs | Paper design / architecture specs only | `0` cloud resources provisioned |

---

## 3. Documents in This Research Folder

1. [`BENCHMARK_AND_FAULT_SUMMARY.md`](BENCHMARK_AND_FAULT_SUMMARY.md) — Verified isolated PG 16.15 test counts (`382` pytest when PG container live), `13/13` worker failure-injection boundaries, `6/6` adversarial checks, and Workload A–D latency/throughput measurements (`~30.0` exec/s `8w×100`).
2. [`INDEPENDENT_CORRECTNESS_AUDIT.md`](INDEPENDENT_CORRECTNESS_AUDIT.md) — Candid documentation of **`Blocker 1`** (`_reconcile_already_receipted_run`), **`Blocker 2`** (`_handle_uncertain_outcome`), Finding 3, low-severity findings, and uncovered test paths.
3. Diagrams:
   - [`diagrams/01-distributed-pg-lab.png`](diagrams/01-distributed-pg-lab.png) — Multi-process workers, canonical lock rank & `FORCE RLS` architecture.
   - [`diagrams/02-validation-matrix-concurrency.png`](diagrams/02-validation-matrix-concurrency.png) — Concurrency, `SKIP LOCKED`, Check #8, crash boundary & quarantine validation matrix.
