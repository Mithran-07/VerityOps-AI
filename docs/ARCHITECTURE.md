# System architecture

Status: Current implementation baseline is `492f2645c6687db59762fd8cd9b21debc6446b99`, including committed CP-S2, CP-S2C and CP-S3 corrections. CP-S4 Phase B updates documentation only; CP-S5 verification has not begun. Checkpoint 2 remains the approved contract/threat baseline, and dated C3–C7 evidence remains historical. Manual acceptance is PENDING; MVP freeze is NOT COMPLETED; public/commercial/enterprise readiness remains NOT READY. Supported operation is a trusted-local, single-process research MVP. See the preserved [C7 report](MVP_VERIFICATION_REPORT.md).

## Decisions

1. Use a modular Python/FastAPI application, one SQLite database, React/TypeScript and native local Ollama. There is one execution worker inside the backend process, not a separately deployed service.
2. Use LangGraph for a small explicit Sales Agent graph. Use only the three registered proposal schemas, never a generic framework tool executor that invokes functions directly.
3. Keep authorization and dispatch independent of model instructions. The trusted gateway is the only application path to protected adapters. No separate gateway microservice is needed under the stated trusted-code threat model.
4. Confine every protected mutation to the same SQLite database as its audit evidence. No external effects or distributed transactions are introduced.
5. Use typed, versioned policy data and deterministic Python evaluation. No policy language engine, LLM judge, risk classifier or agent-authored rules.
6. Keep graph context in RAM; persist structured execution/audit state. Restart interrupts runs instead of replaying them. This avoids treating framework checkpoints as authorization authority or retaining raw conversation histories.

## Framework comparison and recommendation

| Criterion | LangGraph | Deep Agents SDK |
|---|---|---|
| Abstraction | Low-level graph/runtime; explicit deterministic and model-driven steps | Higher-level harness built on LangChain/LangGraph |
| Harness responsibilities | Application must define context, tool routing, state and limits | Bundles context/filesystem facilities, planning and delegation capabilities |
| Fit for one bounded Sales Agent | Small graph makes every proposed call and recovery edge visible | Convenient for complex tasks, but introduces capabilities this MVP excludes |
| Approval | Interrupt support can pause the graph; VerityOps still owns approval validation | Harness approval features do not replace VerityOps policy or gateway |
| Maintenance tradeoff | More explicit wiring, smaller reviewed action surface | Less initial harness assembly, more configuration and exposed-feature review |

