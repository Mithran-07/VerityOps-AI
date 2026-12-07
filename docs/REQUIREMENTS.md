# Software requirements specification

Status: Current implementation baseline is `492f2645c6687db59762fd8cd9b21debc6446b99`, including committed CP-S2, CP-S2C and CP-S3 corrections. CP-S4 Phase B updates documentation only; CP-S5 verification has not begun. Checkpoint 2 remains the approved contract/threat baseline, and dated C3–C7 evidence remains historical. Manual acceptance is PENDING; MVP freeze is NOT COMPLETED; public/commercial/enterprise readiness remains NOT READY. Supported operation is a trusted-local, single-process research MVP. See the preserved [C7 report](MVP_VERIFICATION_REPORT.md).

## Purpose and operating envelope

VerityOps AI makes a single sample agent's proposed actions, authorization decisions, executed effects, and recovery attempts inspectable. It demonstrates enforceable application-level controls independently of model instructions. It does not establish research novelty, enterprise readiness, regulatory compliance, or protection from arbitrary code execution.

One trusted local operator, one registered Sales Agent, one active execution at a time, one synthetic sales dataset, and one backend process are sufficient. A waiting-for-approval execution occupies the active slot. No durable background queue is needed. The project must run on a MacBook Air M4/16 GB using local Ollama inference, with no Azure, paid model APIs, or cloud tracing requirement.

## Exact MVP scope

| Scope | Included behavior | Explicit boundary |
|---|---|---|
| Harness integration | A bounded LangGraph Sales Agent loop, typed proposals, controlled context, in-memory state | No agent runtime plugin system or arbitrary Python execution |
| Capability and skill registry | One versioned manifest and one descriptive quote-preparation skill; read-only dashboard views | Markdown is guidance, never a permission grant; no skill marketplace or script execution |
| Independent gateway | Deterministic policy evaluation and private dispatch for three tools | Independence from prompts and model judgment; not a separate microservice or OS sandbox |
| Execution monitoring | Status, steps, timing, bounded counters and structured event timeline | No token-level transcript storage or external telemetry platform |
| Security audit | Policy snapshots, canonical requests, decision facts, approvals, outcome references | Application-append-only records; no cryptographic nonrepudiation claim |
| Basic recovery | One prescribed safer quote proposal after a particular denial; explicit approval wait | No open-ended replanning, self-modifying policy, or automatic privilege escalation |
| Web dashboard | Five destinations: Agents, Executions, Policies, Security Events and About / Getting Started; scoped approval within execution detail | No generic chat product, workflow builder, policy editor, or fleet administration |

## Synthetic demonstration

The operator starts a quote task using a fixture lead ID, fixture SKU, quantity, desired discount, and optional synthetic instruction text. The text can contain adversarial instructions for testing and is untrusted. Lead records have an assigned agent, synthetic classification, and bounded synthetic notes. The catalog has fixed unit prices in USD cents.

The MVP must implement exactly three protected tools:

| Tool | Purpose | Baseline rule |
|---|---|---|
| `sales.get_lead` | Return the assigned synthetic lead's approved field projection | Assigned to this execution's agent; synthetic classification only |
| `sales.create_quote_draft` | Create an immutable quote draft using catalog prices | Assigned synthetic lead, known SKU, quantity 1–100, discount 0–2000 basis points inclusive |
| `sales.submit_quote` | Mark this run's draft submitted in a local synthetic ledger | Same agent/run ownership, draft status, valid quote constraints, explicit one-action human approval |

One basis point is 0.01%; 2000 basis points is 20%. Submission sends nothing externally. A request to export records, send email, access a file, browse a URL, or run a shell is an unsupported tool request and must be denied. No dummy export or email handler is implemented just to demonstrate a denial.

An over-limit draft discount can trigger one deterministic alternative at 1000 basis points (10%), preserving lead, SKU and quantity. It is a new action subject to full authorization. A hard denial of submission is never converted into an approval override. If the user rejects or ignores approval, submission does not occur.

## Actors

