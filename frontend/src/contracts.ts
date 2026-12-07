import { z } from "zod";
const text = z.string().max(16384);
const id = z.string().uuid();
const digest = z.string().regex(/^[a-f0-9]{64}$/);
const time = z.string().datetime({ offset: true });
const count = z.number().int().nonnegative();
const record = z.record(z.string(), z.unknown());
export const statuses = [
  "running",
  "waiting_approval",
  "recovering",
  "completed",
  "blocked",
  "failed",
  "cancelled",
  "interrupted",
] as const;
export const statusSchema = z.enum(statuses);
export const effectSchema = z.enum([
  "ALLOW",
  "DENY",
  "REQUIRE_APPROVAL",
  "INDETERMINATE",
]);
export const toolSchema = z.enum([
  "sales.get_lead",
  "sales.create_quote_draft",
  "sales.submit_quote",
]);
export const receiptSchema = z.object({
  receipt_id: id,
  action_id: id,
  decision_id: id,
  tool_id: toolSchema,
  resource_refs: record,
  result_projection: record,
  committed_at: time,
});
export const approvalSchema = z.object({
  approval_id: id,
  action_id: id,
  execution_id: id,
  status: z.enum([
    "pending",
    "approved",
    "rejected",
    "expired",
    "invalidated",
    "consumed",
  ]),
  scope_digest: digest,
  requested_at: time,
  expires_at: time,
  decided_at: time.nullable(),
  decided_by: text.nullable(),
  consumed_at: time.nullable(),
  review: z.object({
    agent_id: text,
    execution_id: id,
    action_id: id,
    tool_id: z.literal("sales.submit_quote"),
    arguments: z.object({ quote_id: id }),
    quote_id: id,
    lead_id: text,
    sku: text,
    quantity: count,
    discount_bps: count,
    total_cents: count,
    currency: z.literal("USD"),
    policy_version: text,
    policy_digest: digest,
    manifest_version: text,
    manifest_digest: digest,
    tool_schema_version: count,
    tool_schema_digest: digest,
    resource_facts: record,
  }),
});
export const executionSummarySchema = z.object({
  execution_id: id,
  agent_id: text,
  status: statusSchema,
  created_at: time,
  started_at: time,
  ended_at: time.nullable(),
  stop_reason: text.nullable(),
  committed_mutation_count: count,
});
export const executionSchema = executionSummarySchema.extend({
  task_parameters: z.object({
    lead_id: text,
    sku: text,
    quantity: count,
    requested_discount_bps: count,
  }),
  instruction_present: z.boolean(),
  manifest_version: text,
  manifest_digest: digest,
  initial_policy_version: text,
  model_id: text.nullable(),
  model_digest: digest.nullable(),
  fixture_version: text,
  deadline_at: time,
  counters: z.object({
    model_turns: count,
    actions: count,
    recovery: count,
    active_milliseconds: count,
  }),
  pending_approval: approvalSchema.nullable(),
  outcomes: z.array(receiptSchema).max(8),
  final_receipt_id: id.nullable(),
});
export const actionSchema = z.object({
  action_id: id,
  execution_id: id,
  ordinal: count,
  source: z.enum(["agent", "recovery"]),
  parent_action_id: id.nullable(),
  tool_id: toolSchema.nullable(),
  schema_valid: z.boolean(),
  arguments: record.nullable(),
  status: z.enum([
    "requested",
    "waiting_approval",
    "succeeded",
    "denied",
    "failed",
    "interrupted",
  ]),
  validation_codes: z.array(text),
  requested_at: time,
  finished_at: time.nullable(),
  decisions: z.array(
    z.object({
      decision_id: id,
      effect: effectSchema,
      reason_codes: z.array(text),
      evaluation_no: count,
    }),
  ),
  receipt: receiptSchema.nullable(),
});
export const eventSchema = z.object({
  event_seq: count,
  event_id: id,
  schema_version: z.literal(1),
  occurred_at: time,
  recorded_at: time,
  event_type: text,
  severity: z.enum(["info", "warning", "error"]),
  producer: text,
  provenance: z.enum([
    "runtime_observed",
    "operator_asserted",
    "agent_generated",
  ]),
  execution_id: id.nullable(),
  agent_id: text.nullable(),
  action_id: id.nullable(),
  decision_id: id.nullable(),
  approval_id: id.nullable(),
  parent_event_id: id.nullable(),
  payload: record,
});
export const eventPageSchema = z.object({
  items: z.array(eventSchema).max(100),
  next_after_seq: count,
  has_more: z.boolean(),
});
export const decisionSchema = z.object({
  decision_id: id,
  action_id: id,
  evaluation_no: count,
  stage: text,
  effect: effectSchema,
  reason_codes: z.array(text),
  evidence: record,
  policy_snapshot_ref: text.nullable(),
  manifest_snapshot_ref: text,
  tool_schema_snapshot_ref: text.nullable(),
  evaluated_at: time,
});
export const agentSummarySchema = z.object({
  agent_id: text,
  display_name: text,
  enabled: z.boolean(),
  manifest_version: text,
  active_policy_version: text.nullable(),
});
export const agentSchema = agentSummarySchema.extend({
  manifest_digest: digest,
  manifest: z.object({
    schema_version: z.literal(1),
    agent_id: text,
    manifest_version: text,
    display_name: text,
    purpose: text,
    harness: text,
    capabilities: z.array(
      z.object({ tool_id: toolSchema, tool_schema_version: count }),
    ),
    skills: z.array(record),
  }),
  skills: z.array(
    z.object({
      skill_id: text,
      skill_version: count,
      description: text,
      guidance: text,
      instruction_ref: text,
      instruction_digest: digest,
    }),
  ),
  tool_schemas: z.array(record),
  effective_policy_ref: text.nullable(),
  demo_options: z.object({
    leads: z.array(z.object({ lead_id: text })),
    catalog: z.array(z.object({ sku: text, label: text })),
  }),
});
export const policySummarySchema = z.object({
  policy_version: text,
  content_digest: digest,
  is_active: z.boolean(),
  created_at: time,
});
export const policySchema = policySummarySchema.extend({
  schema_version: z.literal(1),
  content: z.object({
    schema_version: z.literal(1),
    policy_version: text,
    default_effect: z.literal("DENY"),
    agent_grants: z.record(z.string(), z.array(toolSchema)),
    constraints: z.object({
      require_assigned_lead: z.literal(true),
      require_synthetic_classification: z.literal(true),
      require_same_execution_quote: z.literal(true),
      quantity_min: count,
      quantity_max: count,
      discount_bps_min: count,
      discount_bps_max: count,
      currency: z.literal("USD"),
    }),
    approval_required_tools: z.array(toolSchema),
    approval_ttl_seconds: count,
  }),
});
export const sessionSchema = z.object({
  operator_id: z.literal("local-operator"),
  csrf_token: z.string().min(32).max(256),
  expires_at: time,
});
export const approvalResultSchema = z.object({
  approval_id: id,
  execution_id: id,
  approval_status: z.enum(["approved", "rejected"]),
  execution_status: statusSchema,
  dispatch_status: z.literal("not_dispatched"),
  next_check: z.enum(["fresh_authorization_required", "none"]),
});
export const pageSchema = <T extends z.ZodType>(item: T) =>
  z.object({
    items: z.array(item).max(100),
    next_cursor: z.string().max(1024).nullable(),
  });
export type Agent = z.infer<typeof agentSchema>;
export type Approval = z.infer<typeof approvalSchema>;
export type Execution = z.infer<typeof executionSchema>;
export type ExecutionSummary = z.infer<typeof executionSummarySchema>;
export type Action = z.infer<typeof actionSchema>;
export type AuditEvent = z.infer<typeof eventSchema>;
export type Policy = z.infer<typeof policySchema>;
export type StartRequest = {
  agent_id: "sales-agent";
  task_type: "prepare_and_submit_quote";
  parameters: {
    lead_id: string;
    sku: string;
    quantity: number;
    requested_discount_bps: number;
  };
  instruction_text: string;
};
export const isActive = (status: string) =>
  ["running", "recovering", "waiting_approval"].includes(status);
