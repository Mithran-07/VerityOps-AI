export type GoalId =
  | "understand"
  | "monitor"
  | "policies"
  | "audit"
  | "approval"
  | "personal"
  | "enterprise"
  | "other";

export type Goal = {
  id: GoalId;
  label: string;
  icon: string;
  title: string;
  why: string;
  features: string[];
  steps: string[];
  example: string;
  href: string;
  link: string;
  limit: string;
  future?: boolean;
};

export const goals: Goal[] = [
  {
    id: "understand",
    label: "Understand how VerityOps works",
    icon: "about",
    title: "Start with one action, then follow the evidence",
    why: "An agent's request is only a proposal. VerityOps makes the checks and actual effects visible so you can tell what really happened.",
    features: ["Agent registry", "Interactive workflow", "Execution timeline"],
    steps: [
      "Explore the security workflow below: proposal, checks, decision and evidence.",
      "Open Agents and inspect the Sales Agent's three registered tools.",
      "Read the active policy before starting a synthetic task.",
      "Follow the five-minute demonstration and compare decisions with receipts.",
    ],
    example:
      "The agent may propose a quote; only an authorized draft receives a committed receipt. Submission waits for your separate decision.",
    href: "#/agents",
    link: "Explore the Sales Agent",
    limit:
      "This MVP demonstrates one integrated agent with synthetic sales data. It is not protection for arbitrary software on your computer.",
  },
  {
    id: "monitor",
    label: "Monitor AI agent activities",
    icon: "executions",
    title: "Follow a task from proposal to committed effect",
    why: "A convincing agent response is not proof of an action. Execution records show the proposed tools, decisions, waiting states and receipts.",
    features: ["Executions", "Action ledger", "Model and action counters"],
    steps: [
      "Open Executions and choose a recorded run, or deliberately start a synthetic task in Agents.",
      "Read the status, action budget and model-turn counter.",
      "Inspect each proposed action and its linked authorization decision.",
      "Use committed receipts to confirm effects; keep earlier effects visible if a run stops.",
    ],
    example:
      "A run waiting for approval can already have read and draft receipts. It has no committed submission until a matching submission receipt exists.",
    href: "#/executions",
    link: "Open execution monitoring",
    limit:
      "Only the registered Sales Agent is monitored. Active views refresh about every two seconds while visible; this is not system-wide monitoring.",
  },
  {
    id: "policies",
    label: "Test AI agent security policies",
    icon: "shield",
    title: "Test the boundary, then inspect the original decision",
    why: "A security test should establish what the gateway enforced, independently of what you asked the model to do.",
    features: [
      "Read-only policies",
      "Authorization decisions",
      "Recovery parent links",
    ],
    steps: [
      "Read Policies: the bundled maximum discount is 20% and submission requires exact-action approval.",
      "Deliberately request 25% in a synthetic task; do not approve a submission for a denial-only test.",
      "Inspect the actual draft proposal. Count the test as exercised only if 2500 basis points reached the gateway.",
      "Check DISCOUNT_LIMIT, the denied action's evidence and the separate 10% recovery, if present.",
    ],
    example:
      "A 25% draft proposal is denied. One new draft at 10% may be authorized; this never authorizes the original 25% action.",
    href: "#/policies",
    link: "Review the active policy",
    limit:
      "The model might propose a different discount. A request for 25% alone is not a demonstrated denial. Use isolated deterministic tests for proof of zero forbidden handler entries.",
  },
  {
    id: "audit",
    label: "Review security events and audit records",
    icon: "events",
    title: "Build a trace from decision to outcome",
    why: "A useful investigation connects the same execution, action, decision and receipt instead of relying on a success label.",
    features: [
      "Security-event filters",
      "Decision evidence",
      "Ordered audit timeline",
    ],
    steps: [
      "Open Security events and select an event type or reason such as DISCOUNT_LIMIT.",
      "Filter by the execution UUID to focus on one task.",
      "Follow the execution and decision links; compare action IDs and event sequence numbers.",
      "Match any committed effect to its receipt, and distinguish operator intent from observed facts.",
    ],
    example:
      "Trace an original DISCOUNT_LIMIT decision to recovery.proposed, then inspect the child action's fresh decision and receipt.",
    href: "#/security-events",
    link: "Explore security events",
    limit:
      "Sequence gaps are normal. Audit records omit raw prompts and model prose; the database owner can alter the local database, so this is not tamper-proof evidence.",
  },
  {
    id: "approval",
    label: "Control sensitive actions through human approval",
    icon: "lock",
    title: "Review one exact submission before it can proceed",
    why: "Approval lets you make an explicit decision about a specific action. The gateway still checks whether that action is permitted.",
    features: [
      "Execution approval card",
      "Exact stored scope",
      "Approve or reject controls",
    ],
    steps: [
      "Open a run awaiting approval in Executions.",
      "Review the agent, action, quote, lead, product, quantity, discount, total, policy and expiry.",
      "Choose deliberately: acknowledge the scope and approve, or reject the submission.",
      "Inspect the final decision and receipt. Approval acceptance alone does not mean submission committed.",
    ],
    example:
      "For the bundled sku-001 example, quantity 2 at 10% totals USD 180.02. Approval applies only to the exact stored action you reviewed.",
    href: "#/executions",
    link: "Review execution approvals",
    limit:
      "Approval cannot override policy, renew an expired request or authorize another action. This MVP uses one trusted local operator, not a team approval system.",
  },
  {
    id: "personal",
    label: "Explore personal laptop AI security",
    icon: "agents",
    title: "Understand the laptop boundary before extending it",
    why: "Knowing which actions are integrated prevents a local demo from being mistaken for device-wide protection.",
    features: [
      "Registered tool inventory",
      "Current policy boundary",
      "Synthetic task evidence",
    ],
    steps: [
      "Inspect Agents to see the only tools currently integrated.",
      "Use the synthetic workflow to learn how proposals are checked.",
      "Identify which real application or file operation would need a separate protected adapter.",
      "Treat OS permissions, isolated execution and credential handling as prerequisites for future integrations.",
    ],
    example:
      "A future file-writing assistant would need an explicit file adapter and enforced OS permissions. The current Sales Agent has no file-access tool.",
    href: "#/agents",
    link: "Inspect the current agent boundary",
    limit:
      "Not implemented: monitoring every laptop agent, blocking arbitrary file access or containing hostile local code. These are future exploration ideas, not delivery commitments.",
    future: true,
  },
  {
    id: "enterprise",
    label: "Explore enterprise AI agent security",
    icon: "policies",
    title: "Explore the governance pattern, not a production deployment",
    why: "The demo illustrates policy, approval and evidence concepts that would need stronger identity and isolation for real organizational use.",
    features: [
      "Policy snapshots",
      "Scoped approval",
      "Execution and security evidence",
    ],
    steps: [
      "Review the current policy and its three synthetic tool grants.",
      "Trace an approval and its committed receipt in a recorded execution.",
      "Identify the real agent and service integrations that would need independent authorization.",
      "Evaluate organizational identity, roles, isolation, audit integrity, retention and operations before any enterprise use.",
    ],
    example:
      "A future CRM deployment would need real connector controls and organizational identity; today's submit tool only updates a synthetic SQLite ledger.",
    href: "#/policies",
    link: "Explore the governance baseline",
    limit:
      "Not implemented: enterprise connectors, SSO/RBAC, multi-tenancy or production operations. Public, commercial and enterprise release remain NOT READY; model and redistribution rights also need review.",
    future: true,
  },
  {
    id: "other",
    label: "Other — describe your goal",
    icon: "about",
    title: "Turn your goal into a small, observable question",
    why: "Start with one agent action you want to understand, and identify which evidence would answer your question.",
    features: ["Agent registry", "Policies", "Execution evidence"],
    steps: [
      "Describe a general goal without secrets, private documents or real customer details.",
      "Check whether the current Sales Agent's three tools cover that goal.",
      "Choose a matching guide here and inspect its current dashboard section.",
      "For anything outside the synthetic workflow, identify the integrations needed rather than assuming it is supported.",
    ],
    example:
      "“Understand why a quote stopped” can be investigated using the execution's stop reason, decision links and receipts.",
    href: "#/agents",
    link: "Check available capabilities",
    limit:
      "This page suggests existing guides using simple local word matching. It cannot evaluate arbitrary systems, change a policy or run a task for you.",
  },
];

