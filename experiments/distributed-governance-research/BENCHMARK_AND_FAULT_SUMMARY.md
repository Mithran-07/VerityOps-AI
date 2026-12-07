# Benchmark & Fault-Injection Summary (`CP-A5–A8` PG 16.15 Lab)

> **Important Qualification:** All measurements below were executed inside an **isolated disposable local PostgreSQL 16.15 Docker container** using **synthetic workloads and deterministic test fixtures** (except Workload B's 4-run local Ollama baseline). They are **not** production SLAs, **not** multi-node WAN cluster numbers, and **do not** run against the integrated SQLite `v0.2.0` application.

![Concurrency and Failure Engineering Validation Matrix](diagrams/02-validation-matrix-concurrency.png)

---

## 1. Experimental Verification Snapshot (Disposable PG 16.15 Container Live)

| Check / Suite | Observed Outcome | Notes |
| :--- | :---: | :--- |
| **Pytest Suite (`verityops-ai-distributed-lab`)** | **`382 passed in 25.77s`** | `353` preserved SQLite/API/eval/provider/telemetry tests + `14` PG correctness tests + `15` distributed worker tests. *(The `29` PG/worker tests auto-skip via `pytest.skip()` when the disposable PG container is absent.)* |
| **Adversarial & Handler-Entry Verification** | **`6 / 6` positive + `6 / 6` adversarial** | Zero duplicate, denied, or uncorrelated `_sales_pg` handler entries (`handler_entry_verification.json`). |
| **Simulated Crash / Failure Boundaries (`CP-A7`)** | **`13 / 13` boundaries passed** | Verified receipt-first reconciliation, Check #8 pre-commit abort, and lease recovery across 13 failure injection boundaries (`failure_injection_results.json`). |
| **Frontend Regression Inside Lab Worktree** | **`71 / 71` Vitest (`1.32s`)** | `0` TypeScript errors, `109 ms` Vite build (UI remained wired to SQLite, not PG). |

---

## 2. Controlled Workloads (`Workloads A–D`)

| Workload | Configuration | Observed Result | Scope & Honest Caveat |
| :--- | :--- | :--- | :--- |
| **Workload A — Worker Throughput Scaling** | Deterministic fixture jobs across `1w -> 8w × 100` jobs against local PG 16.15 | **`7.647 -> 30.003 exec/s`** | Synthetic no-network fixture inference; single local Docker host + pooled connections; NOT HTTP API throughput. |
| **Workload B — Live Local Inference Under Worker** | `1` worker × `4` executions using local Ollama `qwen2.5:3b-instruct` (`Q4_K_M`) | **`4/4 EXECUTED` (`p50 = 1191.152 ms` inference)** | Small `n=4` local GPU/CPU bound smoke; live LLM latency dominates database time by orders of magnitude. |
| **Workload C — DB-Only Governance Overhead** | `n = 100` isolated PG transaction cycles (`claim -> auth -> commit`) | **`p50 = 7.351 ms`** | Local Unix/loopback Docker PG latency only; excludes network WAN RTT and external SaaS API latency. |
| **Workload D — Contention & Stale Fence Rejection** | Concurrent workers contending over queued jobs & expired fence tokens | **`20 / 20` claimed (`0` dupes) · `20 / 20` `FENCE_STALE` rejected** | Proved `FOR UPDATE OF e SKIP LOCKED` and monotonic `fence_token` enforcement in tested race paths; see [`INDEPENDENT_CORRECTNESS_AUDIT.md`](INDEPENDENT_CORRECTNESS_AUDIT.md) for unexercised recovery defect (`Blocker 1`). |
