import type { Action, Execution } from "../contracts";
import { Icon } from "./Icons";
import { StatusBadge } from "./StatusBadge";
import { actionState } from "./Timeline";
import { pct, short } from "./ui";

/**
 * Left Execution Summary Rail.
 * Action sequence keys strictly by backend action_id and maps parent/recovery relationships explicitly.
 */
export function ExecutionSummary({
  execution: run,
  actions,
  selectedNodeId,
  onSelectAction,
  canCancel,
  cancelPending,
  cancelUncertain,
  onCancel,
  onRetryCancel,
}: {
  execution: Execution;
  actions: Action[];
  selectedNodeId: string;
  onSelectAction: (actionId: string) => void;
  canCancel: boolean;
  cancelPending: boolean;
  cancelUncertain: boolean;
  onCancel: () => void;
  onRetryCancel: () => void;
}) {
  const sorted = [...actions].sort((a, b) => a.ordinal - b.ordinal);

  return (
    <aside className="run-summary" aria-label="Execution summary and action sequence">
      <div>
        <span className="eyebrow">Execution summary</span>
        <h3>Sales quote task</h3>
        <p className="muted mono">
          {run.task_parameters.lead_id} · {run.task_parameters.sku} ×{" "}
          {run.task_parameters.quantity} ·{" "}
          {pct(run.task_parameters.requested_discount_bps)}
        </p>
      </div>

      <div className="summary-stats">
        <div>
          <span>Actions</span>
          <b>{run.counters.actions} / 8</b>
        </div>
        <div>
          <span>Model turns</span>
          <b>{run.counters.model_turns} / 6</b>
        </div>
        <div>
          <span>Recovery</span>
          <b>{run.counters.recovery} / 1</b>
        </div>
        <div>
          <span>Receipts</span>
          <b>{run.outcomes.length}</b>
        </div>
      </div>

      <div>
        <span className="run-actions-label">Action sequence</span>
        <div className="run-actions">
          {sorted.length ? (
            sorted.map((action) => {
              const state = actionState(action);
              const nodeId = `action:${action.action_id}`;
              const isSelected = selectedNodeId === nodeId;
              return (
                <button
                  key={action.action_id}
                  type="button"
                  aria-pressed={isSelected}
                  className={`run-action-item ${isSelected ? "selected" : ""} ${
                    state === "DENIED" ? "is-denied" : ""
                  }`}
                  onClick={() => onSelectAction(action.action_id)}
                >
                  <span className="run-action-ordinal">{action.ordinal}</span>
                  <span className="run-action-meta">
                    <b>
                      {action.tool_id
                        ? action.tool_id.replace("sales.", "")
                        : "invalid_proposal"}
                      {action.source === "recovery" ? " · recovery" : ""}
                    </b>
                    <small>
                      <StatusBadge value={state} />
                      {action.parent_action_id
                        ? ` · parent ${short(action.parent_action_id)}`
                        : ""}
                    </small>
                  </span>
                  <Icon name="chevron" size={14} />
                </button>
              );
            })
          ) : (
            <p className="muted">No tool actions recorded yet.</p>
          )}
        </div>
      </div>

      {canCancel && (
        <div>
          <button
            type="button"
            className="button danger-outline full"
            disabled={cancelPending || cancelUncertain}
            onClick={onCancel}
          >
            <Icon name="x" size={15} />
            {cancelPending ? "Cancelling…" : "Cancel execution"}
          </button>
          {cancelUncertain && (
            <div className="button-row">
              <button
                type="button"
                className="button full"
                disabled={cancelPending}
                onClick={onRetryCancel}
              >
                Retry the same cancellation
              </button>
            </div>
          )}
        </div>
      )}
    </aside>
  );
}