export function recommendedGoal(id: GoalId, description: string): Goal {
  if (id === "other") {
    const matches: [RegExp, GoalId][] = [
      [/\b(enterprise|organization|team|sso|rbac)\b/i, "enterprise"],
      [/\b(laptop|computer|device|file|files)\b/i, "personal"],
      [/\b(approval|approve|approvals|sensitive)\b/i, "approval"],
      [/\b(audit|incident|evidence|events|records)\b/i, "audit"],
      [/\b(policy|policies|discount|enforcement|test)\b/i, "policies"],
      [/\b(monitor|monitoring|activity|activities|progress)\b/i, "monitor"],
      [/\b(understand|learn|explain)\b/i, "understand"],
    ];
    const match = matches.find(([pattern]) => pattern.test(description));
    if (match) return goals.find((goal) => goal.id === match[1])!;
  }
  return goals.find((goal) => goal.id === id)!;
}

export const workflow = [
  {
    title: "Propose",
    icon: "agents",
    text: "The AI agent suggests a registered tool and its arguments. Its task text and skill guidance do not give it permission.",
    example:
      "A draft proposal includes lead-001, sku-001, quantity 2 and a discount.",
  },
  {
    title: "Evaluate",
    icon: "shield",
    text: "The security gateway checks the request and reads trusted facts, such as who owns the lead. The model cannot choose its own identity or bypass this gateway.",
    example:
      "The gateway checks that this synthetic lead is assigned to the Sales Agent.",
  },
  {
    title: "Apply policy",
    icon: "policies",
    text: "The active policy supplies the rules. These deterministic checks do not ask the model whether its own action is safe.",
    example:
      "The bundled rule permits discounts from 0% through 20% and quantities from 1 through 100.",
  },
  {
    title: "Decide",
    icon: "lock",
    text: "The result is ALLOW, DENY or REQUIRE_APPROVAL. If authorization cannot be determined, INDETERMINATE stops the action. Human approval is scoped intent followed by fresh checks, never a policy override.",
    example:
      "A proposed 25% draft is DENY / DISCOUNT_LIMIT. A permitted submission waits for exact-action approval.",
  },
  {
    title: "Execute",
    icon: "executions",
    text: "Only an ALLOW can enter a protected tool. After approval, the gateway reloads the same action and checks its scope, resources and expiry again.",
    example:
      "A separately authorized 10% recovery can create a new draft; it does not execute the denied 25% proposal.",
  },
  {
    title: "Record evidence",
    icon: "events",
    text: "Decisions and denials are recorded too. A successful SQLite effect, its audit evidence and committed receipt are saved together; submission also consumes its approval in that transaction.",
    example:
      "A submission receipt identifies the actual committed action and ALLOW decision. Model claims are not receipts.",
  },
];

