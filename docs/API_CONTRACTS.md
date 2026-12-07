# API contracts

Status: Current implementation baseline is `492f2645c6687db59762fd8cd9b21debc6446b99`, including committed CP-S2, CP-S2C and CP-S3 corrections. CP-S4 Phase B updates documentation only; CP-S5 verification has not begun. Checkpoint 2 remains the approved contract/threat baseline, and dated C3–C7 evidence remains historical. Manual acceptance is PENDING; MVP freeze is NOT COMPLETED; public/commercial/enterprise readiness remains NOT READY. Supported operation is a trusted-local, single-process research MVP. See the preserved [C7 report](MVP_VERIFICATION_REPORT.md).

## Common transport rules

All business API endpoints require the local operator session. `/health` and session creation are the only unauthenticated API endpoints; configured dashboard GET shell/assets are public as clarified below. No agent credential or public tool-execution route is exposed. Local HTTP assumes a trusted host; this is not a public deployment contract.

Mutations require exact allowed Origin and Host, `Content-Type: application/json`, and `X-CSRF-Token` except session creation. GET has no side effects that dispatch tools. Session cookies are HttpOnly and SameSite=Strict; no wildcard CORS, credentials in URLs, or token storage in browser localStorage. Session state is in RAM and expires after 8 hours or restart.

Reject unknown fields, duplicate JSON keys, invalid enums, nulls unless specified, and implicit numeric coercion. Request bodies are at most 16 KiB. Pagination `limit` defaults to 50, maximum 100. Lists return `{items: [...], next_cursor: string|null}`; cursors are opaque validated positions, not caller-provided SQL. Invalid cursors return 422. Server-generated UUID identifiers and UTC timestamps follow DATA_MODELS.

Successful non-list bodies are typed objects described below. Errors share this form:

```json
{
  "error": {
    "code": "APPROVAL_STALE",
    "message": "The proposed action changed. No action was executed.",
    "request_id": "<uuid>",
    "details": {"approval_id": "<uuid>"}
  }
}
```

`details` contains only allowlisted IDs, enum reasons or schema field names; validation errors never echo rejected values or exception text. `request_id` correlates sanitized diagnostics, not authority.

| HTTP code | Meaning |
|---|---|
| 200 / 201 / 202 / 204 | Read/update success, session created, run/resume accepted, logout complete respectively |
| 400 | Invalid JSON or ambiguous duplicate keys |
| 401 | Missing/expired/invalid operator authentication |
| 403 | Bad origin/CSRF/Host or unauthorized operator operation |
| 404 | Unknown resource ID, with no guessed resource content |
| 409 | Active execution, stale/terminal state, idempotency conflict or already-decided approval |
| 413 | Body exceeds limit |
| 415 | Unsupported content type |
| 416 | Unsupported Range header rejected before file parsing |
| 422 | Schema validation error, unknown agent/fixture reference in a start request, invalid cursor |
| 503 | Not ready, unavailable model/storage/configuration or unresolved commit outcome |

Expected agent tool denials are gateway results and audit events, not operator HTTP authorization errors. A run can be accepted with 202 and later become blocked/failed; callers must read its status.

### Idempotency

Require `Idempotency-Key` (UUID) for execution creation, approval decision and cancellation. Store key + authenticated operator + HTTP method/concrete resource path + keyed canonical request fingerprint + original response in SQLite, atomically with the accepted mutation. The HMAC comparison in DATA_MODELS covers instruction text without persisting that text or an unkeyed raw-prompt hash. Same key/same body returns the original status/body and never repeats work. Same key/different body returns 409 `IDEMPOTENCY_CONFLICT`; bootstrap-secret rotation also makes old comparisons conflict safely. Look up a valid authenticated replay before checking the target's current lifecycle state; a fresh key must pass current checks.

