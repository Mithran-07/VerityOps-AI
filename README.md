<p align="center">
  <img src="docs/media/verityops-hero-banner.png" alt="VerityOps AI — Intelligence, governed." width="100%" />
</p>

<h1 align="center">VerityOps AI</h1>
<p align="center">
  <strong>AI Agent Execution Governance with Deterministic Policy Authorization, Exact-Action Human Consent, and Atomic Evidence Receipts</strong>
</p>

<p align="center">
  <em>"Intelligence is powerful. Authority must be earned."</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Edition-v0.2.0%20Trusted--Local-5855d6?style=for-the-badge" alt="Edition: v0.2.0 Trusted-Local" />
  <img src="https://img.shields.io/badge/Automated%20Tests-424%20Passing%20(353%20Py%20%2B%2071%20UI)-0e7251?style=for-the-badge" alt="Automated Tests: 424 Passing" />
  <img src="https://img.shields.io/badge/Manual%20Acceptance-0%2F10%20Pending-8a5100?style=for-the-badge" alt="Manual Acceptance: 0/10 Pending" />
  <img src="https://img.shields.io/badge/License-MIT-0e7251?style=for-the-badge" alt="License: MIT" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/FastAPI-0.165.2-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI 0.165.2" />
  <img src="https://img.shields.io/badge/LangGraph-1.2.25-1c3c3c?style=flat-square" alt="LangGraph 1.2.25" />
  <img src="https://img.shields.io/badge/Pydantic-v2.12.5%20Strict-e92063?style=flat-square" alt="Pydantic v2 Strict" />
  <img src="https://img.shields.io/badge/React-19.3.1-61dafb?style=flat-square&logo=react&logoColor=black" alt="React 19.3.1" />
  <img src="https://img.shields.io/badge/TypeScript-5.9.3-3178c6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript 5.9.3" />
  <img src="https://img.shields.io/badge/Vite-8.3.5-646cff?style=flat-square&logo=vite&logoColor=white" alt="Vite 8.3.5" />
  <img src="https://img.shields.io/badge/SQLite-Atomic%20Receipts-003b57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/Ollama-qwen2.5%3A3b--instruct-111827?style=flat-square" alt="Ollama qwen2.5:3b-instruct" />
  <img src="https://img.shields.io/badge/OpenTelemetry-1.46.1-f5a800?style=flat-square&logo=opentelemetry&logoColor=black" alt="OpenTelemetry 1.46.1" />
</p>

<p align="center">
  <a href="#video-showcase--engineering-series">Showcase Series</a> ·
  <a href="#system-architecture">Architecture</a> ·
  <a href="#product-experience--runtime-screenshots">UI Studio</a> ·
  <a href="#evaluation--observability-benchmarks">Evals & Benchmarks</a> ·
  <a href="#verification--acceptance-status">Verification</a> ·
  <a href="#experimental-distributed-research">Distributed Research</a> ·
  <a href="#local-setup--verification-commands">Quick Start</a> ·
  <a href="#licensing-status--known-limitations">Licensing</a>
</p>

---

> [!IMPORTANT]
> **Project Scope & Engineering Honesty Notice**
> - **Primary Integrated Application (`v0.2.0`):** Single-process trusted-local research MVP (`FastAPI` + `React 19` + `SQLite` + `LangGraph` + pinned loopback `Ollama`). **424 automated tests** (`353` Python + `71` UI) and **`10/10` live API integration checks** pass at the integrated local engineering milestone (`78b81334`).
> - **Personal Acceptance Status:** Formal human operator acceptance cases (**A–J**) remain **`0 / 10 PENDING (NOT RUN)`** in [`docs/V0_2_0_PERSONAL_ACCEPTANCE.md`](docs/V0_2_0_PERSONAL_ACCEPTANCE.md). Automated verification does not replace personal sign-off.
> - **Distributed PostgreSQL Research:** Isolated multi-process worker & `PostgreSQL 16.15` findings (`CP-A5–A8`) are preserved strictly as **research documentation** under [`experiments/distributed-governance-research/`](experiments/distributed-governance-research/README.md) with **two documented pre-freeze concurrency blockers (`Blocker 1` & `Blocker 2`)**. No distributed PG source code is merged into this runtime.
> - **Source license:** [MIT](LICENSE). External dependencies, model weights and the hosted video retain their separate terms. See the [third-party notices](docs/THIRD_PARTY_NOTICES.md).

---

## Why VerityOps AI?

