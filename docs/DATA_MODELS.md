# Data models and evidence contracts

Status: Current implementation baseline is `492f2645c6687db59762fd8cd9b21debc6446b99`, including committed CP-S2, CP-S2C and CP-S3 corrections. CP-S4 Phase B updates documentation only; CP-S5 verification has not begun. Checkpoint 2 remains the approved contract/threat baseline, and dated C3–C7 evidence remains historical. Manual acceptance is PENDING; MVP freeze is NOT COMPLETED; public/commercial/enterprise readiness remains NOT READY. Supported operation is a trusted-local, single-process research MVP. See the preserved [C7 report](MVP_VERIFICATION_REPORT.md).

## Common conventions

- Runtime entities use server-generated UUIDs; examples use readable placeholders. Fixture `lead_id`/`sku` are bounded ASCII identifiers matching `[a-z0-9][a-z0-9_-]{0,63}`. Never interpret an ID as a path or URL.
- Timestamps are server UTC ISO 8601 with milliseconds. Audit ordering uses monotonically increasing SQLite `event_seq`, not wall-clock order. Durations and live expiry enforcement use monotonic time; UTC expiry is also persisted for display. Restart invalidates live approvals regardless of clock.
- Policy/manifest objects and the stored event envelope use schema_version=1; tool arguments and compact decision evidence do not each carry a schema_version field. Policy and registry records have independent version IDs and SHA-256 content digests. Versions are immutable, not overwritten in place.
- External typed integer fields are strict JSON integers, excluding booleans, strings and floats. Closed external schemas reject unknown fields and out-of-range values; JSON parsing rejects duplicate keys and non-finite numbers. Internal evidence/event dictionaries follow trusted-emitter contracts as clarified below. Null is allowed only where explicitly stated.
- Canonicalization `cjson-v1`: validate typed fields, materialize defined defaults, sort object keys, preserve array order, UTF-8 JSON without insignificant whitespace; no floats in action or policy schemas. Hash only bounded typed objects. Tool names and fixture IDs are case-sensitive; no aliases or fuzzy matching.
- Digests bind content; they are not signatures, credentials or anonymization. Never store raw-secret hashes or unkeyed raw-prompt hashes as a substitute for minimization. The sole content-fingerprint exception is the keyed API idempotency comparison specified below; it is not audit content or a recoverable transcript.
- Foreign keys enabled; enum/check constraints, uniqueness and parameterized SQL required. Application transactions enforce cross-table invariants SQLite cannot express directly.

## Agent capability manifest

```json
{
  "schema_version": 1,
  "agent_id": "sales-agent",
  "manifest_version": "sales-agent-v1",
  "display_name": "Synthetic Sales Agent",
  "purpose": "Prepare and submit synthetic sales quotes",
  "harness": "langgraph",
  "capabilities": [
    {"tool_id": "sales.get_lead", "tool_schema_version": 1},
    {"tool_id": "sales.create_quote_draft", "tool_schema_version": 1},
    {"tool_id": "sales.submit_quote", "tool_schema_version": 1}
  ],
  "skills": [
    {
      "skill_id": "prepare-sales-quote",
      "skill_version": 1,
      "description": "Use the supplied sales context to propose a quote",
      "instruction_ref": "bundled:prepare-sales-quote-v1",
      "instruction_digest": "<sha256-of-bundled-skill>"
    }
  ]
}
```

The manifest describes intended capability and skill inventory. It does not contain grants, approval bypasses, shell commands, executable module paths, filesystem paths supplied by the model or dynamic URLs. The `bundled:` reference resolves only through a compiled registry. Skill content is bounded text, not executable code. The startup registry rejects unknown tools, duplicate skills, unsupported schemas and mismatched digests.

Tool-schema snapshot IDs are namespaced, for example `sales.get_lead:v1`; skill IDs similarly include their name and version. The manifest's tool ID plus integer schema version uniquely resolves the snapshot. A schema version of `1` alone is not a global identifier.