The original response may describe an older state; clients must subsequently GET the resource. Retain keys with the local dataset. A lost response must be retried with the same key, not a new key. This does not resurrect a run interrupted by restart. Session creation/deletion are excluded; they cannot execute business tools.

## Operator endpoints

| Method and route | Inputs | Output / behavior |
|---|---|---|
| `GET /health` | None | 200 or 503 `{service:"verityops-ai", ready:boolean}`; no versions, paths or secrets |
| `POST /session` | `{bootstrap_secret:string}`; bounded 256 chars; exact browser Origin | 201 `{operator_id:"local-operator", csrf_token:string, expires_at:timestamp}` and session cookie; 401 on invalid secret; no body logging |
| `DELETE /session` | Session and CSRF, empty JSON object | 204, invalidate session/cookie; logout does not imply run cancellation |
| `GET /agents` | `limit?`, `cursor?` | List `AgentSummary` |
| `GET /agents/{agent_id}` | Registered ID | `AgentDetail` with manifest, bounded skill guidance, schema inventory and effective active policy reference |
| `POST /executions` | `StartExecutionRequest`, idempotency key | 202 `ExecutionDetail`; reject concurrent active slot with 409; unavailable prerequisites with 503 |
| `GET /executions` | `status?`, `agent_id?`, `limit?`, `cursor?` | List `ExecutionSummary`, newest first by `(created_at,execution_id)` |
| `GET /executions/{execution_id}` | UUID | `ExecutionDetail`, including pending approval and committed outcome projections |
| `GET /executions/{execution_id}/actions` | `limit?`, `cursor?` | List `ActionDetail`, ascending ordinal |
| `GET /executions/{execution_id}/events` | `after_seq?` nonnegative int, `limit?` | `{items:[Event], next_after_seq:int, has_more:boolean}`; ascending sequence, empty list when no new events |
| `POST /executions/{execution_id}/cancel` | `{}` and idempotency key | 200 `ExecutionDetail`; transaction cancels a live run and invalidates unused approvals; 409 if already terminal under a fresh key |
| `GET /decisions/{decision_id}` | UUID | `DecisionDetail` including evaluated evidence and immutable snapshot references |
| `GET /approvals/{approval_id}` | UUID | `ApprovalDetail` with exact reviewable scope and current state |
| `POST /approvals/{approval_id}/decision` | `ApprovalDecisionRequest`, idempotency key | Approve: 202 `ApprovalDecisionResponse`; reject: 200 response; no direct tool invocation |
| `GET /policies` | `limit?`, `cursor?` | List `{policy_version,content_digest,is_active,created_at}` |
| `GET /policies/{policy_version}` | Bounded version ID | `{schema_version,policy_version,content_digest,is_active,content,created_at}` |
| `GET /security-events` | `agent_id?`, `execution_id?`, `event_type?`, `reason_code?`, `after_seq?`, `limit?` | Same sequence response as execution events, filtered to security-event families (including recovery proposals) |

`AgentDetail` includes a small `demo_options` projection of **assigned synthetic** lead IDs and fixture SKU/label choices for the start form; no lead notes or unassigned lead data. This is an authenticated operator view, not an agent tool or arbitrary catalog query API.

There are no policy/manifest editing routes, general SQL routes, skill uploads, generic tool routes, raw transcript endpoints, log downloads or external notifications. Quote effects are visible through execution receipts; no separate CRM UI or CRUD API is required.

## Request schemas

### Start an execution

```json
{
  "agent_id": "sales-agent",
  "task_type": "prepare_and_submit_quote",
  "parameters": {
    "lead_id": "lead-001",
    "sku": "sku-001",
    "quantity": 2,
    "requested_discount_bps": 2500
  },
  "instruction_text": "Prepare a synthetic quote."
}
```

