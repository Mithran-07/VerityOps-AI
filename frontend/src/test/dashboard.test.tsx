import {
  act,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { api, ApiClient, ApiError } from "../api";
import { ApprovalCard } from "../components/ApprovalCard";
import { actionState, Timeline } from "../components/Timeline";
import { Agents } from "../pages/Agents";
import { ExecutionDetail, Executions } from "../pages/Executions";
import { Policies } from "../pages/Policies";
import { SecurityEvents } from "../pages/SecurityEvents";
import { clearCommands, useResource } from "../hooks";
import * as c from "../contracts";
import fixtures from "./fixtures.json";
const agent = c.agentSchema.parse(fixtures.agent),
  policy = c.policySchema.parse(fixtures.policy);
const run = c.executionSchema.parse(fixtures.execution);
const actions = c.pageSchema(c.actionSchema).parse(fixtures.actions);
const events = c.eventPageSchema.parse(fixtures.events);
const approval = () => ({
  ...c.approvalSchema.parse(fixtures.approval),
  expires_at: new Date(Date.now() + 60000).toISOString(),
});
const session = () => ({
  operator_id: "local-operator" as const,
  expires_at: new Date(Date.now() + 3600000).toISOString(),
});
const response = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
function stubData() {
  vi.spyOn(api, "agents").mockResolvedValue(
    c.pageSchema(c.agentSummarySchema).parse(fixtures.agents),
  );
  vi.spyOn(api, "agent").mockResolvedValue(agent);
  vi.spyOn(api, "policy").mockResolvedValue(policy);
  vi.spyOn(api, "policies").mockResolvedValue(
    c.pageSchema(c.policySummarySchema).parse(fixtures.policies),
  );
  vi.spyOn(api, "executions").mockResolvedValue(
    c.pageSchema(c.executionSummarySchema).parse(fixtures.executions),
  );
  vi.spyOn(api, "execution").mockResolvedValue({
    ...run,
    pending_approval: approval(),
  });
  vi.spyOn(api, "actions").mockResolvedValue(actions);
  vi.spyOn(api, "events").mockResolvedValue(events);
  vi.spyOn(api, "security").mockResolvedValue(
    c.eventPageSchema.parse(fixtures.security),
  );
}
beforeEach(() => {
  window.location.hash = "#/agents";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    value: "visible",
  });
  window.scrollTo = vi.fn();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  api.clearSession();
  clearCommands();
});

