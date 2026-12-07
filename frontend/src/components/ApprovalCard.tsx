import { useEffect, useState } from "react";
import { api } from "../api";
import { useCommand } from "../hooks";
import type { Approval } from "../contracts";
import { CopyButton } from "./CopyButton";
import {
  Badge,
  ErrorNotice,
  Facts,
  Icon,
  JsonView,
  date,
  money,
  pct,
} from "./ui";

export function ApprovalCard({
  approval: a,
  refresh,
  reliable = true,
  onMinimize,
}: {
  approval: Approval;
  refresh: () => void;
  reliable?: boolean;
  onMinimize?: () => void;
}) {
  const [now, setNow] = useState(Date.now());
  const [ack, setAck] = useState(false);
  const [accepted, setAccepted] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const command = useCommand(
    `/approvals/${a.approval_id}/decision`,
    (c) => api.decide(c),
    () => {
      setAccepted(true);
      refresh();
    },
  );

  const expired = now >= Date.parse(a.expires_at);
  const disabled =
    !reliable ||
    expired ||
    a.status !== "pending" ||
    command.pending ||
    command.uncertain ||
    accepted ||
    !!command.error;

  const choose = (decision: "approve" | "reject") =>
    void command.execute(
      api.command(`/approvals/${a.approval_id}/decision`, {
        decision,
        scope_digest: a.scope_digest,
      }),
    );

  return (
    <section className="panel approval" aria-labelledby="approval-heading">
      <div className="approval-title">
        <div className="icon-tile amber">
          <Icon name="lock" />
        </div>
        <div>
          <p className="eyebrow">Human decision required · Protected action review</p>
          <h2 id="approval-heading">Review this simulated submission</h2>
        </div>
        <Badge
          value={expired && a.status === "pending" ? "expired" : a.status}
        />
        {onMinimize && (
          <button
            type="button"
            className="button ghost"
            onClick={onMinimize}
          >
            Inspect workflow
          </button>
        )}
      </div>

      <p className="muted">
        Approval applies to this stored action only. The gateway checks
        authorization again before submission (status stays not_dispatched until
        fresh gateway authorization completes).
      </p>

      <div className="approval-amount-box">
        <span>Exact quote submission total</span>
        <strong>{money(a.review.total_cents, a.review.currency)}</strong>
        <small>
          {a.review.quantity} × {a.review.sku} · {pct(a.review.discount_bps)}{" "}
          discount · Lead {a.review.lead_id}
        </small>
      </div>

      <Facts
        items={[
          ["Agent", a.review.agent_id],
          [
            "Execution",
            <span className="inline" key="exec">
              <code>{a.execution_id}</code>
              <CopyButton value={a.execution_id} label="Copy complete execution ID" />
            </span>,
          ],
          ["Tool", <code>{a.review.tool_id}</code>],
          [
            "Action",
            <span className="inline" key="act">
              <code>{a.action_id}</code>
              <CopyButton value={a.action_id} label="Copy complete action ID" />
            </span>,
          ],
          ["Quote ID", <code>{a.review.quote_id}</code>],
          ["Lead", a.review.lead_id],
          ["Product / SKU", a.review.sku],
          ["Quantity", a.review.quantity],
          ["Discount", pct(a.review.discount_bps)],
          ["Currency", a.review.currency],
          ["Policy version", a.review.policy_version],
          ["Manifest version", a.review.manifest_version],
          ["Expires", date(a.expires_at)],
        ]}
      />

      <div className="scope-digest">
        <div className="scope-digest-head">
          <span className="eyebrow">Exact server scope digest</span>
          <CopyButton value={a.scope_digest} label="Copy complete scope digest" />
        </div>
        <code>{a.scope_digest}</code>
      </div>

      <JsonView
        value={a.review}
        label="Review stored arguments, resource versions and scope references"
      />

      <ErrorNotice error={command.error} />

      {expired && (
        <p role="status" className="notice danger">
          <Icon name="clock" size={16} />
          <span>This approval has expired. Submission is disabled.</span>
        </p>
      )}
      {a.status === "invalidated" && (
        <p role="status" className="notice amber">
          <Icon name="lock" size={16} />
          <span>Scope invalidated. An invalidated approval cannot authorize submission.</span>
        </p>
      )}
      {!reliable && (
        <p className="notice danger">
          <Icon name="x" size={16} />
          <span>Server state could not be refreshed. Approval is disabled.</span>
        </p>
      )}
      {accepted && (
        <p role="status" className="notice">
          <Icon name="check" size={16} />
          <span>
            Your decision was recorded. This does not yet establish a committed
            submission.
          </span>
        </p>
      )}

      <label className="ack">
        <input
          type="checkbox"
          checked={ack}
          disabled={disabled}
          onChange={(e) => setAck(e.target.checked)}
        />
        <span>I reviewed the exact action, amount and scope above.</span>
      </label>

      <div className="button-row">
        <button
          type="button"
          className="button primary"
          disabled={disabled || !ack}
          onClick={() => choose("approve")}
        >
          <Icon name="check" size={16} />
          {command.pending
            ? "Recording decision…"
            : "Approve this simulated submission"}
        </button>
        <button
          type="button"
          className="button danger-outline"
          disabled={disabled}
          onClick={() => choose("reject")}
        >
          <Icon name="x" size={16} />
          Reject submission
        </button>
      </div>

      {!!command.error && !command.uncertain && (
        <div className="button-row">
          <button type="button" className="button" onClick={refresh}>
            <Icon name="refresh" size={16} />
            Refresh approval state
          </button>
        </div>
      )}

      {command.uncertain && (
        <div className="notice amber">
          <Icon name="clock" size={16} />
          <div>
            <p>
              The decision outcome is unknown. Keep this page open and reconcile
              the same request.
            </p>
            <div className="button-row">
              <button
                type="button"
                className="button"
                disabled={command.pending}
                onClick={() => void command.execute()}
              >
                Retry the same decision
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