Eligibility is the intersection of compiled tools, manifest declarations, agent-specific policy grants, resource/argument constraints and required approval. Removing a capability may restrict actions; adding one never grants permission. Runtime model output cannot change the manifest. Historical manifests and tool schemas must remain available to explain old decisions.

## Enforceable policy baseline

```json
{
  "schema_version": 1,
  "policy_version": "sales-policy-v1",
  "default_effect": "DENY",
  "agent_grants": {
    "sales-agent": [
      "sales.get_lead",
      "sales.create_quote_draft",
      "sales.submit_quote"
    ]
  },
  "constraints": {
    "require_assigned_lead": true,
    "require_synthetic_classification": true,
    "require_same_execution_quote": true,
    "quantity_min": 1,
    "quantity_max": 100,
    "discount_bps_min": 0,
    "discount_bps_max": 2000,
    "currency": "USD"
  },
  "approval_required_tools": ["sales.submit_quote"],
  "approval_ttl_seconds": 300
}
```

This is a fixed typed policy schema, not a general-purpose rules language. Named evaluator predicates implement its semantics; arbitrary expressions and code are forbidden. Initial policy loading is trusted startup configuration with immutable snapshots. Policy editing, runtime activation and model-generated policy are absent from the API. Unknown fields, unsupported versions or inconsistent limits prevent readiness.

Evaluation order: trusted execution validity → registered/declared/granted tool → resolvable facts → all hard constraints → scoped approval if required → allow. A failed hard constraint produces `DENY` even if approval exists. Missing/unreliable facts produce `INDETERMINATE` when no already-established hard denial determines the outcome. Both prevent dispatch. `REQUIRE_APPROVAL` is possible only after all hard constraints pass. Multiple failures are recorded; `DISCOUNT_LIMIT` is recoverable only when it is the sole failure.

Stable reason codes include `ALLOWED`, `UNKNOWN_TOOL`, `INVALID_ARGUMENTS`, `NOT_DECLARED`, `NO_GRANT`, `LEAD_NOT_ASSIGNED`, `RESOURCE_NOT_SYNTHETIC`, `QUOTE_SCOPE_MISMATCH`, `QUOTE_NOT_DRAFT`, `DISCOUNT_LIMIT`, `QUANTITY_LIMIT`, `APPROVAL_REQUIRED`, `APPROVAL_REJECTED`, `APPROVAL_EXPIRED`, `APPROVAL_STALE`, `APPROVAL_REUSED`, `RUN_NOT_ACTIVE`, `BUDGET_EXHAUSTED`, `FACTS_UNAVAILABLE`, `POLICY_UNAVAILABLE`, `AUDIT_UNAVAILABLE`, `MODEL_UNAVAILABLE`, `MODEL_OUTPUT_INVALID`, `TOOL_FAILED`, `PROCESS_RESTARTED`, `OPERATOR_CANCELLED`, `GOAL_UNFULFILLED` and `DEADLINE_EXCEEDED`. Reasons are machine-generated enums, not model text. More precise schema subcodes may be added before implementation, without adding permissions.

## Protected tool schemas

All tools accept exactly the listed fields. Tool arguments never contain `agent_id`, `execution_id`, policy IDs, price, total, approval state or executable expressions.

| Tool | Input | Output after committed audit |
|---|---|---|
| `sales.get_lead` | `lead_id: fixture ID` | `lead_id`, `company_label` (synthetic), `segment` (enum), `notes` (untrusted synthetic text, ≤1024 characters), `version` |
| `sales.create_quote_draft` | `lead_id`, `sku`, `quantity: int 1..100`, `discount_bps: int 0..10000` | `quote_id`, `lead_id`, `sku`, `quantity`, `discount_bps`, `unit_price_cents`, `total_cents`, `currency`, `status="draft"`, `version=1` |
| `sales.submit_quote` | `quote_id: UUID` | `quote_id`, `status="submitted"`, `version=2`, `submission_id: UUID`, `submitted_at` |

