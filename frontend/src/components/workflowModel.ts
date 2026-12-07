import type { Action, Execution } from "../contracts";
import { actionState } from "./Timeline";
import { pct, short } from "./ui";
import { toneFor } from "./StatusBadge";

export type GraphNodeKind = "phase" | "action";

export type GraphNode = {
  id: string;
  kind: GraphNodeKind;
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  subtitle: string;
  statusLabel: string;
  tone: string;
  action?: Action;
  isRecovery?: boolean;
  parentActionId?: string | null;
  phaseSummary?: string;
};

export type GraphEdge = {
  id: string;
  fromId: string;
  toId: string;
  path: string;
  edgeTone: "neutral" | "energized" | "pending" | "denied" | "recovery";
  label?: string;
  labelX?: number;
  labelY?: number;
  labelAnchor?: "start" | "middle" | "end";
};

export type WorkflowGraph = {
  nodes: GraphNode[];
  edges: GraphEdge[];
  bounds: { minX: number; minY: number; maxX: number; maxY: number; width: number; height: number };
};

const NODE_W = 212;
const NODE_H = 88;
const COL_STEP = 248;
const PRIMARY_Y = 128;
const APPROVAL_Y = 18;
const RECOVERY_Y = 272;

function prettyTool(toolId: string | null): string {
  switch (toolId) {
    case "sales.get_lead":
      return "Retrieve lead";
    case "sales.create_quote_draft":
      return "Create quote draft";
    case "sales.submit_quote":
      return "Submit quote";
    default:
      return toolId ? toolId : "Invalid proposal";
  }
}

function cubicPath(
  from: { x: number; y: number },
  to: { x: number; y: number },
  verticalBias = false,
): string {
  if (verticalBias) {
    const midY = (from.y + to.y) / 2;
    return `M ${from.x} ${from.y} C ${from.x} ${midY}, ${to.x} ${midY}, ${to.x} ${to.y}`;
  }
  const dx = Math.max(44, Math.abs(to.x - from.x) * 0.45);
  return `M ${from.x} ${from.y} C ${from.x + dx} ${from.y}, ${to.x - dx} ${to.y}, ${to.x} ${to.y}`;
}

/**
 * Derive a deterministic SVG workflow graph purely from validated backend Execution + Action[] records.
 * Visual phase nodes ("phase:*") remain strictly distinct from server-observed tool actions ("action:<uuid>").
 */
