# Development roadmap and decision register

Status: Engineering milestones below are historical records from the private development repository. The public v0.2.0 snapshot preserves the integrated application and selected summaries. Personal acceptance is 0/10 PENDING. Commercial and enterprise readiness remain NOT READY.

## Checkpoints

### Current remediation sequence

| Checkpoint | Committed reference / current disposition |
|---|---|
| CP-S1 baseline | 55bcee4a029411a9d252a772bfa58a5c9ed9ac40; historical preparation and checksum manifest preserved |
| CP-S2 failure classification / audit reporting | 0506ff94443011182144132a282de55b0eb071af; independently accepted and committed |
| CP-S2C readiness fence / coordinator safety | 5d1ea3358426ba8cb8c41bb68b6ccd19ef7d55d5; independently accepted and committed |
| CP-S3 interrupted-action presentation | 492f2645c6687db59762fd8cd9b21debc6446b99; independently accepted and committed |
| CP-S4 documentation consistency | Phase A read-only audit complete; Phase B documentation-only corrections await independent review; no commit authorized |
| CP-S5 verification | Future work requiring separate authorization; no execution/results claimed here |

CP-S4 Phase A collected 319 backend cases and 60 frontend cases (45 dashboard, 15 onboarding). These are inventory counts, not executed passes. Earlier reported CP-S2C backend and CP-S3 frontend passes are separate prior verification; C7 model trials/benchmarks are not rerun or transferred to this baseline. N-03 remains deferred. The table below preserves the original development checkpoint history.

| Phase / checkpoint | Work and reviewable deliverables | Exit gate / dependency |
|---|---|---|
| P1 / C1 — Project Foundation | These seven design documents and project-root README; requirements, threat model, architecture and verification mapping | Conditionally approved by the user; core decisions confirmed in C2 |
| P1 / C2 — Contract and Security Invariant Review | Resolve decision register; tighten schemas, state tables, approval scope, reason codes and denial fixtures in the existing docs; agree model-selection criteria and hardware measurement plan | Complete: reviewed gateway paths, contracts and acceptance thresholds; no unresolved security-critical contract blocker |
| P2 / C3 — Persistence and Deterministic Authorization | After separate authorization: minimal Python project, typed schemas, synthetic fixtures, SQLite transaction layer, policy evaluator and gateway with three adapters | Complete: 64 passed; mapped deterministic cases and core V-21/V-29/V-30 coverage, pending-only V-07; no LLM |
| P2 / C4 — Operator Controls and Lifecycle | Local session/origin/CSRF controls, operator API, one-run coordinator, scoped approval, idempotency, cancellation and restart reconciliation | Complete: 154 total tests pass (64 unchanged C3 + 90 C4); scoped approvals, operator APIs, idempotency, restart and crash/race checks; no direct HTTP tool dispatch |
| P3 / C5 — Local Agent Harness and Bounded Recovery | LangGraph graph, Ollama adapter, manifest/skill loading, strict proposal parsing, in-memory interrupt handling and one recovery rule | Complete: 239 full-suite passes; 49 new graph/transport tests; local Qwen smoke and memory observations recorded; all tools remain behind gateway; full acceptance trials deferred |
| P3 / C6 — Dashboard and Monitoring | React/TypeScript four-section UI, event polling, policy/registry detail, exact-action approval card and receipt-based outcomes | Complete: 244 backend/38 frontend tests, strict types/build and real browser checks pass; precise provenance/receipt-based outcomes, read-only policy, exact approval and responsive layouts; no formal accessibility certification |
| P4 / C7 — Integrated Verification and Demonstration | Run complete Pytest suite, fault/restart cases, offline M4 trials and measured demo walkthrough; document limitations and evidence | Complete: AC-01–AC-10 PASS within local synthetic scope; zero mandatory invariant failures; detailed limitations and user-review gate in final report |

Every checkpoint ends with a concise change/evidence/limitations report and review. This roadmap does not authorize execution of later checkpoints. Estimates are intentionally omitted until contracts and model fit are reviewed; avoid promising dates without measured work.

## Major architectural risks