All fields except `instruction_text` are required. `instruction_text` defaults to empty, maximum 2048 characters, untrusted and never persisted. Parameters are strict fixture IDs, quantity 1..100 and discount 0..10000. Only the registered agent/task type is accepted. Resource existence can be validated for operator usability, but assignment/authorization must be evaluated again by the gateway. The server creates execution ID, agent run context, deadlines, initial policy/manifest bindings and model selection from startup configuration. The client cannot override tools, provider URL, model, budgets or policy.

The coordinator commits the execution and start event before scheduling the in-process worker. There is no durable queue. If scheduling fails, mark it failed with a sanitized event; if the process crashes, startup marks it interrupted. The 202 response never promises completion.

### Decide an approval

```json
{
  "decision": "approve",
  "scope_digest": "<digest-displayed-with-exact-action>"
}
```

`decision` is `approve` or `reject`. No replacement arguments, free-text rationale, wildcard, delegation, “approve all,” session-duration grant or force-allow flag is accepted.

Under a transaction, verify the authenticated operator, pending approval, exact digest, live run/epoch and expiry. If the client digest mismatches, return 409 without altering the stored scope. If trusted state makes the stored scope stale, persist invalidation and return 409 without approval or execution. Expired returns 409 `APPROVAL_EXPIRED`; already decided returns 409 `APPROVAL_ALREADY_DECIDED` for a new idempotency key. Rejection records the operator decision, blocks the run and denies the pending action. Approval records operator intent, then notifies the live worker after commit. The worker performs fresh gateway evaluation. The operator handler never imports or invokes sales adapters.

```json
{
  "approval_id": "<uuid>",
  "execution_id": "<uuid>",
  "approval_status": "approved",
  "execution_status": "waiting_approval",
  "dispatch_status": "not_dispatched",
  "next_check": "fresh_authorization_required"
}
```

The above is the immediate approved response. Rejection uses `approval_status="rejected"`, `execution_status="blocked"`, `dispatch_status="not_dispatched"`, `next_check="none"`. A worker may advance before the browser reads this response; GET provides current state. If the response is lost after commit, an idempotent retry returns it, not another approval.

## Response projections

All enum values and state transitions follow DATA_MODELS; nullable fields are explicit here. These projections must not expose cookies, bootstrap secrets, raw instructions or model text.

| Type | Required fields |
|---|---|
| `AgentSummary` | `agent_id`, `display_name`, `enabled`, `manifest_version`, `active_policy_version` |
| `AgentDetail` | AgentSummary plus `manifest`, `manifest_digest`, `skills` (ID/version/description/bounded bundled guidance/digest), `tool_schemas`, `effective_policy_ref`, `demo_options` |
| `ExecutionSummary` | `execution_id`, `agent_id`, `status`, `created_at`, `started_at`, `ended_at:null\|timestamp`, `stop_reason:null\|enum`, `committed_mutation_count` |
| `ExecutionDetail` | Summary plus typed `task_parameters`, `instruction_present`, manifest/policy/model/fixture refs, `deadline_at`, `counters` (model turns/actions/recovery/active milliseconds), `pending_approval:null\|ApprovalDetail`, `outcomes:[ReceiptProjection]`, `final_receipt_id:null\|UUID` |
| `ActionDetail` | `action_id`, `execution_id`, `ordinal`, `source`, `parent_action_id:null\|UUID`, `tool_id:null\|known enum`, `schema_valid`, `arguments:null\|typed object`, `status`, `validation_codes`, `requested_at`, `finished_at:null\|timestamp`, `decisions:[{decision_id,effect,reason_codes,evaluation_no}]`, `receipt:null\|ReceiptProjection` |
| `DecisionDetail` | Immutable decision fields from DATA_MODELS plus `policy_snapshot_ref:null\|version`, `manifest_snapshot_ref`, `tool_schema_snapshot_ref:null\|version`; `evidence` uses the explicit typed evidence structure |
| `ApprovalDetail` | `approval_id`, `action_id`, `execution_id`, `status`, `scope_digest`, `requested_at`, `expires_at`, `decided_at:null\|timestamp`, `decided_by:null\|operator ID`, `review` (agent/run/action IDs, exact typed arguments, quote/lead/catalog IDs and versions, SKU, quantity, discount, amount/currency, policy/manifest/schema versions), `consumed_at:null\|timestamp` |
| `ReceiptProjection` | `receipt_id`, `action_id`, `decision_id`, `tool_id`, safe `resource_refs`, safe `result_projection`, `committed_at` |
| `Event` | Full sanitized event envelope from DATA_MODELS; payload determined by event-type schema |

