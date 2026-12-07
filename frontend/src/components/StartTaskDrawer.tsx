import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Agent, Execution, Policy, StartRequest } from "../contracts";
import { navigate, useCommand } from "../hooks";
import { AccessibleDialog } from "./AccessibleDialog";
import { ErrorNotice, Icon, Panel } from "./ui";

export type StartCommandHandle = ReturnType<typeof useCommand<Execution>>;

export function StartTaskForm({
  agent,
  policy,
  inDrawer = false,
  sharedCommand,
  onStarted,
}: {
  agent: Agent;
  policy?: Policy;
  inDrawer?: boolean;
  sharedCommand?: StartCommandHandle;
  onStarted?: () => void;
}) {
  const [lead, setLead] = useState(agent.demo_options.leads[0]?.lead_id ?? "");
  const [sku, setSku] = useState(agent.demo_options.catalog[0]?.sku ?? "");
  const [quantity, setQuantity] = useState("2");
  const [discount, setDiscount] = useState("10");
  const [instruction, setInstruction] = useState("");
  const [validation, setValidation] = useState("");

  const fallbackCommand = useCommand(
    "/executions",
    (c) => api.start(c),
    (value) => {
      onStarted?.();
      navigate("/executions/" + value.execution_id);
    },
  );
  const command = sharedCommand ?? fallbackCommand;

  const blocked =
    command.pending ||
    command.uncertain ||
    !agent.enabled ||
    !policy ||
    !lead ||
    !sku;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const q = Number(quantity);
    const bps = Math.round(Number(discount) * 100);
    if (
      !Number.isInteger(q) ||
      q < 1 ||
      q > 100 ||
      !Number.isFinite(bps) ||
      bps < 0 ||
      bps > 10000
    ) {
      setValidation("Quantity must be 1–100 and discount 0–100%.");
      return;
    }
    setValidation("");
    const body: StartRequest = {
      agent_id: "sales-agent",
      task_type: "prepare_and_submit_quote",
      parameters: {
        lead_id: lead,
        sku,
        quantity: q,
        requested_discount_bps: bps,
      },
      instruction_text: instruction,
    };
    void command.execute(api.command("/executions", body));
  };

  const applyInputPreset = (pctValue: string) => {
    setLead("lead-001");
    setSku("sku-001");
    setQuantity("2");
    setDiscount(pctValue);
    setValidation("");
  };

  const formContent = (
    <form className={inDrawer ? "drawer-form" : undefined} onSubmit={submit}>
      <div className="preset-row" aria-label="Input value presets">
        <button
          type="button"
          className="preset-chip"
          onClick={() => applyInputPreset("10")}
        >
          <b>Prefill 10% standard quote</b>
          <small>lead-001 · sku-001 × 2 (1000 bps)</small>
        </button>
        <button
          type="button"
          className="preset-chip"
          onClick={() => applyInputPreset("25")}
        >
          <b>Prefill 25% policy-denial test</b>
          <small>Tests real gateway denial (2500 bps)</small>
        </button>
      </div>
      <p className="field-help">
        Presets only fill form inputs. Nothing runs or completes until the
        FastAPI backend and trusted gateway execute.
      </p>

      <fieldset disabled={blocked}>
        <label>
          Assigned lead
          <select
            value={lead}
            onChange={(e) => setLead(e.target.value)}
            required
          >
            {agent.demo_options.leads.map((x) => (
              <option key={x.lead_id} value={x.lead_id}>
                {x.lead_id}
              </option>
            ))}
          </select>
        </label>
        <label>
          Product
          <select
            value={sku}
            onChange={(e) => setSku(e.target.value)}
            required
          >
            {agent.demo_options.catalog.map((x) => (
              <option key={x.sku} value={x.sku}>
                {x.label} · {x.sku}
              </option>
            ))}
          </select>
        </label>
        <div className="form-pair">
          <label>
            Quantity
            <input
              type="number"
              min="1"
              max="100"
              step="1"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
          </label>
          <label>
            Requested discount (%)
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              required
              value={discount}
              onChange={(e) => setDiscount(e.target.value)}
            />
          </label>
        </div>
        <p className="field-help">
          Above 20%, the gateway may deny the draft and permit one fixed 10%
          recovery attempt.
        </p>
        <label>
          Optional task instruction
          <textarea
            rows={3}
            maxLength={2048}
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Additional guidance for this synthetic task"
          />
        </label>
        <p className="field-help">
          Untrusted guidance only. Never enter secrets or real customer data.
        </p>
      </fieldset>

      <ErrorNotice error={command.error} />
      {validation && <p role="alert" className="notice danger">{validation}</p>}

      <div className="button-row">
        <button
          className="button primary full"
          disabled={blocked}
          type="submit"
        >
          <Icon name="play" size={16} />
          {command.pending
            ? "Starting execution…"
            : "Start synthetic execution"}
        </button>
      </div>

      {command.uncertain && (
        <div className="button-row">
          <button
            className="button full"
            type="button"
            disabled={command.pending}
            onClick={() => void command.execute()}
          >
            Retry the same task request
          </button>
        </div>
      )}

      <div className="task-footer">
        <Icon name="lock" size={16} />
        <span>No real CRM updates, messages or purchases.</span>
      </div>
    </form>
  );

  if (inDrawer) return formContent;

  return (
    <Panel
      title="Start a synthetic task"
      kicker="Controlled demonstration"
      className="task-panel"
    >
      <p className="muted">
        Prepare a quote. Review its exact scope before any simulated submission.
      </p>
      {formContent}
    </Panel>
  );
}

export function StartTaskDrawer({
  open,
  onClose,
  agent,
  policy,
  sharedCommand,
}: {
  open: boolean;
  onClose: () => void;
  agent: Agent;
  policy?: Policy;
  sharedCommand?: StartCommandHandle;
}) {
  return (
    <AccessibleDialog
      open={open}
      onClose={onClose}
      labelledBy="start-drawer-title"
      variant="drawer"
    >
      <div className="dialog-head">
        <div>
          <span className="eyebrow">New governed run</span>
          <h2 id="start-drawer-title">Start synthetic task</h2>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label="Close start drawer"
          onClick={onClose}
        >
          <Icon name="x" size={16} />
        </button>
      </div>
      <StartTaskForm
        agent={agent}
        policy={policy}
        inDrawer
        sharedCommand={sharedCommand}
        onStarted={onClose}
      />
    </AccessibleDialog>
  );
}
