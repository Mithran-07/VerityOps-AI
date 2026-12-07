# VerityOps AI — Showcase Series & Engineering Publication Companion

VerityOps AI is accompanied by a two-part visual engineering video series and a long-form technical article documenting the problem, interface design, deterministic gateway engineering, and isolated concurrency research.

---

## Part 01 — The Product Experience (Published on LinkedIn)

- **Watch on LinkedIn:** [https://lnkd.in/p/gWe8YNpv](https://lnkd.in/p/gWe8YNpv)
- **Format:** `1920 × 1080`, `60 FPS`, `01:37.5` (`97.500s`, `5,850` frames), 100% narration-free kinetic showcase with soundtrack aligned to visual transitions.
- **Thumbnail:** [`docs/media/verityops-part1-thumbnail.png`](media/verityops-part1-thumbnail.png)

### Chapter Timeline

| Timestamp | Chapter | Featured Capability & Screen |
| :--- | :--- | :--- |
| `00:00 – 00:20.8` | **Opening, Product Reveal & Policies** | Obsidian Shield reveal -> Operator Login (`#/login`) -> Agents Workspace -> Read-only Policy Explorer |
| `00:20.8 – 00:40.4` | **Launch, Policy Denial & Recovery** | Start Execution drawer requesting `25%` -> Deterministic `DISCOUNT_LIMIT` denial (`0` handler entries) -> Bounded `10%` recovery child proposal |
| `00:40.4 – 01:00.0` | **Exact-Action Human Approval** | SHA-256 `scope_digest` approval modal (`US$180.02`, lead/SKU/policy versions, `300s` TTL, explicit review checkbox) |
| `01:00.0 – 01:29.4` | **Committed Execution & Audit** | `COMMITTED` submission receipt -> Action Ledger -> Execution Timeline -> Security Events filter -> Dark Studio, `Cmd+K` palette, mobile approval, and `#/about` |
| `01:29.4 – 01:37.5` | **Closing Lockup** | *"VerityOps AI — Intelligence, governed. Trust every action."* + honest trusted-local scope attribution |

> **Media Policy:** Rendered `.mp4` masters and `.wav` stems are deliberately excluded from this Git repository to keep repository clones fast and clean.

---

## Part 02 — The Engineering Behind Trust (Pending LinkedIn Publication)

- **Publication Status:** **Rendered locally — LinkedIn post pending.** No external video URL is linked until published.
- **Format:** `1920 × 1080`, `60 FPS`, `02:56.5` (`176.500s`, `10,590` frames), narration-free technical deep dive.
- **Preview Asset:** [`docs/media/verityops-part2-thumbnail.png`](media/verityops-part2-thumbnail.png)

### Architectural Diagrams Included in This Repository

- [`docs/media/diagrams/01-system-architecture.png`](media/diagrams/01-system-architecture.png) — Seven-layer boundary separating Untrusted LLM Proposals from Trusted Execution & SQLite Evidence.
- [`docs/media/diagrams/02-deterministic-authorization.png`](media/diagrams/02-deterministic-authorization.png) — Pure 11-predicate evaluation over trusted database facts (`ALLOW`, `DENY`, `REQUIRE_APPROVAL`, `INDETERMINATE`).
- [`docs/media/diagrams/03-execution-lifecycle-scope.png`](media/diagrams/03-execution-lifecycle-scope.png) — Single-use SHA-256 approval scope card and pre-dispatch revalidation (`APPROVAL_STALE`, `RESOURCE_CHANGED`).
- [`docs/media/diagrams/04-transaction-integrity.png`](media/diagrams/04-transaction-integrity.png) — Single SQLite `BEGIN IMMEDIATE` transaction unifying private `_Permit` execution, single-use approval consumption, durable `tool_receipts`, and append-only audit events.
- [`docs/media/diagrams/05-validation-matrix-auth.png`](media/diagrams/05-validation-matrix-auth.png) — Adversarial validation across policy bounds, stale resources, oversized inputs, and (for the separate PG Lab row) tenant isolation.
- [`experiments/distributed-governance-research/diagrams/01-distributed-pg-lab.png`](../experiments/distributed-governance-research/diagrams/01-distributed-pg-lab.png) & [`02-validation-matrix-concurrency.png`](../experiments/distributed-governance-research/diagrams/02-validation-matrix-concurrency.png) — Isolated `CP-A5–A8` PostgreSQL 16.15 multi-worker research overview & concurrency validation.

---

## Companion Medium Engineering Article

- **Publication Status:** **In preparation — link will be added once published.**
- **Planned Scope:** Why model prompts and skill Markdown cannot serve as authorization boundaries, how VerityOps separates proposal intelligence from transactional capability permits, and candid lessons from our independent distributed concurrency audit (`Blocker 1` & `Blocker 2`).