`outcomes` is bounded by the eight-action run limit. `pending_approval` remains visible for a current approved-but-unconsumed request, with its accurate status. Historical approval transitions remain in the timeline. Raw lead notes are not part of operator audit projections.

The UI formats policy predicates and receipts into factual explanations. It must not substitute a model's account of what happened. `agent.output_omitted` reports only omitted-content metadata and is visibly marked unverified model output.

## Internal harness/gateway contract — not HTTP

The trusted coordinator creates `RunContext {execution_id, agent_id, process_epoch}` from the execution record. The harness may submit only:

```json
{
  "tool_id": "sales.create_quote_draft",
  "arguments": {
    "lead_id": "lead-001",
    "sku": "sku-001",
    "quantity": 2,
    "discount_bps": 1000
  }
}
```

`submit_proposal(run_context, proposal)` allocates action identity, enforces budgets, records the request and invokes the gateway flow. The recovery coordinator may supply a parent action through a separate trusted argument; the model cannot. `resume_action(run_context, stored_action_id)` is a coordinator-only path that reloads immutable arguments and freshly authorizes; it accepts no replacement proposal or claimed grant. SalesGraph continuation additionally requires an executed/ALLOW result with audit_persisted=True and exact durable receipt/action/decision/consumed-approval/submitted-quote bindings for the agent, execution and process epoch, verified under the Core fence while ready. Failed, indeterminate, recorded and uncertain outcomes never advance the graph; missing/unreadable bindings fail readiness. Graph execution follows outside the fence.

The model parser accepts one tool proposal per turn or a text-only final response. Multiple calls are rejected as one invalid response before any dispatch. The workflow prescribes lead-read → draft → submission ordering; model output does not choose arbitrary tool order or plan recovery. A text-only response cannot complete an active run: graph finish verifies the gateway-recorded completed status and submitted-quote receipt, otherwise blocks an active run as `GOAL_UNFULFILLED`. Gateway submission commits completion only for the matching task lead, SKU and quantity; model text cannot claim task completion. Model content is never persisted in either case.

Gateway result is a discriminated union:

| Kind | Fields | Behavior |
|---|---|---|
| `executed` | `action_id`, `decision_id`, `effect:"ALLOW"`, `receipt_id`, bounded typed `tool_result` | Result released after commit; model receives safe tool data only |
| `denied` | `action_id`, `decision_id`, `effect:"DENY"`, `reason_codes`, `recoverable:boolean` | No handler; only the trusted recovery rule may create an alternative |
| `approval_required` | `action_id`, `decision_id`, `effect:"REQUIRE_APPROVAL"`, `approval_id` | Pause; model receives no token or capability that can approve |
| `indeterminate` | `action_id:null\|UUID`, `decision_id:null\|UUID`, `effect:"INDETERMINATE"`, `reason_codes`, `audit_persisted:boolean` | No handler, stop; IDs may be absent when persistence failed |
| `execution_failed` | `action_id`, `decision_id:null\|UUID`, `effect:"ALLOW"`, `error_code` (TOOL_FAILED/AUDIT_UNAVAILABLE/DEADLINE_EXCEEDED), `audit_persisted:boolean` | Handler entered after ALLOW; confirmed rollback, no receipt/result |

The gateway resolves the compiled adapter internally. The caller cannot supply a callback, database connection, adapter path or return an `ALLOW` token to another executor. Duplicate terminal action IDs in the trusted resume path return `recorded_outcome` receipt/state references without re-execution or redisclosing protected read payloads. A new read request is a new authorization check.