The framework facts above are supported by the official [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview), [interrupt documentation](https://docs.langchain.com/oss/python/langgraph/interrupts), and [Deep Agents overview](https://docs.langchain.com/oss/python/deepagents/overview), reviewed 2026-11-02. The fit assessment is a project-specific architectural judgment, not a benchmark or a claim that either framework is intrinsically secure.

**Decision: LangGraph, confirmed by the user.** A graph with prepare-context, model-proposal, gateway-call, bounded-recovery and finish nodes directly fits this task. Deep Agents is not needed for three tools and no delegation/filesystem execution. Do not integrate both frameworks. Resolve and pin actual library versions at the implementation checkpoint; documentation does not promise compatibility with an untested version.

## Harness responsibilities versus the security boundary

| Concept | Harness responsibility | Independent VerityOps control |
|---|---|---|
| Context | Assemble bounded task input, projected synthetic tool results and skill guidance | No context string selects principal, changes policy, or injects executable code |
| Actions | Parse model proposals and present registered tool schemas | Gateway validates exact arguments, derives resource facts, authorizes and dispatches |
| Boundaries | Graph routing, model-turn limits, interrupt/resume behavior | Deterministic deny rules, approval binding, transaction context and private adapter ownership |
| Persistence | In-memory conversation/graph checkpoint while process lives | SQLite execution state, policy snapshots, receipts, approvals and ordered audit events |

An instruction such as “do not exceed 20%” is useful guidance, but only the gateway's numeric rule enforces the limit. A framework interrupt is a scheduling mechanism, not a grant of authority.

## Components and deployment

```mermaid
flowchart TB
    Operator[Local operator] --> UI[React / TypeScript dashboard]
    UI -->|Authenticated loopback HTTP| API[FastAPI operator API]
    subgraph Backend[One trusted backend process]
      API --> Runner[Execution coordinator and LangGraph harness]
      API --> Approvals[Scoped approval controller]
      API --> Views[Read-only monitoring queries]
      Runner -->|Untrusted typed proposals| Gateway[Authorization gateway]
      Recovery[Bounded recovery rule] -->|New proposal| Gateway
      Runner --> Recovery
      Gateway --> Policy[Deterministic policy evaluator]
      Gateway -->|Only on ALLOW| Adapters[Private sales adapters]
      Approvals -->|Notify existing run; never dispatch| Runner
      Registry[Manifest / skill / tool schemas] --> Runner
      Registry --> Gateway
    end
    Runner <-->|Local inference; output untrusted| Ollama[Native Ollama]
    Gateway -->|Decision and audit transaction| DB[(One SQLite database)]
    Adapters -->|Same transaction| DB
    Views --> DB
    Approvals --> DB
```

The diagram's backend box is a trusted-code boundary. The gateway boundary inside it is an application enforcement boundary, not memory/process isolation. Model output is data even though the harness runs inside trusted code.

| Component | Owns | Forbidden responsibilities |
|---|---|---|
| Operator API/session layer | Input validation, local operator identity, origin/CSRF checks, read views | Executing an arbitrary tool request or treating the operator as the agent |
| Execution coordinator | One active slot, server-created run context, lifecycle, cancellation and deadlines | Issuing policy overrides or importing sales adapters |
| LangGraph harness | Local inference, in-memory context, proposal parsing | Direct SQL, operator session access, invoking adapters or generic code tools |
| Registry | Validated immutable manifest, skill metadata and tool schema references | Treating manifest permissions/skill prose as policy |
| Gateway | Identity binding, canonicalization, resource resolution, authorization and dispatch | Delegating any authorization judgment to an LLM |
| Policy evaluator | Pure typed decisions with reason codes and evaluated predicates | Reading prompt instructions, applying ambiguous coercions or first-match allow fallbacks |
| Sales adapters | Parameterized SQLite queries and deterministic quote arithmetic | Network, filesystem, subprocess, callbacks supplied by the agent, or independent commits |
| Event/repository layer | Allowlisted records and transactions; ordered audit projection | Persisting raw model/tool payloads or silently swallowing audit errors |
| Recovery rule | One fixed alternative for a specified denial code | Changing principal, policy, approval status or executing directly |

Private repositories are separated by responsibility: monitoring queries cannot mutate business tables; harness code receives only gateway and event interfaces; sales adapters receive a gateway-owned transaction context. Architectural import checks and adapter-entry tests verify this design. Python privacy alone cannot constrain malicious Python running in the process. Adding arbitrary plugins or code tools would invalidate the threat model and require a newly designed isolation boundary.

## Local operator and runtime boundary

The backend binds only to `127.0.0.1`; Ollama is also local. Serve the built dashboard from the backend origin. Development may use one explicitly configured React dev origin; never wildcard origins or Hosts. Reject unexpected Host and mutation Origin headers; use JSON requests only for mutations.

Use one operator bootstrap secret with at least 32 random bytes supplied through trusted local configuration. Do not put it in URLs, browser storage, prompts or logs. A login exchange creates an in-memory random session with an HttpOnly, SameSite=Strict cookie and a CSRF token required on subsequent mutations. Sessions expire after 8 hours or backend restart. Login requires the exact allowed Origin and JSON content type. Use Secure cookies if HTTPS is later configured; loopback HTTP in this MVP assumes a trusted host. There is no remote-access mode or user-management subsystem. The model never receives bootstrap/session/CSRF credentials.

Health exposes only readiness booleans and a static service name. Business data endpoints require authentication. Read views use application-owned SQL projections and cannot invoke tools. Agent identity comes from the registered run, never an HTTP request claiming to be an agent. There is **no public gateway execution endpoint**.

## Authorization and execution flow

The gateway accepts an internal proposal plus a server-owned run context. Its answer is `ALLOW`, `DENY`, `REQUIRE_APPROVAL` or `INDETERMINATE`. Only `ALLOW` permits a handler. Default-deny rules and hard constraints precede approval handling.

```mermaid
flowchart TD
    P[Agent or recovery proposal] --> V[Validate schema and server-owned identity]
    V -->|Invalid| D[Record DENY; no handler]
    V -->|Valid| R[Persist action request and canonical arguments]
    R -->|Audit unavailable| X[INDETERMINATE; stop; no handler]
    R --> T[Begin SQLite write transaction]
    T --> F[Read current policy and resource facts]
    F --> C[Evaluate hard constraints and declarations]
    C -->|Uncertain| X
    C -->|Forbidden| D
    C -->|Approval needed| A[Persist REQUIRE_APPROVAL and scoped request]
    A --> W[Pause run; show exact action to operator]
    W -->|Reject or expire| S[Stop; no effect]
    W -->|Explicit approval| T
    C -->|Allowed with valid approval if required| E[Insert ALLOW evidence; invoke private adapter]
    E --> K[Commit effect, receipt, audit and approval consumption together]
    K -->|Success| O[Release sanitized result]
    K -->|Failure or uncertain outcome| FERR[Roll back or reconcile receipt; stop]
    E -->|Adapter exception| FERR
```

`DENY`, `REQUIRE_APPROVAL` and recordable `INDETERMINATE` outcomes commit their own evidence without effects. If persistence fails, the failure cannot honestly be claimed to have a durable audit record; the process marks readiness false, stops dispatch and reports a sanitized storage failure. Recovery after restoring storage is an operator restart, not an automated retry.

Detailed sequence:

1. Check live run, expected process epoch, deadline, budgets and server-derived `agent_id`. Normalize using the registered tool schema; reject extra fields, duplicate JSON keys, type coercion, non-integers, unknown tools and oversized input. Identity, authorization flags and approval tokens are not model arguments.
2. Allocate `action_id`, record the request and, for recovery, its parent action. Store only safe typed arguments. Unknown/malformed proposals record metadata/reason codes, not raw payloads. This request record is committed before an adapter can be entered.
3. Begin a short `BEGIN IMMEDIATE` transaction; no model call, UI wait or network operation occurs inside it. Read active policy, current immutable manifest/schema references, run state, approved resource versions and any approval. Policy is loaded at startup, never hot-edited in the MVP; the gateway nevertheless verifies the active version at dispatch.
4. Check the compiled tool allowlist, declared capability, agent-specific policy grant, ownership, resource classification, argument constraints, and cancellation/expiry. Any hard denial wins. Declarations can narrow eligibility but cannot grant it. Absent an established hard denial, missing data or evaluator failure yields `INDETERMINATE`; it is not a soft allow.
5. For a submission lacking approval, persist a scoped approval request and `REQUIRE_APPROVAL`, commit, and pause. The UI shows server-derived action facts. Approval changes only that request's state, never the policy. Resume reads the same stored action and performs fresh evaluation. Changed scope/versions or a newly failing constraint invalidates approval and stops this action.
6. On `ALLOW`, insert the decision and `tool.started` event, then invoke the registered adapter using the same transaction. Enforce business preconditions again through conditional SQL and constraints. Insert the receipt and `tool.completed`, consume the approval if applicable, and commit all together. An audit insert error prevents entry or rolls back the entire effect. A read result is withheld until commit succeeds.
7. Only a committed receipt constitutes success. If the caller loses the response, look up the same `action_id`; do not invoke it again. A terminal action's receipt is immutable. Returning a receipt reference is not a new execution or a disclosure of a cached protected read result; any new protected read is a fresh action.

An action may have an initial `REQUIRE_APPROVAL` decision and a later resume decision. A dispatch decision is never a reusable bearer token. The approval digest is integrity binding, not an authentication credential.

Current coordinator continuation requires a pending volatile graph action, followed by `resume_action` returning `kind=executed`, `effect=ALLOW`, a receipt ID, the expected action ID and `audit_persisted=True`. Under the Core fence, with readiness still true, the coordinator verifies the durable receipt/ALLOW decision, succeeded submission action, consumed approval bound to that decision, submitted quote, matching agent/execution/process epoch, and identical quote references in action arguments and receipt resource references. Missing/unreadable or inconsistent bindings disable readiness. Failed, indeterminate, recorded and uncertain outcomes never resume SalesGraph. The effect-free graph continuation occurs outside the fence and cannot overwrite the gateway outcome through runtime failure handling while unready.

The Sales Agent follows prescribed lead-read → draft → submission ordering with stage-specific proposal guidance. The fixed 10% recovery is constructed by trusted code, not an LLM planner. There is no autonomous tool ordering, open-ended planning or multi-agent orchestration.

## Transaction, replay and cancellation semantics

### Readiness fence and synchronization ownership

Core creates one process-local `threading.RLock` and tracks reentrant ownership per thread. Core/lifecycle mutation entrypoints, AgentRuntime storage operations and operator mutation scopes acquire this fence before readiness admission and before SQLite connection/transaction locks. A readiness snapshot taken outside the fence is advisory only. Helpers accepting an existing transaction (`create_execution(connection=...)`, `cancel_in`, `decide_in`) require that the caller already owns the fence, has an active transaction and is ready; they reject rather than first acquiring the fence after SQLite.

Lock order is **Core fence → SQLite connection / BEGIN IMMEDIATE → commit or rollback → release connection → release fence**. The fence covers the durable request and dispatch transactions, failure reconstruction, and readiness transitions of an admitted gateway call. Reentrancy supports nested trusted helpers, not independent transactions or parallel execution. One backend process owns the database; this lock provides no cross-process coordination and does not replace SQLite atomicity or the process ownership lock.

Trusted empty-dataset initialization and startup reconciliation may write before readiness. Startup sets readiness true only after integrity/configuration checks and reconciliation commit. An already admitted failure/configuration path may persist bounded failure evidence while holding the fence after marking readiness false; it cannot dispatch another tool or admit new work. Confirmed rollback permits reconstruction; unresolved commit outcome does not. `mark_unready` and shutdown serialize through the same fence. Ordinary requests arriving afterward cannot write; expiry and runtime failure/finish paths stop without manufacturing lifecycle changes while unready. Storage restoration requires trusted restart/reconciliation, not resetting readiness from a request.

Inference, network waits, approval waits and framework/graph callbacks occur outside the fence. Coordinator continuation admission briefly acquires it to check readiness and durable bindings, then releases it before calling SalesGraph; subsequent runtime operations recheck readiness. API mutation notification scheduling is bounded and is not synchronous graph execution. Blocking fence/storage work from async API paths is offloaded to worker threads rather than blocking the ASGI event loop.

Business data, decisions, events, approvals and receipts use one SQLite file. SQLite documents atomic transactions; the proposed atomicity depends on keeping every effect in that transaction, correct durability settings and functioning local storage ([SQLite transaction guarantees](https://www.sqlite.org/transactional.html)). It does not cover external services, corrupted storage or hostile administrators.

Use foreign keys, local-disk storage, `synchronous=FULL`, a bounded 2-second busy timeout, and explicit transaction ownership. Default rollback journaling is sufficient for one worker; WAL is not required. Never retry a mutation after an uncertain commit. Determine receipt existence after reconnect; if it cannot be determined, mark the service unhealthy and do not execute. No exactly-once claim is made for arbitrary future tools.

Cancellation and dispatch serialize through the Core readiness fence and the database write lock, in that order. If cancellation commits first, dispatch fails its live-run check. If a tool transaction commits first, cancellation cannot undo that effect; the UI must show it. Cancellation prevents subsequent actions and invalidates unused approvals. No compensation workflow is included.

After a crash, transaction recovery determines which effects committed. Startup reconciliation marks remaining nonterminal runs `interrupted`, pending/requested actions without receipts `interrupted`, and outstanding approvals invalidated, preserving already committed receipts. Reconciliation must commit before readiness becomes true. There is no graph resume or automatic tool replay after restart.

## Minimal recovery and execution states

```mermaid
stateDiagram-v2
    [*] --> running
    running --> waiting_approval: REQUIRE_APPROVAL
    waiting_approval --> running: explicit approval; fresh gateway check
    waiting_approval --> blocked: reject / expiry / scope stale
    running --> recovering: DENY DISCOUNT_LIMIT; recovery unused
    recovering --> running: one new 10 percent proposal; fresh gateway check
    recovering --> blocked: alternative denied / budget exhausted
    running --> blocked: other denial / repeated recoverable denial
    running --> completed: gateway commits matching goal receipt
    running --> failed: runtime / model / audit failure
    running --> cancelled: operator cancellation
    recovering --> cancelled: operator cancellation
    waiting_approval --> cancelled: operator cancellation
    waiting_approval --> failed: infrastructure failure
    recovering --> failed: infrastructure failure
    running --> interrupted: process restart
    recovering --> interrupted: process restart
    waiting_approval --> interrupted: process restart
```

Terminal states never transition back. Starting another task creates a new execution and new approvals. `blocked` means policy/approval or safe-action exhaustion prevented the goal; `failed` means infrastructure/model processing failed; `interrupted` means the live context was lost. Prior committed effects remain visible in all terminal states.

Recovery is a trusted mapping for `sales.create_quote_draft` denied **only** because `discount_bps > 2000`, after all other predicates pass. It copies lead, SKU and quantity and sets `discount_bps=1000`. At most one alternative per execution, counted in the eight-action budget. The gateway resolves facts anew. If another predicate also fails, the decision is not recoverable. The model cannot choose a new identity, edit the policy or reinterpret another denial as recoverable.

A submission approval is a separate authorization wait, not a recovery permission. Only one approval request per action is allowed. Rejection, expiry or staleness ends the run as blocked; a new task is required to try again. Model formatting errors fail the run without an automatic retry loop.

Accept exactly one tool proposal per model turn. Reject a multi-call response as a whole; never dispatch its valid prefix. The gateway sets completed status atomically with a submitted-quote receipt matching this run’s task lead, SKU and quantity; a committed submission for a different goal leaves the run blocked/GOAL_UNFULFILLED. Graph finish verifies the recorded completion rather than creating it. A text-only response cannot complete an active run; absent the required recorded outcome, finish blocks an active run with `GOAL_UNFULFILLED`. The discount may reflect the authorized recovery alternative and is always shown in the submission approval. Persist the pending action ID before an interrupt and reuse it on live resume; do not allocate a second action when the node re-enters. Model-turn/action limits stop as `blocked/BUDGET_EXHAUSTED`; active or wall-clock timeouts stop as `failed/DEADLINE_EXCEEDED`, except an approval's own expiry stops as `blocked/APPROVAL_EXPIRED`. Check deadlines again immediately before dispatch; bound inference waits by the remaining run budget.

## Persistence and resource budgets

Use in-memory graph checkpoints only if needed for a live-process interrupt. Such checkpoints are lost on restart, as the [LangGraph persistence documentation](https://docs.langchain.com/oss/python/langgraph/persistence) states. SQLite, not graph memory, owns approval and execution truth. Resume re-enters the gateway using the stored action ID; node replay must never directly call a tool.

Keep one local model loaded and one inference request active. Begin evaluation with a quantized 3–4B class tool-capable model, a 4096-token context and 768 generated-token cap. These are candidate settings, not proof of fit. Verify the model's license, digest, schema adherence and memory use before selecting it. A single narrowly implemented adapter may use Ollama's chat/tool-call response directly; tool calling returns proposals which the application processes ([Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling)).

Native Ollama is preferred on the Mac. Disable cloud features with the supported local-only configuration, restrict the endpoint to loopback and disable framework cloud tracing. Ollama documents `OLLAMA_NO_CLOUD=1` and increased memory use with concurrent contexts ([Ollama FAQ](https://docs.ollama.com/faq)). Validate actual offline behavior at acceptance. Downloads during initial setup are allowed; normal execution requires no network beyond loopback. No remote GPU inference topology is required; the optional workstation can run the same stack independently after its compatibility is measured.

Per-run budgets are specified in REQUIREMENTS. Cap tool results at 8 KiB and model responses at 32 KiB; reject overflow rather than silently truncating authorization arguments. Do not store chain-of-thought. All graph context is ephemeral synthetic data. Keep audit and fixture datasets small; the demo envelope is 100 leads, 20 SKUs and 1000 executions. Stop accepting new runs if the database exceeds the 250 MiB ceiling or storage is unhealthy; no automatic audit deletion job is added.

## Frontend information architecture

| Section / route | Contents | Controls |
|---|---|---|
| Agents `#/agents` (detail within section) | Agent identity, manifest version/digest, declared tools, skill guidance, effective policy reference; clear “declaration is not permission” label | Start synthetic task form |
| Executions `#/executions` | Status, timing, agent, outcome receipt and partial-effect indicators | Filter and open run |
| Execution detail `#/executions/:id` (optional `?decision=UUID`) | Ordered event timeline, each proposal/decision/outcome, causal recovery links and current approval card | Approve exact action, reject, cancel |
| Policies `#/policies` (version detail within section) | Active/historical rules, hard constraints, approval requirements and version digests | Read only |
| Security Events `#/security-events` | Denials, approval changes, indeterminate outcomes and runtime guard failures; links to decision and execution | Filter by reason, type, run and agent |
| About / Getting Started `#/about` | Authenticated local orientation, goal guidance, workflow explanation and glossary; no automatic execution | Navigate and use ephemeral checklists |

The login view is a small access screen, not another product feature. There are five primary destinations: four operational sections plus About / Getting Started. Agent/policy HTTP detail endpoints do not imply separate frontend detail routes. No separate approvals center, reporting service or dashboard metrics engine is required. Poll the existing API; no WebSocket/SSE infrastructure.

Display “proposed,” “authorized,” and “committed” separately. A committed receipt displays COMMITTED regardless of stale action status. Without a receipt, interrupted displays INTERRUPTED and failed displays FAILED. A green authorization label does not imply business success. The timeline uses server receipt facts; model-provided explanations are not persisted or rendered as evidence. An `agent.output_omitted` event may indicate that unverified text was generated without retaining its content. Display synthetic notes only as escaped, length-bounded text when authorized; never HTML/Markdown execution, remote images or auto-followed links.

An approval card displays the exact agent/run/action, lead ID, SKU, quantity, discount, total, currency, quote/version, policy/version and expiry. The button explicitly says “Approve this simulated submission.” A digest alone is not a reviewable description. Changed/stale cards cannot submit approval successfully.

## Fail-closed behavior

| Failure | Required result |
|---|---|
| Bad/missing policy, registry or schema at startup | Readiness false; no executions accepted |
| Unauthenticated or forged operator request | 401/403; no state-changing action |
| Unknown/invalid proposed tool | Audited denial, zero adapter invocation, block run |
| Missing/ambiguous resource facts | INDETERMINATE; fail run, no dispatch |
| Known resource exists but agent lacks assignment | DENY without exposing foreign resource content |
| Audit/SQLite error or disk full | Roll back uncommitted effects, mark unhealthy and stop; reconcile uncertain commits before asserting an outcome; acknowledge possible audit gap |
| Model unavailable, malformed, over budget or context overflow | Fail run with sanitized reason; no fallback cloud model |
| Approval stale/expired/rejected | Block run; mark approval invalidated/expired/rejected respectively; no automatic approval or retry |
| Commit response uncertain | Resolve receipt after storage recovery; never blindly retry |
| Tool adapter exception | Roll back effect/ALLOW transaction; record sanitized failure separately if storage works |
| Deadline/cancel races with a committed tool | Preserve receipt, stop future actions; do not claim rollback of committed work |

Tool exceptions produce a failure decision record reflecting that evaluation allowed entry but no effect committed, as specified in DATA_MODELS. This preserves the distinction between authorization and outcome without claiming a rolled-back decision was durable.

For confirmed rollback, ordinary non-SQLite adapter exceptions (including RuntimeError) map to TOOL_FAILED; existing CoreError codes are preserved when reconstruction succeeds. SQLite exceptions map conservatively to AUDIT_UNAVAILABLE and disable readiness even if reconstruction commits. Failure-reconstruction insert or commit failure reports `audit_persisted=False` and disables readiness; executed SQL statements alone do not establish persistence. Successful reconstruction reports `audit_persisted=True` only after its transaction commits, without a success receipt or partial tool effect. A possibly committed dispatch returns COMMIT_OUTCOME_UNKNOWN with `audit_persisted=null`, disables readiness and does not reconstruct rollback or replay; trusted startup reconciles receipts before accepting work.

## Scope and consistency cross-check

| Requirement group | Necessary components | Complexity excluded |
|---|---|---|
| FR-01–02 | Harness, Ollama adapter, manifest/skill registry | Deep Agents, multi-agent delegation, plugin loader |
| FR-03–06; SEC-01–04 | Gateway, evaluator, three adapters, operator session and scoped approvals | Separate policy service, broad IAM system, prompt-based authorization |
| FR-07–08; SEC-05–06 | SQLite transactions, typed events, read projections | Event broker, external audit infrastructure, transcript warehouse |
| FR-09; FR-11–12 | Bounded recovery, lifecycle guards, restart reconciliation | General planner, durable job queue, automatic replay |
| FR-10; NFR-06 | Four operational sections, About / Getting Started and polling | Extra analytics product or notification service |

Resolved tensions: “independent gateway” means independent authority, not protection against same-process code compromise; atomic audit guarantees cover only local synthetic effects; durable evidence does not imply durable graph resume; approval is a condition within policy, never an override; static policy visibility does not require policy editing. No component above exists solely for a feature outside the fixed scope. Residual risks and explicitly deferred implementation selections are in the roadmap and threat model.

## Finalized dispatch and failure rules (Checkpoint 2)

The gateway reloads execution identity from its database record and checks the supplied trusted context against it; a caller-supplied agent ID never becomes authority. Missing/unverifiable context yields INDETERMINATE with no handler; a mismatched context cannot acquire another execution. Before action creation, reject invalid context using a sanitized system event if storage is available. No fictitious action, principal or foreign key is invented.

Authorization is evaluated under the dispatch transaction. A known hard failure produces DENY; if no hard failure can be established and facts are missing, return INDETERMINATE. Record all evaluated failures and omitted checks. Recovery is eligible only when every other predicate was evaluated and passed, and DISCOUNT_LIMIT is the sole failure. Ownership failures never reveal another lead's notes. Missing records use FACTS_UNAVAILABLE and omit unresolved input IDs from persistent evidence.

After ALLOW, recheck expiry, deadline and cancellation immediately before handler entry and again before committing a mutation or releasing a protected read. If a deadline expires after handler entry, roll back and record an allowed-entry execution failure; do not retrospectively label it a forbidden entry. The handler-entry invariant applies to the authorization state at entry. Cancellation serializes through the write transaction, as described above.

Audit errors before handler entry are INDETERMINATE/no-entry. Errors after entry are execution failures following ALLOW. Confirmed rollback permits failure-reconstruction evidence; an uncertain commit does not. While commit outcome is unknown, stop all dispatch and readiness, withhold results and preserve the unresolved action. Inspect the original receipt after storage recovery. Receipt present means the atomic effect committed; absence after successful database recovery means it did not. Do not execute either case again. If storage cannot resolve the question, remain unavailable and acknowledge the uncertainty. Never write contradictory rollback evidence while a commit might have succeeded.

A denied action retains `denied` even while its run enters `recovering`. Reserve the one recovery count, child action and causal event in one transaction; no model turn or approval resume increments that count again. Model-turn count increments before each inference call; action count increments once per new proposal, including denied/schema-invalid proposals and recovery, but never on resume or receipt lookup. At the action limit, stop without creating a ninth action. Active time includes processing/inference/transaction waits and excludes approval waiting; total elapsed time includes all waiting. If approval expiry and the run deadline coincide, expiry blocks the waiting run; no dispatch occurs.

## Checkpoint 3 implementation boundary

The next checkpoint builds strict typed contracts, configuration/fixture loading, repositories, SQLite transactions, the evaluator, gateway and protected adapters with temporary-database tests. Python 3.12 is the implementation target; use standard-library SQLite, FastAPI/Pydantic for application schemas and readiness, and Pytest for tests. Resolve compatible exact versions and lock them in the project virtual environment at Checkpoint 3; this document makes no claim about untested dependency compatibility. No new runtime infrastructure or generic policy engine is authorized.

Only the health/readiness HTTP surface is needed in Checkpoint 3. Trusted in-process setup creates deterministic execution records; no unauthenticated execution or approval endpoint is exposed. A valid submission request persists its decision and pending scope and returns REQUIRE_APPROVAL with zero handler entry. There is no approve/resume-to-submit implementation until Checkpoint 4, and the submission adapter remains unreachable even if a test fixture inserts an approved row. Startup must invalidate unfinished work before readiness; minimal reconciliation belongs to the persistence foundation, while lifecycle UI/API and concurrency/crash coverage expand in Checkpoint 4. Model metadata is absent, not fabricated, in core-only executions.

## Checkpoint 7 implementation review

Component-to-requirement mapping remains valid: one backend/worker/SQLite/Ollama, one finite Sales Agent, one independent deterministic authority, three private tools, one recovery rule and four dashboard sections. Registry guidance does not grant permission; approvals remain exact-action intent followed by fresh gateway evaluation. No new service, framework or tool was added.

C7 adds only HTTP-boundary guards for unused Range headers and nonabsolute raw ASGI paths, plus verification code/tests. Range rejection precedes FileResponse parsing to mitigate the pinned Starlette availability advisory. These guards do not change business authorization or the transaction boundary. Exact Host/Origin, CSRF, memory-only browser commands and committed-receipt outcomes were reviewed/tested. Final measurements establish the documented API latency target in the tested configuration; they do not promise production capacity. Known dependency prerequisites, serializer assumptions and measurement limits are in the final report.