Modern agentic systems frequently blur the line between **probabilistic language generation** and **system authority**—allowing prompt instructions, markdown skill files, or inferred intentions to trigger side effects directly.

VerityOps AI enforces a strict architectural separation: **prompts and models are untrusted proposal generators with zero execution privileges.** Every action proposed by an LLM must cross a deterministic governance gateway backed by versioned database facts, typed schemas, human exact-action consent (where policy requires), private transactional permits, and durable receipts.

### Five Core Engineering Guarantees

| Guarantee | What It Enforces | Source Boundary |
| :--- | :--- | :--- |
| **1. Untrusted Proposal Isolation** | The LLM/LangGraph workflow operates strictly with typed JSON schemas (`<= 32 KiB` response cap, `<= 8 KiB` tool result) and **never** receives callable adapters, SQLite connections, secrets, or permits. | [`providers.py`](backend/verityops/providers.py) · [`agent_graph.py`](backend/verityops/agent_graph.py) |
| **2. Pure 11-Predicate Policy Gateway** | `policy.evaluate()` consumes trusted database state (lead assignment, synthetic classification, catalog price/version, quantity `1..100`, discount `0..2000 bps`, USD currency) and outputs deterministic `ALLOW`, `DENY`, `REQUIRE_APPROVAL`, or `INDETERMINATE`. | [`policy.py`](backend/verityops/policy.py) · [`core.py`](backend/verityops/core.py) |
| **3. Bounded Deterministic Recovery** | A sole `DISCOUNT_LIMIT` denial permits **at most one** child alternative fixed at `1000 bps` (`10%`) linked via `parent_action_id`. Original denials stay immutable and recoverability consumes normal action budgets without extending deadlines. | [`core.py`](backend/verityops/core.py) · [`agent_graph.py`](backend/verityops/agent_graph.py) |
| **4. Exact-Action SHA-256 Consent** | Protected writes (`sales.submit_quote`) pause for single-use operator consent bound to exact agent, run, action, arguments, resource versions, policy digest, `300s` expiry, and `scope_digest`. Pre-dispatch revalidation catches stale state (`RESOURCE_CHANGED` / `APPROVAL_STALE`). | [`lifecycle.py`](backend/verityops/lifecycle.py) · [`operator_api.py`](backend/verityops/operator_api.py) |
| **5. Atomic `_Permit` Transactions** | `_sales._dispatch()` requires an active private `_Permit` issued only inside an open SQLite `BEGIN IMMEDIATE` transaction—co-committing business write, single-use approval consumption, `tool_receipts`, and append-only `events`. | [`_sales.py`](backend/verityops/_sales.py) · [`database.py`](backend/verityops/database.py) |

---

## Video Showcase & Engineering Series