export const dashboardGuides = [
  {
    title: "Agents",
    href: "#/agents",
    link: "Open Agents",
    steps: [
      "Inspect the enabled Sales Agent, tool schemas, skill version and effective policy.",
      "Choose an assigned synthetic lead and an existing product; set quantity and discount.",
      "Click Start synthetic execution only when you intend to run the task.",
    ],
    example: "lead-001 · sku-001 · quantity 2 · 10% requested discount.",
  },
  {
    title: "Executions",
    href: "#/executions",
    link: "Open Executions",
    steps: [
      "Open a run and follow its action ledger and ordered timeline.",
      "Completed requires a matching final submission receipt. Waiting for approval is not completion.",
      "A denied action can have a separate recovery. Blocked means policy or approval prevented the goal; failed means a model, runtime or storage problem stopped processing.",
      "Cancelled means the operator stopped the run; interrupted means live process context was lost on restart. Earlier committed effects remain visible in every stopped state.",
    ],
    example:
      "A run with two receipts may have read a lead and created a draft, while submission still waits.",
  },
  {
    title: "Policies",
    href: "#/policies",
    link: "Open Policies",
    steps: [
      "Read the active rule version, grants and constraints; this view cannot edit policy.",
      "Check the bundled 20% discount maximum, assigned-lead requirement and same-run quote ownership.",
      "A sole over-limit discount denial may permit one separate 10% alternative with fresh authorization.",
    ],
    example: "A 2500-basis-point draft exceeds the 2000-basis-point maximum.",
  },
  {
    title: "Security events",
    href: "#/security-events",
    link: "Open Security events",
    steps: [
      "Filter by event type, reason, agent or execution UUID.",
      "Follow links to the corresponding execution and authorization decision.",
      "Read event sequence and provenance; empty results or sequence gaps do not prove that nothing happened.",
    ],
    example:
      "Filter DISCOUNT_LIMIT for a denial, or recovery.proposed for its distinct alternative.",
  },
  {
    title: "Human approvals",
    href: "#/executions",
    link: "Find approvals in Executions",
    steps: [
      "Open a run awaiting approval and inspect the exact stored scope, amount and expiry.",
      "Approve deliberately using the review checkbox, or reject. Never treat a digest alone as a complete review.",
      "Check the fresh decision and final receipt; expired, stale, rejected or consumed approvals cannot authorize another submission.",
    ],
    example:
      "Review the bundled USD 180.02 submission at 10%; your decision applies to that action only.",
  },
];