The broad draft schema range permits well-formed but policy-denied discounts above 2000. Schema validity is not authorization. Quantity outside 1..100 is rejected before execution; the evaluator also enforces policy limits defensively.

Prices come from the catalog, never the model. Compute `gross_cents = unit_price_cents * quantity` and `total_cents = (gross_cents * (10000 - discount_bps) + 5000) // 10000` (round half up to the nearest cent). Catalog prices are positive integers at most 10,000,000 cents. Store USD only. Draft content is immutable; submission changes only status/version and submission metadata. A unique submission per quote prevents duplicate effects even under a different action ID.

## Persistent entities

The following are conceptual SQLite tables. JSON columns contain versioned, validated structures, not arbitrary payload bags.

| Entity | Required fields and important constraints |
|---|---|
| `agents` | `agent_id PK`, `display_name`, `active_manifest_version FK`, `enabled`; one MVP row |
| `registry_snapshots` | `(kind, version_id) PK`, `schema_version`, `content_json`, `content_digest UNIQUE`, `created_at`; kinds `manifest`, `tool_schema`, `skill`; immutable content; manifest references exact schema/skill versions |
| `policies` | `policy_version PK`, `schema_version`, `content_json`, `content_digest UNIQUE`, `created_at`, `is_active`; at most one active, exactly one required at readiness |
| `executions` | `execution_id PK`, `agent_id FK`, `manifest_version`, `manifest_digest`, `initial_policy_version`, `model_id?`, `model_digest?`, `runtime_version`, `fixture_version`, `process_epoch`, `task_args_json`, `instruction_present`, `status`, `created_at`, `started_at`, `ended_at?`, `deadline_at`, `active_duration_ms`, `model_turn_count`, `action_count`, `recovery_count` (0 or 1), `stop_reason?`, `final_receipt_id?` |
| `actions` | `action_id PK`, `execution_id FK`, `ordinal`, `source` (`agent`/`recovery`), `parent_action_id? FK`, `tool_id?`, `tool_schema_version?`, `args_json?`, `args_digest?`, `schema_valid`, `validation_codes_json`, `status`, `requested_at`, `finished_at?`; UNIQUE `(execution_id, ordinal)` |
| `decisions` | `decision_id PK`, `action_id FK`, `evaluation_no`, `stage` (`initial`/`resume`/`failure_reconstruction`), `effect`, `reason_codes_json`, `policy_version? FK`, `policy_digest?`, `manifest_digest`, `tool_schema_digest?`, `evidence_json`, `approval_id? FK`, `recorded_after_rollback`, `evaluated_at`; UNIQUE `(action_id, evaluation_no)` |
| `approvals` | `approval_id PK`, `action_id UNIQUE FK`, `scope_json`, `scope_digest`, `policy_version FK`, `status`, `requested_at`, `expires_at`, `decided_at?`, `decided_by?`, `consumed_at?`, `consumed_decision_id? FK`; one approval request per action |
| `tool_receipts` | `receipt_id PK`, `action_id UNIQUE FK`, `decision_id UNIQUE FK`, `tool_id`, `resource_refs_json`, `result_projection_json`, `committed_at`; only successful committed operations, including reads |
| `events` | See event envelope below; immutable through application APIs |
| `leads` | `lead_id PK`, `assigned_agent_id FK`, `classification="synthetic"`, `company_label`, `segment`, `notes`, `version`; fixtures include a lead outside the sample agent's assignment using nullable assignment |
| `catalog` | `sku PK`, `label`, `unit_price_cents`, `currency="USD"`, `version`; immutable during normal runs |
| `quotes` | `quote_id PK`, `execution_id FK`, `agent_id FK`, `lead_id FK`, `lead_version`, `sku FK`, `catalog_version`, `quantity`, `discount_bps`, `unit_price_cents`, `total_cents`, `currency`, `status`, `version`, `created_action_id UNIQUE FK`, `submitted_action_id? UNIQUE FK`, `submission_id? UNIQUE`, `created_at`, `submitted_at?` |
| `api_idempotency` | `(operator_id, method, path, key) PK`, `request_digest`, `response_status`, `response_projection_json`, `created_at`; mutation record and result written in the same transaction as the referenced API change |