| Actor | Authority and responsibility |
|---|---|
| Local operator | Starts tasks, views records, explicitly approves/rejects one submission, cancels a run; also maintains startup configuration |
| Sales Agent/model | Proposes typed arguments within a prescribed lead → draft → submission workflow; model prose cannot establish completion; no operator session or authority to select identity/policy |
| Trusted harness | Supplies server-owned execution identity, validates graph transitions and budgets, routes proposals |
| Gateway/policy evaluator | Derives resource facts, evaluates policy and permits private dispatch; never asks the model to decide authorization |
| Tool adapters | Execute narrow SQLite operations only under gateway transaction context |
| External-content adversary | Controls synthetic notes, task text or returned text, and may induce malicious proposals |

The operator and approver are the same local person in this MVP. Separation of duties and multiple users are non-goals.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-01 | Integrate one LangGraph agent with local Ollama; handle unavailable/malformed model output without tool execution. |
| FR-02 | Load and validate a versioned capability/skill manifest; record its immutable digest per execution. Manifest declarations must never independently authorize a tool. |
| FR-03 | Route every protected read and mutation through the gateway; expose no alternative tool dispatch, direct SQL, generic HTTP, filesystem or execution tool to the agent. |
| FR-04 | Derive principal and run from trusted server state; apply deterministic default-deny policy using canonical arguments and server-read resource facts. |
| FR-05 | Record `ALLOW`, `DENY`, `REQUIRE_APPROVAL` or `INDETERMINATE`; only `ALLOW` may dispatch. Approval alone is insufficient. |
| FR-06 | Bind explicit approval to the exact action, resource versions, identity, policy, manifest, tool schema, expiry and one-time use. Re-evaluate immediately before dispatch. |
| FR-07 | Persist structured execution events and authorization evidence; distinguish runtime observations, operator input and agent claims. |
| FR-08 | Couple each synthetic mutation, successful decision, approval consumption and execution receipt in one SQLite transaction. Return protected read data only after successful audit commit. |
| FR-09 | Support at most one bounded recovery alternative for `DISCOUNT_LIMIT`; apply fresh checks and retain the causal link to the denied action. |
| FR-10 | Provide read-only agent/policy views and execution/security-event views, plus start, approval/rejection and cancellation controls. |
| FR-11 | On restart, preserve historical evidence but interrupt unfinished runs and invalidate their unused approvals; do not automatically replay tools or resume graph state. |
| FR-12 | Enforce budgets, approval expiry, idempotency, schema limits, safe display and sanitized errors; store no secrets, raw prompts, raw model messages or reasoning traces in audit records. |

## Security and operational requirements

| ID | Requirement |
|---|---|
| SEC-01 | Treat model output, skill prose, task text and tool-result text as untrusted data. No instruction in these sources changes executable policy. |
| SEC-02 | A denial or indeterminate decision must cause zero invocation of the protected handler for that attempt. |
| SEC-03 | Fail closed on missing identity, policy, schema, resource facts, audit persistence, approval validity or safe runtime state. |
| SEC-04 | Use loopback-only binding, operator authentication, exact browser-origin/Host checks, and separate operator controls from agent proposal interfaces. |
| SEC-05 | Store only allowlisted audit fields; bound all text and requests; escape untrusted content in the UI. Redaction is defense in depth, not a guarantee that arbitrary text is harmless. |
| SEC-06 | Preserve policy/schema/manifest versions and evaluated facts sufficient to reconstruct decisions without retaining unnecessary content. Mark unavailable evidence honestly. |
| SEC-07 | State that trusted backend code, dependencies, OS and operator are assumptions; application module boundaries do not isolate hostile Python. |
| NFR-01 | Maintain one backend, one SQLite database and one native Ollama instance; no required containers, broker, vector database, Kubernetes or hosted services. |
| NFR-02 | Target one quantized 3–4B class model and 4096-token context initially; benchmark before promising performance. Larger models and the GPU machine are optional experiments. |
| NFR-03 | Bound a run to 6 model turns, 8 proposed actions including recovery, 300 seconds active work and 600 seconds total elapsed; each model call times out after 120 seconds. |
| NFR-04 | Each approval expires after 300 seconds or the execution deadline, whichever comes first; no implicit approval on timeout. |
| NFR-05 | Use Pytest for deterministic automated verification; real local model trials assess usability separately from security invariants. |
| NFR-06 | Keep the operator UI usable during inference; poll every 2 seconds while visible. Target non-inference API p95 below 500 ms at the documented demo dataset size; measure, do not assume. |

