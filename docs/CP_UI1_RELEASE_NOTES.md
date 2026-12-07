# CP-UI1 — Candidate Release Notes (`v0.1.0-mvp-ui1-candidate`)

**Classification:** Engineering Freeze Candidate (Local Synthetic Research MVP — **Not a Public Release**)<br>
**Base Commit:** `4ad86e7241914fb023b9f5d837e1ec1afb2c2782` (`main`)<br>
**Branch / Tag:** `feat/premium-governance-frontend` / `v0.1.0-mvp-ui1-candidate`

---

## What Changed in `CP-UI1`

### Visual Design System & Application Shell
- Introduced modular CSS token and layout architecture under `frontend/src/styles/` (`tokens.css`, `base.css`, `shell.css`, `components.css`, `studio.css`, `views.css`, `motion.css`, `responsive.css`), replacing monolithic `styles.css` and `pages/about.css`.
- Added synchronized **Light & Dark themes** using WCAG AA contrast pairs (`--accent` vs `--accent-solid` in dark mode, high-contrast `--faint` text `#535f70`, distinct status pill colors).
- Built split-screen operator login (`Trust every action.`) retaining strict session-cookie + RAM-only CSRF authentication and zero stored credentials/hints.
- Added collapsible left navigation rail (`244px` / `68px`), mobile navigation drawer (`<=820px`), sticky breadcrumb topbar, read-only **`⌘K` / `Ctrl+K` Command Palette** (`role="combobox"`), and accessible copy buttons (`<CopyButton />`) copying complete UUIDs and SHA-256 digests.

### Interactive SVG Execution Studio (`#/executions/:id`)
- Replaced static cards with a deterministic world-coordinate SVG DAG (`workflowModel.ts` + `WorkflowCanvas.tsx`) strictly separating `phase:*` conceptual milestones from real server-observed `action:<uuid>` nodes.
- Added pointer-drag pan, center-preserving zoom (`26%–180%`), non-passive `Ctrl/Meta+wheel` zoom, keyboard navigation (`+`/`-`/`0`/Arrows), `ResizeObserver` Fit-to-View (`Math.floor` zero clipping), and docked `<768px` stacked mobile workflow cards.
- Built left `ExecutionSummary` rail with sequence selection keyed strictly by `action_id`, right `NodeInspector` dynamically querying `/api/v1/decisions/{id}` evidence and truthful zero-receipt notices, and WAI-ARIA `tablist`/`tabpanel` switching across **Studio Overview**, **Workflow**, **Action Ledger**, and **Timeline**.
- Added dedicated visual styling for parent-linked `10%` bounded recovery branches (`parent_action_id`), strict `REQUIRE_APPROVAL`-only gate rendering, terminal gate states (`REJECTED`, `EXPIRED`, `INVALIDATED`), and orange `INTERRUPTED` badges.

### Exact-Action Approval, Launchpad & Onboarding
- Upgraded human approval review inside polling-safe `<AccessibleDialog>` (`z-index: 60`) with `"Inspect workflow"` minimization preserving immediate workflow canvas visibility above a docked fallback card.
- Added `StartTaskDrawer` sharing `useCommand("/executions")` retry state with inline `StartTaskForm`, including real `10%` (`1000 bps`) and `25%` (`2500 bps`) input presets (above policy's `20%` / `2000 bps` max).
- Upgraded `#/policies`, `#/security-events` (expanded to all `34` supported gateway/runtime security reason codes), `#/executions` (`table code white-space: nowrap`), and `#/about` (`7`-stage interactive Architecture Explorer).

### Verification Summary & Constraints Preserved
- **Zero backend, policy, schema, contract, API-client, hook, or dependency changes.**
- **Automated Verification (`2026-12-06`):** `320/320` backend Pytest passes (`1` pre-existing LangGraph warning), `71/71` frontend Vitest passes (`60` preserved + `11` new Studio/accessibility/security regression tests), `0` TypeScript errors, `pip check` clean, strict `style-src 'self'; font-src 'self'` CSP intact.
- **Status:** Personal acceptance (`A–J`) remains open; public, commercial, and enterprise releases remain unauthorized.