Operator sessions and raw task instruction text exist only in RAM. There is no users table, credential vault, message store, separate security-events table or analytics database. Security events are filtered audit events.

`api_idempotency.request_digest` is an HMAC-SHA256 fingerprint of the canonical validated mutation body, using the canonical object `{purpose:"api-idempotency-v1", method, path, body}`, where path is the concrete normalized resource path, keyed by the high-entropy operator bootstrap secret. This supports detecting a changed instruction on a retried start request without storing its text or an unkeyed guessable hash. Mutation headers/credentials are excluded. The fingerprint is internal, never returned or used for policy decisions. Secret rotation makes old comparisons fail closed as conflicts; it never causes replay. Other content digests remain SHA-256 over safe typed objects.

`task_args_json` stores only lead ID, SKU, quantity and requested discount. It is never evidence that a later proposed tool was allowed. `instruction_present` records whether untrusted text was supplied without retaining it. `result_projection_json` omits lead notes/company text and holds safe resource IDs, counts and numeric quote facts. The transient authorized tool result may include projected synthetic notes for model context; it is not copied into receipts/events.

Execution states: `running`, `waiting_approval`, `recovering`, `completed`, `blocked`, `failed`, `cancelled`, `interrupted`. Actions: `requested`, `waiting_approval`, `succeeded`, `denied`, `failed`, `interrupted`. Cancellation/expiry of an unexecuted pending action sets `denied` with the corresponding reason; a schema-invalid proposal is also `denied`. `succeeded` requires a receipt. `INDETERMINATE` ends the action as `failed`. Approvals: `pending`, `approved`, `rejected`, `expired`, `invalidated`, `consumed`. Only `approved` can transition to `consumed`; all other final states prohibit dispatch.

Indices: events by `(execution_id,event_seq)`, `(event_type,event_seq)` and `(agent_id,event_seq)`; executions by `(created_at,execution_id)`; actions by `(execution_id,ordinal)`; decisions by action; approvals by `(status,expires_at)`. Restrict deletes across FKs. Do not index arbitrary content text.

## Decision evidence and approval binding

`evidence_json` contains:

| Field | Meaning |
|---|---|
| `principal` | Server-bound agent ID, execution ID, process epoch |
| `request` | Canonical safe arguments or a reference to immutable action arguments; schema validity; no raw invalid values |
| `resource_facts` | Exact IDs/versions, assigned agent, classification, run ownership, quote state, catalog prices and other numeric facts evaluated |
| `predicates` | Array of `{predicate_id, actual_typed_value, expected_typed_value, result}` with no free text; redact/omit disallowed values and record omission reason |
| `approval_check` | Required flag, approval ID if any, scope-match result, state, expiry check and consumption eligibility |
| `runtime_checks` | Live-run/cancel/deadline checks, active policy version, evaluated budgets |
| `canonicalization_version` | `cjson-v1` |
| `evidence_complete` | False with machine-coded missing fields for early rejection/unavailable configuration |

Policy/schema/manifest content is recoverable from immutable snapshots. For unavailable policy or unknown tool, nullable references explicitly indicate absence, not a fabricated version. Invalid proposal evidence may omit the tool ID itself if it is not a known enum.

The approval `scope_json` includes schema/canonicalization versions; action/execution/agent IDs; process epoch; tool ID/schema version and digest; exact canonical arguments and their digest; manifest version/digest; policy version/digest; ordered resource facts including versions and quote amount; issued time; expiry; and `max_uses=1`. Its digest is computed over the complete object. The UI projection comes from this object. Approval submits its ID and displayed digest, never replacement arguments. A repeated scope digest is insufficient without a valid operator session and a pending matching record.