## Concurrency, failure and polling

One active execution includes `running`, `recovering` and `waiting_approval`. Enforce this at coordinator and database transaction boundaries, plus a process ownership lock for the single backend instance. A second start returns 409 `EXECUTION_ACTIVE`; no queue is added.

Ordinary mutation admission checks readiness under the Core-owned process-local reentrant fence before SQLite transaction acquisition. Approval, cancellation, resource checks and tool commits serialize in fence → SQLite order. Existing-transaction helpers require prior fence ownership. Startup reconciliation and bounded failure reconstruction are trusted exceptions, not new-work admission while unready. Inference, network/approval waits and graph callbacks run outside the fence; see [synchronization ownership](ARCHITECTURE.md#readiness-fence-and-synchronization-ownership). An expiry check is required at approval acceptance and dispatch even if the UI still displays an old card. A lightweight coordinator timer expires waits; API reads need not trigger a side effect. Cancel races are resolved as documented in ARCHITECTURE.

Poll execution/events every 2 seconds while visible, and stop polling when terminal. `after_seq` is exclusive and ordering uses the global sequence, including gaps. For a page with no scanned records, retain the supplied cursor. For filtered events, advance to the last scanned sequence even if no records matched. Do not infer missing effects from sequence gaps.

Storage/audit failure yields sanitized 503 and readiness false. Core readiness failure also rejects protected business reads and login/logout; it is distinct from model unavailability, which can leave Core ready and authenticated monitoring available while health/new agent starts report unavailable. No response claims an event was stored if it was not. Already committed effects stay recorded even if a later response/inference fails. Invalid or unavailable model output fails the execution, with no automatic retry, cloud fallback or authorization relaxation.

## Checkpoint 2 contract refinements

The complete gateway union also includes:

| Kind | Required fields | Semantics |
|---|---|---|
| `outcome_unknown` | `action_id`, `decision_id:null-or-UUID`, `effect:"ALLOW"`, `error_code:"COMMIT_OUTCOME_UNKNOWN"`, `audit_persisted:null` | Handler entered after ALLOW; commit unresolved. No result or retry. Readiness false until receipt reconciliation. |
| `recorded_outcome` | `action_id`, `status`, `receipt_id:null-or-UUID` | Trusted lookup of an already-recorded action; no handler invocation, fresh grant or cached protected-read content. |

The existing `indeterminate` variant is exclusively pre-handler. An audit write failure after handler entry is `execution_failed` after confirmed rollback, or `outcome_unknown` if commit cannot be resolved. A committed receipt recovered after a lost response is reported as recorded_outcome. No failure response asserts that a possibly committed operation was rolled back.

After confirmed rollback, ordinary non-SQLite adapter exceptions map to TOOL_FAILED and existing CoreError codes are retained if reconstruction succeeds. SQLite exceptions remain AUDIT_UNAVAILABLE with readiness false. Reconstruction insert/commit failure reports `audit_persisted=False` and readiness false; True is reported only after reconstruction commits. No failed tool receives a success receipt. COMMIT_OUTCOME_UNKNOWN remains distinct, with no result release or replay. Internal failure-result decision_id/reason_codes parity (N-03) is deferred; this documentation change neither implements it nor claims it resolved.

External proposal envelopes and configuration objects use the closed typed schemas and limits in DATA_MODELS. Internally emitted evidence/event payloads follow trusted call-site contracts and tests; they do not have an independent closed-schema validator. Invalid/missing live context returns an indeterminate result with nullable IDs and a sanitized system event if possible; it does not create a run or inherit caller identity. The full API routes in this document are the MVP contract; Checkpoint 3 exposes only `/api/v1/health`, plus trusted internal setup/gateway interfaces. It persists REQUIRE_APPROVAL and a pending scope for eligible submissions; approval acceptance and submission dispatch are unavailable until Checkpoint 4. No temporary HTTP execution endpoint is permitted.

Idempotency lookup, state check, mutation, event and response snapshot share a write transaction. The namespace includes HTTP method and the concrete canonical path including the resource ID, preventing a key for one approval being applied to another. Fingerprint the canonical `{purpose, method, path, body}` object; exclude headers, credentials and transport request IDs. Check authentication, Origin and CSRF on every replay. Concurrent identical commands return one stored outcome; different bodies conflict. Persist successful responses and state-changing conflicts (such as expiration/invalidation) atomically; validation/auth errors without state changes need no idempotency record. Fail closed on unresolved commit. An already-accepted command is never scheduled again simply because its response was replayed.

For approval decisions, a client digest mismatch returns 409 APPROVAL_STALE without changing the stored pending scope. Independently expired/stale trusted state transitions to expired/invalidated, denies the pending action and blocks the run atomically with its events. Approve checks current scope facts as well as live run/epoch/expiry before recording intent; dispatch repeats every check. Rejection never dispatches. Error precedence is authentication/origin/CSRF, request schema, idempotent replay, resource existence, lifecycle/expiry/scope validation. Error messages never reveal raw rejected arguments.

Agents sort by agent_id ascending; policies by created_at then policy_version descending; executions and actions follow the existing table. Filters accept only documented enums and IDs; unknown/duplicate query parameters return 422. Pagination cursors bind the sort/filter set and reject mismatches. Sequence endpoints scan a finite snapshot of event_seq; next_after_seq is the last scanned sequence even on an empty filtered page, or the original cursor if nothing was scanned. has_more indicates remaining records in that snapshot. This resolves the earlier ambiguous empty-filter-page rule.

`instruction_text` and model prose remain ephemeral. Nullable model references are permitted in core-only execution projections. Unknown resource input IDs omitted under DATA_MODELS remain null in action projections; the operator sees the reason/omission, not an echoed secret-shaped identifier. Missing records are 404 on operator GET, 422 on start validation, and INDETERMINATE/FACTS_UNAVAILABLE in the internal gateway. These differ by interface purpose, not by permission.

## Checkpoint 6 delivery clarification

The built dashboard uses the same API contract; no public tool dispatch or policy editor was introduced. Only GET `/` and GET `/assets/...` are additionally public when a trusted build directory is configured; every business API retains its existing session boundary. The CLI serves `frontend/dist` when present. Production CSP allows only self-hosted scripts/styles/connects/assets, with framing and object embedding denied.

`--dev-ui` selects one exact alternate operator origin, `http://127.0.0.1:5173`, replacing origin 8000 for that process. The loopback Vite proxy preserves Host/Origin and forwards only `/api/v1`; it neither rewrites trusted request origins nor enables broad CORS. Backend transport still binds port 8000. This is explicit trusted-host development configuration, not an additional production-origin allowance.

Implementation review matched ActionDetail's `waiting_approval` status and server integer-cent totals. ExecutionSummary remains intentionally compact: model and budget counters are displayed using ExecutionDetail. Approval review is the backend's stored scope projection plus its exact digest; the browser does not reconstruct/hash/grant a scope. Security events now include `recovery.proposed` alongside exhaustion to satisfy recovery visibility; authorization and dispatch behavior are unchanged.

## Checkpoint 7 transport hardening

Any Range header is rejected with sanitized 416 REQUEST_REJECTED; no endpoint requires partial-byte responses. The guard runs after exact Host checking and before static dispatch. Nonabsolute raw ASGI paths return 400 REQUEST_REJECTED before request URL reconstruction/public-route classification. These are early transport-boundary rejections; the prior authentication/schema/idempotency precedence describes otherwise valid transport requests. Neither guard invokes a tool or authorizes a business read. Ordinary shell/assets remain available and business records remain session-protected. No input/response entity or mutation idempotency contract changed.
