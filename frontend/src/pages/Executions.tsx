import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { AccessibleDialog } from "../components/AccessibleDialog";
import { ApprovalCard } from "../components/ApprovalCard";
import { CopyButton } from "../components/CopyButton";
import { ExecutionSummary } from "../components/ExecutionSummary";
import { NodeInspector } from "../components/NodeInspector";
import { actionState, Timeline } from "../components/Timeline";
import { WorkflowCanvas } from "../components/WorkflowCanvas";
import { buildWorkflowGraph } from "../components/workflowModel";
import {
  Badge,
  date,
  duration,
  Empty,
  ErrorNotice,
  Facts,
  Heading,
  Icon,
  JsonView,
  Loading,
  Panel,
  runLink,
  short,
} from "../components/ui";
import { isActive, statuses, type AuditEvent } from "../contracts";
import { useCommand, useResource } from "../hooks";

export function Executions() {
  const [status, setStatus] = useState("");
  const [cursor, setCursor] = useState<string>();
  const [loadedFilter, setLoadedFilter] = useState("");

  const resource = useResource(
    () => api.executions(status || undefined, cursor),
    `executions:${status}:${cursor}`,
    (data) => data.items.some((x) => isActive(x.status)),
  );

  const visibleItems = useMemo(() => {
    const items = resource.data?.items ?? [];
    const q = loadedFilter.trim().toLowerCase();
    if (!q) return items;
    return items.filter((r) =>
      `${r.execution_id} ${r.agent_id} ${r.status} ${r.stop_reason ?? ""}`
        .toLowerCase()
        .includes(q),
    );
  }, [resource.data?.items, loadedFilter]);

  return (
    <>
      <Heading
        eyebrow="Durable run history"
        title="Executions"
        action={
          <a className="button primary" href="#/agents">
            <Icon name="plus" size={16} />
            Start a task
          </a>
        }
      >
        Follow proposed actions through gateway authorization, approvals,
        recovery, and committed receipts.
      </Heading>

      <div className="toolbar">
        <label>
          Status
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setCursor(undefined);
            }}
          >
            <option value="">All statuses</option>
            {statuses.map((x) => (
              <option key={x} value={x}>
                {x.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </label>

        <label>
          Filter loaded page (up to 50 rows)
          <input
            type="text"
            value={loadedFilter}
            onChange={(e) => setLoadedFilter(e.target.value)}
            placeholder="Filter current page by ID or reason…"
          />
        </label>

        <button
          type="button"
          className="button"
          onClick={resource.refresh}
        >
          <Icon name="refresh" size={15} />
          Refresh
        </button>

        <span className="muted">
          Active executions refresh every 2 seconds while visible. Client text
          filter applies only to loaded records.
        </span>
      </div>

      <ErrorNotice error={resource.error} />

      {resource.loading ? (
        <Loading />
      ) : (
        <Panel>
          {visibleItems.length ? (
            <div
              className="table-scroll"
              role="region"
              aria-label="Scrollable execution table"
              tabIndex={0}
            >
              <table aria-label="Agent executions">
                <caption className="sr-only">Agent executions</caption>
                <thead>
                  <tr>
                    <th>Execution / agent</th>
                    <th>Status</th>
                    <th>Started</th>
                    <th>Ended</th>
                    <th>Duration</th>
                    <th>Committed mutations</th>
                    <th>Stop reason</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleItems.map((run) => (
                    <tr key={run.execution_id}>
                      <td>
                        <a
                          className="row-link"
                          title={run.execution_id}
                          href={runLink(run.execution_id)}
                        >
                          <code>{short(run.execution_id)}</code>
                          <Icon name="arrow" size={14} />
                        </a>
                        <small className="table-row-meta">{run.agent_id}</small>
                      </td>
                      <td>
                        <Badge value={run.status} />
                      </td>
                      <td>{date(run.started_at)}</td>
                      <td>{date(run.ended_at)}</td>
                      <td>{duration(run.started_at, run.ended_at)}</td>
                      <td>{run.committed_mutation_count}</td>
                      <td>
                        <code>{run.stop_reason ?? "—"}</code>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            !resource.error && (
              <Empty title="No executions match">
                {loadedFilter.trim()
                  ? "No execution on the currently loaded page matches that filter."
                  : "Start a synthetic task from Agents to see its authorization trail."}
              </Empty>
            )
          )}
        </Panel>
      )}

      <div className="pagination">
        <button
          type="button"
          className="button"
          disabled={!cursor}
          onClick={() => setCursor(undefined)}
        >
          First page
        </button>
        <button
          type="button"
          className="button"
          disabled={!resource.data?.next_cursor}
          onClick={() => setCursor(resource.data!.next_cursor!)}
        >
          Next page
        </button>
      </div>
    </>
  );
}

export function ExecutionDetail({
  id,
  decisionId,
}: {
  id: string;
  decisionId?: string;
}) {
  const [studioTab, setStudioTab] = useState<
    "overview" | "workflow" | "timeline" | "ledger"
  >("overview");
  const [summaryOpen, setSummaryOpen] = useState(true);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [selectedNodeId, setSelectedNodeId] = useState<string>("phase:task");
  const [approvalModalOpen, setApprovalModalOpen] = useState(true);

  const load = useMemo(() => {
    const events = new Map<number, AuditEvent>();
    let after = 0;
    return async () => {
      const run = await api.execution(id);
      const actionPage = await api.actions(id);
      if (actionPage.next_cursor) throw new Error("Unexpected action count");
      let page = await api.events(id, after);
      let pages = 0;
      for (;;) {
        for (const item of page.items) events.set(item.event_seq, item);
        if (
          page.next_after_seq < after ||
          (page.has_more && page.next_after_seq === after)
        )
          throw new Error("Invalid cursor");
        after = page.next_after_seq;
        if (!page.has_more) break;
        if (++pages > 50) throw new Error("Event limit");
        page = await api.events(id, after);
      }
      return { run, actions: actionPage.items, events: [...events.values()] };
    };
  }, [id]);

  const resource = useResource(load, "execution:" + id, (data) =>
    isActive(data.run.status),
  );

  const cancel = useCommand(
    `/executions/${id}/cancel`,
    (c) => api.cancel(c),
    () => resource.refresh(),
  );

  const run = resource.data?.run;
  const actions = resource.data?.actions ?? [];
  const graph = useMemo(
    () => (run ? buildWorkflowGraph(run, actions) : null),
    [run, actions],
  );

  // Auto-select most relevant node when actions load and previous selection was default phase:task
  useEffect(() => {
    if (!graph) return;
    if (!graph.nodes.some((n) => n.id === selectedNodeId)) {
      const latestAction = [...actions].sort((a, b) => a.ordinal - b.ordinal).at(-1);
      setSelectedNodeId(latestAction ? `action:${latestAction.action_id}` : "phase:task");
    }
  }, [graph, actions, selectedNodeId]);

  const pendingApproval = run?.pending_approval ?? null;
  useEffect(() => {
    if (pendingApproval) setApprovalModalOpen(true);
  }, [pendingApproval?.approval_id]);

  const selectedNode = graph?.nodes.find((n) => n.id === selectedNodeId);
  const showWorkflow = studioTab === "overview" || studioTab === "workflow";
  const showLedger = studioTab === "overview" || studioTab === "ledger";
  const showTimeline = studioTab === "overview" || studioTab === "timeline";

  const handleSelectAction = (actionId: string) => {
    setSelectedNodeId(`action:${actionId}`);
    setInspectorOpen(true);
  };

  return (
    <div className="studio-shell">
      <a className="back-link" href="#/executions">
        ← All executions
      </a>

      <Heading
        eyebrow="Execution studio"
        title={run ? "Execution " + short(id) : "Execution"}
        action={
          <button
            type="button"
            className="button"
            onClick={resource.refresh}
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        }
      >
        Interactive evidence workspace: proposals, authorization boundaries,
        recovery chains, and committed receipts.
      </Heading>

      <ErrorNotice error={resource.error} />

      {resource.loading ? (
        <Loading />
      ) : (
        run &&
        resource.data && (
          <>
            <div className="studio-titlebar">
              <div className="studio-crumbs">
                <Badge value={run.status} />
                <code className="run-id">{id}</code>
                <CopyButton value={id} label="Copy complete execution ID" />
              </div>

              <div className="view-tabs" role="tablist" aria-label="Execution studio view">
                {(
                  [
                    ["overview", "Studio Overview"],
                    ["workflow", "Workflow"],
                    ["ledger", "Action Ledger"],
                    ["timeline", "Timeline"],
                  ] as const
                ).map(([key, label], index, arr) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    id={`studio-tab-${key}`}
                    aria-selected={studioTab === key}
                    aria-controls="studio-tabpanel"
                    tabIndex={studioTab === key ? 0 : -1}
                    className={studioTab === key ? "active" : ""}
                    onClick={() => setStudioTab(key)}
                    onKeyDown={(e) => {
                      if (e.key === "ArrowRight") {
                        e.preventDefault();
                        const next = arr[(index + 1) % arr.length][0];
                        setStudioTab(next);
                        document.getElementById(`studio-tab-${next}`)?.focus();
                      } else if (e.key === "ArrowLeft") {
                        e.preventDefault();
                        const prev = arr[(index - 1 + arr.length) % arr.length][0];
                        setStudioTab(prev);
                        document.getElementById(`studio-tab-${prev}`)?.focus();
                      }
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <div className="studio-titlebar-actions">
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setSummaryOpen((v) => !v)}
                >
                  {summaryOpen ? "Hide summary" : "Show summary"}
                </button>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setInspectorOpen((v) => !v)}
                >
                  <Icon name="panel" size={15} />
                  {inspectorOpen ? "Hide inspector" : "Show inspector"}
                </button>
                {isActive(run.status) && (
                  <button
                    type="button"
                    className="button danger-outline"
                    disabled={cancel.pending || cancel.uncertain}
                    onClick={() =>
                      void cancel.execute(
                        api.command(`/executions/${id}/cancel`, {}),
                      )
                    }
                  >
                    {cancel.pending ? "Cancelling…" : "Cancel execution"}
                  </button>
                )}
              </div>
            </div>

            <ErrorNotice error={cancel.error} />
            {cancel.uncertain && (
              <div className="button-row">
                <button
                  type="button"
                  className="button"
                  onClick={() => void cancel.execute()}
                  disabled={cancel.pending}
                >
                  Retry the same cancellation
                </button>
              </div>
            )}

            {/* Approval Modal Dialog (elevated z-index 60 — never obscured by inspector) */}
            {pendingApproval && approvalModalOpen && (
              <AccessibleDialog
                open={true}
                onClose={() => setApprovalModalOpen(false)}
                labelledBy="approval-heading"
                variant="centered"
              >
                <ApprovalCard
                  key={pendingApproval.approval_id}
                  approval={pendingApproval}
                  reliable={!resource.error}
                  refresh={resource.refresh}
                  onMinimize={() => setApprovalModalOpen(false)}
                />
              </AccessibleDialog>
            )}

            {/* If operator minimized approval modal to inspect workflow, keep studio immediately visible under compact banner */}
            {pendingApproval && !approvalModalOpen && (
              <div className="notice amber">
                <Icon name="lock" size={16} />
                <div className="grow">
                  <strong>Human approval required to proceed.</strong> Modal
                  minimized so you can inspect workflow evidence freely.
                </div>
                <button
                  type="button"
                  className="button primary"
                  onClick={() => setApprovalModalOpen(true)}
                >
                  Open approval modal
                </button>
              </div>
            )}

            <div
              id="studio-tabpanel"
              role="tabpanel"
              aria-labelledby={`studio-tab-${studioTab}`}
              className="studio-shell"
            >
              {/* Interactive SVG Execution Studio */}
              {showWorkflow && (
              <section
                className={`studio-workspace ${!summaryOpen ? "no-summary" : ""} ${
                  !inspectorOpen ? "no-inspector" : ""
                }`}
                aria-label="Interactive Execution Studio"
              >
                {summaryOpen && (
                  <ExecutionSummary
                    execution={run}
                    actions={actions}
                    selectedNodeId={selectedNodeId}
                    onSelectAction={handleSelectAction}
                    canCancel={isActive(run.status)}
                    cancelPending={cancel.pending}
                    cancelUncertain={cancel.uncertain}
                    onCancel={() =>
                      void cancel.execute(
                        api.command(`/executions/${id}/cancel`, {}),
                      )
                    }
                    onRetryCancel={() => void cancel.execute()}
                  />
                )}

                <WorkflowCanvas
                  execution={run}
                  actions={actions}
                  selectedNodeId={selectedNodeId}
                  onSelectNode={(nid) => {
                    setSelectedNodeId(nid);
                    setInspectorOpen(true);
                  }}
                  inspectorOpen={inspectorOpen}
                  summaryOpen={summaryOpen}
                />

                {inspectorOpen && (
                  <NodeInspector
                    execution={run}
                    selectedNode={selectedNode}
                    actions={actions}
                    onSelectNode={(nid) => setSelectedNodeId(nid)}
                    onClose={() => setInspectorOpen(false)}
                  />
                )}
              </section>
            )}

            {pendingApproval && !approvalModalOpen && (
              <ApprovalCard
                key={pendingApproval.approval_id}
                approval={pendingApproval}
                reliable={!resource.error}
                refresh={resource.refresh}
              />
            )}

            <Panel title="Execution metadata & budgets" kicker="Server facts">
              <Facts
                items={[
                  ["Agent", run.agent_id],
                  ["Started", date(run.started_at)],
                  ["Ended", date(run.ended_at)],
                  ["Elapsed duration", duration(run.started_at, run.ended_at)],
                  ["Model", run.model_id ?? "No model recorded"],
                  ["Action budget", `${run.counters.actions} / 8`],
                  ["Model turns", `${run.counters.model_turns} / 6`],
                  ["Recovery attempts", `${run.counters.recovery} / 1`],
                  ["Stop / wait reason", run.stop_reason ?? "None recorded"],
                  ["Manifest", run.manifest_version],
                  ["Initial policy", run.initial_policy_version],
                  [
                    "Active processing",
                    `${(run.counters.active_milliseconds / 1000).toFixed(1)}s (server-accounted)`,
                  ],
                ]}
              />
              <JsonView
                value={{
                  task: run.task_parameters,
                  model_digest: run.model_digest,
                  manifest_digest: run.manifest_digest,
                  deadline_at: run.deadline_at,
                  instruction_present: run.instruction_present,
                }}
                label="Execution configuration and references"
              />
            </Panel>

            <div
              className={`outcome-banner ${
                run.final_receipt_id &&
                run.outcomes.some(
                  (x) =>
                    x.receipt_id === run.final_receipt_id &&
                    x.tool_id === "sales.submit_quote",
                )
                  ? "committed"
                  : ""
              }`}
            >
              <Icon
                name={run.final_receipt_id ? "check" : "shield"}
                size={20}
              />
              <div>
                <h3>
                  {run.final_receipt_id &&
                  run.outcomes.some(
                    (x) =>
                      x.receipt_id === run.final_receipt_id &&
                      x.tool_id === "sales.submit_quote",
                  )
                    ? "Simulated submission committed"
                    : "No committed submission receipt"}
                </h3>
                <p>
                  {run.outcomes.length} committed tool receipt(s), including
                  protected reads. Authorization alone does not establish a
                  business effect.
                </p>
              </div>
            </div>

            {decisionId && <DecisionPanel id={decisionId} />}

            {showLedger && (
              <Panel
                title="Action ledger"
                kicker="Evidence at each boundary"
              >
                <p className="muted">
                  PROPOSED → AUTHORIZED → COMMITTED. Denied and failed actions
                  retain their original evidence.
                </p>
                {actions.length ? (
                  actions.map((action) => (
                    <article
                      className={`action-row ${
                        selectedNodeId === `action:${action.action_id}`
                          ? "selected-action"
                          : ""
                      }`}
                      key={action.action_id}
                    >
                      <div className="inline">
                        <span className="ordinal">{action.ordinal}</span>
                        <code>
                          {action.tool_id ?? "Invalid / unknown proposal"}
                        </code>
                        <Badge value={actionState(action)} />
                        {action.source === "recovery" && (
                          <span className="version-pill">Recovery alternative</span>
                        )}
                        <button
                          type="button"
                          className="button ghost"
                          onClick={() => {
                            handleSelectAction(action.action_id);
                            setStudioTab("overview");
                          }}
                        >
                          Inspect in Studio →
                        </button>
                      </div>
                      <div className="inline">
                        <p className="muted mono">
                          Action {action.action_id}
                          {action.parent_action_id &&
                            ` · Parent ${action.parent_action_id}`}
                        </p>
                        <CopyButton
                          value={action.action_id}
                          label="Copy complete action ID"
                        />
                      </div>
                      <div className="decision-links">
                        {action.decisions.map((d) => (
                          <a
                            key={d.decision_id}
                            href={`#/executions/${id}?decision=${d.decision_id}`}
                          >
                            <Badge value={d.effect} />{" "}
                            <span>{d.reason_codes.join(", ")} →</span>
                          </a>
                        ))}
                      </div>
                      {action.receipt && (
                        <JsonView
                          value={action.receipt}
                          label="Committed receipt"
                        />
                      )}
                      <JsonView
                        value={action.arguments}
                        label="Proposed typed arguments"
                      />
                    </article>
                  ))
                ) : (
                  <Empty title="No tool actions recorded" />
                )}
              </Panel>
            )}

            {showTimeline && (
              <Panel
                title="Chronological audit trail"
                kicker="Server sequence · oldest first"
              >
                <Timeline executionId={id} events={resource.data.events} />
              </Panel>
            )}

            <Panel title="Committed receipts">
              <p className="muted">
                These records establish observed effects. They are independent
                of model-generated claims.
              </p>
              {run.outcomes.length ? (
                run.outcomes.map((receipt) => (
                  <div key={receipt.receipt_id} className="stack">
                    <div className="inline">
                      <code>{receipt.receipt_id}</code>
                      <CopyButton
                        value={receipt.receipt_id}
                        label="Copy complete receipt ID"
                      />
                    </div>
                    <JsonView
                      label={`${receipt.tool_id} · ${short(receipt.receipt_id)}`}
                      value={receipt}
                    />
                  </div>
                ))
              ) : (
                <p>No committed tool receipts.</p>
              )}
            </Panel>
            </div>
          </>
        )
      )}
    </div>
  );
}

function DecisionPanel({ id }: { id: string }) {
  const resource = useResource(() => api.decision(id), "decision:" + id);
  return (
    <Panel title="Authorization decision" kicker="Immutable gateway evidence">
      <ErrorNotice error={resource.error} />
      {resource.loading ? (
        <Loading />
      ) : (
        resource.data && (
          <>
            <Badge value={resource.data.effect} />
            <Facts
              items={[
                [
                  "Decision",
                  <span className="inline" key="did">
                    <code>{resource.data.decision_id}</code>
                    <CopyButton
                      value={resource.data.decision_id}
                      label="Copy complete decision ID"
                    />
                  </span>,
                ],
                ["Evaluated", date(resource.data.evaluated_at)],
                ["Reasons", resource.data.reason_codes.join(", ")],
                ["Policy reference", resource.data.policy_snapshot_ref],
                ["Manifest reference", resource.data.manifest_snapshot_ref],
                [
                  "Tool schema reference",
                  resource.data.tool_schema_snapshot_ref ?? "Not recorded",
                ],
              ]}
            />
            <JsonView
              value={resource.data.evidence}
              label="Evaluated predicates and observed resource facts"
            />
            <p className="muted">
              An ALLOW decision permits entry. A separate committed receipt is
              required to establish an effect.
            </p>
          </>
        )
      )}
    </Panel>
  );
}