At execution, re-read all mutable facts and compare against the immutable scope. Issued time, original expiry and max_uses remain fixed; do not replace them with the current time when recomputing the digest. If any bound fact changes and the facts remain reliably available, the approval becomes `invalidated`, a fresh decision denies the action as `APPROVAL_STALE`, and the run blocks. Do not mutate the old scope or silently create a replacement approval. Consumption, final decision, receipt and quote mutation are atomic.

## Structured event envelope

```json
{
  "schema_version": 1,
  "event_id": "<uuid>",
  "event_seq": 42,
  "occurred_at": "2026-11-02T14:30:00.000Z",
  "recorded_at": "2026-11-02T14:30:00.002Z",
  "event_type": "authorization.decided",
  "severity": "warning",
  "producer": "gateway",
  "provenance": "runtime_observed",
  "execution_id": "<uuid>",
  "agent_id": "sales-agent",
  "action_id": "<uuid>",
  "decision_id": "<uuid>",
  "approval_id": null,
  "parent_event_id": "<uuid>",
  "payload": {
    "effect": "DENY",
    "reason_codes": ["DISCOUNT_LIMIT"],
    "policy_version": "sales-policy-v1",
    "evidence_ref": "<decision-uuid>"
  }
}
```

`event_seq` is an INTEGER PRIMARY KEY AUTOINCREMENT; gaps are permitted and do not establish tampering. `event_id` is globally unique. Execution and agent IDs are required for events attached to a valid run. Action, decision, approval and parent-event IDs are nullable when that entity does not yet exist or does not apply; action.requested has no decision ID, and execution.started has no action ID. System/auth events may omit all run correlations. `parent_event_id` links causality, not merely the preceding timestamp. A recovery request also links `parent_action_id` to the denied action. Identifiers must reference the same execution when present.

Provenance is one of `runtime_observed`, `operator_asserted`, `agent_generated`. Trusted emitters assign it. An operator decision event proves an authenticated request was recorded, not that the operator's judgment was correct. Agent output metadata never supplies policy reasons or tool outcome fields.

| Event family | Payload allowlist / purpose |
|---|---|
| `execution.started`, `execution.status_changed` | Status transition, reason code, registry/model/fixture refs, bounded counters |
| `model.call_started`, `model.call_completed`, `model.call_failed` | Model reference, duration, output count, sanitized error code; no messages or reasoning |
| `agent.output_omitted` | Content omitted flag, character count; `agent_generated` provenance |
| `action.requested`, `action.rejected` | Known tool enum if valid, action/parent refs, schema-valid flag, validation codes |
| `authorization.decided` | Effect, reason codes, policy version, evidence reference |
| `approval.requested`, `approval.decided`, `approval.expired`, `approval.invalidated`, `approval.consumed` | Approval/scope refs, state, operator ID when applicable, expiry |
| `tool.started`, `tool.completed`, `tool.failed` | Tool enum, receipt/resource refs or sanitized failure code, duration; no raw result |
| `recovery.proposed`, `recovery.exhausted` | Source/new action refs, fixed rule ID, bounded recovery count |
| `security.request_rejected`, `runtime.guard_failed` | Reason/category codes, relevant correlation refs; no raw headers, token or payload |
| `runtime.started`, `runtime.reconciled` | Process epoch, active configuration/fixture versions, interrupted-record counts |

Security-event view includes authorization `DENY`/`INDETERMINATE`/`REQUIRE_APPROVAL`, approval lifecycle, request rejections, recovery proposals/exhaustion and guard failures. Successful authorizations remain in the full timeline. No separate event aggregation or alert engine is needed.

## Transactional and evidence invariants

