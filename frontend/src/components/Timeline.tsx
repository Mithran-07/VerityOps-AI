import type { Action, AuditEvent } from "../contracts";
import { Badge, date, Empty, JsonView } from "./ui";

export function actionState(action: Action) {
  if (action.receipt) return "COMMITTED";
  if (action.status === "denied") return "DENIED";
  if (action.status === "failed") return "FAILED";
  if (action.status === "interrupted") return "INTERRUPTED";
  const effect = action.decisions.at(-1)?.effect;
  if (effect === "ALLOW") return "AUTHORIZED";
  if (effect === "DENY") return "DENIED";
  if (effect === "INDETERMINATE") return "INDETERMINATE";
  if (effect === "REQUIRE_APPROVAL") return "REQUIRE_APPROVAL";
  return "PROPOSED";
}

export function eventState(event: AuditEvent) {
  if (event.provenance === "agent_generated") return "PROPOSED";
  if (event.event_type === "authorization.decided")
    return typeof event.payload.effect === "string"
      ? event.payload.effect
      : "INDETERMINATE";
  if (
    event.event_type === "tool.completed" &&
    typeof event.payload.receipt_id === "string"
  )
    return "COMMITTED";
  if (
    event.event_type === "tool.failed" ||
    event.event_type === "runtime.guard_failed" ||
    event.event_type === "model.call_failed"
  )
    return "FAILED";
  if (
    event.event_type === "action.requested" ||
    event.event_type === "recovery.proposed"
  )
    return "PROPOSED";
  return null;
}

export function Timeline({
  events,
  executionId,
}: {
  events: AuditEvent[];
  executionId: string;
}) {
  const sorted = [...events].sort((a, b) => a.event_seq - b.event_seq);
  if (!sorted.length)
    return (
      <Empty title="No events recorded yet">
        Events will appear in server sequence order.
      </Empty>
    );

  return (
    <ol className="timeline" aria-label="Execution event timeline">
      {sorted.map((event) => {
        const state = eventState(event);
        return (
          <li
            key={event.event_id}
            className={event.severity === "error" ? "event-error" : ""}
          >
            <div className="timeline-track">
              <span />
            </div>
            <div className="timeline-body">
              <div className="timeline-header">
                <span className="event-title">
                  {event.event_type.replaceAll(".", " / ").replaceAll("_", " ")}
                </span>
                {state && <Badge value={state} />}
                <span className="sequence">#{event.event_seq}</span>
              </div>
              <p className="event-meta">
                <time dateTime={event.occurred_at}>
                  {date(event.occurred_at)}
                </time>
                <span>·</span>
                {event.provenance === "agent_generated"
                  ? "Agent-generated · unverified"
                  : event.provenance === "operator_asserted"
                    ? "Operator intent · not a business effect"
                    : "Observed by " + event.producer}
              </p>
              {event.provenance === "agent_generated" ? (
                <p className="muted">
                  Model content omitted. This is not evidence of authorization
                  or completion.
                </p>
              ) : (
                <>
                  {(() => {
                    const text = Array.isArray(event.payload.reason_codes)
                      ? event.payload.reason_codes
                          .filter((x) => typeof x === "string")
                          .join(" · ")
                      : typeof event.payload.reason_code === "string"
                        ? event.payload.reason_code
                        : "";
                    return text ? <p className="event-reasons">{text}</p> : null;
                  })()}
                  <JsonView
                    value={event.payload}
                    label="Sanitized event facts"
                  />
                </>
              )}
              {event.decision_id && (
                <a
                  href={`#/executions/${executionId}?decision=${event.decision_id}`}
                >
                  Inspect authorization decision →
                </a>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