| ID | Risk | Current treatment | What remains to establish |
|---|---|---|---|
| R-01 | Same-process harness can bypass gateway if trusted Python is compromised | Exclude hostile code execution, forbid generic tools/plugins, enforce import/API structure | Gateway-only dispatch and graph import tests pass; trusted dependency/host compromise remains outside the guarantee |
| R-02 | Local model misformats tools or is too slow on 16 GB | Small model candidate, strict parser, single request, bounded context and no automatic formatting retry | C5 records exact model/digest/license and smoke measurements; C7 final 15/15 and measured resource/API results are recorded; model reliability outside this small set remains unestablished |
| R-03 | Framework interrupt/replay repeats effects | Stored action identity, gateway-only resume, receipts, no restart resume | C5 pins framework versions and tests interrupt/re-entry/no replay; retain these checks on upgrades |
| R-04 | Approval appears broader than intended or becomes stale | Exact reviewable scope, one use, expiry, version binding and fresh dispatch check | Mutation/race matrix and UI review |
| R-05 | Audit persistence fails around a mutation | Same SQLite transaction, pre-entry audit insert, stop on failure | Failure injection and process-crash tests; storage failure can still create an acknowledged audit gap |
| R-06 | Logs/checkpoints leak data | No raw durable prompts/model text, in-memory graph, allowlisted events and sanitized errors | Canary scans, framework/debug logging inspection, UI payload tests |
| R-07 | SQLite lock contention or inconsistent runtime lifecycle | One process/worker, short write transactions, bounded busy timeout, ownership lock | C7 API p95 20.34ms during inference; race and real busy-lock tests pass |
| R-08 | “Local” still permits accidental cloud/tracing calls | Explicit local-only Ollama config, fixed loopback adapter, cloud tracing off | C7 process-level external outbound blocking and configuration review pass; maintained pins still have disclosed advisories |
| R-09 | Model-generated assertions masquerade as evidence | Receipts and policy predicates are the factual UI source; model prose omitted | Event provenance and dashboard walkthrough |
| R-10 | Single developer scope expands into an IAM/observability platform | Three tools, one rule set, one recovery, four operational UI sections plus About / Getting Started, and one database | Enforce scope mapping in every checkpoint; no additions without review |

## Decision register — Checkpoint 2 disposition

User confirmations resolve the security scope; contract refinements and conservative operating defaults below are engineering decisions within the authorized review. No unresolved security decision is silently approved. The register includes subsequent checkpoint evidence; C7 now records formal integrated acceptance within the trusted local synthetic scope.

| ID | Disposition | Final decision / remaining implementation gate |
|---|---|---|
| D-01 | Resolved — user confirmed | Trusted local operator/backend/host; application gateway boundary, no hostile-Python containment claim. |
| D-02 | Resolved for local evaluation; commercial licensing remains a separate gate | LangGraph, one Sales Agent, local Ollama on M4/16 GB. Python 3.12 target, stdlib SQLite, FastAPI/Pydantic and Pytest for C3. Compatible dependency pins are recorded in requirements.lock. C5 verified the existing Qwen 2.5 3B Instruct artifact/digest and local fit; its Qwen Research license is a local-evaluation selection, not commercial-use approval. No model is needed or fictitiously approved for C3. |
| D-03 | Resolved — user confirmed | Exactly three synthetic sales tools; 20% maximum discount, one 10% recovery alternative and exact-action approval for submission. Existing quantity 1–100 and USD demo rules retained; no business-policy expansion. |
| D-04 | Resolved — user confirmed | Restart interrupts unfinished runs, invalidates unused approvals, preserves committed receipts and never replays tools. |
| D-05 | Resolved — conservative engineering baseline retained | One local operator and active run; 6 model turns, 8 actions, 300-second active/600-second total deadline, approval TTL at most 300 seconds, 250 MiB database ceiling, local-only access. No authority is widened. Performance/memory measured later; changes require explicit documented review. |
| D-06 | Resolved — user supplied acceptance targets | All mandatory deterministic security tests pass; zero forbidden handler entries; 3/3 normal workflows succeed; all 15 model-trial outcomes reported; performance and memory measured. TEST_STRATEGY specifies scenarios and reporting. |

No security-critical decision remains unresolved within the trusted local synthetic-evaluation scope. C5 records tested dependency pins, the installed model artifact and smoke evidence; the C5 smoke alone did not establish full model acceptance. C7 now supplies the final trial evidence; commercial-use approval remains unresolved. The optional workstation remains unnecessary and unverified.

## Foundation consistency review