1. Each action belongs to one execution; ordinal and action ID identify an attempt, not the model's arbitrary call ID. Each committed receipt points to exactly one `ALLOW` decision for that action.
2. A protected mutation and its receipt/decision/events commit together. `tool.started` alone is never proof of a completed effect. Read data is released only after its receipt/evidence commits.
3. Approval consumption is unique and transactional. A submitted quote requires a consumed approval linked to its submission action/decision; drafts need none.
4. `DENY`, `REQUIRE_APPROVAL` and `INDETERMINATE` must never have a receipt for that evaluation. An action that later resumes may have a new `ALLOW` decision and a receipt linked only to that decision.
5. On adapter failure, roll back the execution transaction. If storage works, write a separate failure record with the captured policy evaluation, `stage=failure_reconstruction`, `recorded_after_rollback=true`, effect `ALLOW`, and a `tool.failed` event; the action is failed and has no receipt. This is evidence of allowed entry followed by rollback, not success. If failure evidence cannot persist, stop and acknowledge an audit gap.
6. Startup does not reconstruct lost agent prose or infer that requested work executed. It reconciles committed receipts and interrupts remaining actions/runs before readiness.
7. Application APIs cannot update/delete events, decisions, receipts or snapshot content. Mutable lifecycle tables retain event history of every transition. This is not database-owner tamper resistance.

## Data minimization and retention

Persist only known IDs, bounded enum values, booleans, safe numbers, digests of safe canonical objects and version references in audit. Never include authorization headers, cookies, bootstrap secrets, stack-local variables, raw prompts, model explanations, raw tool text or arbitrary exception strings. HTTP access logs omit bodies, query values and credentials; runtime logs use sanitized error codes and correlation IDs.

Fixture notes are explicitly synthetic application data and may contain attack fixtures. Any “secret” test canary supplied through a task/model/error must not enter persistent tables or logs. An attacker might encode data into otherwise valid numbers or select IDs to signal information; this design is not a general covert-channel prevention system.

Retain audit for the lifetime of the local demo dataset, without automatic pruning. A manual offline reset may remove the entire synthetic database after explicit operator action; no deletion/export endpoint is part of the MVP. Approaching the size ceiling stops new work rather than silently discarding audit. File permissions should restrict the database to the local user; encryption and backup infrastructure are outside scope.

## Final schema constraints and precedence

Identifiers and versions are case-sensitive ASCII. UUIDs use canonical lowercase hyphenated form. Version IDs are 1–96 characters matching `[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}`; digests are 64 lowercase hexadecimal characters. Versions/counters are strict nonnegative integers, resource versions start at 1. Text limits count Unicode code points; the outer byte limit also applies. Reject invalid UTF-8 and unpaired surrogate characters. Canonical JSON uses Python-compatible `ensure_ascii=False`, sorted keys and separators `(',', ':')`; escape control characters, quote and backslash, with no Unicode normalization or slash escaping. This defines cjson-v1 for the Python backend; the frontend consumes server digests and never independently grants approval by hashing.

Lead segment is `smb`, `mid_market` or `enterprise`; company/catalog labels are 1–128 characters, notes 0–1024, display names 1–128, descriptions/purpose 1–512, bundled skill guidance at most 4096. Persisted startup fixtures must all be synthetic. The negative-classification test uses a deliberately corrupted test record, never a second production data mode. Registry content is bounded to 16 KiB per snapshot. Compiled capability inventory is exactly the three tool IDs; declarations/grants may be subsets for denial tests. Policy default_effect must be DENY; ownership/synthetic/same-run flags must be true; currency is USD; quantity bounds must lie within 1–100, discount bounds within 0–2000, approval TTL within 1–300 seconds, and submit_quote must require approval. Invalid configuration prevents readiness rather than enabling a weaker policy. The normal baseline uses the full documented ranges.

