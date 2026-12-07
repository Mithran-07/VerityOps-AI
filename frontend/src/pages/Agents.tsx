import { useState } from "react";
import { api } from "../api";
import { StartTaskDrawer, StartTaskForm } from "../components/StartTaskDrawer";
import {
  Badge,
  CopyButton,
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
import { navigate, useCommand, useResource } from "../hooks";

const previewStages = [
  { id: "task", title: "Task input", tech: "operator.request", icon: "spark" },
  { id: "lead", title: "Retrieve lead", tech: "sales.get_lead", icon: "user" },
  {
    id: "draft",
    title: "Create quote draft",
    tech: "sales.create_quote_draft",
    icon: "tool",
  },
  {
    id: "policy",
    title: "Evaluate policy",
    tech: "gateway.authorize",
    icon: "shield",
    boundary: true,
  },
  {
    id: "approval",
    title: "Human approval",
    tech: "approval.exact_action",
    icon: "lock",
  },
  {
    id: "submit",
    title: "Submit quote",
    tech: "sales.submit_quote",
    icon: "arrow",
  },
  {
    id: "receipt",
    title: "Durable receipt",
    tech: "receipt.commit",
    icon: "receipt",
  },
];

export function Agents() {
  const [cursor, setCursor] = useState<string>();
  const list = useResource(() => api.agents(cursor), "agents:" + cursor);

  return (
    <>
      <Heading
        eyebrow="Governed agents"
        title="Agents"
        action={
          <a className="button" href="#/about">
            <Icon name="about" size={16} />
            Getting started
          </a>
        }
      >
        Behavior proposes. Policy decides. Every protected action leaves
        durable evidence.
      </Heading>

      <ErrorNotice error={list.error} />

      {list.loading ? (
        <Loading />
      ) : list.data?.items.length ? (
        list.data.items.map((agent) => (
          <AgentProfile key={agent.agent_id} id={agent.agent_id} />
        ))
      ) : (
        !list.error && <Empty title="No agents registered" />
      )}

      {(list.data?.next_cursor || cursor) && (
        <div className="pagination">
          {cursor && (
            <button
              type="button"
              className="button"
              onClick={() => setCursor(undefined)}
            >
              First agents
            </button>
          )}
          {list.data?.next_cursor && (
            <button
              type="button"
              className="button"
              onClick={() => setCursor(list.data!.next_cursor!)}
            >
              Next agents
            </button>
          )}
        </div>
      )}
    </>
  );
}

function AgentProfile({ id }: { id: string }) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const startCommand = useCommand(
    "/executions",
    (c) => api.start(c),
    (value) => {
      setDrawerOpen(false);
      navigate("/executions/" + value.execution_id);
    },
  );

  const resource = useResource(async () => {
    const agent = await api.agent(id);
    const policy = agent.effective_policy_ref
      ? await api.policy(agent.effective_policy_ref)
      : undefined;
    return { agent, policy };
  }, id);

  if (resource.loading) return <Loading />;
  if (!resource.data) return <ErrorNotice error={resource.error} />;

  const { agent: a, policy } = resource.data;

  return (
    <>
      <ErrorNotice error={resource.error} />

      <section className="agent-banner" aria-label="Registered agent profile">
        <div className="agent-avatar">
          <Icon name="spark" size={26} />
        </div>
        <div className="agent-banner-copy">
          <div className="inline">
            <h2>{a.display_name}</h2>
            <Badge value={a.enabled ? "enabled" : "disabled"} />
          </div>
          <p>{a.manifest.purpose}</p>
          <div className="agent-tags">
            <span>
              Agent <code>{a.agent_id}</code>
            </span>
            <span>
              Manifest <code>{a.manifest_version}</code>
            </span>
            <span>
              Harness <code>{a.manifest.harness}</code>
            </span>
            <span>
              Model <code>Observed per execution (local Ollama runtime)</code>
            </span>
          </div>
        </div>
        <div className="inline">
          <span className="synthetic-tag">Synthetic data only</span>
          <button
            type="button"
            className="button primary"
            onClick={() => setDrawerOpen(true)}
          >
            <Icon name="play" size={15} />
            Quick launch drawer
          </button>
        </div>
      </section>

      <section
        className="split-guidance-grid"
        aria-label="Guidance versus enforced permission"
      >
        <div className="split-guidance-col">
          <span className="eyebrow">Behavior &amp; guidance</span>
          <h3>What the agent is taught to propose</h3>
          <p className="muted">
            Prompt skills encourage catalog-grounded quote arguments and valid
            lead identifiers, but hold zero authority.
          </p>
        </div>
        <div className="split-guidance-col enforced">
          <span className="eyebrow">Enforced permission</span>
          <h3>What the agent may actually do</h3>
          <p className="muted">
            The trusted gateway independently checks every proposed action under{" "}
            <code>{policy?.policy_version ?? "unavailable policy"}</code>{" "}
            (default deny, exact-action approval).
          </p>
        </div>
      </section>

      <div className="workspace-grid">
        <div className="stack">
          <Panel
            title="Capabilities & registered tools"
            kicker="Declared inventory · exposure is not authorization"
          >
            <p className="muted">
              Declarations describe eligibility. Only the active security policy
              and fresh gateway checks can authorize an action.
            </p>
            <div className="tool-list">
              {a.manifest.capabilities.map((cap) => (
                <div className="tool-row" key={cap.tool_id}>
                  <span className="icon-tile">
                    <Icon
                      name={
                        cap.tool_id === "sales.submit_quote"
                          ? "lock"
                          : cap.tool_id === "sales.get_lead"
                            ? "user"
                            : "tool"
                      }
                      size={17}
                    />
                  </span>
                  <div>
                    <code>{cap.tool_id}</code>
                    <p>
                      {cap.tool_id === "sales.get_lead"
                        ? "Read the assigned synthetic lead"
                        : cap.tool_id === "sales.create_quote_draft"
                          ? "Create a policy-constrained quote draft"
                          : "Submit a reviewed simulated quote"}
                    </p>
                  </div>
                  <span className="tool-version">
                    Schema v{cap.tool_schema_version}
                  </span>
                </div>
              ))}
            </div>
            <JsonView
              value={a.tool_schemas}
              label="Inspect registered tool schemas"
            />
          </Panel>

          <Panel title="Skill guidance" kicker="Behavior, not permission">
            {a.skills.map((skill) => (
              <article key={skill.skill_id} className="skill">
                <div className="inline">
                  <h3>{skill.description}</h3>
                  <span className="version-pill">v{skill.skill_version}</span>
                </div>
                <p className="guidance">{skill.guidance}</p>
                <div className="inline">
                  <code>{skill.instruction_ref}</code>
                  <CopyButton
                    value={skill.instruction_digest}
                    label="Copy skill instruction digest"
                  />
                </div>
              </article>
            ))}
            <div className="notice">
              <Icon name="shield" size={16} />
              <span>
                Skill text cannot grant access, change policy or approve a
                submission.
              </span>
            </div>
          </Panel>

          <Panel
            title="Effective security policy"
            kicker="Enforced by VerityOps"
          >
            {policy ? (
              <>
                <div className="inline">
                  <a href="#/policies" className="button">
                    Inspect {policy.policy_version} →
                  </a>
                  <CopyButton
                    value={policy.content_digest}
                    label="Copy effective policy digest"
                  />
                </div>
                <Facts
                  items={[
                    [
                      "Maximum discount",
                      pct(policy.content.constraints.discount_bps_max),
                    ],
                    [
                      "Lead access",
                      policy.content.constraints.require_assigned_lead
                        ? "Assigned synthetic leads only"
                        : "Not available",
                    ],
                    ["Quote ownership", "Same execution"],
                    ["Default decision", policy.content.default_effect],
                    ["Submission", "Explicit exact-action approval"],
                    ["Recovery", "One fixed 10% alternative"],
                  ]}
                />
                <p className="muted">
                  Policy grant:{" "}
                  {policy.content.agent_grants[a.agent_id]?.join(", ") ||
                    "None"}
                  .
                </p>
              </>
            ) : (
              <p className="notice danger">
                No effective policy is available. A capability declaration is
                insufficient to authorize execution.
              </p>
            )}
          </Panel>
        </div>

        <StartTaskForm agent={a} policy={policy} sharedCommand={startCommand} />
      </div>

      <Panel
        title="Governed path to action"
        kicker="Read-only execution contract"
        className="governed-path-panel"
      >
        <div className="preview-flow" role="list" aria-label="Governed execution stages">
          {previewStages.map((stage, idx) => (
            <div className="preview-step" role="listitem" key={stage.id}>
              <div className={`step-node ${stage.boundary ? "boundary" : ""}`}>
                <span className="step-index">{String(idx + 1).padStart(2, "0")}</span>
                <Icon name={stage.icon} size={17} />
                <b>{stage.title}</b>
                <code>{stage.tech}</code>
              </div>
              {idx < previewStages.length - 1 && (
                <span className="preview-arrow" aria-hidden="true">
                  <Icon name="arrow" size={14} />
                </span>
              )}
            </div>
          ))}
        </div>
        <div className="notice">
          <Icon name="shield" size={16} />
          <span>
            Deterministic trust boundary: AI output creates a proposal only —
            authorization, consent, and committed receipts are enforced by the
            backend.
          </span>
        </div>
      </Panel>

      <StartTaskDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        agent={a}
        policy={policy}
        sharedCommand={startCommand}
      />
    </>
  );
}