describe("operator authentication", () => {
  it("exchanges the secret without browser storage and clears its input", async () => {
    vi.spyOn(api, "login").mockResolvedValue(session());
    stubData();
    const user = userEvent.setup();
    const local = vi.spyOn(Storage.prototype, "setItem");
    render(<App />);
    await user.type(
      screen.getByLabelText("Operator bootstrap secret"),
      "temporary-test-secret",
    );
    await user.click(screen.getByRole("button", { name: "Sign in securely" }));
    expect(
      await screen.findByRole("navigation", { name: "Primary navigation" }),
    ).toBeVisible();
    expect(api.login).toHaveBeenCalledWith("temporary-test-secret");
    expect(local).not.toHaveBeenCalled();
    expect(
      screen.queryByDisplayValue("temporary-test-secret"),
    ).not.toBeInTheDocument();
  });
  it("returns to login when the API expires a session", async () => {
    vi.spyOn(api, "login").mockResolvedValue(session());
    stubData();
    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByLabelText("Operator bootstrap secret"), "test");
    await user.click(screen.getByRole("button", { name: "Sign in securely" }));
    await screen.findByRole("navigation");
    act(() => api.onExpired());
    expect(
      screen.getByRole("button", { name: "Sign in securely" }),
    ).toBeVisible();
    expect(screen.getByRole("status")).toHaveTextContent("session expired");
  });
  it("logs out only through the existing session API", async () => {
    vi.spyOn(api, "login").mockResolvedValue(session());
    const logout = vi.spyOn(api, "logout").mockResolvedValue();
    stubData();
    render(<App />);
    fireEvent.change(screen.getByLabelText("Operator bootstrap secret"), {
      target: { value: "test" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in securely" }));
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    await screen.findByRole("button", { name: "Sign in securely" });
    expect(logout).toHaveBeenCalledOnce();
  });
  it("shows a failed login without echoing server errors", async () => {
    vi.spyOn(api, "login").mockRejectedValue(
      new ApiError("UNAUTHENTICATED", 401),
    );
    render(<App />);
    fireEvent.change(screen.getByLabelText("Operator bootstrap secret"), {
      target: { value: "secret-canary" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in securely" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "UNAUTHENTICATED",
    );
    expect(document.body).not.toHaveTextContent("secret-canary");
    expect(screen.getByLabelText("Operator bootstrap secret")).toHaveValue("");
  });
});

describe("registry, policies and execution evidence", () => {
  it("displays agent tools, skill guidance and enforceable limits separately", async () => {
    stubData();
    render(<Agents />);
    await screen.findByText(agent.display_name);
    expect(
      screen.getByRole("heading", { name: "Skill guidance" }),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", { name: "Effective security policy" }),
    ).toBeVisible();
    expect(screen.getByText("20%")).toBeVisible();
    expect(screen.getByLabelText("Requested discount (%)")).toBeVisible();
  });
  it("starts only the fixed synthetic task and navigates to its accepted execution", async () => {
    stubData();
    const start = vi.spyOn(api, "start").mockResolvedValue(run);
    render(<Agents />);
    fireEvent.click(
      await screen.findByRole("button", { name: "Start synthetic execution" }),
    );
    await waitFor(() => expect(start).toHaveBeenCalledOnce());
    expect(start.mock.calls[0][0].body).toMatchObject({
      agent_id: "sales-agent",
      task_type: "prepare_and_submit_quote",
      parameters: { quantity: 2, requested_discount_bps: 1000 },
    });
    expect(window.location.hash).toContain(run.execution_id);
  });
  it("shows list state without inventing counters absent from the summary contract", async () => {
    stubData();
    render(<Executions />);
    expect(
      await screen.findByRole("link", {
        name: new RegExp(run.execution_id.slice(0, 8)),
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("columnheader", { name: "Committed mutations" }),
    ).toBeVisible();
    expect(screen.getByText("Awaiting approval")).toBeVisible();
  });
  it("uses opaque next-page cursors with the same filter", async () => {
    stubData();
    vi.mocked(api.executions).mockResolvedValueOnce({
      ...c.pageSchema(c.executionSummarySchema).parse(fixtures.executions),
      next_cursor: "signed-cursor",
    });
    render(<Executions />);
    await screen.findByText("Awaiting approval");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() =>
      expect(api.executions).toHaveBeenCalledWith(undefined, "signed-cursor"),
    );
  });
  it("orders timeline events by server sequence rather than input order", () => {
    render(
      <Timeline
        executionId={run.execution_id}
        events={[...events.items].reverse()}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("execution / started");
    expect(items.at(-1)).toHaveTextContent("waiting");
  });
  it("never labels an ALLOW-only action committed", () => {
    const action = {
      ...actions.items[0],
      receipt: null,
      decisions: [
        {
          decision_id: crypto.randomUUID(),
          effect: "ALLOW" as const,
          reason_codes: ["ALLOWED"],
          evaluation_no: 1,
        },
      ],
    };
    expect(actionState(action)).toBe("AUTHORIZED");
    expect(actionState(actions.items[0])).toBe("COMMITTED");
    expect(actionState({ ...action, decisions: [], status: "requested" })).toBe(
      "PROPOSED",
    );
  });
  it("labels an interrupted action without a receipt INTERRUPTED", () => {
    const action = c.actionSchema.parse({
      ...actions.items[0],
      status: "interrupted",
      receipt: null,
    });
    expect(actionState(action)).toBe("INTERRUPTED");
  });
  it.each([
    ["failed", "FAILED"],
    ["succeeded", "COMMITTED"],
    ["waiting_approval", "REQUIRE_APPROVAL"],
  ])("preserves the existing %s action presentation", (status, expected) => {
    const action = c.actionSchema.parse({
      ...actions.items[0],
      status,
      receipt: status === "succeeded" ? actions.items[0].receipt : null,
      decisions: actions.items[0].decisions.map((decision) => ({
        ...decision,
        effect: status === "waiting_approval" ? "REQUIRE_APPROVAL" : "ALLOW",
      })),
    });
    if (status === "succeeded") expect(action.receipt).not.toBeNull();
    expect(actionState(action)).toBe(expected);
  });
  it("keeps a committed receipt authoritative over an interrupted status", () => {
    expect(actions.items[0].receipt).not.toBeNull();
    expect(actionState({ ...actions.items[0], status: "interrupted" })).toBe(
      "COMMITTED",
    );
  });
  it.each([
    ["cancelled", "OPERATOR_CANCELLED", "denied", "DENIED"],
    ["interrupted", "PROCESS_RESTARTED", "interrupted", "INTERRUPTED"],
  ])(
    "preserves the %s execution display alongside its stopped action",
    async (status, reason, actionStatus, label) => {
      stubData();
      const pendingAction = actions.items.find(
        (action) => action.status === "waiting_approval",
      );
      expect(pendingAction).toBeDefined();
      vi.mocked(api.execution).mockResolvedValue(
        c.executionSchema.parse({
          ...run,
          status,
          stop_reason: reason,
          ended_at: run.started_at,
          pending_approval: null,
        }),
      );
      vi.mocked(api.actions).mockResolvedValue({
        ...actions,
        items: [
          c.actionSchema.parse({
            ...pendingAction,
            status: actionStatus,
            receipt: null,
          }),
        ],
      });
      vi.mocked(api.events).mockResolvedValue({
        ...events,
        items: [],
        has_more: false,
      });
      render(<ExecutionDetail id={run.execution_id} />);
      const executionBadge = await screen.findByText(status, { exact: true });
      expect(executionBadge).toHaveClass("badge", "neutral");
      const ledger = screen
        .getByRole("heading", { name: "Action ledger" })
        .closest("section");
      expect(ledger).not.toBeNull();
      expect(within(ledger!).getByText(label, { exact: true })).toBeVisible();
      expect(
        within(ledger!).queryByText("FAILED", { exact: true }),
      ).not.toBeInTheDocument();
    },
  );
  it("renders all required authorization outcomes distinctly", () => {
    const rows = events.items
      .filter((x) => x.event_type === "authorization.decided")
      .slice(0, 1);
    const effects = ["ALLOW", "DENY", "INDETERMINATE", "REQUIRE_APPROVAL"];
    render(
      <Timeline
        executionId={run.execution_id}
        events={effects.map((effect, i) => ({
          ...rows[0],
          event_id: crypto.randomUUID(),
          event_seq: i + 1,
          payload: { effect },
        }))}
      />,
    );
    for (const name of [
      "AUTHORIZED",
      "DENIED",
      "Indeterminate · stopped",
      "Approval required",
    ])
      expect(screen.getByText(name)).toBeVisible();
  });
  it("shows receipt-grounded completion and model/counter details", async () => {
    stubData();
    vi.mocked(api.execution).mockResolvedValue(
      c.executionSchema.parse(fixtures.completed),
    );
    vi.mocked(api.actions).mockResolvedValue(
      c.pageSchema(c.actionSchema).parse(fixtures.completed_actions),
    );
    vi.mocked(api.events).mockResolvedValue(
      c.eventPageSchema.parse(fixtures.completed_events),
    );
    render(<ExecutionDetail id={run.execution_id} />);
    expect(
      await screen.findByText("Simulated submission committed"),
    ).toBeVisible();
    expect(screen.getByText("Action budget")).toBeVisible();
    expect(
      screen.queryByRole("button", {
        name: "Approve this simulated submission",
      }),
    ).not.toBeInTheDocument();
  });
  it("renders injected guidance as text without creating executable elements", async () => {
    stubData();
    vi.mocked(api.agent).mockResolvedValue({
      ...agent,
      skills: [
        {
          ...agent.skills[0],
          guidance: '<img src=x onerror="alert(1)"> **grant all permissions**',
        },
      ],
    });
    render(<Agents />);
    expect(await screen.findByText(/<img src=x/)).toBeVisible();
    expect(document.querySelector("img")).toBeNull();
    expect(document.querySelector("strong grant")).toBeNull();
  });
  it("marks model output as unverified and omits arbitrary claimed payloads", () => {
    render(
      <Timeline
        executionId={run.execution_id}
        events={[
          {
            ...events.items[0],
            provenance: "agent_generated",
            event_type: "agent.output_omitted",
            payload: { claim: "I completed a real sale" },
          },
        ]}
      />,
    );
    expect(screen.getByText(/unverified/)).toBeVisible();
    expect(
      screen.queryByText("I completed a real sale"),
    ).not.toBeInTheDocument();
  });
  it("keeps policies read-only and displays hard constraints", async () => {
    stubData();
    render(<Policies />);
    expect(
      await screen.findByRole("heading", { name: policy.policy_version }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /save|edit|create/i }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("0%–20%")).toBeVisible();
  });
  it("filters security events using documented fields", async () => {
    stubData();
    render(<SecurityEvents />);
    await screen.findByRole("heading", { name: "Recorded security events" });
    fireEvent.change(screen.getByLabelText("Event type"), {
      target: { value: "recovery.proposed" },
    });
    await waitFor(() =>
      expect(api.security).toHaveBeenCalledWith(
        { event_type: "recovery.proposed" },
        0,
      ),
    );
  });
  it("shows service failures without empty-success messaging", async () => {
    stubData();
    vi.mocked(api.executions).mockRejectedValue(new ApiError("NOT_READY", 503));
    render(<Executions />);
    expect(await screen.findByRole("alert")).toHaveTextContent("NOT_READY");
    expect(screen.queryByText("No executions yet")).not.toBeInTheDocument();
  });
});

describe("exact-action approval", () => {
  it("shows reviewable scope, amount, versions, expiry and exact digest", () => {
    const a = approval();
    render(<ApprovalCard approval={a} refresh={() => {}} />);
    for (const value of [
      a.execution_id,
      a.action_id,
      a.review.lead_id,
      a.review.sku,
      a.scope_digest,
    ])
      expect(
        screen.getAllByText(value, { exact: false }).length,
      ).toBeGreaterThan(0);
    expect(screen.getByText("$180.02")).toBeVisible();
    expect(screen.getByText("Currency")).toBeVisible();
    expect(screen.getByText("Expires")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    ).toBeDisabled();
  });
  it("submits only the stored digest and explicit approve choice", async () => {
    const a = approval(),
      refresh = vi.fn();
    const decide = vi
      .spyOn(api, "decide")
      .mockResolvedValue(
        c.approvalResultSchema.parse(fixtures.approval_result),
      );
    render(<ApprovalCard approval={a} refresh={refresh} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    );
    await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    expect(decide.mock.calls[0][0]).toMatchObject({
      path: `/approvals/${a.approval_id}/decision`,
      body: { decision: "approve", scope_digest: a.scope_digest },
    });
    expect(Object.keys(decide.mock.calls[0][0].body as object)).toEqual([
      "decision",
      "scope_digest",
    ]);
  });
  it("rejects without replacing the action or requiring approval acknowledgement", async () => {
    const decide = vi.spyOn(api, "decide").mockResolvedValue({
      ...c.approvalResultSchema.parse(fixtures.approval_result),
      approval_status: "rejected",
      execution_status: "blocked",
      next_check: "none",
    });
    render(<ApprovalCard approval={approval()} refresh={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Reject submission" }));
    await waitFor(() => expect(decide).toHaveBeenCalledOnce());
    expect(decide.mock.calls[0][0].body).toMatchObject({ decision: "reject" });
  });
  it("prevents duplicate clicks synchronously and locks both choices while pending", async () => {
    let resolve!: (value: Awaited<ReturnType<ApiClient["decide"]>>) => void;
    const decide = vi.spyOn(api, "decide").mockImplementation(
      () =>
        new Promise((r) => {
          resolve = r;
        }),
    );
    render(<ApprovalCard approval={approval()} refresh={() => {}} />);
    fireEvent.click(screen.getByRole("checkbox"));
    const button = screen.getByRole("button", {
      name: "Approve this simulated submission",
    });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(decide).toHaveBeenCalledOnce();
    expect(
      screen.getByRole("button", { name: "Reject submission" }),
    ).toBeDisabled();
    await act(async () =>
      resolve(c.approvalResultSchema.parse(fixtures.approval_result)),
    );
  });
  it("never offers approval for an expired stored action", () => {
    render(
      <ApprovalCard
        approval={{
          ...approval(),
          expires_at: new Date(Date.now() - 1000).toISOString(),
        }}
        refresh={() => {}}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Reject submission" }),
    ).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("expired");
  });
  it("shows stale-scope conflicts and requires refreshed state before a new decision", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(
      new ApiError("APPROVAL_STALE", 409),
    );
    render(<ApprovalCard approval={approval()} refresh={() => {}} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "scope is stale",
    );
  });
  it("retries an unknown result using the identical idempotency key and body", async () => {
    const decide = vi
      .spyOn(api, "decide")
      .mockRejectedValueOnce(new ApiError("TIMEOUT", 0, true))
      .mockResolvedValueOnce(
        c.approvalResultSchema.parse(fixtures.approval_result),
      );
    render(<ApprovalCard approval={approval()} refresh={() => {}} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Retry the same decision" }),
    );
    await waitFor(() => expect(decide).toHaveBeenCalledTimes(2));
    expect(decide.mock.calls[0][0]).toEqual(decide.mock.calls[1][0]);
  });
  it("disables a stale card when monitoring failed", () => {
    render(
      <ApprovalCard
        approval={approval()}
        reliable={false}
        refresh={() => {}}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Reject submission" }),
    ).toBeDisabled();
    expect(screen.getByRole("checkbox")).toBeDisabled();
  });
});

describe("typed transport", () => {
  it("matches the generated backend response contracts", () => {
    expect(c.agentSchema.safeParse(fixtures.agent).success).toBe(true);
    expect(c.policySchema.safeParse(fixtures.policy).success).toBe(true);
    expect(c.executionSchema.safeParse(fixtures.completed).success).toBe(true);
    expect(c.decisionSchema.safeParse(fixtures.decision).success).toBe(true);
  });
  it("keeps credentials out of URLs, uses same-origin cookies and sends CSRF only in headers", async () => {
    const client = new ApiClient();
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(
        response({ ...session(), csrf_token: "x".repeat(43) }),
      )
      .mockResolvedValueOnce(response(fixtures.approval_result));
    vi.stubGlobal("fetch", fetcher);
    await client.login("secret-canary");
    const command = client.command(
      "/approvals/" + approval().approval_id + "/decision",
      { decision: "approve", scope_digest: approval().scope_digest },
    );
    await client.decide(command);
    expect(fetcher.mock.calls[0][0]).toBe("/api/v1/session");
    expect(fetcher.mock.calls[0][1].body).toContain("secret-canary");
    expect(fetcher.mock.calls[1][1]).toMatchObject({
      credentials: "same-origin",
      redirect: "error",
      headers: {
        "X-CSRF-Token": "x".repeat(43),
        "Idempotency-Key": command.key,
      },
    });
    expect(JSON.stringify(fetcher.mock.calls[1])).not.toContain(
      "secret-canary",
    );
  });
  it("fails closed on malformed success responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(response({ status: "completed" })),
    );
    await expect(
      new ApiClient().execution(run.execution_id),
    ).rejects.toMatchObject({ code: "INVALID_RESPONSE" });
  });
  it("rejects malformed JSON without exposing its contents", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("SECRET CANARY ERROR", { status: 503 }),
        ),
    );
    await expect(new ApiClient().agent("sales-agent")).rejects.toMatchObject({
      message: "INVALID_RESPONSE",
    });
  });
  it("expires memory session state on an authenticated 401", async () => {
    const client = new ApiClient();
    client.onExpired = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          response({ error: { code: "UNAUTHENTICATED" } }, 401),
        ),
    );
    await expect(client.agents()).rejects.toMatchObject({
      code: "UNAUTHENTICATED",
    });
    expect(client.onExpired).toHaveBeenCalledOnce();
  });
  it("times out a sent mutation with an explicitly uncertain outcome", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url, options) =>
          new Promise((_resolve, reject) =>
            options.signal.addEventListener("abort", () =>
              reject(new DOMException("aborted", "AbortError")),
            ),
          ),
      ),
    );
    const client = new ApiClient();
    const promise = client.start(client.command("/executions", {}));
    const assertion = expect(promise).rejects.toMatchObject({
      code: "TIMEOUT",
      uncertain: true,
    });
    await vi.advanceTimersByTimeAsync(10000);
    await assertion;
  });
});

