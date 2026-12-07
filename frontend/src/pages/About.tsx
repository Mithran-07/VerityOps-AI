import { useState } from "react";
import { Heading, Icon, Panel } from "../components/ui";
import {
  dashboardGuides,
  glossary,
  goals,
  questions,
  recommendedGoal,
  workflow,
  type Goal,
  type GoalId,
} from "./aboutContent";

const architectureStages = [
  {
    icon: "user",
    label: "Human operator",
    detail:
      "Configures synthetic sales tasks and grants explicit digest-bound approval before quote submission.",
  },
  {
    icon: "code",
    label: "React frontend",
    detail:
      "Presents verified FastAPI/SQLite execution state, interactive workflow evidence, and scoped approval review.",
  },
  {
    icon: "executions",
    label: "FastAPI backend",
    detail:
      "Enforces same-origin authentication, CSRF, idempotency, rate/readiness fences, and immutable SQLite state.",
  },
  {
    icon: "spark",
    label: "LangGraph + Ollama",
    detail:
      "Produces constrained tool proposals locally. Model inference does not possess execution authority.",
  },
  {
    icon: "shield",
    label: "Trusted gateway",
    detail:
      "Deterministically evaluates every exact proposed tool argument under default-deny policy outside model control.",
    gateway: true,
  },
  {
    icon: "tool",
    label: "Protected tools",
    detail:
      "Execute only when the gateway has issued ALLOW and any required exact-action approval has passed fresh re-check.",
  },
  {
    icon: "receipt",
    label: "SQLite receipts",
    detail:
      "Records atomic local business effects alongside durable tool receipts and audit events.",
  },
];