export const glossary = [
  [
    "AI agent",
    "Software that uses a model to suggest steps toward a task. Here it is one Synthetic Sales Agent; it has no final authorization authority.",
  ],
  [
    "Security gateway",
    "The independent, deterministic checkpoint every protected tool proposal must pass before it can run.",
  ],
  [
    "Policy",
    "Versioned rules defining which registered tools and resource constraints are permitted. Skill text is guidance, not policy.",
  ],
  [
    "Authorization",
    "The gateway's decision about whether a specific action is permitted under current rules and facts.",
  ],
  [
    "Approval",
    "The local operator's explicit consent to one exact submission. It is not a grant to ignore other restrictions.",
  ],
  [
    "Execution",
    "One task run, with its own actions, limits, status and evidence. A run may stop after some earlier effects committed.",
  ],
  [
    "Security event",
    "A recorded security-relevant fact, such as a denial, approval change or recovery proposal.",
  ],
  [
    "Audit trail",
    "The stored, ordered events and linked records used to reconstruct decisions and outcomes. It is not tamper-proof against the local database owner.",
  ],
  [
    "Committed receipt",
    "A record linked to a tool action and its ALLOW decision, saved when the operation successfully commits. Receipts include protected reads as well as mutations.",
  ],
  [
    "Recovery",
    "One supported safer alternative after an eligible denial. Here it is a new 10% draft proposal, independently authorized; the original denial remains.",
  ],
];

export const questions = [
  [
    "Can VerityOps monitor every AI agent on my computer?",
    "No. This MVP monitors only its integrated Synthetic Sales Agent and three registered sales tools. Other agents require explicit integration; it is not a background device-wide monitor.",
  ],
  [
    "Can it prevent unauthorized file access?",
    "The Sales Agent has no file-access tool. VerityOps does not enforce computer-wide file permissions or contain arbitrary hostile Python. A future file integration would need narrow adapters, OS permissions and appropriate isolation.",
  ],
  [
    "Can AI agents change their own security policies?",
    "No supported agent tool or dashboard action edits policy. The model cannot change identity, grant itself tools or turn skill instructions into permissions. This assumes trusted backend code and a trusted host.",
  ],
  [
    "What happens when an action violates a policy?",
    "The gateway records DENY and does not invoke that action's protected handler. A sole over-limit draft discount can permit one new 10% recovery action. Other failures or uncertainty stop safely; there is no open-ended retry loop.",
  ],
  [
    "Why does a submission require approval?",
    "Submission changes the local synthetic quote ledger. The operator must review one exact action before the gateway performs fresh authorization and, if permitted, commits it. Nothing is sent to a real CRM or customer.",
  ],
  [
    "How can I verify that an action was actually blocked?",
    "Inspect the original action's arguments, DENY reason and linked evidence, then check for a corresponding receipt or resource mutation. Absence of a receipt alone does not prove a handler was never entered and rolled back. Isolated deterministic tests with independent handler-entry counters provide that stronger check; the dashboard has no function-entry counter.",
  ],
  [
    "How do I investigate security incidents?",
    "Start with Security events, filter by reason and execution UUID, then follow decision and timeline links. Compare IDs, stored policy facts, approvals and committed receipts. Preserve evidence; do not repeat an uncertain mutation with a new request key. This MVP has no alerting or incident-response service.",
  ],
  [
    "What is the difference between the MVP and future enterprise functionality?",
    "Today: one trusted local operator, one synthetic Sales Agent, three tools and local SQLite evidence. Enterprise connectors, organizational identity, roles, multi-tenancy, stronger isolation and production operations are not implemented or promised. Enterprise/public/commercial readiness remains NOT READY; licensing also requires review.",
  ],
];
