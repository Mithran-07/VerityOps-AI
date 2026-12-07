import { useMemo, useState } from "react";
import { api } from "../api";
import { eventState } from "../components/Timeline";
import {
  Badge,
  CopyButton,
  date,
  Empty,
  ErrorNotice,
  Heading,
  Icon,
  JsonView,
  Loading,
  Panel,
  runLink,
  short,
} from "../components/ui";
import { useResource } from "../hooks";

const eventTypes = [
  "authorization.decided",
  "approval.requested",
  "approval.decided",
  "approval.expired",
  "approval.invalidated",
  "approval.consumed",
  "recovery.proposed",
  "recovery.exhausted",
  "runtime.guard_failed",
  "security.request_rejected",
];

const reasons = [
  "DISCOUNT_LIMIT",
  "QUANTITY_LIMIT",
  "APPROVAL_REQUIRED",
  "APPROVAL_REJECTED",
  "APPROVAL_EXPIRED",
  "APPROVAL_STALE",
  "APPROVAL_REUSED",
  "LEAD_NOT_ASSIGNED",
  "RESOURCE_NOT_SYNTHETIC",
  "RESOURCE_CHANGED",
  "QUOTE_SCOPE_MISMATCH",
  "QUOTE_NOT_DRAFT",
  "PROCESS_RESTARTED",
  "OPERATOR_CANCELLED",
  "TOOL_FAILED",
  "DEADLINE_EXCEEDED",
  "FACTS_UNAVAILABLE",
  "POLICY_UNAVAILABLE",
  "REGISTRY_UNAVAILABLE",
  "MODEL_UNAVAILABLE",
  "MODEL_OUTPUT_INVALID",
  "MODEL_TIMEOUT",
  "CONTEXT_OVERFLOW",
  "OUTPUT_OVERFLOW",
  "BUDGET_EXHAUSTED",
  "GOAL_UNFULFILLED",
  "COMMIT_OUTCOME_UNKNOWN",
  "AUDIT_UNAVAILABLE",
  "RUN_NOT_ACTIVE",
  "NOT_DECLARED",
  "NO_GRANT",
  "UNKNOWN_TOOL",
  "INVALID_ARGUMENTS",
  "SCHEDULING_FAILED",
];