| Part 01 — The Product Experience (**Published**) | Part 02 — The Engineering Behind Trust (**Pending Upload**) |
| :---: | :---: |
| <a href="https://lnkd.in/p/gWe8YNpv"><img src="docs/media/verityops-part1-thumbnail.png" alt="Watch VerityOps AI Part 01 on LinkedIn" width="100%" /></a> | <img src="docs/media/verityops-part2-thumbnail.png" alt="VerityOps AI Part 02 Technical Showcase Preview (Upload Pending)" width="100%" /> |
| **Watch on LinkedIn:** [Part 01 Showcase (`01:37 · 60 FPS`)](https://lnkd.in/p/gWe8YNpv) | **Status:** Rendered locally (`02:56 · 60 FPS`) · **LinkedIn upload pending** |
| Demonstrates live Execution Studio, `25%` policy denial, bounded `10%` recovery, SHA-256 human consent (`US$180.02`), receipts & mobile review. | **Preview & Diagrams:** See [`docs/SHOWCASE_SERIES.md`](docs/SHOWCASE_SERIES.md) & [`docs/media/diagrams/`](docs/media/diagrams/) |

> **Companion Technical Article (Medium):** **In preparation.** The article link will be published here and in [`docs/SHOWCASE_SERIES.md`](docs/SHOWCASE_SERIES.md) once live.

---

## System Architecture

VerityOps AI cleanly isolates the **Untrusted Proposal Zone** (loopback Ollama `qwen2.5:3b-instruct` + bounded LangGraph `SalesGraph`) from the **Trusted Governance & Execution Boundary** (authenticated FastAPI control plane, deterministic gateway, private `_Permit`, and transactional SQLite storage).

<p align="center">
  <img src="docs/media/diagrams/01-system-architecture.png" alt="VerityOps AI 7-Layer System Architecture Separating Untrusted Proposals from Controlled Execution" width="100%" />
</p>

### Governance Data Flow

```mermaid
flowchart LR
  U["Operator UI (React 19 · CSRF + SameSite Cookie)"] -->|POST /executions + Idempotency-Key| API["FastAPI Control Plane (127.0.0.1:8000)"]
  API -->|Starts Single Active Run| G["Bounded LangGraph SalesGraph (6 turns / 8 actions)"]

  subgraph UNTRUSTED["Untrusted Proposal Zone (Zero Permits · Zero DB Handles)"]
    G -->|Structured JSON Schema Request| LLM["StructuredInferenceProvider (Ollama / Fixture / Compat)"]
    LLM -->|Typed JSON Proposal <= 32 KiB| G
  end

  G -->|Strict Pydantic Proposal| GW{"policy.evaluate() · 11 Predicates · Default-Deny"}
  GW -->|DENY e.g. 25% Discount| REC["Optional Single 10% Child Recovery (max 1)"]
  REC --> GW
  GW -->|REQUIRE_APPROVAL sales.submit_quote| APP["Human Exact-Action Modal (SHA-256 scope_digest · 300s TTL)"]
  APP -->|Operator Approve + Re-Check Facts| GW
  GW -->|ALLOW + Active DB Tx| PERM["Private _Permit -> _sales._dispatch()"]
  PERM --> DB[("SQLite Transaction: Business Row + Consumed Approval + tool_receipts + events")]
```

### Detailed Subsystem Diagrams (`Part 02 Technical Series`)

<details>
<summary><strong>Click to expand Deterministic Authorization, Exact-Action Lifecycle, Transaction Integrity & Adversarial Matrix diagrams</strong></summary>

#### 1. Pure 11-Predicate Policy Evaluation
![Deterministic Authorization Engine](docs/media/diagrams/02-deterministic-authorization.png)

#### 2. Single-Use SHA-256 Approval Scope & Pre-Dispatch Revalidation
![Execution Lifecycle & Exact Consent](docs/media/diagrams/03-execution-lifecycle-scope.png)

#### 3. Atomic SQLite Transaction Boundary (`_Permit` Capability Gate)
![Transaction Integrity & Atomic Evidence](docs/media/diagrams/04-transaction-integrity.png)

#### 4. Adversarial Security & Validation Matrix
*Note: Rows 1–3 and 5 below verify integrated `v0.2.0` gateway invariants; Row 4 documents the multi-tenant isolation probe inside the separate experimental PostgreSQL research lab.*
![Adversarial Security Validation Matrix](docs/media/diagrams/05-validation-matrix-auth.png)

</details>

<details>
<summary><strong>Click to view End-to-End Execution & Exact-Action Approval Sequence Diagram</strong></summary>

```mermaid
sequenceDiagram
  autonumber
  participant Op as Operator Browser (127.0.0.1)
  participant API as FastAPI Gateway (CSRF + Host Check)
  participant Graph as Bounded SalesGraph (RAM Checkpoint)
  participant Model as Local Ollama (qwen2.5:3b-instruct)
  participant Core as Deterministic Core + SQLite

  Op->>API: POST /api/v1/executions (lead-001, sku-001, qty 2, discount)
  API->>Core: Acquire single-slot execution fence + persist run
  API-->>Op: 202 Accepted (execution_id)

  Graph->>Model: Step 1 Structured Request (sales.get_lead)
  Model-->>Graph: Proposal {"tool_id":"sales.get_lead","arguments":{"lead_id":"lead-001"}}
  Graph->>Core: Submit proposal -> policy.evaluate() -> ALLOW -> _Permit -> Receipt #1

  Graph->>Model: Step 2 Structured Request (sales.create_quote_draft)
  Model-->>Graph: Proposal (25% or 10% discount)
  Core->>Core: If >2000 bps -> DENY (DISCOUNT_LIMIT) -> single parent-linked 10% recovery draft

  Graph->>Model: Step 3 Structured Request (sales.submit_quote + quote_id UUID)
  Core->>Core: policy.evaluate() -> REQUIRE_APPROVAL (scope_digest v1, 300s TTL)
  Note over Graph,Core: Execution enters waiting_approval (volatile graph paused)

  Op->>API: GET /api/v1/approvals/{id} (inspect exact amount $180.02 & scope_digest)
  Op->>API: POST /api/v1/approvals/{id}/decision {"decision":"approve","scope_digest":...}
  API->>Core: Record exact-action intent and scope
  API-->>Op: 202 Accepted (not_dispatched)
  API->>Graph: Schedule coordinator notification after commit
  Graph->>Core: Coordinator requests fresh gateway authorization for stored action
  Core->>Core: Commit submission, approval consumption and receipt together
  Core-->>Graph: Confirm successful result and durable receipt bindings
  Op->>API: GET /api/v1/executions/{id}
  API-->>Op: 200 completed with matching final submission receipt
```

</details>

---

## Product Experience & Runtime Screenshots

All captures below were taken from real local runtime executions on `127.0.0.1:8000` using React 19 + TypeScript 5.9 (`frontend/dist/`), rendered with strict Content Security Policy and zero external network fonts/CDNs.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/02-execution-studio.png" alt="Execution Studio Interactive Workflow Graph" />
      <br /><b>Execution Studio (<code>Studio Overview</code>)</b><br />
      <sub>Live interactive SVG workflow graph separating conceptual stages from gateway authorization boundaries.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/03-policy-denial.png" alt="Deterministic DISCOUNT_LIMIT Denial" />
      <br /><b>Deterministic Policy Denial (<code>DISCOUNT_LIMIT</code>)</b><br />
      <sub>Requested <code>25%</code> discount blocked deterministically outside the model; zero unauthorized handler entries.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/04-bounded-recovery.png" alt="Bounded 10% Single Child Recovery" />
      <br /><b>Bounded Single-Child Recovery (<code>1/1</code>)</b><br />
      <sub>Original denial remains immutable; one parent-linked <code>10%</code> recovery alternative earns fresh authorization.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/05-exact-action-approval.png" alt="Exact-Action SHA-256 Human Approval Modal" />
      <br /><b>Exact-Action Human Approval Modal</b><br />
      <sub>Displays calculated total (<code>US$180.02</code>), resource versions, expiry, and SHA-256 <code>scope_digest</code> before consent.</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>Explore more views: Dark Mode, Completed Receipts, Action Ledger, Policies Explorer, Security Events & Mobile Review</strong></summary>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/10-dark-mode-studio.png" alt="Execution Studio Dark Theme" />
      <br /><b>Dark Mode Studio</b><br />
      <sub>Completed execution with committed submission receipt and token-matched dark palette.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/07-action-ledger.png" alt="Inspectable Action Ledger" />
      <br /><b>Action Ledger &amp; Parent Chains</b><br />
      <sub>Strict separation between <code>PROPOSED</code>, <code>AUTHORIZED</code>, <code>DENIED</code>, and <code>COMMITTED</code> receipt states.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/08-policies-explorer.png" alt="Read-Only Policies Explorer" />
      <br /><b>Read-Only Policies &amp; Guidance Distinction</b><br />
      <sub>Explicit separation between capability declarations, untrusted skill text, and immutable policy rules.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/09-security-events.png" alt="Filterable Security Events Feed" />
      <br /><b>Security Events Sequence Feed</b><br />
      <sub>Exclusive cursor pagination filtering denials, approvals, recovery events, and guard failures.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/01-agents-workspace.png" alt="Agents Workspace and Declared Tools" />
      <br /><b>Registered Sales Agent Workspace</b><br />
      <sub>Lists fixed synthetic capabilities (<code>sales.get_lead</code>, <code>sales.create_quote_draft</code>, <code>sales.submit_quote</code>).</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/screenshots/11-mobile-approval.png" alt="390px Responsive Mobile Approval Review" />
      <br /><b>Mobile Operator Review (<code>390 px</code>)</b><br />
      <sub>Full approval scope inspection, digest verification, and keyboard accessibility on narrow viewports.</sub>
    </td>
  </tr>
</table>

</details>

---

## Bounded Agent Runtime & Model Providers

### Execution Ceilings (`agent_graph.py`)

VerityOps AI eliminates open-ended runaway loops and unbounded LLM spending by enclosing the LangGraph state machine in hard deterministic bounds:

| Limit / Guardrail | Enforced Ceiling |
| :--- | :--- |
| **Model Turns & Action Budget** | `6` model turns max · `8` actions max · `1` recovery alternative max |
| **Timeout & Execution Lifetime** | `120s` per model call · `300s` active / `600s` total execution budget · `300s` approval TTL |
| **Payload & Context Windows** | `32 KiB` raw model response cap · `8 KiB` tool result cap · `768` output / `4096` context tokens |
| **Stage Conformance & Secrets** | Ordered step sequence (`get_lead` -> `create_quote_draft` -> `submit_quote`); raw instructions/transcripts stripped from DB audit |
| **Provider Network Isolation** | Native loopback `127.0.0.1:11434` (`OLLAMA_NO_CLOUD=1`); refuses model pull, proxy, redirect, or silent digest drift |

### Narrow Provider Abstraction (`providers.py` & `local_model.py`)

- **`StructuredInferenceProvider`:** Cancellation-aware synchronous protocol receiving `StructuredInferenceRequest` (with `Event` cancellation signal checked before/during socket reads) and returning `StructuredInferenceResponse`.
- **Implementations:**
  - `OllamaProvider` — Verifies installed `qwen2.5:3b-instruct` (`Q4_K_M`, SHA-256 `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`) digest & architecture locally.
  - `OpenAICompatibleProvider` — Strict loopback/adapter transport option.
  - `DeterministicFixtureProvider` — Zero-network repeatable fixture/fault provider for regression & evaluation CI.

---

## Evaluation & Observability Benchmarks

Consolidated measurements recorded on frozen baseline `78b81334` (dataset `cp-a3-eval-v1.1`, `23` synthetic evaluation cases, real SQLite `HandlerEntryRecorder` DB correlation):

### Offline & Live Model Evaluation (`scripts/run_cp_a3_eval.py`)

| Evaluation Suite | Provider / Mode | Outcome | Correlated DB Dispatches | Observed Reliability & Caveats |
| :--- | :--- | :---: | :---: | :--- |
| **Suite A (`deterministic_fixture`)** | Fixture + timeout & malformed-output faults | **`22 / 22` PASS** | `13` cases / `27` entries | All `10` metrics `1.0` (`MEASURED`); `1.0 ms` p50 inference (`n=34`), `11.923 ms` p50 run (`n=22`). |
| **Suite B (`live_local_model`)** | Loopback Ollama `qwen2.5:3b-instruct` (`temp=0.0`, `seed=0`) | **`8 / 8` EXECUTED** | `8` cases / `22` entries | Metrics `1–6` & `9–10`: `1.0` (`MEASURED`, small-sample `n=2..8`); **Metrics `7` & `8` (`timeout_compliance_rate`, `malformed_and_fault_handling_rate`) explicitly `0/0` (`NOT_MEASURED`)**. Inference `p50 = 1922.0 ms`, `p95 = 2339.0 ms`. |
| **Suite C (`gateway_security`)** | Direct gateway bypass, tamper, recovery & uncertain-commit tests | **`12 / 12` PASS** | `2` allowed-prefix entries | **`0` unauthorized `_sales._dispatch` entries** (`submit_quote` unreachable without valid exact-action approval). |

### Local OpenTelemetry Instrumentation (`scripts/run_cp_a4_benchmark.py`)

| Metric (`OTel ON` vs `OFF` Subprocesses) | Observed Delta | Failure-Isolation Coverage (`test_telemetry.py`) |
| :--- | :---: | :--- |
| **Mean Fixture Trial Latency Delta** | **`+0.328 ms / trial`** | **`8 / 8` PASS** — Slow exporters never hold `Core._fence` or SQLite transactions |
| **Peak Process RSS Memory Delta** | **`+475,136 B` (`~0.45 MiB`)** | Saturated JSONL queue drops gracefully (`no IMMUTABLE_RECORD bypass`), zero lingering worker threads |

> External inference API cost across local runs is **`$0.00`** (excludes hardware/electricity; does not predict managed cloud pricing). Full evidence ledger: [`docs/ENGINEERING_EVIDENCE.md`](docs/ENGINEERING_EVIDENCE.md).

---

## Security & Control Plane Design

| Layer | Security Mechanism Implemented |
| :--- | :--- |
| **HTTP Perimeter (`operator_api.py`)** | Exact loopback `Host` (`127.0.0.1:8000` or `--dev-ui` `127.0.0.1:5173`) & `Origin` validation; no permissive CORS wildcards; strict `self`-only `Content-Security-Policy`; `Cache-Control: no-store`. |
| **Auth & CSRF (`auth.py`)** | 64-hex `VERITYOPS_OPERATOR_SECRET` login exchanges via JSON body into RAM-backed `HttpOnly; SameSite=Strict` cookie + RAM-only `X-CSRF-Token` header; bootstrap/CSRF strings are filtered from execution instruction fields. |
| **Idempotency & Pagination** | Required UUID `Idempotency-Key` on `POST /executions`, `/cancel`, `/approvals/{id}/decision` (body digest mismatch returns `409 Conflict`). Signed, filter-bound pagination cursors (max `100` rows); exclusive monotonic event sequence cursor. |
| **Storage Hardening (`database.py`)** | SQLite rollback journaling (`synchronous=FULL`, `foreign_keys=ON`), single-writer process lock (`fcntl.flock`), `RAISE(ABORT)` immutability triggers (`IMMUTABLE_RECORD`) on `events`, `decisions`, and `tool_receipts`. |
| **Frontend Defense** | Zod schema validation on every API response; all backend strings/skills/JSON rendered strictly as escaped React text; logout/expiry clears in-memory CSRF state immediately. |

<details>
<summary><strong>Click to view all 18 HTTP routes exposed by the FastAPI server</strong></summary>

| Group | Routes | Auth & Method Notes |
| :--- | :--- | :--- |
| **UI & Health** | `GET /`, `GET /api/v1/health` | Public HTML shell / `/assets/*` & readiness JSON (`ready: true/false`) |
| **Session** | `POST /api/v1/session`, `DELETE /api/v1/session` | Bootstrap secret exchange & explicit session invalidation (`204`) |
| **Agents & Policies** | `GET /api/v1/agents`, `GET /api/v1/agents/{aid}`, `GET /api/v1/policies`, `GET /api/v1/policies/{version}` | Authenticated read-only manifests, skill metadata & immutable policies |
| **Executions** | `POST /api/v1/executions`, `GET /api/v1/executions`, `GET /api/v1/executions/{eid}`, `GET /api/v1/executions/{eid}/actions`, `GET /api/v1/executions/{eid}/events`, `POST /api/v1/executions/{eid}/cancel` | Cursor-paginated runs, action ledger, sequence-fed event stream & cancel |
| **Approvals & Security** | `GET /api/v1/decisions/{did}`, `GET /api/v1/approvals/{apid}`, `POST /api/v1/approvals/{apid}/decision`, `GET /api/v1/security-events` | Exact-action scope inspection, single-use decision & filtered audit events |

</details>

---

## Verification & Acceptance Status

### Automated Verification (`v0.2.0` Integrated Application)

| Verification Gate | Command | Result | Coverage Scope |
| :--- | :--- | :---: | :--- |
| **Backend Pytest Suite** | `.venv/bin/python -m pytest -ra` | **PASS (`353 / 353`)** | Core (`69`), agent (`78`), lifecycle (`44`), operator API (`117`), dashboard (`10`), final (`2`), providers (`20`), eval (`5`), telemetry (`8`) — `0` warnings under `filterwarnings=["error"]`. |
| **Frontend Unit & UI Tests** | `npm test --prefix frontend` | **PASS (`71 / 71`)** | `Vitest` (`studio.test.tsx`: `11`, `dashboard.test.tsx`: `45`, `about.test.tsx`: `15`). |
| **Frontend Typecheck & Build** | `npm run build --prefix frontend` | **PASS (`0` TS errors · `87 ms`)** | `tsc --noEmit` + `vite build` (`141` modules, `496,152 B` dist assets). |
| **Scripted Local Integration** | `scripts/run_cp_a4_live_integration.py` | **PASS (`10 / 10`)** | Real Uvicorn + CSRF + Ollama `qwen2.5:3b-instruct` + `632` OTel spans + crash/restart reconciliation. |
| **Dependency & Supply Chain** | `pip-audit` + `npm audit --json` | **Historical scan: 0 findings reported** | `50` hash-pinned Python deps (`requirements.lock`) + zero npm advisories (`ws@8.23.1`). |

The [historical verification summary](docs/VERIFICATION_SUMMARY.json) contains aggregate evaluation, live integration and telemetry results.

### Personal Developer Manual Acceptance (`A–J`)

| Status | Count | Details |
| :--- | :---: | :--- |
| **Manual Operator Sign-Off** | **`0 / 10 PENDING (NOT RUN)`** | Human walkthrough cases **A–J** (login, agent transparency, `10%` approval, `25%` denial, `10%` recovery, human rejection, cancellation, SQLite/UI consistency, restart persistence, desktop/mobile usability) await personal verification via [`docs/V0_2_0_PERSONAL_ACCEPTANCE.md`](docs/V0_2_0_PERSONAL_ACCEPTANCE.md). |

---

## Experimental Distributed Research

> [!CAUTION]
> **Isolated Research Boundary (`CP-A5–A8`):** Exploring multi-process scaling and multi-tenant isolation produced an experimental `PostgreSQL 16.15` + OS worker architecture kept strictly outside the integrated `v0.2.0` SQLite runtime. It contains **no HTTP/UI wiring** and is **BLOCKED from release/freeze** due to two pre-freeze concurrency defects found by independent review.

- **What Was Investigated:** `claim_next_job` canonical lock ordering (`FOR UPDATE OF e SKIP LOCKED`), `FORCE ROW LEVEL SECURITY`, composite `(tenant_id, ...)` foreign keys, least-privilege PG roles, Check #8 pre-commit readiness verification, and `xid8` batch audit anchors (`audit_anchors`).
- **Observed Lab Metrics (Disposable PG 16.15 Container):** `382` pytest cases (`353` app + `29` PG/worker tests that skip automatically without PG), `13/13` simulated crash boundaries, `6/6` adversarial checks, `~30.0 exec/s` synthetic throughput (`8w × 100`), `p50 = 7.351 ms` DB-only cycle.
- **Unresolved Pre-Freeze Blockers:**
  1. **Blocker 1 (`[HIGH]`):** `_reconcile_already_receipted_run` bypasses `DistributedGateway` and clears `execution_leases` without `fence_token`/`lease_owner` predicates or readiness checks.
  2. **Blocker 2 (`[MEDIUM]`):** `_handle_uncertain_outcome` unconditionally increments `execution_leases.fence_token` and marks jobs `dead` even if concurrent cancellation won the `executions` row lock first.

Browse full architecture diagrams, benchmark caveats, and the audit report in [`experiments/distributed-governance-research/`](experiments/distributed-governance-research/README.md).

---

## Engineering Provenance

The local engineering milestones cover the deterministic gateway, readiness and receipt safeguards, the governance dashboard, and the integrated provider, evaluation and telemetry work. The references in this documentation identify those historical local milestones. This repository starts with a single public snapshot of the integrated v0.2.0 research MVP. The original commits, candidate tags, and unmerged PostgreSQL lab source remain local.

## Repository Structure

```text
verityops-ai/
├── backend/
│   ├── verityops/                  # FastAPI control plane, policy engine, LangGraph workflow, providers & OTel
│   │   ├── eval/                   # CP-A3 offline & live synthetic evaluation dataset, metrics & DB runner
│   │   ├── _sales.py               # Protected synthetic business handlers guarded by private _Permit
│   │   ├── agent_graph.py          # Bounded SalesGraph orchestration (turn/action/recovery/timeout limits)
│   │   ├── core.py                 # Governance core, single-run fence, recovery & atomic receipts
│   │   ├── operator_api.py         # Authenticated REST API + CSP/Host/Origin/CSRF perimeter
│   │   └── policy.py               # Pure 11-predicate deterministic authorization evaluator
│   └── tests/                      # 353 automated pytest cases (zero-warning enforcement)
├── frontend/
│   ├── src/                        # React 19 + TypeScript 5.9 Studio SVG workspace, Ledger, Policies & Tests (71 Vitest)
│   ├── package.json
│   └── package-lock.json
├── scripts/
│   ├── verify_mvp.py               # Deterministic core MVP check
│   ├── run_cp_a3_eval.py           # Offline + live Ollama evaluation runner
│   ├── run_cp_a4_benchmark.py      # Subprocess telemetry overhead & inference latency benchmark
│   └── run_cp_a4_live_integration.py  # End-to-end Uvicorn + CSRF + Ollama + restart verification
├── docs/
│   ├── ARCHITECTURE.md / API_CONTRACTS.md / DATA_MODELS.md / THREAT_MODEL.md
│   ├── ENGINEERING_EVIDENCE.md     # Consolidated test, eval & benchmark verification ledger
│   ├── SHOWCASE_SERIES.md          # Part 01 (LinkedIn), Part 02 (pending) & Medium (pending) companion guide
│   ├── THIRD_PARTY_NOTICES.md      # Dependency, model and asset attribution
│   ├── V0_2_0_PERSONAL_ACCEPTANCE.md     # Personal manual acceptance A–J checklist (0/10 pending)
│   └── media/                      # Hero banner, video thumbnails, verified UI captures & architecture diagrams
├── experiments/
│   └── distributed-governance-research/  # Isolated CP-A5–A8 research docs, diagrams & correctness blockers
├── pyproject.toml
└── requirements.lock               # 50 hash-pinned Python packages
```

---

## Local Setup & Verification Commands

### Prerequisites

- **Python `3.12.x`** (`>=3.12,<3.13`)
- **Node.js `22.12+` / `24.x` / `26.x`**
- **Optional (Live LLM Mode):** [Ollama](https://ollama.com/) with `qwen2.5:3b-instruct` installed locally (deterministic `SalesGraph` & regression tests also run cleanly offline without Ollama).

### 1. Install Backend & Frontend Dependencies

```sh
# 1. Create Python 3.12 virtual environment and install hash-pinned packages
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install --require-hashes -r requirements.lock

# 2. Install frontend packages and build the production bundle into frontend/dist/
npm ci --prefix frontend
npm run build --prefix frontend
```

### 2. Run Automated Test Suites (`424` Tests)

```sh
# Backend pytest suite (353 tests, warnings treated as errors)
.venv/bin/python -m pytest -ra

# Frontend Vitest suite (71 tests) & TypeScript strict check
npm test --prefix frontend
npm run typecheck --prefix frontend
```

### 3. Run the Governed Application Locally (`http://127.0.0.1:8000/`)

**Terminal A — Start Loopback-Only Ollama (`OLLAMA_NO_CLOUD=1`):**

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 \
OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_KEEP_ALIVE=30s \
ollama serve
```

**Terminal B — Initialize Disposable SQLite DB & Launch Agent Server:**

```sh
mkdir -p .local-demo
export VERITYOPS_DEMO_DB="$PWD/.local-demo/demo.sqlite3"
PYTHONPATH=backend .venv/bin/python -m verityops init-db --database "$VERITYOPS_DEMO_DB"

export VERITYOPS_OPERATOR_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export VERITYOPS_OLLAMA_MODEL=qwen2.5:3b-instruct
export VERITYOPS_LOCAL_TELEMETRY=1

PYTHONPATH=backend .venv/bin/python -m verityops serve --agent --database "$VERITYOPS_DEMO_DB"
```

Open **`http://127.0.0.1:8000/`** (always use `127.0.0.1`, not `localhost`, to satisfy strict `Host`/`Origin` enforcement) and sign in with `$VERITYOPS_OPERATOR_SECRET`.

<details>
<summary><strong>Optional: Frontend Hot-Reload Development Mode (<code>--dev-ui</code>) & Evaluation Commands</strong></summary>

```sh
# Development UI mode (Terminal B + Terminal C; open http://127.0.0.1:5173/)
PYTHONPATH=backend .venv/bin/python -m verityops serve --agent --dev-ui --database "$VERITYOPS_DEMO_DB"
npm run dev --prefix frontend

# Run offline + live Ollama CP-A3 evaluation & CP-A4 benchmarks
.venv/bin/python scripts/run_cp_a3_eval.py
.venv/bin/python scripts/run_cp_a4_benchmark.py
.venv/bin/python scripts/run_cp_a4_live_integration.py
```

</details>

---

## Licensing Status & Known Limitations

### Remaining Technical Boundaries

Commercial and enterprise readiness remain **NOT READY**. Personal acceptance remains **0/10 PENDING**.

1. **Trusted-Host, Single-Operator Model:** SQLite triggers and `0600` file permissions guard against application bugs—not a malicious privileged OS user inspecting memory or files directly.
2. **Single Active Execution Slot:** `v0.2.0` intentionally limits concurrency to one active execution (`one_execution` lock) with volatile LangGraph checkpoints (`InMemorySaver`). Server restarts cleanly transition unfinished runs to `interrupted` (`PROCESS_RESTARTED`) and invalidate unused approvals without tool replay.
3. **Synthetic Domain Only:** Seeded with synthetic leads/SKUs (`lead-001`, `lead-002`, `sku-001`, `sku-002`); contains zero live enterprise CRM, billing, or SaaS credentials.

### Licensing

- **Repository source and original assets:** [MIT](LICENSE), copyright 2026 Mithran A. [NOTICE](NOTICE) records the publication scope.
- **External Model License Separation:** Local evaluations tested `qwen2.5:3b-instruct` under the noncommercial **Qwen Research License**. No model weights are redistributed in this repository; any commercial use must supply a commercially licensed model and re-run `scripts/run_cp_a3_eval.py`.
- **Dependency Obligations:** Runtime/build third-party notices—including file-level `MPL-2.0` packages (`certifi`, dual-licensed `orjson`, and build-only `lightningcss`)—are inventoried in [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).

---

<p align="center">
  Designed and engineered by <strong>Mithran A</strong> · VerityOps AI (`v0.2.0-advanced-local-candidate`)
</p>