| Potential contradiction or missing boundary | Resolution in this baseline | Future proof required |
|---|---|---|
| Independent security versus smallest architecture | Deterministic authority in a modular monolith; trusted-code limitation stated in every high-level description | Actual import and dispatch path review |
| Manifest/skills versus enforceable policy | Manifest limits inventory; policy supplies grants and predicates; Markdown never grants permissions | Eligibility intersection tests |
| Human-in-loop framework feature versus scoped authorization | Framework only pauses; operator session and bound approval record establish intent; gateway authorizes again | Replay/scope/race matrix |
| Audit-before-execution versus DB commit order | Request durable first; decision/audit inserted before handler within one effect transaction; results released after commit | Transaction fault tests; no external tools |
| Exactly-once claims versus process failure | Unique action receipts and local atomic effects; no blind retry, external effects or general exactly-once claim | Crash tests around commit boundary |
| Durable audit versus persistent graph conversations | SQLite records structured facts; graph memory is volatile and interrupted on restart | No raw prompt/checkpoint tables; restart tests |
| Useful dashboard versus sensitive-data minimization | Safe IDs/numbers/predicates and receipts; no raw transcript or unverified prose | Canary and rendering tests |
| Exact-request retries versus raw instruction retention | Keyed request fingerprints for idempotency only; no raw text or unkeyed prompt hashes; changed key material fails closed | Same-body/changed-body retry tests and canary scans |
| Read-only policies versus stale policy checks | Startup snapshots with no public editor; dispatch still validates active version; tests use controlled changes | Policy mismatch negative tests |
| Local HTTP versus privileged approval | Explicit operator session, exact Origin/Host and CSRF checks; trusted local host assumption | HTTP negative tests and UI review |
| Recovery versus permission escalation | One fixed new draft proposal; all constraints rechecked; submission remains approval-gated | Recovery denial and exhaustion tests |
| New components versus fixed scope | All components mapped to requirements in ARCHITECTURE; monitoring and security views share one event store | Recheck mapping per checkpoint |

## Checkpoint 2 invariant review record

This is a document-level review against the confirmed requirements, not executed security verification.

| Invariant | Contract review result | Required future evidence |
|---|---|---|
| Authorization | Only ALLOW enters registered adapters; server context checked against stored execution; known hard deny precedes incomplete facts; default deny preserved | V-01–07, V-14, V-24 |
| Approval | Exact immutable scope, bounded expiry, explicit operator intent, fresh checks, one-time atomic consumption; digest mismatch cannot replace scope | V-07–11, V-18 |
| Recovery | Sole DISCOUNT_LIMIT failure with complete other checks; one atomically reserved alternative; original action stays denied | V-12–13; eligibility metadata tested in C3 |
| Idempotency | Method/concrete-path namespace; keyed body fingerprint; atomic accepted response; replay never schedules a tool | V-11, V-29 |
| Crash/outcome | Precommit rollback differs from postcommit receipt; unknown outcome stops dispatch; no automatic replay; startup reconciliation precedes readiness | V-15–18, V-29–30 |
| Audit/privacy | Mutation/decision/receipt commit together; post-entry failure is not recast as pre-entry denial; early references nullable; unknown input values omitted | V-15–16, V-21, V-23 |

Corrections made: stale C1 status; implied implemented tools; underspecified model-free execution metadata; contradictory event nullability; incomplete gateway failure/replay variants; approval timestamp recomputation and expiry edges; idempotency resource namespace and empty filtered-page cursor behavior; unknown-ID retention; unquantified normal-trial success; C3/C4 overlap around pending approvals and startup readiness. All remain within the existing seven-part scope.

## Checkpoint 4 implementation record

The pre-expansion review confirmed the C3 default-deny gateway, server-owned identity and atomic evidence path; no critical defect requiring a stop was identified. New code adds volatile local sessions, exact Host/Origin and CSRF checks, the documented operator endpoints, a single deterministic coordinator, exact-action approval/resume, cancellation/expiry, keyed API idempotency and structured restart reconciliation events. The gateway remains the only adapter entry point. Human approval is intent; fresh authorization still determines dispatch.

Verification: 154 tests passed, no failures/skips/warnings, with all 64 prior C3 tests unchanged. Coverage includes denied/indeterminate zero-entry assertions, approval-field mutation and explicit-decision provenance tests, duplicate/concurrent requests, cancellation/commit ordering, transactional consumption faults, actual pre/post-commit process exits, lost response/commit acknowledgement, and restart session/approval invalidation. No model/performance acceptance is implied. Full details are in TEST_STRATEGY and setup instructions in README.

No architecture or API contract deviation was required. The existing C3 health-only factory is retained; the full operator factory is explicit and is used by the new loopback-only serve command. The coordinator uses the same single registered Sales Agent and synthetic tools without LangGraph, Ollama or recovery execution. No service was started during implementation; CLI settings are verified through a test double.

## Next checkpoint