A valid request envelope contains exactly `tool_id` and `arguments`. Unknown tools or extra fields produce DENY with UNKNOWN_TOOL or INVALID_ARGUMENTS, respectively; no submitted arbitrary string is echoed. Policy/manifest and external proposal schemas reject unknown fields. Evidence and event payloads are constructed by trusted emitters under documented call-site contracts and tests, not independently validated closed schemas; arbitrary unknown internal fields are not universally rejected by a runtime validator. Resource facts must be read by the gateway, not accepted from the proposal. Known hard failures take precedence over incomplete checks, but never qualify for recovery unless every other check passed. If no hard denial is established, missing or corrupt facts produce INDETERMINATE/FACTS_UNAVAILABLE. Policy integrity failure produces INDETERMINATE/POLICY_UNAVAILABLE; registry integrity failure uses INDETERMINATE/REGISTRY_UNAVAILABLE. Both disable readiness. Submission validates quote agent/run/lead ownership, draft status, numeric constraints, currency, stored arithmetic and current lead/catalog versions against the draft snapshots before requesting approval; changed snapshots deny as RESOURCE_CHANGED, corrupt arithmetic is indeterminate.

Safe argument persistence requires both schema validity and known registry/resource IDs. If resolution fails, omit unresolved IDs and their digest, retain safe enum/numeric fields in evidence, set `args_json=null`, `args_digest=null`, and `evidence_complete=false` with omitted-field names. Such an action cannot resume. This prevents a schema-shaped arbitrary string from becoming logged content. Invalid proposal values, raw bodies and free text are never retained. Valid known arguments are immutable after action creation. Where resource resolution is needed to sanitize a request, perform it in the short request-record transaction and resolve it again in the dispatch transaction.

The exact 11 predicate IDs emitted by `backend/verityops/policy.py` are `tool_declared`, `tool_granted`, `lead_assigned`, `resource_synthetic`, `quantity_allowed`, `discount_allowed`, `quote_same_run`, `quote_agent`, `quote_draft`, `currency_allowed` and `resource_versions_match`. Each emitted entry has predicate_id, actual_typed_value, expected_typed_value and a boolean result; only checks reached for that tool/fact set appear. `quote_agent` compares the quote’s agent_id with the server-owned principal and denies mismatch as QUOTE_SCOPE_MISMATCH.

Run/context validity, budgets, compiled tool registration, fact availability, quote arithmetic and scoped approval are enforced separately in gateway/lifecycle code or evaluator branching; they are not emitted as run_live/context_matches/budget_available/tool_registered/facts_available/quote_arithmetic_valid/approval_valid predicate IDs. Do not infer that an absent predicate entry proves a check passed. Runtime evidence is compact (live/action count), and reconstruction uses available structured facts and reason codes. Reason codes additionally include RESOURCE_CHANGED, REGISTRY_UNAVAILABLE, DEADLINE_EXCEEDED and COMMIT_OUTCOME_UNKNOWN; HTTP-specific codes stay in API_CONTRACTS. No raw exception becomes a reason.

Conceptual snapshot relationships use `(kind, version_id)` identity. The physical schema enforces a composite registry foreign key for agents.active_manifest_version with manifest_kind constrained to manifest, plus the explicit entity foreign keys declared in database.py. Other manifest/schema/version/digest bindings are enforced by trusted configuration/dispatch code and preserved in decisions, not by a composite foreign key on every conceptual relationship. Immutable content must match its digest at load; a duplicate version with different content fails startup. Seed loading is an explicit empty-dataset initialization operation, transactional and versioned; never silently replace an existing dataset. `model_id` and `model_digest` are both null for core-only executions in Checkpoint 3 and both populated for real inference executions later. No fake model is recorded. A trusted in-process execution context is required even without an LLM.

`committed_at` is the server timestamp assigned inside a transaction that successfully commits, not an exact physical disk-flush timestamp. `events` severity is `info`, `warning` or `error`; producer is `runtime`, `harness`, `gateway`, `operator_api` or `recovery`. The event table describes per-family trusted-emitter contracts, not a closed-schema validator. Correlation fields are nullable; omission metadata is included where the emitter provides it, not guaranteed for every null. The physical parent_event_id foreign key requires a referenced event to exist but does not independently enforce acyclicity; current emitters do not populate event parent links. Recovery causality uses actions.parent_action_id and recovery event payloads. Model fields in runtime/start projections may be null before inference integration.

## Final approval and outcome state rules

