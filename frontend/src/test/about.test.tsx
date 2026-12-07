import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { About } from "../pages/About";
import { App } from "../App";
import { api } from "../api";

beforeEach(() => {
  window.location.hash = "#/about";
  window.scrollTo = vi.fn();
});
afterEach(() => {
  api.clearSession();
  vi.unstubAllGlobals();
});

describe("About and goal-based onboarding", () => {
  it("introduces the actual MVP with a single page heading and eight labelled goals", () => {
    render(<About />);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(
      screen.getByRole("heading", { name: "About & Getting Started" }),
    ).toBeVisible();
    const goals = screen.getByRole("group", { name: "Your primary goal" });
    expect(within(goals).getAllByRole("radio")).toHaveLength(8);
    expect(
      screen.getByRole("radio", { name: "Understand how VerityOps works" }),
    ).toBeChecked();
    expect(
      screen.getByText("1 Sales Agent · 3 protected tools · Local evidence"),
    ).toBeVisible();
    expect(
      screen.getByText(
        /These are exploration ideas, not a delivery commitment/,
      ),
    ).toBeVisible();
  });

  it.each([
    [
      "Monitor AI agent activities",
      "Follow a task from proposal to committed effect",
      "Open execution monitoring",
      "#/executions",
    ],
    [
      "Test AI agent security policies",
      "Test the boundary, then inspect the original decision",
      "Review the active policy",
      "#/policies",
    ],
    [
      "Review security events and audit records",
      "Build a trace from decision to outcome",
      "Explore security events",
      "#/security-events",
    ],
    [
      "Control sensitive actions through human approval",
      "Review one exact submission before it can proceed",
      "Review execution approvals",
      "#/executions",
    ],
    [
      "Explore personal laptop AI security",
      "Understand the laptop boundary before extending it",
      "Inspect the current agent boundary",
      "#/agents",
    ],
    [
      "Explore enterprise AI agent security",
      "Explore the governance pattern, not a production deployment",
      "Explore the governance baseline",
      "#/policies",
    ],
    [
      "Other — describe your goal",
      "Turn your goal into a small, observable question",
      "Check available capabilities",
      "#/agents",
    ],
  ])("provides a useful route for %s", async (label, heading, link, href) => {
    const user = userEvent.setup();
    render(<About />);
    await user.click(screen.getByRole("radio", { name: new RegExp(label) }));
    expect(screen.getByRole("heading", { name: heading })).toBeVisible();
    expect(screen.getByRole("link", { name: link })).toHaveAttribute(
      "href",
      href,
    );
    expect(
      within(
        screen.getByRole("group", { name: "Your next steps" }),
      ).getAllByRole("checkbox"),
    ).toHaveLength(4);
    expect(screen.getByRole("status")).toHaveTextContent("Guidance for:");
  });

  it("uses local word matching for Other and keeps HTML-shaped input inert and bounded", async () => {
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    const store = vi.spyOn(Storage.prototype, "setItem");
    const user = userEvent.setup();
    const page = render(<About />);
    await user.click(screen.getByRole("radio", { name: /Other — describe/ }));
    const note = screen.getByRole("textbox", { name: "Describe your goal" });
    expect(note).toHaveAttribute("maxLength", "320");
    fireEvent.change(note, {
      target: { value: '<img src=x onerror="bad()"> check discount policy' },
    });
    expect(
      screen.getByRole("heading", {
        name: "Test the boundary, then inspect the original decision",
      }),
    ).toBeVisible();
    expect(note).toHaveValue(
      '<img src=x onerror="bad()"> check discount policy',
    );
    expect(page.container.querySelector("img")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
    expect(store).not.toHaveBeenCalled();
    page.unmount();
    render(<About />);
    await user.click(screen.getByRole("radio", { name: /Other — describe/ }));
    expect(
      screen.getByRole("textbox", { name: "Describe your goal" }),
    ).toHaveValue("");
  });

  it("marks laptop and enterprise guidance as unavailable future directions", async () => {
    const user = userEvent.setup();
    render(<About />);
    await user.click(
      screen.getByRole("radio", { name: /Explore personal laptop/ }),
    );
    const route = screen.getByRole("region", {
      name: "Understand the laptop boundary before extending it",
    });
    expect(
      within(route).getByText("Future exploration · Not implemented"),
    ).toBeVisible();
    expect(
      within(route).getByText(/Not implemented: monitoring every laptop agent/),
    ).toBeVisible();
    await user.click(screen.getByRole("radio", { name: /Explore enterprise/ }));
    expect(
      screen.getByText(/Not implemented: enterprise connectors, SSO\/RBAC/),
    ).toBeVisible();
    expect(
      screen.getByText(/Enterprise connectors, organizational identity, roles/),
    ).not.toBeVisible();
  });

  it("supports keyboard checklist use and resets reminder progress when the goal changes", async () => {
    const user = userEvent.setup();
    render(<About />);
    const checklist = screen.getByRole("group", { name: "Your next steps" });
    const first = within(checklist).getAllByRole("checkbox")[0];
    first.focus();
    await user.keyboard(" ");
    expect(first).toBeChecked();
    expect(
      screen.getByRole("progressbar", { name: "Getting started progress" }),
    ).toHaveAttribute("value", "1");
    await user.click(
      screen.getByRole("radio", { name: "Monitor AI agent activities" }),
    );
    expect(screen.getByRole("progressbar")).toHaveAttribute("value", "0");
    expect(
      screen.getByText(/Checking a box does not run a task, approve an action/),
    ).toBeVisible();
  });

  it("explains fresh authorization and atomic evidence with keyboard-operable workflow controls", async () => {
    const user = userEvent.setup();
    render(<About />);
    const flow = screen.getByRole("list", { name: "Security workflow steps" });
    expect(within(flow).getAllByRole("button")).toHaveLength(6);
    const decide = within(flow).getByRole("button", { name: /4 Decide/ });
    decide.focus();
    await user.keyboard("{Enter}");
    expect(decide).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/INDETERMINATE stops the action/)).toBeVisible();
    await user.click(
      within(flow).getByRole("button", { name: /6 Record evidence/ }),
    );
    expect(
      screen.getByText(
        /successful SQLite effect, its audit evidence and committed receipt are saved together/,
      ),
    ).toBeVisible();
  });

  it("distinguishes the requested discount from the proposed action and actual enforcement", () => {
    render(<About />);
    expect(
      screen.getByRole("heading", {
        name: "The 25% test: request ≠ proposal ≠ decision",
      }),
    ).toBeVisible();
    expect(
      screen.getByText(/the model might propose another value/),
    ).toBeVisible();
    expect(screen.getByText(/A denied 25% action stays denied/)).toBeVisible();
    expect(
      screen.getByText(/For a denial-only test, do not approve submission/),
    ).toBeVisible();
  });

  it("provides section guides and FAQ disclosures without starting or approving a task", async () => {
    const user = userEvent.setup();
    const start = vi.spyOn(api, "start");
    const decide = vi.spyOn(api, "decide");
    const cancel = vi.spyOn(api, "cancel");
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    render(<About />);
    await user.click(
      screen.getByText("Human approvals", { selector: "summary" }),
    );
    expect(
      screen.getByRole("link", { name: "Find approvals in Executions" }),
    ).toHaveAttribute("href", "#/executions");
    await user.click(
      screen.getByText("Can VerityOps monitor every AI agent on my computer?", {
        selector: "summary",
      }),
    );
    expect(
      screen.getByText(
        /No. This MVP monitors only its integrated Synthetic Sales Agent/,
      ),
    ).toBeVisible();
    await user.click(
      screen.getByText(
        "How can I verify that an action was actually blocked?",
        { selector: "summary" },
      ),
    );
    expect(
      screen.getByText(/Absence of a receipt alone does not prove/),
    ).toBeVisible();
    expect(start).not.toHaveBeenCalled();
    expect(decide).not.toHaveBeenCalled();
    expect(cancel).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("keeps onboarding inside the existing login boundary and marks its navigation destination", async () => {
    const login = vi
      .spyOn(api, "login")
      .mockResolvedValue({
        operator_id: "local-operator",
        expires_at: new Date(Date.now() + 3600000).toISOString(),
      });
    render(<App />);
    expect(
      screen.queryByRole("heading", { name: "About & Getting Started" }),
    ).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Operator bootstrap secret"), {
      target: { value: "synthetic-test-only" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in securely" }));
    expect(
      await screen.findByRole("heading", { name: "About & Getting Started" }),
    ).toBeVisible();
    expect(login).toHaveBeenCalledOnce();
    const link = within(
      screen.getByRole("navigation", { name: "Primary navigation" }),
    ).getByRole("link", { name: "About / Getting Started" });
    expect(link).toHaveAttribute("href", "#/about");
    expect(link).toHaveAttribute("aria-current", "page");
    act(() => api.onExpired());
    expect(
      screen.getByRole("button", { name: "Sign in securely" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("heading", { name: "About & Getting Started" }),
    ).not.toBeInTheDocument();
  });
});
