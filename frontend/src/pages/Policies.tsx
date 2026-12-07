import { useState } from "react";
import { api } from "../api";
import { CopyButton } from "../components/CopyButton";
import {
  Badge,
  date,
  Empty,
  ErrorNotice,
  Facts,
  Heading,
  Icon,
  JsonView,
  Loading,
  Panel,
  pct,
} from "../components/ui";
import { useResource } from "../hooks";

export function Policies() {
  const [cursor, setCursor] = useState<string>();
  const list = useResource(() => api.policies(cursor), "policies:" + cursor);

  return (
    <>
      <Heading
        eyebrow="Deterministic governance · Read-only explorer"
        title="Policies"
        action={
          <span className="read-only">
            <Icon name="lock" size={15} />
            <span>Read-only · Editing unavailable in MVP</span>
          </span>
        }
      >
        Enforceable permissions and constraints evaluated by the trusted gateway
        outside model control.
      </Heading>

      <div className="notice">
        <Icon name="shield" size={16} />
        <span>
          The LLM is never the authorization authority. Skills and declared
          capabilities cannot override these rules.
        </span>
      </div>

      <ErrorNotice error={list.error} />

      {list.loading ? (
        <Loading />
      ) : list.data?.items.length ? (
        list.data.items.map((item) => (
          <PolicyDetail
            key={item.policy_version}
            version={item.policy_version}
          />
        ))
      ) : (
        !list.error && <Empty title="No policy snapshots available" />
      )}

      {(list.data?.next_cursor || cursor) && (
        <div className="pagination">
          {cursor && (
            <button
              type="button"
              className="button"
              onClick={() => setCursor(undefined)}
            >
              First page
            </button>
          )}
          {list.data?.next_cursor && (
            <button
              type="button"
              className="button"
              onClick={() => setCursor(list.data!.next_cursor!)}
            >
              Next page
            </button>
          )}
        </div>
      )}
    </>
  );
}

