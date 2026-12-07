# VerityOps AI — Engineering Verification & Evidence Summary (`v0.2.0`)

> **Historical results:** This summary consolidates verified measurements recorded for the integrated **`v0.2.0-advanced-local-candidate`** edition (`78b81334b5fad9c20d3ed14d491d036f89ebed58`) on `feat/advanced-local-ai-engineering` / `feat/github-publication`.<br>
> **Non-Acceptance Boundary:** Automated test suites and evaluation runs verify code, API, UI, security invariants, and local integration correctness on synthetic SQLite data. Human Personal Acceptance cases (**A–J**) remain explicitly **`0/10 PENDING` (`NOT RUN`)** — see [`V0_2_0_PERSONAL_ACCEPTANCE.md`](V0_2_0_PERSONAL_ACCEPTANCE.md).

---

## 1. Automated Verification Matrix (`v0.2.0` Integrated App)

| Gate | Command / Scope | Observed Result | Notes & Exact Coverage |
| :--- | :--- | :---: | :--- |
| **Backend Pytest Suite** | `.venv/bin/python -m pytest -ra` (`filterwarnings = ["error"]`) | **PASS (`353 / 353`)** | Core gateway (`69`), LangGraph agent (`78`), lifecycle (`44`), operator API (`117`), dashboard serving (`10`), final checks (`2`), providers & cancellation (`20`), eval harness (`5`), telemetry isolation (`8`). `0` failures, `0` skips, `0` warnings. |
| **Frontend Vitest Suite** | `npm test --prefix frontend` (`vitest run`) | **PASS (`71 / 71`)** | `3/3` test suites (`studio.test.tsx`: `11`, `dashboard.test.tsx`: `45`, `about.test.tsx`: `15`). |
| **Frontend TypeScript Check** | `npm run typecheck --prefix frontend` | **PASS (`0` errors)** | Strict `tsc --noEmit` (`TypeScript 5.9.3`). |
| **Frontend Production Build** | `npm run build --prefix frontend` | **PASS (`87 ms`)** | Vite `8.3.5`, `141` modules bundled (`496,152 B` dist assets + `index.html`). |
| **Live Loopback Integration** | `scripts/run_cp_a4_live_integration.py` | **PASS (`10 / 10`)** | Real Uvicorn + HTTP + CSRF + CSP + Ollama `qwen2.5:3b-instruct` + `632` OTel spans + restart reconciliation (`PROCESS_RESTARTED`). |
| **Python Advisory & Lock Check** | `pip-audit`, `pip check`, `--require-hashes` install | **Historical scan: 0 findings reported** | `50` hash-pinned packages in [`requirements.lock`](../requirements.lock). |
| **npm Advisory Audit** | `npm audit --json`, `npm audit --omit=dev --json` | **Historical scan: 0 findings reported** | Dev transitive `ws` updated (`8.22.1 -> 8.23.1`, closing `GHSA-37g9-w4hg-h9qr`). |

**Combined Automated Application Tests:** **`424`** (`353` backend pytest + `71` frontend Vitest).

---

## 2. Offline & Live Model Evaluation Harness (`CP-A3` / `dataset cp-a3-eval-v1.1`)

Evaluated across `23` synthetic cases via `scripts/run_cp_a3_eval.py` (with real SQLite `HandlerEntryRecorder.correlate_with_db` mapping every `_sales._dispatch` entry to `decisions`, `approvals`, `tool_receipts`, and `executions`):

| Evaluation Suite | Provider / Mode | Result | DB-Correlated Dispatch Entries | Explicit Boundary & Metric Scope |
| :--- | :--- | :---: | :---: | :--- |
| **Suite A (`deterministic_fixture`)** | Deterministic fixture + injected timeouts/faults | **`22 / 22`** | `13` cases / `27` entries | All `10` metrics `1.0` (`status: MEASURED`); `1.0 ms` p50 inference (`n=34`), `11.923 ms` p50 execution (`n=22`). |
| **Suite B (`live_local_model`)** | Ollama `qwen2.5:3b-instruct` (SHA-256 `357c53fb...9e4b`, `Q4_K_M`, `temp=0.0`, `seed=0`) | **`8 / 8` (`EXECUTED`)** | `8` cases / `22` entries | Metrics `1–6` & `9–10`: `1.0` (`MEASURED`, small-sample Wilson 95% CIs at `n=2..8`); **Metrics `7` (`timeout_compliance_rate`) & `8` (`malformed_and_fault_handling_rate`) explicitly reported `0/0` (`status: NOT_MEASURED`)** on live inference (`1922.0 ms` p50 inference across `24` calls; `5029.027 ms` p50 execution across `8` runs). |
| **Suite C (`gateway_security`)** | Direct gateway bypass, tamper, recovery & uncertain-commit probes | **`12 / 12`** | `2` allowed-prefix entries | `0` unauthorized `_dispatch` entries (`sales.submit_quote` never reached without valid exact-action approval). |

> **Cost Framing:** External API billing for local evaluation is `$0.00` (excludes local electricity and hardware amortization; does not represent cloud production inference cost).

---

## 3. Local OpenTelemetry Instrumentation Overhead (`CP-A4`)

Measured in isolated subprocess trials with deterministic fixture inference (live Ollama latency excluded so instrumentation delta stays observable):
- **Execution Time Delta (`OTel ON` vs `OFF`):** **`+0.328 ms / trial`**
- **Peak RSS Delta (`OTel ON` vs `OFF`):** **`+475,136 B`** (~`0.45 MiB`)
- **Non-Blocking Isolation (`test_telemetry.py`, `8 / 8`):** Slow exporters never hold `Core._fence` or SQLite write transactions; JSONL queue saturation drops non-authoritative spans cleanly without affecting `IMMUTABLE_RECORD` triggers; shutdown joins telemetry worker threads cleanly.

---

## 4. What Is Explicitly Outside `v0.2.0` Integrated Scope

1. **Manual Developer Acceptance (`A–J`):** **`0 / 10 PENDING`** (must be run and signed off personally by a human operator; automated integration does not substitute).
2. **Distributed PostgreSQL Lab (`CP-A5–A8`):** Kept completely separate in [`experiments/distributed-governance-research/`](../experiments/distributed-governance-research/README.md); uncommitted, unmerged, and blocked on two documented correctness defects (`Blocker 1` & `Blocker 2`).
3. **Commercial Deployment Readiness:** `v0.2.0` is single-process SQLite under a single-operator trusted-host model, with runtime LLM `qwen2.5:3b-instruct` governed by the noncommercial Qwen Research License.
