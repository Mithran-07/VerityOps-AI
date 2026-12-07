const tones: Record<string, string> = {
  running: "blue",
  recovering: "violet",
  RECOVERY: "violet",
  waiting_approval: "amber",
  completed: "green",
  blocked: "red",
  failed: "red",
  cancelled: "neutral",
  interrupted: "neutral",
  ALLOW: "blue",
  AUTHORIZED: "blue",
  APPROVED: "green",
  COMMITTED: "green",
  DENY: "red",
  DENIED: "red",
  DENY_OVER_CAP: "red",
  FAILED: "red",
  INTERRUPTED: "orange",
  INDETERMINATE: "amber",
  REQUIRE_APPROVAL: "amber",
  PROPOSED: "neutral",
  pending: "amber",
  approved: "blue",
  consumed: "green",
  rejected: "red",
  expired: "red",
  invalidated: "red",
  REJECTED: "red",
  INVALIDATED: "red",
  EXPIRED: "red",
  REQUIRED: "amber",
  RECORDED: "green",
  "AWAITING APPROVAL": "amber",
  enabled: "green",
  active_policy: "green",
};

const labels: Record<string, string> = {
  waiting_approval: "Awaiting approval",
  ALLOW: "AUTHORIZED",
  DENY: "DENIED",
  REQUIRE_APPROVAL: "Approval required",
  INDETERMINATE: "Indeterminate · stopped",
};

export function toneFor(value: string): string {
  return tones[value] ?? "neutral";
}

export function StatusBadge({ value }: { value: string }) {
  const tone = toneFor(value);
  return (
    <span className={`badge ${tone}`}>
      <span className="status-dot" aria-hidden="true" />
      {labels[value] ?? value.replaceAll("_", " ")}
    </span>
  );
}