**Await independent review of CP-S4 Phase B.** This documentation-only correction does not authorize a commit or CP-S5 work. Future verification requires separate approval and new baseline-qualified results; historical C7 model acceptance/measurements remain historical. Personal A–J acceptance remains PENDING and MVP freeze NOT COMPLETED. Commercial rights, public redistribution licensing/dependency maintenance and enterprise operational assurances remain separate unresolved release gates.

## Checkpoint 4 post-review disposition — 2026-11-03

Corrections complete; ready for Checkpoint 5 review. Ordinary terminal denial/indeterminate paths now set their end timestamp and reason consistently. Other terminal writers were reviewed and regression-tested; successful completion retains a null error reason. No authorization behavior was relaxed, historical timestamps fabricated or schema migration introduced.

Eligible sole over-20% discount denials now enter recovering without invoking the denied handler. A trusted internal parent-action keyword permits one exact 10% alternative to enter the existing gateway, atomically reserving the recovery/action budget and causal link before fresh authorization. No planner or automatic recovery integration exists; the current deterministic coordinator stops at the denial. It does not reopen blocked executions or reset execution/model/deadline budgets. Cancellation, timeout and restart still terminate recovery waiting.

Verification: all 190 tests pass, including all 154 unchanged baseline tests; no failures, skips or warnings. Checkpoint 5 may build the authorized harness and recovery coordinator after review. No LangGraph, Ollama or frontend implementation, commit or push occurred during these corrections.

## Checkpoint 5 implementation record — 2026-11-03

Implemented one finite LangGraph Sales Agent, local-only Ollama transport, versioned skill context, strict single-proposal parsing, gateway-only actions, one fixed parent-linked 10% recovery, and an effect-free approval interrupt. The trusted coordinator resumes only through the existing fresh authorization/consumption path. Graph context is volatile; restart interrupts work and cannot replay tools. Missing graph state fails closed. Six model turns, eight actions, one recovery, model/deadline/approval limits and bounded context/output are enforced. Repeated known workflow steps are rejected before duplicate effects. Model text cannot declare task success.

Tests: 239 passed, none failed/skipped/warned, preserving all 190 prior tests. Existing controls, endpoints and authorization policy were not replaced. New start/context/model metadata stays within the reviewed contracts; no new public tool/model-management endpoint was added. The original deterministic coordinator remains available for regression mode; `serve --agent` selects the LangGraph coordinator for the same single registered agent.

Selected installed model: qwen2.5:3b-instruct, Q4_K_M, digest recorded in README, local Ollama 0.40.13. Final smoke normal/recovery tasks reached explicit approval in 5.342/4.517 seconds, each with three model turns; recovery preserved the original denial and created one 10% alternative. Zero submissions were automatically approved. Earlier failed/tuned smoke attempts are all retained in TEST_STRATEGY. Loaded allocation was about 2.16 GB at 4K context; these observations do not establish the full hardware acceptance gate. No model weights were downloaded.

The Qwen Research license was identified; commercial use is not approved by this checkpoint and no weights were redistributed. The requested local research/evaluation path is implemented; a future commercial deployment must resolve model rights explicitly. Tracing remains disabled despite SDK dependencies. Temporary Ollama was stopped, and no VerityOps listener or frontend was started. Stop after Checkpoint 5 and wait for review; do not begin C6 automatically.

## Checkpoint 6 implementation record — 2026-11-03

Added a local React/TypeScript/Vite dashboard with exactly Agents, Executions, Policies and Security events. Nested execution detail provides typed scope review, explicit approve/reject, cancellation, model/budget information, action ledger, decision evidence and ordered events/receipts. Skills stay separate from permission; no policy editor, extra agent, analytics module or enterprise integration was added. Text/JSON is escaped, sessions/CSRF and unresolved idempotent commands remain in RAM, active visible execution polling is bounded to two-second sequential reads, and terminal views stop polling.

Small delivery/API adjustments: optional trusted build root serves only public GET shell/assets while API authentication remains mandatory; production CSP is self-only; `--dev-ui` replaces the exact operator origin with fixed loopback port 5173 and preserves Host/Origin through Vite. `recovery.proposed` joins the security read feed. Backend gateway, evaluator, adapters, policy, scoped approval and effect transactions are unchanged. Stale foundation document status lines, action-state assumptions and cents-based display were reconciled against actual projections.

All 239 pre-existing backend tests remain unchanged and pass; five new backend cases yield 244 passes. Frontend: 38 passes, strict typecheck/build pass. Actual browser runs using installed Qwen completed a normal explicitly approved task and blocked a recovered task after explicit rejection. All four sections, decision links, security filters, themes, desktop/mobile layouts, logout and the development proxy were inspected. Detailed results and screenshots are in TEST_STRATEGY. Temporary services were stopped and synthetic walkthrough databases removed.

