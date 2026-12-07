import { api } from "../api";
import type { Action, Execution } from "../contracts";
import { useResource } from "../hooks";
import { CopyButton } from "./CopyButton";
import { Icon } from "./Icons";
import { StatusBadge } from "./StatusBadge";
import { actionState } from "./Timeline";
import { date, ErrorNotice, Facts, JsonView, Loading, runLink } from "./ui";
import type { GraphNode } from "./workflowModel";

/**
 * Right Node Inspector Drawer.
 * Derives every field dynamically from the selected real Action record + backend Decision API.
 * Never fabricates receipts, authorization outcomes, or truncated static IDs.
 */
export function NodeInspector({
  execution,
  selectedNode,
  actions,
  onSelectNode,
  onClose,
}: {
  execution: Execution;
  selectedNode?: GraphNode;
  actions: Action[];
  onSelectNode: (nodeId: string) => void;
  onClose: () => void;
}) {
  const action = selectedNode?.action;
  const latestDecision = action?.decisions.at(-1);

  return (
    <aside className="inspector" aria-label="Selected node evidence inspector">
      <div className="inspector-head">
        <div>
          <span className="eyebrow">Node inspector</span>
          <h2>{selectedNode?.title ?? "Select a workflow node"}</h2>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label="Close inspector"
          onClick={onClose}
        >
          <Icon name="x" size={15} />
        </button>
      </div>

      {!selectedNode ? (
        <p className="muted">
          Select any workflow stage or observed action node on the canvas to
          inspect its validated server evidence.
        </p>
      ) : selectedNode.kind === "phase" || !action ? (
        <>
          <div className="inspector-section">
            <span className="inspector-label">Conceptual stage</span>
            <StatusBadge value={selectedNode.statusLabel} />
            <p className="field-help">
              {selectedNode.phaseSummary ??
                "Conceptual phase derived from execution state."}
            </p>
          </div>
          <div className="inspector-section">
            <span className="inspector-label">Execution context</span>
            <Facts
              items={[
                ["Execution ID", <code>{execution.execution_id}</code>],
                ["Model ID", execution.model_id ?? "No model recorded"],
                ["Manifest", execution.manifest_version],
                ["Policy", execution.initial_policy_version],
              ]}
            />
          </div>
        </>
      ) : (
        <ActionEvidenceView
          execution={execution}
          action={action}
          latestDecisionId={latestDecision?.decision_id}
          actions={actions}
          onSelectNode={onSelectNode}
        />
      )}
    </aside>
  );
}

function ActionEvidenceView({
  execution,
  action,
  latestDecisionId,
  actions,
  onSelectNode,
}: {
  execution: Execution;
  action: Action;
  latestDecisionId?: string;
  actions: Action[];
  onSelectNode: (nodeId: string) => void;
}) {
  const state = actionState(action);
  const decisionResource = useResource(
    () =>
      latestDecisionId
        ? api.decision(latestDecisionId)
        : Promise.resolve(null),
    `inspector-decision:${latestDecisionId ?? "none"}`,
  );

  const parentAction = action.parent_action_id
    ? actions.find((a) => a.action_id === action.parent_action_id)
    : undefined;

  return (
    <>
      <div className="inspector-section">
        <span className="inspector-label">Tool & outcome state</span>
        <div className="inline">
          <code>{action.tool_id ?? "invalid_proposal"}</code>
          <StatusBadge value={state} />
        </div>
        {action.source === "recovery" && (
          <div className="button-row">
            <span className="version-pill">Recovery alternative</span>
            {parentAction && (
              <button
                type="button"
                className="button ghost"
                onClick={() => onSelectNode(`action:${parentAction.action_id}`)}
              >
                Inspect denied parent #{parentAction.ordinal} →
              </button>
            )}
          </div>
        )}
      </div>

      <div className="inspector-section">
        <span className="inspector-label">Server action identifiers</span>
        <Facts
          items={[
            [
              "Action ID",
              <span className="inline" key="aid">
                <code>{action.action_id}</code>
                <CopyButton value={action.action_id} label="Copy complete action ID" />
              </span>,
            ],
            ["Ordinal / Source", `#${action.ordinal} · ${action.source}`],
            [
              "Parent action",
              action.parent_action_id ? (
                <code>{action.parent_action_id}</code>
              ) : (
                "None (primary proposal)"
              ),
            ],
            ["Requested at", date(action.requested_at)],
            ["Finished at", date(action.finished_at)],
          ]}
        />
      </div>

      <div className="inspector-section">
        <span className="inspector-label">Proposed typed arguments</span>
        <pre>
          {action.arguments !== null
            ? JSON.stringify(action.arguments, null, 2)
            : "No valid typed arguments recorded"}
        </pre>
      </div>

      <div className="inspector-section">
        <span className="inspector-label">Gateway decisions ({action.decisions.length})</span>
        {action.decisions.length ? (
          <div className="stack">
            {action.decisions.map((d) => (
              <div key={d.decision_id} className="digest-row">
                <div>
                  <StatusBadge value={d.effect} />
                  <span className="table-row-meta mono">
                    Eval #{d.evaluation_no} · {d.reason_codes.join(", ") || "NONE"}
                  </span>
                </div>
                <a href={`${runLink(execution.execution_id)}?decision=${d.decision_id}`}>
                  Full view →
                </a>
              </div>
            ))}
            {decisionResource.loading && <Loading />}
            <ErrorNotice error={decisionResource.error} />
            {decisionResource.data && (
              <>
                <Facts
                  items={[
                    ["Stage", decisionResource.data.stage],
                    [
                      "Policy snapshot",
                      decisionResource.data.policy_snapshot_ref ?? "Not recorded",
                    ],
                    [
                      "Tool schema ref",
                      decisionResource.data.tool_schema_snapshot_ref ??
                        "Not recorded",
                    ],
                  ]}
                />
                <JsonView
                  value={decisionResource.data.evidence}
                  label="Inspect gateway decision evidence"
                />
              </>
            )}
          </div>
        ) : (
          <p className="muted">No gateway decision recorded for this action yet.</p>
        )}
      </div>

      <div className="inspector-section">
        <span className="inspector-label">Committed receipt evidence</span>
        {action.receipt ? (
          <>
            <div className="notice">
              <Icon name="receipt" size={16} />
              <span>
                Committed receipt verified: <code>{action.receipt.receipt_id}</code>
              </span>
            </div>
            <CopyButton
              value={action.receipt.receipt_id}
              label="Copy complete receipt ID"
            />
            <JsonView
              value={action.receipt}
              label="Inspect durable receipt payload"
            />
          </>
        ) : (
          <div className="notice danger">
            <Icon name="x" size={16} />
            <span>
              No receipt exists ({state}). Only a committed durable receipt
              establishes protected tool execution.
            </span>
          </div>
        )}
      </div>
    </>
  );
}
