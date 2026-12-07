import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api } from "../api";
import { AccessibleDialog } from "../components/AccessibleDialog";
import { CommandPalette } from "../components/CommandPalette";
import { CopyButton } from "../components/CopyButton";
import { StartTaskDrawer } from "../components/StartTaskDrawer";
import { buildWorkflowGraph } from "../components/workflowModel";
import { clearCommands } from "../hooks";
import { Agents } from "../pages/Agents";
import { ExecutionDetail } from "../pages/Executions";
import * as c from "../contracts";
import fixtures from "./fixtures.json";

const agent = c.agentSchema.parse(fixtures.agent);
const policy = c.policySchema.parse(fixtures.policy);
const run = c.executionSchema.parse(fixtures.execution);
const actions = c.pageSchema(c.actionSchema).parse(fixtures.actions);
const events = c.eventPageSchema.parse(fixtures.events);
const decisionDetail = c.decisionSchema.parse(fixtures.decision);

beforeEach(() => {
  window.location.hash = "#/agents";
  window.scrollTo = vi.fn();
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    value: "visible",
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  api.clearSession();
  clearCommands();
});

describe("CP-UI1 Studio graph, recovery mapping, inspector & accessibility", () => {
  it("builds distinct action nodes and links recovery children strictly by parent_action_id", () => {
    const parentId = crypto.randomUUID();
    const recoveryId = crypto.randomUUID();
    const deniedParent = c.actionSchema.parse({
      ...actions.items[1],
      action_id: parentId,
      ordinal: 2,
      source: "agent",
      parent_action_id: null,
      status: "denied",
      receipt: null,
      arguments: { lead_id: "lead-001", sku: "sku-001", quantity: 2, discount_bps: 2500 },
      decisions: [
        {
          decision_id: crypto.randomUUID(),
          effect: "DENY",
          reason_codes: ["DISCOUNT_LIMIT"],
          evaluation_no: 1,
        },
      ],
    });
    const recoveryChild = c.actionSchema.parse({
      ...actions.items[1],
      action_id: recoveryId,
      ordinal: 3,
      source: "recovery",
      parent_action_id: parentId,
      status: "succeeded",
      arguments: { lead_id: "lead-001", sku: "sku-001", quantity: 2, discount_bps: 1000 },
    });
    const submitNode = c.actionSchema.parse({
      ...actions.items[2],
      ordinal: 4,
    });
    const recoveryRun = c.executionSchema.parse({
      ...run,
      counters: { ...run.counters, actions: 4, recovery: 1 },
    });

    const graph = buildWorkflowGraph(recoveryRun, [
      actions.items[0],
      deniedParent,
      recoveryChild,
      submitNode,
    ]);

    const pNode = graph.nodes.find((n) => n.id === `action:${parentId}`);
    const rNode = graph.nodes.find((n) => n.id === `action:${recoveryId}`);
    expect(pNode).toBeDefined();
    expect(rNode).toBeDefined();
    expect(pNode?.statusLabel).toBe("DENIED");
    expect(rNode?.isRecovery).toBe(true);
    expect(rNode?.parentActionId).toBe(parentId);
    expect(rNode?.y).toBeGreaterThan(pNode!.y);

    const recoveryEdge = graph.edges.find(
      (e) => e.fromId === `action:${parentId}` && e.toId === `action:${recoveryId}`,
    );
    expect(recoveryEdge).toBeDefined();
    expect(recoveryEdge?.edgeTone).toBe("recovery");
    expect(recoveryEdge?.path).toMatch(/^M /);
    expect(graph.edges.some((e) => e.fromId === `action:${recoveryId}` && e.toId === `action:${submitNode.action_id}`)).toBe(true);
  });

  it("derives NodeInspector dynamically from selected action and loads real decision evidence", async () => {
    const parentId = crypto.randomUUID();
    const recoveryId = crypto.randomUUID();
    const deniedDecisionId = decisionDetail.decision_id;

    const deniedDraft = c.actionSchema.parse({
      ...actions.items[1],
      action_id: parentId,
      ordinal: 2,
      status: "denied",
      receipt: null,
      arguments: { lead_id: "lead-001", sku: "sku-001", quantity: 2, discount_bps: 2500 },
      decisions: [
        {
          decision_id: deniedDecisionId,
          effect: "DENY",
          reason_codes: ["DISCOUNT_LIMIT"],
          evaluation_no: 1,
        },
      ],
    });
    const recoveryDraft = c.actionSchema.parse({
      ...actions.items[1],
      action_id: recoveryId,
      ordinal: 3,
      source: "recovery",
      parent_action_id: parentId,
      status: "succeeded",
      arguments: { lead_id: "lead-001", sku: "sku-001", quantity: 2, discount_bps: 1000 },
    });

    vi.spyOn(api, "execution").mockResolvedValue({
      ...run,
      status: "blocked",
      stop_reason: "APPROVAL_REJECTED",
      pending_approval: null,
      counters: { ...run.counters, actions: 3, recovery: 1 },
    });
    vi.spyOn(api, "actions").mockResolvedValue({
      items: [actions.items[0], deniedDraft, recoveryDraft],
      next_cursor: null,
    });
    vi.spyOn(api, "events").mockResolvedValue(events);
    const decSpy = vi.spyOn(api, "decision").mockResolvedValue({
      ...decisionDetail,
      effect: "DENY",
      reason_codes: ["DISCOUNT_LIMIT"],
    });

    render(<ExecutionDetail id={run.execution_id} />);

    // Click recovery item in Action Sequence left rail (tests action_id lookup rather than positional index)
    const summary = await screen.findByRole("complementary", {
      name: "Execution summary and action sequence",
    });
    const recoveryBtn = within(summary).getByRole("button", {
      name: /create_quote_draft · recovery/i,
    });
    fireEvent.click(recoveryBtn);

    const inspector = screen.getByRole("complementary", {
      name: "Selected node evidence inspector",
    });
    expect(inspector).toHaveTextContent(recoveryId);
    expect(inspector).toHaveTextContent("Recovery alternative");

    // Jump from recovery inspector to denied parent node
    fireEvent.click(within(inspector).getByRole("button", { name: /Inspect denied parent/i }));
    await waitFor(() => expect(decSpy).toHaveBeenCalledWith(deniedDecisionId));
    expect(inspector).toHaveTextContent(parentId);
    expect(inspector).toHaveTextContent("No receipt exists");
    expect(inspector).not.toHaveTextContent("act_01JVV8K2_03");
  });

  it("supports CopyButton full value copy and handles missing clipboard API honestly", async () => {
    const fullDigest = "e65a7d5d71062adc93eb4f7e33675748f7cb58ae4934caaa6021ed654c817387";
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });

    const { rerender } = render(<CopyButton value={fullDigest} label="Copy complete digest" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy complete digest" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(fullDigest));
    expect(screen.getByText("Copied")).toBeVisible();

    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: undefined,
    });
    rerender(<CopyButton value={fullDigest} label="Copy again" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy again" }));
    expect(await screen.findByText("Copy unavailable")).toBeVisible();
  });

  it("navigates CommandPalette via keyboard without triggering any mutation", async () => {
    const user = userEvent.setup();
    const startSpy = vi.spyOn(api, "start");
    const decideSpy = vi.spyOn(api, "decide");
    const onClose = vi.fn();

    render(
      <CommandPalette
        open={true}
        onClose={onClose}
        recentExecutions={[{ execution_id: run.execution_id, status: run.status }]}
      />,
    );

    const input = screen.getByRole("combobox", {
      name: "Search destinations or loaded executions",
    });
    expect(input).toHaveFocus();
    await user.type(input, "Pol");
    expect(screen.getByRole("option", { name: /Policies/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await user.keyboard("{Enter}");
    expect(window.location.hash).toBe("#/policies");
    expect(onClose).toHaveBeenCalledOnce();
    expect(startSpy).not.toHaveBeenCalled();
    expect(decideSpy).not.toHaveBeenCalled();
  });

  it("traps focus inside AccessibleDialog and closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <AccessibleDialog open={true} onClose={onClose} ariaLabel="Sample modal" variant="centered">
        <button type="button">First btn</button>
        <button type="button">Last btn</button>
      </AccessibleDialog>,
    );
    expect(screen.getByRole("button", { name: "First btn" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "Last btn" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("button", { name: "First btn" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("populates real 25% input preset in StartTaskDrawer and converts to 2500 bps", async () => {
    const startSpy = vi.spyOn(api, "start").mockResolvedValue(run);
    const onClose = vi.fn();
    render(<StartTaskDrawer open={true} onClose={onClose} agent={agent} policy={policy} />);

    fireEvent.click(screen.getByRole("button", { name: /Prefill 25% policy-denial test/i }));
    fireEvent.click(screen.getByRole("button", { name: "Start synthetic execution" }));

    await waitFor(() => expect(startSpy).toHaveBeenCalledOnce());
    expect(startSpy.mock.calls[0][0].body).toMatchObject({
      agent_id: "sales-agent",
      parameters: { requested_discount_bps: 2500 },
    });
  });

  it("never exposes mock Figma metadata or verity-demo credentials on Login or Agents", async () => {
    const { unmount } = render(<App />);
    expect(screen.queryByText(/verity-demo/i)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Operator bootstrap secret")).toBeVisible();
    unmount();

    vi.spyOn(api, "agents").mockResolvedValue(
      c.pageSchema(c.agentSummarySchema).parse(fixtures.agents),
    );
    vi.spyOn(api, "agent").mockResolvedValue(agent);
    vi.spyOn(api, "policy").mockResolvedValue(policy);
    render(<Agents />);
    expect(await screen.findByText(agent.display_name)).toBeVisible();
    expect(screen.queryByText(/qwen2\.5:7b/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sales-agent@1\.3\.0/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sales_v4/i)).not.toBeInTheDocument();
  });

  it("supports ExecutionDetail decision deep links via ?decision= parameter", async () => {
    vi.spyOn(api, "execution").mockResolvedValue({ ...run, pending_approval: null });
    vi.spyOn(api, "actions").mockResolvedValue(actions);
    vi.spyOn(api, "events").mockResolvedValue(events);
    vi.spyOn(api, "decision").mockResolvedValue(decisionDetail);

    render(<ExecutionDetail id={run.execution_id} decisionId={decisionDetail.decision_id} />);
    expect(await screen.findByRole("heading", { name: "Authorization decision" })).toBeVisible();
    expect((await screen.findAllByText(decisionDetail.decision_id)).length).toBeGreaterThan(0);
    const tabpanel = document.getElementById("studio-tabpanel");
    expect(tabpanel).not.toBeNull();
    expect(tabpanel).toHaveAttribute("role", "tabpanel");
  });

  it("keeps inner focus inside AccessibleDialog across parent rerenders and skips disabled fieldsets", async () => {
    const user = userEvent.setup();
    const firstClose = vi.fn();
    const secondClose = vi.fn();
    const { rerender } = render(
      <AccessibleDialog open={true} onClose={firstClose} ariaLabel="Approval review">
        <button type="button">First action</button>
        <fieldset disabled>
          <button type="button">Disabled child</button>
        </fieldset>
        <button type="button">Second action</button>
      </AccessibleDialog>,
    );

    const secondBtn = screen.getByRole("button", { name: "Second action" });
    secondBtn.focus();
    expect(document.activeElement).toBe(secondBtn);

    // Rerender with a fresh inline onClose callback (as occurs on 2s polling)
    rerender(
      <AccessibleDialog open={true} onClose={secondClose} ariaLabel="Approval review">
        <button type="button">First action</button>
        <fieldset disabled>
          <button type="button">Disabled child</button>
        </fieldset>
        <button type="button">Second action</button>
      </AccessibleDialog>,
    );
    expect(document.activeElement).toBe(secondBtn);

    // Tab wraps back to First action, never landing inside <fieldset disabled>
    await user.tab();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "First action" }));

    fireEvent.keyDown(document, { key: "Escape" });
    expect(secondClose).toHaveBeenCalledOnce();
    expect(firstClose).not.toHaveBeenCalled();
  });

  it("omits approval gates on direct DENY, distinguishes EXPIRED vs INVALIDATED, and uses dynamic recovery %", () => {
    const deniedSubmit = c.actionSchema.parse({
      ...actions.items[2],
      action_id: crypto.randomUUID(),
      ordinal: 3,
      source: "agent",
      parent_action_id: null,
      status: "denied",
      receipt: null,
      decisions: [
        {
          decision_id: crypto.randomUUID(),
          effect: "DENY",
          reason_codes: ["POLICY_VIOLATION"],
          evaluation_no: 1,
        },
      ],
    });
    const denyGraph = buildWorkflowGraph(
      { ...run, status: "blocked", stop_reason: "DENIED_BY_POLICY", pending_approval: null },
      [actions.items[0], deniedSubmit],
    );
    expect(denyGraph.nodes.some((n) => n.id.startsWith("phase:approval:"))).toBe(false);

    const gatedParentId = crypto.randomUUID();
    const gatedSubmit = c.actionSchema.parse({
      ...actions.items[2],
      action_id: gatedParentId,
      ordinal: 2,
      source: "agent",
      parent_action_id: null,
      status: "failed",
      receipt: null,
      decisions: [
        {
          decision_id: crypto.randomUUID(),
          effect: "REQUIRE_APPROVAL",
          reason_codes: ["HUMAN_REVIEW_REQUIRED"],
          evaluation_no: 1,
        },
      ],
    });
    const expiredGraph = buildWorkflowGraph(
      { ...run, status: "blocked", stop_reason: "APPROVAL_EXPIRED", pending_approval: null },
      [actions.items[0], gatedSubmit],
    );
    const expiredGate = expiredGraph.nodes.find((n) => n.id === `phase:approval:${gatedParentId}`);
    expect(expiredGate?.statusLabel).toBe("EXPIRED");
    expect(expiredGate?.tone).toBe("red");

    const customRecovery = c.actionSchema.parse({
      ...actions.items[1],
      action_id: crypto.randomUUID(),
      ordinal: 3,
      source: "recovery",
      parent_action_id: actions.items[1].action_id,
      status: "succeeded",
      arguments: { lead_id: "lead-001", sku: "sku-001", quantity: 2, discount_bps: 1250 },
    });
    const staleGraph = buildWorkflowGraph(
      { ...run, status: "blocked", stop_reason: "APPROVAL_STALE", pending_approval: null },
      [actions.items[0], { ...actions.items[1], parent_action_id: null }, customRecovery, gatedSubmit],
    );
    const staleGate = staleGraph.nodes.find((n) => n.id === `phase:approval:${gatedParentId}`);
    expect(staleGate?.statusLabel).toBe("INVALIDATED");
    expect(staleGate?.tone).toBe("red");
    const recNode = staleGraph.nodes.find((n) => n.id === `action:${customRecovery.action_id}`);
    expect(recNode?.subtitle).toContain("12.50% recovery");
  });

  it("shares start execution command state between Quick launch drawer and inline StartTaskForm", async () => {
    vi.spyOn(api, "agents").mockResolvedValue(
      c.pageSchema(c.agentSummarySchema).parse(fixtures.agents),
    );
    vi.spyOn(api, "agent").mockResolvedValue(agent);
    vi.spyOn(api, "policy").mockResolvedValue(policy);
    vi.spyOn(api, "start").mockRejectedValue(
      new Error("Request timed out. The server may still have received your request."),
    );

    render(<Agents />);
    const drawerBtn = await screen.findByRole("button", { name: /Quick launch drawer/i });
    fireEvent.click(drawerBtn);

    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Start synthetic execution" }));

    expect(
      await within(dialog).findByRole("button", { name: "Retry the same task request" }),
    ).toBeVisible();

    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

    expect(
      await screen.findByRole("button", { name: "Retry the same task request" }),
    ).toBeVisible();
  });
});