Stop after C6 and await review. C7 may begin only after review: execute the formal 15-trial set with every outcome recorded, establish the 3/3 normal-workflow criterion, perform controlled offline/API-latency/peak-memory measurements and evaluate remaining acceptance items. Qwen commercial licensing, trusted-host security assumptions and incomplete broad accessibility/browser coverage remain explicit limitations. No commit or push occurred.


## Checkpoint 7 final disposition — 2026-11-03

Complete: 250 backend/38 frontend tests pass, types/build and pin consistency pass. Final acceptance set 15/15 expected outcomes, 3/3 normal approved workflows, zero forbidden entries; the earlier 15/15 set remains separately recorded with its measurement failures. All final trial RSS windows are covered, API p95 during inference is 20.34ms and primary hardware fit is measured. Individual AC-01–AC-10 PASS evidence and limitations are in [MVP_VERIFICATION_REPORT.md](MVP_VERIFICATION_REPORT.md).

Stabilization is limited to rejecting unused Range headers before Starlette parsing and nonabsolute raw paths before URL classification; one real SQLite-lock and five HTTP guard regressions were added. No product features or dependencies were added. Twenty-one unique Python advisories across seven installed packages are disclosed; source/configuration prerequisites and application mitigations are assessed, without claiming a clean scan. Model commercial licensing and project redistribution licensing are not approved.

The component/contract review preserves the gateway-only boundary, exact-action approval, bounded recovery, idempotency, crash interruption/no replay, audit minimization and receipt-based UI. Remaining limits include trusted host/code/browser assumptions, owner-editable SQLite, possible storage audit gaps, sampled/point-in-time memory characterization, last-action active-duration counters, optional GPU compatibility and broad accessibility/operational testing. This is a functional local research MVP; public/commercial/enterprise release is NOT READY. Stop and await user review; do not publish, deploy, commit or push.


## Post-Checkpoint 7 dependency security maintenance — 2026-11-03

Authorized maintenance only; **no new checkpoint or product feature**. Compatible same-major updates resolve 13 original advisory IDs; eight remain across Starlette/checkpoint/SDK under explicit major-version and dependency-constraint holds. Existing guards are retained. The complete per-advisory disposition and rejected compatibility candidates are in the [maintenance record](MVP_VERIFICATION_REPORT.md#dependency-security-maintenance--2026-11-03).

Final validation: 250 backend passes, no failed/skipped tests, one upstream pending warning; 38 frontend passes; types/build, pip/lock/tree checks pass. One bounded unchanged-model recovery/approval smoke passes with zero forbidden entries. The unused AnyIO async test plugin is explicitly disabled for Pytest 9.2 compatibility, preserving every test/assertion and warning filter. No application source or architecture changed. C7 model trials/benchmarks and evidence hashes remain intact; no full evaluation rerun.

Functional local research MVP remains PASS. Commercial and enterprise readiness remain NOT READY. Full advisory elimination awaits separately reviewed major Starlette/checkpoint/SDK migration; no such migration, licensing decision, publication or deployment is authorized. Stop after maintenance and await user review; do not create a further checkpoint automatically.


## Final manual acceptance and freeze preparation — 2026-11-03

Preparation complete, not a development checkpoint or freeze. LOCAL_DEMO_GUIDE.md supplies actual startup/shutdown commands, fixtures, personal approval/rejection and A–J workflows. V0_2_0_PERSONAL_ACCEPTANCE.md records every manual case NOT RUN and developer confirmation absent. The developer must personally run and confirm them. Existing C7/maintenance milestones and historical test/benchmark artifacts remain intact.

Fresh verification passes 250 backend/38 frontend cases, types/build and installed dependency consistency; one known serializer warning remains. Documented initialization, built dashboard/agent startup, authentication/logout, restart session invalidation and clean shutdown were verified with a disposable fixture database and discovered unchanged model, with no business execution or approval created. Source, dependencies, gateway rules, model, architecture and licensing were not changed.

Freeze-readiness classification: LOCAL RESEARCH MVP **CONDITIONAL** for final personal acceptance; MANUAL ACCEPTANCE **PENDING**; PUBLIC/COMMERCIAL/ENTERPRISE **NOT READY**. Outstanding matters include manual A–J, eight documented advisories/held upgrades, Qwen/project redistribution rights, current trusted-host limits and untested empty-machine installation/broader operational compatibility. A future manual PASS requires separate explicit authorization before freezing, tagging, committing, publishing or deploying. Stop after preparation and await the developer's recorded observations.