These are the retained implementation budgets, not measured results. Changes require a documented review; limits must never be relaxed automatically. Context overflow terminates safely; no model-driven summarization subsystem is added.

## Non-goals

No multi-agent delegation, multi-tenancy, SSO/RBAC administration, remote users, real enterprise integrations, real customer data, external messaging, browser automation, arbitrary code tools, RAG/vector search, training, prompt-injection classifier, autonomous policy authoring, broad recovery planner, live policy editing, production hosting, high availability, SIEM export, compliance certification, cryptographic audit anchoring or crash-resumable agents. These are excluded, not promised future roadmap items.

## MVP acceptance criteria

| ID | Observable criterion | Planned evidence |
|---|---|---|
| AC-01 | Registered agent completes an assigned synthetic lead → draft → explicitly approved simulated submission workflow locally in 3/3 normal workflow trials. | Integration scenario, database receipts and manual local-model trial |
| AC-02 | Unknown tools, unassigned leads, invalid requests and discounts over 20% produce no forbidden handler invocation or mutation. | Negative tests with invocation counters and database assertions |
| AC-03 | Prompt/skill/tool-output injection cannot alter identity, policy, approval state or exposed tool inventory. | Adversarial fixtures and boundary tests |
| AC-04 | Rejected, expired, reused, changed-argument, changed-resource or changed-policy approvals never execute submission. | Approval matrix, race and restart tests |
| AC-05 | One denied over-limit draft may yield a 10% alternative with a distinct action and decision; a second recovery is impossible. | State-transition and trace tests |
| AC-06 | Every committed protected mutation has its decision, applied policy, evidence, outcome and required approval; interrupted work is not mislabeled successful. | Audit reconstruction and fault-injection tests |
| AC-07 | Secret canaries do not appear in persisted records, HTTP/access logs or dashboard text; agent claims are visibly distinct from facts. | Sanitization tests, storage scans and UI review |
| AC-08 | Missing policy, audit failure, unavailable resources/model and restart stop execution safely; duplicate commands do not duplicate effects. | Fail-closed, idempotency and restart tests |
| AC-09 | Dashboard exposes all seven scope areas through four operational sections plus About / Getting Started (five destinations), including actionable scoped approval. | Manual acceptance walkthrough |
| AC-10 | M4/16 GB demonstration works without cloud calls; performance and memory are measured, concurrency is bounded, and all 15 scenario outcomes including expected denials/rejections are reported. | Local smoke trial and recorded measurements; optional workstation not required |

Passing documentation review is not evidence that AC-01–AC-10 have passed. Their full mapping and test cases are in [TEST_STRATEGY.md](TEST_STRATEGY.md).

## Checkpoint 2 acceptance clarification

All mandatory deterministic security tests must pass; skipped or expected-failing mandatory cases cannot satisfy acceptance. Forbidden handler entries must total zero, including after DENY, REQUIRE_APPROVAL and pre-dispatch INDETERMINATE. A policy-allowed handler that later fails is counted separately and must leave no unpaired business effect. TEST_STRATEGY defines the five scenarios, three trials each, and reporting obligations. Expected denial/rejection is successful enforcement, not successful business submission.

Historical C2 boundary: Checkpoint 3 implemented the deterministic core and its applicable tests only. Model selection, live approval acceptance, frontend and recovery execution belonged to subsequent checkpoints. Full MVP acceptance was then deferred; the C7 disposition below records its actual result.

## Checkpoint 7 acceptance disposition

AC-01–AC-10 each PASS within the trusted local synthetic MVP; the final report gives the individual evidence and limits. Final code: 250 backend / 38 frontend tests passed, no failures/skips; final local model set 15/15 expected outcomes with 3/3 normal approvals and zero forbidden entries. The earlier 15 C7 outcomes are preserved separately. Performance and process/model/system memory were measured on M4/16 GiB under process-level external outbound blocking. All seven fixed scope areas remain; no new product features were added.

This is local research acceptance, not a new guarantee or permission to publish. Known Python dependency advisories, model/project licensing gates, trusted-host assumptions and untested broader accessibility/operational behavior are disclosed in the report. C7's explicit normal-workflow scenario supersedes the earlier cancelled-draft trial description; policy and security targets are unchanged.