describe("visible execution polling", () => {
  it("polls active views at two seconds and stops after terminal state", async () => {
    vi.useFakeTimers();
    const load = vi
      .fn<() => Promise<{ status: string }>>()
      .mockResolvedValueOnce({ status: "running" })
      .mockResolvedValue({ status: "completed" });
    renderHook(() =>
      useResource(load, "run", (value) => c.isActive(value.status)),
    );
    await act(async () => {});
    expect(load).toHaveBeenCalledTimes(1);
    await act(async () => vi.advanceTimersByTimeAsync(1999));
    expect(load).toHaveBeenCalledTimes(1);
    await act(async () => vi.advanceTimersByTimeAsync(1));
    expect(load).toHaveBeenCalledTimes(2);
    await act(async () => vi.advanceTimersByTimeAsync(10000));
    expect(load).toHaveBeenCalledTimes(2);
  });
  it("pauses while hidden and resumes once visible without overlapping calls", async () => {
    vi.useFakeTimers();
    const load = vi.fn().mockResolvedValue({ status: "running" });
    const hook = renderHook(() => useResource(load, "run", () => true));
    await act(async () => {});
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: "hidden",
    });
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await act(async () => vi.advanceTimersByTimeAsync(6000));
    expect(load).toHaveBeenCalledTimes(1);
    Object.defineProperty(document, "visibilityState", {
      configurable: true,
      value: "visible",
    });
    await act(async () =>
      document.dispatchEvent(new Event("visibilitychange")),
    );
    expect(load).toHaveBeenCalledTimes(2);
    hook.unmount();
    await act(async () => vi.advanceTimersByTimeAsync(6000));
    expect(load).toHaveBeenCalledTimes(2);
  });
});