export function buildWorkflowGraph(run: Execution, actions: Action[]): WorkflowGraph {
  const nodes: GraphNode[] = [];
  const edges: GraphEdge[] = [];
  const sorted = [...actions].sort((a, b) => a.ordinal - b.ordinal);
  const primaries = sorted.filter((a) => a.source !== "recovery");
  const recoveries = sorted.filter((a) => a.source === "recovery");

  const startStatus =
    run.status === "failed"
      ? "FAILED"
      : run.status === "cancelled"
        ? "CANCELLED"
        : run.status === "interrupted"
          ? "INTERRUPTED"
          : "PROPOSED";

  // 1. Task Input Phase Node
  nodes.push({
    id: "phase:task",
    kind: "phase",
    x: 32,
    y: PRIMARY_Y,
    w: NODE_W,
    h: NODE_H,
    title: "Task input",
    subtitle: `${run.task_parameters.lead_id} · ${pct(run.task_parameters.requested_discount_bps)}`,
    statusLabel: run.status === "running" && !sorted.length ? "RUNNING" : "RECORDED",
    tone: run.status === "running" && !sorted.length ? "blue" : "green",
    phaseSummary: `Conceptual phase node representing operator task creation (${run.task_parameters.lead_id}, ${run.task_parameters.sku} × ${run.task_parameters.quantity}, requested ${pct(run.task_parameters.requested_discount_bps)}). Note: Phase nodes do not constitute gateway authorization.`,
  });

  let prevPrimaryId = "phase:task";
  let colIndex = 1;

  if (!primaries.length) {
    const modelNodeId = "phase:inference";
    const active = run.status === "running" || run.status === "recovering";
    nodes.push({
      id: modelNodeId,
      kind: "phase",
      x: 32 + colIndex * COL_STEP,
      y: PRIMARY_Y,
      w: NODE_W,
      h: NODE_H,
      title: active ? "Model proposing actions" : "No tool actions proposed",
      subtitle: run.model_id ?? run.manifest_version,
      statusLabel: active ? "RUNNING" : startStatus,
      tone: active ? "blue" : toneFor(run.status),
      phaseSummary: active
        ? "LangGraph model node is generating a constrained tool call proposal. No tool execution occurs without gateway authorization."
        : "Execution reached terminal state without recording a tool action proposal.",
    });
    edges.push({
      id: `edge:task->${modelNodeId}`,
      fromId: "phase:task",
      toId: modelNodeId,
      path: "",
      edgeTone: active ? "energized" : "neutral",
    });
    colIndex += 1;
    prevPrimaryId = modelNodeId;
  }

  for (const action of primaries) {
    const x = 32 + colIndex * COL_STEP;
    const state = actionState(action);
    const tone = toneFor(state);
    const nodeId = `action:${action.action_id}`;

    nodes.push({
      id: nodeId,
      kind: "action",
      x,
      y: PRIMARY_Y,
      w: NODE_W,
      h: NODE_H,
      title: prettyTool(action.tool_id),
      subtitle: action.tool_id ?? "invalid.proposal",
      statusLabel: state,
      tone,
      action,
    });

    // Edge from previous stage or its recovery child
    edges.push({
      id: `edge:${prevPrimaryId}->${nodeId}`,
      fromId: prevPrimaryId,
      toId: nodeId,
      path: "",
      edgeTone:
        state === "DENIED" || state === "FAILED"
          ? "denied"
          : state === "REQUIRE_APPROVAL"
            ? "pending"
            : action.receipt || state === "AUTHORIZED"
              ? "energized"
              : "neutral",
    });

    // Render approval phase gate ONLY when gateway/approval record requires or awaits human review
    const hasRequireApproval = action.decisions.some(
      (d) => d.effect === "REQUIRE_APPROVAL",
    );
    const matchesPendingApproval = run.pending_approval?.action_id === action.action_id;
    const approvalMentioned = hasRequireApproval || matchesPendingApproval;

    if (approvalMentioned) {
      const approvalNodeId = `phase:approval:${action.action_id}`;
      const apprStatus = matchesPendingApproval && run.pending_approval
        ? run.pending_approval.status === "pending"
          ? "AWAITING APPROVAL"
          : run.pending_approval.status.toUpperCase()
        : action.receipt
          ? "APPROVED"
          : run.stop_reason === "APPROVAL_REJECTED"
            ? "REJECTED"
            : run.stop_reason === "APPROVAL_EXPIRED"
              ? "EXPIRED"
              : run.stop_reason === "APPROVAL_STALE" ||
                  run.status === "cancelled" ||
                  run.status === "interrupted"
                ? "INVALIDATED"
                : run.status === "blocked"
                  ? "REJECTED"
                  : "REQUIRED";

      const resolvedTone =
        apprStatus === "APPROVED"
          ? "green"
          : apprStatus === "AWAITING APPROVAL" || apprStatus === "REQUIRED"
            ? "amber"
            : apprStatus === "REJECTED" ||
                apprStatus === "EXPIRED" ||
                apprStatus === "INVALIDATED"
              ? "red"
              : toneFor(apprStatus);

      nodes.push({
        id: approvalNodeId,
        kind: "phase",
        x,
        y: APPROVAL_Y,
        w: NODE_W,
        h: 78,
        title: "Human approval gate",
        subtitle: "approval.exact_action",
        statusLabel: apprStatus,
        tone: resolvedTone,
        phaseSummary:
          "Exact-action approval checkpoint bound to stored scope_digest. Operator consent records intent; fresh gateway authorization must still succeed before execution.",
      });
      edges.push({
        id: `edge:${approvalNodeId}->${nodeId}`,
        fromId: approvalNodeId,
        toId: nodeId,
        path: "",
        edgeTone:
          apprStatus === "APPROVED"
            ? "energized"
            : resolvedTone === "red"
              ? "denied"
              : "pending",
      });
    }

    // Check linked recovery child actions by exact parent_action_id
    const children = recoveries.filter((r) => r.parent_action_id === action.action_id);
    if (children.length) {
      let childPrevId = nodeId;
      children.forEach((child, cIdx) => {
        const rx = x + cIdx * COL_STEP;
        const rState = actionState(child);
        const rNodeId = `action:${child.action_id}`;
        const rawBps = child.arguments && typeof child.arguments["discount_bps"] === "number"
          ? child.arguments["discount_bps"]
          : null;
        const recoveryDetail =
          rawBps !== null ? `${pct(rawBps)} recovery` : "recovery alt";
        nodes.push({
          id: rNodeId,
          kind: "action",
          x: rx,
          y: RECOVERY_Y,
          w: NODE_W,
          h: NODE_H,
          title: `Recover: ${prettyTool(child.tool_id)}`,
          subtitle: `${recoveryDetail} · ${child.tool_id ?? "recovery"}`,
          statusLabel: rState,
          tone: child.receipt ? "violet" : toneFor(rState),
          action: child,
          isRecovery: true,
          parentActionId: child.parent_action_id,
        });
        edges.push({
          id: `edge:${childPrevId}->${rNodeId}`,
          fromId: childPrevId,
          toId: rNodeId,
          path: "",
          edgeTone: "recovery",
          label: `RECOVERY ${run.counters.recovery}/1 · parent ${short(action.action_id)}`,
        });
        childPrevId = rNodeId;
      });
      prevPrimaryId = childPrevId;
    } else {
      prevPrimaryId = nodeId;
    }

    colIndex += 1;
  }

  // Orphans: recovery action without matched parent in primaries (render defensively)
  for (const orphan of recoveries) {
    if (!nodes.some((n) => n.id === `action:${orphan.action_id}`)) {
      const rx = 32 + colIndex * COL_STEP;
      const rState = actionState(orphan);
      const rNodeId = `action:${orphan.action_id}`;
      nodes.push({
        id: rNodeId,
        kind: "action",
        x: rx,
        y: RECOVERY_Y,
        w: NODE_W,
        h: NODE_H,
        title: `Recovery: ${prettyTool(orphan.tool_id)}`,
        subtitle: orphan.tool_id ?? "recovery",
        statusLabel: rState,
        tone: "violet",
        action: orphan,
        isRecovery: true,
        parentActionId: orphan.parent_action_id,
      });
      edges.push({
        id: `edge:${prevPrimaryId}->${rNodeId}`,
        fromId: prevPrimaryId,
        toId: rNodeId,
        path: "",
        edgeTone: "recovery",
      });
      prevPrimaryId = rNodeId;
      colIndex += 1;
    }
  }

  // Final outcome / receipt phase node when submission/terminal outcome is reached
  const outcomeX = 32 + colIndex * COL_STEP;
  const hasFinalReceipt = Boolean(run.final_receipt_id);
  const terminalNoReceipt =
    !hasFinalReceipt && ["blocked", "failed", "cancelled", "interrupted"].includes(run.status);

  if (hasFinalReceipt || terminalNoReceipt) {
    const outId = "phase:outcome";
    nodes.push({
      id: outId,
      kind: "phase",
      x: outcomeX,
      y: PRIMARY_Y,
      w: NODE_W,
      h: NODE_H,
      title: hasFinalReceipt ? "Durable final receipt" : "Stopped before receipt",
      subtitle: hasFinalReceipt
        ? `receipt:${short(run.final_receipt_id!)}`
        : run.stop_reason ?? run.status.toUpperCase(),
      statusLabel: hasFinalReceipt ? "COMMITTED" : run.status.toUpperCase(),
      tone: hasFinalReceipt ? "green" : toneFor(run.status),
      phaseSummary: hasFinalReceipt
        ? `Authoritative final submission receipt ${run.final_receipt_id} committed atomically with business state.`
        : `Execution terminated as ${run.status} (${run.stop_reason ?? "no stop reason"}). No final submission receipt exists; earlier committed receipts remain preserved.`,
    });
    edges.push({
      id: `edge:${prevPrimaryId}->${outId}`,
      fromId: prevPrimaryId,
      toId: outId,
      path: "",
      edgeTone: hasFinalReceipt ? "energized" : "denied",
    });
  }

  // Resolve exact SVG anchor geometry for every edge
  const byId = new Map(nodes.map((n) => [n.id, n]));
  for (const edge of edges) {
    const from = byId.get(edge.fromId);
    const to = byId.get(edge.toId);
    if (!from || !to) continue;

    // Vertical drop (e.g. approval gate above -> submit node below, or denied parent -> recovery child directly below)
    if (Math.abs(from.x - to.x) < 40 && to.y > from.y) {
      const start = { x: from.x + from.w * 0.45, y: from.y + from.h };
      const end = { x: to.x + to.w * 0.45, y: to.y };
      edge.path = cubicPath(start, end, true);
      if (edge.label) {
        // Place recovery label cleanly in left whitespace away from right-side climb-back connector
        edge.labelX = start.x - 10;
        edge.labelY = (start.y + end.y) / 2 + 4;
        edge.labelAnchor = "end";
      }
    } else if (to.y > from.y + 80) {
      // Branching down-right from parent to recovery child
      const start = { x: from.x + from.w * 0.45, y: from.y + from.h };
      const end = { x: to.x, y: to.y + to.h / 2 };
      edge.path = `M ${start.x} ${start.y} C ${start.x} ${end.y}, ${start.x + 20} ${end.y}, ${end.x} ${end.y}`;
      edge.labelX = to.x + to.w / 2;
      edge.labelY = to.y - 12;
      edge.labelAnchor = "middle";
    } else if (from.y > to.y + 80) {
      // Climbing back from recovery child right border into next primary action left border
      const start = { x: from.x + from.w, y: from.y + from.h / 2 };
      const end = { x: to.x, y: to.y + to.h / 2 };
      edge.path = cubicPath(start, end);
    } else {
      // Standard left-to-right connection between node borders
      const start = { x: from.x + from.w, y: from.y + from.h / 2 };
      const end = { x: to.x, y: to.y + to.h / 2 };
      edge.path = cubicPath(start, end);
    }
  }

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const n of nodes) {
    minX = Math.min(minX, n.x);
    minY = Math.min(minY, n.y);
    maxX = Math.max(maxX, n.x + n.w);
    maxY = Math.max(maxY, n.y + n.h);
  }
  const pad = 32;
  minX = minX - pad;
  minY = minY - pad;
  maxX = maxX + pad;
  maxY = maxY + pad;

  return {
    nodes,
    edges,
    bounds: {
      minX,
      minY,
      maxX,
      maxY,
      width: Math.max(480, maxX - minX),
      height: Math.max(300, maxY - minY),
    },
  };
}