export function SecurityEvents() {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [draftId, setDraftId] = useState("");
  const [after, setAfter] = useState(0);

  const resource = useResource(
    () => api.security(filters, after),
    "security:" + JSON.stringify(filters) + ":" + after,
  );

  const update = (name: string, value: string) => {
    setAfter(0);
    setFilters((f) => ({ ...f, [name]: value }));
  };

  const loadedSummary = useMemo(() => {
    const items = resource.data?.items ?? [];
    return {
      total: items.length,
      errors: items.filter((e) => e.severity === "error").length,
      approvals: items.filter((e) => e.event_type.startsWith("approval.")).length,
      recoveries: items.filter((e) => e.event_type.startsWith("recovery.")).length,
    };
  }, [resource.data?.items]);

  return (
    <>
      <Heading
        eyebrow="Security audit"
        title="Security events"
        action={
          <button
            type="button"
            className="button"
            onClick={() => {
              setAfter(0);
              resource.refresh();
            }}
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        }
      >
        Denials, approval decisions, bounded recovery, and runtime security
        failures recorded by the local gateway.
      </Heading>

      {resource.data && resource.data.items.length > 0 && (
        <div
          className="event-summary-bar"
          aria-label="Loaded event page breakdown (applies only to current page)"
        >
          <div className="event-stat-tile">
            <span>Loaded events</span>
            <b>{loadedSummary.total}</b>
          </div>
          <div className="event-stat-tile">
            <span>Severity: error</span>
            <b>{loadedSummary.errors}</b>
          </div>
          <div className="event-stat-tile">
            <span>Approval signals</span>
            <b>{loadedSummary.approvals}</b>
          </div>
          <div className="event-stat-tile">
            <span>Recovery signals</span>
            <b>{loadedSummary.recoveries}</b>
          </div>
        </div>
      )}

      <form
        className="toolbar event-filters"
        onSubmit={(e) => {
          e.preventDefault();
          update("execution_id", draftId.trim());
        }}
      >
        <label>
          Event type
          <select
            value={filters.event_type ?? ""}
            onChange={(e) => update("event_type", e.target.value)}
          >
            <option value="">All security events</option>
            {eventTypes.map((type) => (
              <option key={type}>{type}</option>
            ))}
          </select>
        </label>

        <label>
          Reason
          <select
            value={filters.reason_code ?? ""}
            onChange={(e) => update("reason_code", e.target.value)}
          >
            <option value="">All reasons</option>
            {reasons.map((reason) => (
              <option key={reason}>{reason}</option>
            ))}
          </select>
        </label>

        <label>
          Agent
          <select
            value={filters.agent_id ?? ""}
            onChange={(e) => update("agent_id", e.target.value)}
          >
            <option value="">All / system</option>
            <option value="sales-agent">Sales Agent</option>
          </select>
        </label>

        <label>
          Execution UUID
          <input
            value={draftId}
            onChange={(e) => setDraftId(e.target.value)}
            placeholder="Filter by execution UUID"
            pattern="[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
          />
        </label>

        <button className="button" type="submit">
          <Icon name="filter" size={14} />
          Apply execution filter
        </button>
      </form>

      <ErrorNotice error={resource.error} />

      {resource.loading ? (
        <Loading />
      ) : (
        <Panel
          title="Recorded security events"
          kicker="Ascending server sequence"
        >
          {resource.data?.items.length
            ? resource.data.items.map((event) => {
                const badge = eventState(event);
                const reasonText = Array.isArray(event.payload.reason_codes)
                  ? event.payload.reason_codes
                      .filter((x) => typeof x === "string")
                      .join(" · ")
                  : typeof event.payload.reason_code === "string"
                    ? event.payload.reason_code
                    : "";

                return (
                  <article className="security-event" key={event.event_id}>
                    <div className="inline">
                      <span className="icon-tile amber">
                        <Icon
                          name={
                            event.event_type.startsWith("approval")
                              ? "lock"
                              : "events"
                          }
                          size={16}
                        />
                      </span>
                      <div className="grow">
                        <h3>{event.event_type}</h3>
                        <p className="muted">
                          {date(event.occurred_at)} · #{event.event_seq} ·{" "}
                          {event.provenance.replaceAll("_", " ")}
                        </p>
                      </div>
                      {badge && <Badge value={badge} />}
                    </div>

                    {reasonText && (
                      <p className="event-reasons">{reasonText}</p>
                    )}

                    <div className="button-row">
                      {event.execution_id && (
                        <>
                          <a
                            className="button secondary"
                            href={runLink(event.execution_id)}
                          >
                            Execution {short(event.execution_id)} →
                          </a>
                          <CopyButton
                            value={event.execution_id}
                            label="Copy complete execution ID"
                          />
                        </>
                      )}
                      {event.decision_id && event.execution_id && (
                        <a
                          className="button secondary"
                          href={`${runLink(event.execution_id)}?decision=${event.decision_id}`}
                        >
                          Authorization decision →
                        </a>
                      )}
                    </div>

                    <JsonView
                      value={event.payload}
                      label="Sanitized security facts"
                    />
                  </article>
                );
              })
            : !resource.error && (
                <Empty title="No matching security events">
                  No events matched these filters. This is not a claim that no
                  security failures exist.
                </Empty>
              )}
        </Panel>
      )}

      <div className="pagination">
        <button
          type="button"
          className="button"
          disabled={after === 0}
          onClick={() => setAfter(0)}
        >
          First events
        </button>
        <button
          type="button"
          className="button"
          disabled={!resource.data?.has_more}
          onClick={() => setAfter(resource.data!.next_after_seq)}
        >
          Next events
        </button>
      </div>

      <p className="field-help">
        Filters use existing API fields. Sequence gaps are normal; they do not
        establish missing effects. Summary counts reflect only the loaded page.
      </p>
    </>
  );
}