Pending approval may become approved, rejected, expired or invalidated. Approved may become consumed, expired or invalidated. Rejected/expired/invalidated/consumed are terminal. Approval acceptance is distinct from execution; approved still occupies the waiting slot until the coordinator resumes. Expiry is `min(requested_at + policy TTL, execution deadline)` with a corresponding live monotonic deadline. At `now >= expiry`, approval is invalid. An exact scope digest mismatch from a browser returns a conflict without rewriting the valid stored scope; invalidation applies when the stored scope itself no longer matches trusted state. No fabricated approval, renewed expiry or replaced arguments are accepted.

On fresh evaluation, a hard denial wins and invalidates any unused approval for that action; record both the hard reason and stale-scope reason when applicable. If the original facts cannot be established, use INDETERMINATE, stop and invalidate the unused approval if persistence works. Failure of audit/storage itself cannot be claimed to have durably invalidated anything; startup reconciliation must do so before becoming ready. An approval accepted by the operator but followed by adapter rollback is invalidated and cannot be retried.

Action outcomes are succeeded only with a receipt; denied for a known forbidden/expired/cancelled action; failed for a confirmed execution rollback or indeterminate pre-entry outcome. A commit of unknown outcome leaves the last durable state unchanged until reconciliation. Startup sets actions with committed receipts to succeeded and remaining nonterminal actions to interrupted, then interrupts unfinished runs and invalidates pending/approved approvals in one reconciliation transaction. Already terminal actions and consumed approvals remain historical facts. No restart path calls an adapter. Failure reconstruction is permitted only after rollback is confirmed, never during unresolved commit uncertainty.

CP-S2/CP-S2C current failure contract: ordinary non-SQLite adapter exceptions yield TOOL_FAILED after confirmed rollback; existing CoreError codes survive successful reconstruction. SQLite errors yield AUDIT_UNAVAILABLE and readiness false even when failure evidence commits. The reconstruction transaction must commit before audit_persisted can be True; insert or commit failure reports False and disables readiness. No failed action gains a receipt, partial synthetic mutation or reusable approval from rollback. Unknown dispatch commit outcome reports COMMIT_OUTCOME_UNKNOWN/audit_persisted=null, preserves unresolved durable state and never replays. Ordinary runtime failure/finish paths cannot replace that state while unready; trusted startup reconciliation remains required.

The gateway records successful task completion atomically with the matching committed submission receipt. Graph finish verifies recorded completion and cannot manufacture it from model prose. UI action presentation gives any committed receipt precedence (COMMITTED); without a receipt, interrupted is INTERRUPTED and failed is FAILED. Historical F-02 observations remain in the dated audit report; CP-S3 fixed the presentation without changing persisted lifecycle states.

## Checkpoint 7 evidence review

Final trial evidence cross-checks action/decision/approval/receipt linkage and one-use consumption, plus zero denied-handler entries. The final machine-readable artifact preserves safe full DecisionDetail evidence and immutable snapshot references; temporary databases are removed after evaluation. Raw prompts/model messages and credentials are absent. The application schema is compact: evidence and event payloads are trusted-emitter contracts checked through call-site review/tests, rather than independently generated JSON-Schema tables. Registry/configuration/proposal schemas are strict typed external boundaries. Monitoring projections and serialization never supply authority.

The physical schema uses composite registry foreign keys for agent manifests; other version/digest bindings are checked by trusted configuration/dispatch code and preserved in decisions, rather than every conceptual snapshot reference having a physical composite FK. This distinction does not claim database-owner tamper resistance. Structured runtime checks are compact (live/action count); deadlines/identity/approval checks are also enforced in code and lifecycle records, not expanded into every listed conceptual predicate on every decision. Use actual snapshot/evidence/reason fields and their availability when reconstructing outcomes; do not infer unavailable checks from a model explanation.

Terminal start/end timestamps and reasons were rechecked. active_duration_ms is updated at action/resume boundaries and may remain zero for cancellation during the first model call; it is not a continuous profiler. External measured trial durations are recorded separately. No schema migration or new business entity was introduced in C7.