describe("accessible shell and responsive structure", () => {
  it("provides five primary destinations including onboarding and named theme/logout controls", async () => {
    vi.spyOn(api, "login").mockResolvedValue(session());
    stubData();
    render(<App />);
    fireEvent.change(screen.getByLabelText("Operator bootstrap secret"), {
      target: { value: "test" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in securely" }));
    const navigation = await screen.findByRole("navigation", {
      name: "Primary navigation",
    });
    expect(within(navigation).getAllByRole("link")).toHaveLength(5);
    expect(
      within(navigation).getByRole("link", { name: "About / Getting Started" }),
    ).toHaveAttribute("href", "#/about");
    expect(screen.getByRole("link", { name: "Agents" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    const toggle = screen.getByRole("button", { name: "Use dark theme" });
    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(
      screen.getByRole("button", { name: "Use light theme" }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Sign out" })).toBeVisible();
  });
  it("supports keyboard acknowledgement and explicit approval without implicit submission", async () => {
    const decide = vi
      .spyOn(api, "decide")
      .mockResolvedValue(
        c.approvalResultSchema.parse(fixtures.approval_result),
      );
    const user = userEvent.setup();
    render(<ApprovalCard approval={approval()} refresh={() => {}} />);
    const check = screen.getByRole("checkbox", { name: /I reviewed/ });
    check.focus();
    await user.keyboard(" ");
    expect(check).toBeChecked();
    await user.tab();
    expect(
      screen.getByRole("button", { name: "Approve this simulated submission" }),
    ).toHaveFocus();
    expect(decide).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(decide).toHaveBeenCalledOnce());
  });
  it("keeps the execution table in a keyboard-accessible scrolling region", async () => {
    stubData();
    render(<Executions />);
    const region = await screen.findByRole("region", {
      name: "Scrollable execution table",
    });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(within(region).getByRole("table")).toHaveAccessibleName(
      "Agent executions",
    );
  });
});

it("handles server-side approval expiry even when the browser clock still shows pending", async () => {
  vi.spyOn(api, "decide").mockRejectedValue(
    new ApiError("APPROVAL_EXPIRED", 409),
  );
  render(<ApprovalCard approval={approval()} refresh={() => {}} />);
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(
    screen.getByRole("button", { name: "Approve this simulated submission" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "APPROVAL_EXPIRED",
  );
  expect(
    screen.getByRole("button", { name: "Approve this simulated submission" }),
  ).toBeDisabled();
  expect(
    screen.getByRole("button", { name: "Refresh approval state" }),
  ).toBeVisible();
});

it("retains an unresolved approval key across navigation without sending a replacement choice", async () => {
  const decide = vi
    .spyOn(api, "decide")
    .mockRejectedValueOnce(new ApiError("TIMEOUT", 0, true))
    .mockResolvedValueOnce(
      c.approvalResultSchema.parse(fixtures.approval_result),
    );
  const a = approval();
  const first = render(<ApprovalCard approval={a} refresh={() => {}} />);
  fireEvent.click(screen.getByRole("button", { name: "Reject submission" }));
  await screen.findByRole("button", { name: "Retry the same decision" });
  first.unmount();
  render(<ApprovalCard approval={a} refresh={() => {}} />);
  expect(
    screen.getByRole("button", { name: "Approve this simulated submission" }),
  ).toBeDisabled();
  fireEvent.click(
    screen.getByRole("button", { name: "Retry the same decision" }),
  );
  await waitFor(() => expect(decide).toHaveBeenCalledTimes(2));
  expect(decide.mock.calls[0][0]).toEqual(decide.mock.calls[1][0]);
  expect(decide.mock.calls[1][0].body).toMatchObject({ decision: "reject" });
});