export function About() {
  const [goal, setGoal] = useState<GoalId>("understand");
  const [description, setDescription] = useState("");
  const [stage, setStage] = useState(0);
  const [archIndex, setArchIndex] = useState(4);
  const recommendation = recommendedGoal(goal, description);

  return (
    <div className="about-page">
      <Heading
        eyebrow="Your five-minute orientation"
        title="About & Getting Started"
      >
        Understand the boundary. Choose a goal. Follow the evidence.
      </Heading>

      <section className="about-hero" aria-labelledby="about-intro">
        <div>
          <span className="about-tag">
            Current MVP · Local synthetic research
          </span>
          <h2 id="about-intro">
            AI can propose.
            <br />
            You keep control.
          </h2>
          <p>
            VerityOps AI helps you see what an AI agent wants to do, check it
            against clear rules, and review sensitive actions before they
            happen. It exists to make agent activity inspectable and policy
            enforcement independent of the model's instructions.
          </p>
          <a className="button primary" href="#/agents">
            Explore the Sales Agent <Icon name="arrow" size={16} />
          </a>
          <span className="about-link-note">
            Opens the registry. No task starts automatically.
          </span>
        </div>

        <div
          className="about-boundary"
          aria-label="Three independent responsibilities"
        >
          <div>
            <Icon name="agents" />
            <span>
              Agent proposes<small>Suggestions are not permission</small>
            </span>
          </div>
          <div>
            <Icon name="shield" />
            <span>
              Gateway checks<small>Rules decide what may run</small>
            </span>
          </div>
          <div>
            <Icon name="lock" />
            <span>
              You review<small>One exact submission at a time</small>
            </span>
          </div>
          <p>1 Sales Agent · 3 protected tools · Local evidence</p>
        </div>
      </section>

      {/* Figma Interactive Architecture Explorer */}
      <section
        className="architecture-explorer"
        aria-labelledby="about-arch-title"
      >
        <div className="architecture-explorer-head">
          <div>
            <span className="eyebrow">Implemented local project architecture</span>
            <h2 id="about-arch-title">Proposal and authority stay separate</h2>
            <p>
              Select any component in the local VerityOps architecture to read
              its exact responsibility and boundary.
            </p>
          </div>
          <span className="concept-badge">TRUSTED-LOCAL MVP</span>
        </div>

        <div
          className="architecture-flow"
          role="group"
          aria-label="Interactive architecture stages"
        >
          {architectureStages.map((item, idx) => (
            <button
              key={item.label}
              type="button"
              className={`arch-stage-btn ${item.gateway ? "gateway" : ""} ${
                archIndex === idx ? "selected" : ""
              }`}
              aria-pressed={archIndex === idx}
              onClick={() => setArchIndex(idx)}
            >
              <Icon name={item.icon} size={20} />
              <span>{item.label}</span>
            </button>
          ))}
        </div>

        <div className="architecture-detail" aria-live="polite">
          <span className="icon-tile">
            <Icon name={architectureStages[archIndex].icon} size={18} />
          </span>
          <div>
            <strong>{architectureStages[archIndex].label}</strong>
            <p>{architectureStages[archIndex].detail}</p>
          </div>
        </div>
      </section>

      <section className="about-section" aria-labelledby="about-goals">
        <p className="eyebrow">A starting point that fits your goal</p>
        <h2 id="about-goals">
          What would you like to achieve with VerityOps AI?
        </h2>
        <p className="about-section-intro">
          Choose a path. Your guidance and checklist update here; nothing is
          executed.
        </p>

        <fieldset className="about-goal-fieldset">
          <legend className="sr-only">Your primary goal</legend>
          <div className="about-goal-grid">
            {goals.map((item) => (
              <label
                className={`about-goal ${goal === item.id ? "selected" : ""}`}
                key={item.id}
              >
                <input
                  type="radio"
                  name="onboarding-goal"
                  value={item.id}
                  checked={goal === item.id}
                  onChange={() => setGoal(item.id)}
                />
                <Icon name={item.icon} size={20} />
                <span>{item.label}</span>
                {item.future && <small>Future exploration</small>}
              </label>
            ))}
          </div>
        </fieldset>

        {goal === "other" && (
          <div className="about-other">
            <label htmlFor="onboarding-goal-note">Describe your goal</label>
            <textarea
              id="onboarding-goal-note"
              maxLength={320}
              rows={2}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              aria-describedby="onboarding-note-help"
              placeholder="For example: understand why a quote was blocked"
            />
            <p id="onboarding-note-help" className="muted">
              Use a general goal, without secrets or private data. Simple word
              matching suggests an existing guide. This note is held only while
              this page is open; it is not sent or saved.
            </p>
          </div>
        )}

        <p role="status" className="about-selection-status">
          Guidance for: {recommendation.label}
        </p>

        <Recommendation
          key={`${goal}:${recommendation.id}`}
          goal={recommendation}
        />
      </section>

      <section className="about-section" aria-labelledby="about-workflow">
        <p className="eyebrow">How VerityOps works</p>
        <h2 id="about-workflow">Follow an action through the boundary</h2>
        <p className="about-section-intro">
          Select a step to see who is responsible and what the evidence means.
        </p>
        <ol className="about-workflow" aria-label="Security workflow steps">
          {workflow.map((step, index) => (
            <li key={step.title}>
              <button
                type="button"
                aria-pressed={stage === index}
                aria-controls="about-stage-detail"
                onClick={() => setStage(index)}
              >
                <span className="about-step-number">{index + 1}</span>
                <Icon name={step.icon} size={18} />
                <span>{step.title}</span>
              </button>
            </li>
          ))}
        </ol>
        <div
          id="about-stage-detail"
          className="about-stage-detail"
          aria-live="polite"
          aria-atomic="true"
        >
          <h3>{workflow[stage].title}</h3>
          <p>{workflow[stage].text}</p>
          <p className="about-example">
            <strong>Sales example:</strong> {workflow[stage].example}
          </p>
        </div>
        <p className="about-footnote">
          Audit runs throughout the flow, including denials. Successful effects
          and receipts commit together; evidence is not created from the model's
          account of events.
        </p>
      </section>

      <Panel
        title="Try the Sales Agent, deliberately"
        kicker="A guided five-minute demonstration"
        className="about-demonstration"
      >
        <p>
          These are bundled fixture examples, not live execution records. Check
          Agents and the active policy for current facts. Opening a link below
          does not run a demonstration.
        </p>
        <ol className="about-demo-steps">
          <li>
            <strong>Choose a permitted task.</strong> In Agents, select
            lead-001, sku-001, quantity 2 and 10% discount. Click Start
            synthetic execution yourself.
          </li>
          <li>
            <strong>Watch the decisions.</strong> In the run's action ledger,
            inspect the lead read and draft ALLOW decisions and their committed
            receipts.
          </li>
          <li>
            <strong>Review the draft.</strong> The bundled example totals USD
            180.02. Submission should show REQUIRE_APPROVAL and no committed
            submission receipt.
          </li>
          <li>
            <strong>Make your decision.</strong> Review exact scope, resources
            and expiry. Acknowledge and approve only if intended, or reject.
            Approval is not a policy override.
          </li>
          <li>
            <strong>Verify the outcome.</strong> An approved submission needs a
            fresh ALLOW, consumed approval and matching final receipt. A
            rejection blocks submission; earlier read/draft receipts remain.
          </li>
          <li>
            <strong>Follow the security trail.</strong> In Security events,
            filter by this execution UUID and inspect approval or denial events
            in sequence.
          </li>
        </ol>
        <div className="about-discount-note">
          <Icon name="shield" />
          <div>
            <h3>The 25% test: request ≠ proposal ≠ decision</h3>
            <p>
              You can request 25%, but the model might propose another value.
              Inspect the actual draft arguments: a 2500-basis-point proposal
              must reach the gateway before you can claim a DISCOUNT_LIMIT test
              was exercised.
            </p>
            <p>
              A denied 25% action stays denied. One separately authorized 10%
              recovery draft may follow, and submission still needs exact-action
              approval. For a denial-only test, do not approve submission; use
              isolated deterministic tests for independent no-handler-entry
              proof.
            </p>
          </div>
        </div>
        <div className="button-row">
          <a className="button primary" href="#/agents">
            Open the synthetic task form
          </a>
          <a className="button" href="#/policies">
            Read the policy first
          </a>
        </div>
      </Panel>

      <section
        className="about-section"
        aria-labelledby="about-dashboard-guide"
      >
        <p className="eyebrow">Your dashboard, explained</p>
        <h2 id="about-dashboard-guide">Know where to look</h2>
        <div className="about-guide-grid">
          {dashboardGuides.map((guide) => (
            <details className="about-disclosure" key={guide.title}>
              <summary>
                {guide.title}
                <span>Guide &amp; example</span>
              </summary>
              <ol>
                {guide.steps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
              <p className="about-example">
                <strong>Example:</strong> {guide.example}
              </p>
              <a className="button" href={guide.href}>
                {guide.link}
                <Icon name="arrow" size={14} />
              </a>
            </details>
          ))}
        </div>
      </section>

      <section className="about-section" aria-labelledby="about-capabilities">
        <p className="eyebrow">A clear scope</p>
        <h2 id="about-capabilities">
          Available today. Possibilities for later.
        </h2>
        <div className="about-capability-grid">
          <article className="panel about-capability">
            <span className="about-tag">Available in this MVP</span>
            <h3>One visible, governed sales workflow</h3>
            <p>
              One trusted local operator and one Synthetic Sales Agent use three
              protected tools: sales.get_lead, sales.create_quote_draft and
              sales.submit_quote.
            </p>
            <p>
              Current features include capability/skill views, deterministic
              policy checks, execution monitoring, exact-action approval, one
              bounded 10% recovery and local SQLite audit evidence. Submission
              updates only the synthetic ledger.
            </p>
          </article>
          <article className="panel about-capability about-future">
            <span className="about-tag future">
              Future directions · Not implemented
            </span>
            <h3>Explicit integrations before broader protection</h3>
            <p>
              <strong>Personal laptop:</strong> other agents and file operations
              would require protected adapters, OS permissions, credential
              handling and appropriate isolation.
            </p>
            <p>
              <strong>Enterprise:</strong> real connectors would need
              organizational identity/roles, stronger isolation and audit
              integrity, retention, operational assurance and licensing review.
            </p>
            <p className="muted">
              These are exploration ideas, not a delivery commitment. Public,
              commercial and enterprise release remain NOT READY. The local
              database owner and host are trusted; this is not a hostile-code
              sandbox.
            </p>
          </article>
        </div>
      </section>

      <section className="about-section" aria-labelledby="about-glossary">
        <p className="eyebrow">No specialist vocabulary required</p>
        <h2 id="about-glossary">Ten terms, in plain language</h2>
        <div className="about-glossary">
          {glossary.map(([term, meaning]) => (
            <details className="about-disclosure" key={term}>
              <summary>{term}</summary>
              <p>{meaning}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="about-section" aria-labelledby="about-faq">
        <p className="eyebrow">Before you go further</p>
        <h2 id="about-faq">Frequently asked questions</h2>
        <div className="about-faq">
          {questions.map(([question, answer]) => (
            <details className="about-disclosure" key={question}>
              <summary>{question}</summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}

function Recommendation({ goal }: { goal: Goal }) {
  const [checked, setChecked] = useState<Set<number>>(new Set());
  return (
    <section
      className="about-recommendation"
      aria-labelledby="about-recommendation-title"
    >
      <div className="about-recommendation-copy">
        <span className={`about-tag ${goal.future ? "future" : ""}`}>
          {goal.future
            ? "Future exploration · Not implemented"
            : "Your recommended route"}
        </span>
        <h3 id="about-recommendation-title">{goal.title}</h3>
        <p>{goal.why}</p>
        <div
          className="about-feature-list"
          aria-label="Current features that can help"
        >
          {goal.features.map((feature) => (
            <span key={feature}>{feature}</span>
          ))}
        </div>
        <p className="about-example">
          <strong>Practical example:</strong> {goal.example}
        </p>
        <a className="button primary" href={goal.href}>
          {goal.link}
          <Icon name="arrow" size={16} />
        </a>
        <p className="about-limit">
          <strong>Know the limit.</strong> {goal.limit}
        </p>
      </div>

      <div className="about-checklist">
        <fieldset>
          <legend>Your next steps</legend>
          <p className="muted">A small checklist for your chosen goal.</p>
          {goal.steps.map((step, index) => (
            <label key={step} className="about-check-item">
              <input
                type="checkbox"
                checked={checked.has(index)}
                onChange={() =>
                  setChecked((previous) => {
                    const next = new Set(previous);
                    if (next.has(index)) next.delete(index);
                    else next.add(index);
                    return next;
                  })
                }
              />
              <span>{step}</span>
            </label>
          ))}
        </fieldset>
        <div className="about-progress-label">
          <span>
            {checked.size} of {goal.steps.length} reminders checked
          </span>
          <Icon name="check" size={15} />
        </div>
        <progress
          aria-label="Getting started progress"
          max={goal.steps.length}
          value={checked.size}
        />
        <p className="about-footnote">
          Personal reminders only. Checking a box does not run a task, approve
          an action or verify a security result. Progress is not saved.
        </p>
      </div>
    </section>
  );
}
