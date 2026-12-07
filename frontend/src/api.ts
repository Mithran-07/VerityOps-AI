import { z } from "zod";
import * as c from "./contracts";
export class ApiError extends Error {
  constructor(
    public code: string,
    public status = 0,
    public uncertain = false,
  ) {
    super(code);
  }
}
export const errorMessage = (error: unknown) => {
  const code = error instanceof ApiError ? error.code : "INVALID_RESPONSE";
  const messages: Record<string, string> = {
    UNAUTHENTICATED: "Your session ended. Sign in again.",
    CSRF_REJECTED:
      "The session could not verify this request. Sign out and sign in again.",
    APPROVAL_STALE:
      "The approval scope is stale. No new approval was accepted. Review refreshed server state.",
    APPROVAL_EXPIRED:
      "This approval has expired. It cannot authorize submission.",
    APPROVAL_ALREADY_DECIDED:
      "This approval was already decided. Review its current state.",
    EXECUTION_ACTIVE:
      "Another execution is active. Finish or cancel it before starting a task.",
    MODEL_UNAVAILABLE:
      "The local model is unavailable. Monitoring remains available.",
    NOT_READY: "The backend is not ready. No new action can be confirmed.",
    TIMEOUT:
      "The request timed out. Its outcome may be unknown. Retry the same request to reconcile.",
    NETWORK_ERROR:
      "The service could not be reached. A sent mutation may still have been accepted.",
    INVALID_RESPONSE:
      "The server returned an invalid response. No successful outcome can be confirmed.",
    INVALID_ARGUMENTS: "The request did not match the accepted contract.",
    IDEMPOTENCY_CONFLICT:
      "This request conflicts with its recorded retry. Refresh and review the current state.",
  };
  return `${messages[code] ?? "The request could not be accepted. Refresh and review the current state."} (${code})`;
};
export type Command = {
  method: "POST";
  path: string;
  body: unknown;
  key: string;
};
export class ApiClient {
  private csrf: string | null = null;
  onExpired: () => void = () => {};
  clearSession() {
    this.csrf = null;
  }
  command(path: string, body: unknown): Command {
    return {
      method: "POST",
      path,
      body: structuredClone(body),
      key: crypto.randomUUID(),
    };
  }
  private async request<T>(
    method: string,
    path: string,
    schema: z.ZodType<T> | null,
    body?: unknown,
    key?: string,
  ): Promise<T> {
    if (!path.startsWith("/") || path.startsWith("//") || path.includes("://"))
      throw new ApiError("INVALID_ARGUMENTS");
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 10000);
    const headers: Record<string, string> = { Accept: "application/json" };
    if (method !== "GET") {
      headers["Content-Type"] = "application/json";
      if (this.csrf) headers["X-CSRF-Token"] = this.csrf;
    }
    if (key) headers["Idempotency-Key"] = key;
    try {
      const response = await fetch("/api/v1" + path, {
        method,
        headers,
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      if (response.status === 401 && path !== "/session") {
        this.clearSession();
        this.onExpired();
      }
      // Bound unexpected service responses and omit all raw errors from UI and logs.
      if (response.status === 204 && schema === null) return undefined as T;
      const raw = await response.text();
      if (raw.length > 1048576)
        throw new ApiError(
          "INVALID_RESPONSE",
          response.status,
          method !== "GET",
        );
      let value: unknown;
      try {
        value = JSON.parse(raw);
      } catch {
        throw new ApiError(
          "INVALID_RESPONSE",
          response.status,
          method !== "GET",
        );
      }
      if (!response.ok) {
        const result = z
          .object({
            error: z.object({ code: z.string().regex(/^[A-Z_]{1,64}$/) }),
          })
          .safeParse(value);
        throw new ApiError(
          result.success ? result.data.error.code : "INVALID_RESPONSE",
          response.status,
          response.status >= 500 && method !== "GET",
        );
      }
      const result = schema?.safeParse(value);
      if (!result?.success)
        throw new ApiError(
          "INVALID_RESPONSE",
          response.status,
          method !== "GET",
        );
      return result.data;
    } catch (e) {
      if (e instanceof ApiError) throw e;
      throw new ApiError(
        timedOut ? "TIMEOUT" : "NETWORK_ERROR",
        0,
        method !== "GET",
      );
    } finally {
      clearTimeout(timer);
    }
  }
  async login(secret: string) {
    this.clearSession();
    const s = await this.request("POST", "/session", c.sessionSchema, {
      bootstrap_secret: secret,
    });
    this.csrf = s.csrf_token;
    return { operator_id: s.operator_id, expires_at: s.expires_at };
  }
  async logout() {
    await this.request("DELETE", "/session", null, {});
    this.clearSession();
  }
  agents(cursor?: string) {
    return this.request(
      "GET",
      query("/agents", { limit: "50", cursor }),
      c.pageSchema(c.agentSummarySchema),
    );
  }
  agent(id: string) {
    return this.request(
      "GET",
      "/agents/" + encodeURIComponent(id),
      c.agentSchema,
    );
  }
  executions(status?: string, cursor?: string) {
    return this.request(
      "GET",
      query("/executions", { limit: "50", status, cursor }),
      c.pageSchema(c.executionSummarySchema),
    );
  }
  execution(id: string) {
    return this.request(
      "GET",
      `/executions/${encodeURIComponent(id)}`,
      c.executionSchema,
    );
  }
  actions(id: string, cursor?: string) {
    return this.request(
      "GET",
      query(`/executions/${encodeURIComponent(id)}/actions`, {
        limit: "100",
        cursor,
      }),
      c.pageSchema(c.actionSchema),
    );
  }
  events(id: string, after = 0) {
    return this.request(
      "GET",
      query(`/executions/${encodeURIComponent(id)}/events`, {
        after_seq: String(after),
        limit: "100",
      }),
      c.eventPageSchema,
    );
  }
  security(filters: Record<string, string>, after = 0) {
    return this.request(
      "GET",
      query("/security-events", {
        ...filters,
        after_seq: String(after),
        limit: "50",
      }),
      c.eventPageSchema,
    );
  }
  policies(cursor?: string) {
    return this.request(
      "GET",
      query("/policies", { limit: "50", cursor }),
      c.pageSchema(c.policySummarySchema),
    );
  }
  policy(id: string) {
    return this.request(
      "GET",
      "/policies/" + encodeURIComponent(id),
      c.policySchema,
    );
  }
  decision(id: string) {
    return this.request(
      "GET",
      "/decisions/" + encodeURIComponent(id),
      c.decisionSchema,
    );
  }
  start(command: Command) {
    return this.request(
      "POST",
      command.path,
      c.executionSchema,
      command.body,
      command.key,
    );
  }
  decide(command: Command) {
    return this.request(
      "POST",
      command.path,
      c.approvalResultSchema,
      command.body,
      command.key,
    );
  }
  cancel(command: Command) {
    return this.request(
      "POST",
      command.path,
      c.executionSchema,
      command.body,
      command.key,
    );
  }
}
function query(path: string, values: Record<string, string | undefined>) {
  const q = new URLSearchParams();
  Object.entries(values).forEach(([k, v]) => {
    if (v) q.set(k, v);
  });
  return `${path}?${q}`;
}
export const api = new ApiClient();