function PolicyDetail({ version }: { version: string }) {
  const [openRule, setOpenRule] = useState<number | null>(0);
  const resource = useResource(() => api.policy(version), "policy:" + version);

  if (resource.loading) return <Loading />;
  if (!resource.data) return <ErrorNotice error={resource.error} />;

  const p = resource.data;
  const c = p.content.constraints;

  const enforcedRules = [
    {
      title: "Assigned lead required",
      summary: c.require_assigned_lead
        ? "Lead access is restricted to leads assigned to the registered agent."
        : "Not enforced",
      badge: "AUTHORIZED",
      spec: `constraint.require_assigned_lead = ${String(c.require_assigned_lead)}\nreason_code_on_fail = "LEAD_NOT_ASSIGNED"`,
    },
    {
      title: `Discount range · ${pct(c.discount_bps_min)}–${pct(c.discount_bps_max)}`,
      summary:
        "Quote drafts outside this discount ceiling are deterministically denied by the gateway.",
      badge: "DENY_OVER_CAP",
      spec: `constraint.discount_bps_min = ${c.discount_bps_min}\nconstraint.discount_bps_max = ${c.discount_bps_max}\nreason_code_on_fail = "DISCOUNT_LIMIT"`,
    },
    {
      title: "Exact-action approval",
      summary: `Tools [${p.content.approval_required_tools.join(", ")}] require digest-bound approval before dispatch.`,
      badge: "APPROVAL REQUIRED",
      spec: `approval_required_tools = ${JSON.stringify(p.content.approval_required_tools)}\napproval_ttl_seconds = ${p.content.approval_ttl_seconds}\nreason_code = "APPROVAL_REQUIRED"`,
    },
    {
      title: "Same-execution quote & synthetic isolation",
      summary:
        "Submitted quotes must match the current execution and synthetic data classification.",
      badge: "AUTHORIZED",
      spec: `require_same_execution_quote = ${String(c.require_same_execution_quote)}\nrequire_synthetic_classification = ${String(c.require_synthetic_classification)}\ncurrency = "${c.currency}"`,
    },
    {
      title: "Fixed 10% bounded recovery",
      summary:
        "Eligible DISCOUNT_LIMIT failures may propose one separately authorized 10% alternative.",
      badge: "RECOVERY",
      spec: `recovery_budget_per_execution = 1\nfixed_alternative_discount_bps = 1000\nrequires_fresh_gateway_check = true`,
    },
  ];

  return (
    <div className="stack">
      <Panel>
        <div className="policy-header">
          <span className="icon-tile">
            <Icon name="policies" size={24} />
          </span>
          <div>
            <p className="eyebrow">Policy snapshot</p>
            <h2>{p.policy_version}</h2>
          </div>
          <Badge value={p.is_active ? "active_policy" : "inactive"} />
          <div>
            <span className="eyebrow">Default</span>
            <Badge value={p.content.default_effect} />
          </div>
        </div>

        <Facts
          items={[
            ["Default authorization", p.content.default_effect],
            ["Created", date(p.created_at)],
            [
              "Approval lifetime",
              `${p.content.approval_ttl_seconds} seconds maximum`,
            ],
            ["Scope", `Agents: ${Object.keys(p.content.agent_grants).join(", ") || "None"}`],
          ]}
        />

        <div className="scope-digest">
          <div className="scope-digest-head">
            <span className="eyebrow">Immutable content digest</span>
            <CopyButton
              value={p.content_digest}
              label="Copy complete policy digest"
            />
          </div>
          <code>{p.content_digest}</code>
        </div>
      </Panel>

      <div className="policy-layout">
        <div className="stack">
          <section aria-label="Enforced gateway rules">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Gateway evaluation matrix</span>
                <h2>Enforced rules</h2>
              </div>
            </div>
            <div className="rule-accordion">
              {enforcedRules.map((rule, idx) => {
                const isOpen = openRule === idx;
                return (
                  <div className="rule-item" key={rule.title}>
                    <button
                      type="button"
                      className="rule-trigger"
                      aria-expanded={isOpen}
                      onClick={() => setOpenRule(isOpen ? null : idx)}
                    >
                      <span className="rule-num">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                      <div>
                        <h3>{rule.title}</h3>
                        <p>{rule.summary}</p>
                      </div>
                      <Badge value={rule.badge} />
                      <Icon name="chevron" size={15} />
                    </button>
                    {isOpen && (
                      <div className="rule-body">
                        <pre>{rule.spec}</pre>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          <div className="two-columns">
            <Panel
              title="Granted tool inventory"
              kicker="Subject to every constraint"
            >
              {Object.entries(p.content.agent_grants).map(([agent, tools]) => (
                <div key={agent}>
                  <h3>{agent}</h3>
                  <div className="tool-list">
                    {tools.map((tool) => (
                      <div className="tool-row" key={tool}>
                        <Icon
                          name={
                            p.content.approval_required_tools.includes(tool)
                              ? "lock"
                              : "check"
                          }
                          size={16}
                        />
                        <div>
                          <code>{tool}</code>
                          <p>
                            {p.content.approval_required_tools.includes(tool)
                              ? "Exact-action approval required"
                              : "Fresh gateway authorization required"}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
              <p className="muted">
                Capabilities can narrow this inventory. They never grant
                permissions beyond policy.
              </p>
            </Panel>

            <Panel
              title="Enforced constraints"
              kicker="No prompt-based overrides"
            >
              <Facts
                items={[
                  [
                    "Lead access",
                    c.require_assigned_lead
                      ? "Assigned lead only"
                      : "Not enforced",
                  ],
                  [
                    "Classification",
                    c.require_synthetic_classification
                      ? "Synthetic only"
                      : "Not enforced",
                  ],
                  [
                    "Quote scope",
                    c.require_same_execution_quote
                      ? "Same execution only"
                      : "Not enforced",
                  ],
                  ["Quantity", `${c.quantity_min}–${c.quantity_max}`],
                  [
                    "Discount range",
                    `${pct(c.discount_bps_min)}–${pct(c.discount_bps_max)}`,
                  ],
                  ["Currency", c.currency],
                ]}
              />
            </Panel>
          </div>
        </div>

        <Panel
          title="Guidance is not authority."
          kicker="Separation of concerns"
        >
          <div className="tool-list">
            <div className="tool-row">
              <span className="icon-tile">
                <Icon name="agents" size={16} />
              </span>
              <div>
                <strong>Capability declaration</strong>
                <p>Tool schema eligible to propose.</p>
              </div>
            </div>
            <div className="tool-row">
              <span className="icon-tile">
                <Icon name="spark" size={16} />
              </span>
              <div>
                <strong>Skill guidance</strong>
                <p>Preferred model behavior only.</p>
              </div>
            </div>
            <div className="tool-row">
              <span className="icon-tile">
                <Icon name="shield" size={16} />
              </span>
              <div>
                <strong>Enforced policy</strong>
                <p>Deterministic gateway authorization.</p>
              </div>
            </div>
          </div>
          <div className="notice">
            <Icon name="lock" size={15} />
            <span>Only enforced policy can authorize protected execution.</span>
          </div>
        </Panel>
      </div>

      <Panel title="Exact policy record">
        <JsonView
          value={p.content}
          label="Inspect structured enforceable policy"
        />
        <p className="muted">
          Policy modification is disabled in this control plane. Missing or
          indeterminate authorization fails closed.
        </p>
      </Panel>
    </div>
  );
}
