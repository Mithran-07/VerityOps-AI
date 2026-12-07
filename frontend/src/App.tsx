import { useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { Brand } from "./components/Brand";
import { CommandPalette } from "./components/CommandPalette";
import { ErrorNotice, Icon } from "./components/ui";
import { clearCommands, useRoute } from "./hooks";
import { About } from "./pages/About";
import { Agents } from "./pages/Agents";
import { ExecutionDetail, Executions } from "./pages/Executions";
import { Policies } from "./pages/Policies";
import { SecurityEvents } from "./pages/SecurityEvents";

const sections = [
  ["agents", "Agents", "agents", "Workspace"],
  ["executions", "Executions", "executions", "Workspace"],
  ["policies", "Policies", "policies", "Workspace"],
  ["security-events", "Security Events", "events", "Workspace"],
  ["about", "About / Getting Started", "about", "Learn"],
] as const;

export function App() {
  const [session, setSession] = useState<{
    operator_id: string;
    expires_at: string;
  } | null>(null);
  const [expired, setExpired] = useState(false);
  const [logoutPending, setLogoutPending] = useState(false);
  const [logoutError, setLogoutError] = useState<unknown>();
  const [dark, setDark] = useState(
    () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false,
  );
  const [collapsed, setCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const route = useRoute();

  useEffect(() => {
    api.onExpired = () => {
      clearCommands();
      setSession(null);
      setExpired(true);
    };
    return () => {
      api.onExpired = () => {};
    };
  }, []);

  useEffect(() => {
    setPaletteOpen(false);
    setMobileNavOpen(false);
  }, [route]);

  useEffect(() => {
    if (!session) return;
    const timer = setTimeout(
      () => {
        api.clearSession();
        clearCommands();
        setSession(null);
        setExpired(true);
      },
      Math.max(0, Date.parse(session.expires_at) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [session]);

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    if (!session) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [session]);

  const logout = async () => {
    if (logoutPending) return;
    setLogoutPending(true);
    setLogoutError(undefined);
    try {
      await api.logout();
      clearCommands();
      setSession(null);
      setExpired(false);
    } catch (e) {
      setLogoutError(e);
    } finally {
      setLogoutPending(false);
    }
  };

  if (!session) {
    return (
      <Login
        expired={expired}
        onLogin={(value) => {
          setSession(value);
          setExpired(false);
        }}
      />
    );
  }

  const url = new URL(route, "http://127.0.0.1");
  const segment = url.pathname.split("/")[1];
  const current = sections.find(([key]) => key === segment);
  const match = url.pathname.match(/^\/executions\/([0-9a-f-]{36})$/);
  const decision = url.searchParams.get("decision") ?? undefined;
  const validDecision = !decision || /^[0-9a-f-]{36}$/.test(decision);

  const workspaceItems = sections.filter((s) => s[3] === "Workspace");
  const learnItems = sections.filter((s) => s[3] === "Learn");

  return (
    <div className="app-shell">
      <a
        href="#main-content"
        className="skip-link"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Skip to content
      </a>

      {mobileNavOpen && (
        <button
          type="button"
          className="mobile-scrim"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <aside
        className={`sidebar ${collapsed ? "collapsed" : ""} ${
          mobileNavOpen ? "mobile-open" : ""
        }`}
      >
        <div className="side-head">
          <a
            href="#/agents"
            aria-label="VerityOps AI home"
            onClick={() => setMobileNavOpen(false)}
          >
            <Brand compact={collapsed} />
          </a>
          <button
            type="button"
            className="collapse-btn"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((v) => !v)}
          >
            <Icon name="chevron" size={16} />
          </button>
        </div>

        {!collapsed && (
          <div className="workspace-chip">
            <span className="workspace-avatar" aria-hidden="true">
              L
            </span>
            <span className="workspace-chip-meta">
              <b>Local workspace</b>
              <small>Trusted-local MVP</small>
            </span>
            <span className="env-ready-dot" aria-hidden="true" />
          </div>
        )}

        <nav aria-label="Primary navigation">
          {!collapsed && <p className="nav-label">Workspace</p>}
          {workspaceItems.map(([key, label, icon]) => {
            const isActive = segment === key;
            return (
              <a
                key={key}
                href={`#/${key}`}
                aria-current={isActive ? "page" : undefined}
                aria-label={collapsed ? label : undefined}
                className={isActive ? "active" : ""}
                onClick={() => setMobileNavOpen(false)}
              >
                <Icon name={icon} size={18} />
                {!collapsed && <span>{label}</span>}
              </a>
            );
          })}

          {!collapsed && <p className="nav-label">Learn</p>}
          {learnItems.map(([key, label, icon]) => {
            const isActive = segment === key;
            return (
              <a
                key={key}
                href={`#/${key}`}
                aria-current={isActive ? "page" : undefined}
                aria-label={collapsed ? label : undefined}
                className={isActive ? "active" : ""}
                onClick={() => setMobileNavOpen(false)}
              >
                <Icon name={icon} size={18} />
                {!collapsed && <span>{label}</span>}
              </a>
            );
          })}
        </nav>

        {!collapsed && (
          <div className="sidebar-boundary">
            <div className="sidebar-boundary-title">
              <Icon name="shield" size={15} />
              <span>Authority stays outside model</span>
            </div>
            <p>
              Deterministic policy · Exact-action approval · Committed SQLite
              receipts
            </p>
          </div>
        )}

        <div className="side-bottom">
          {!collapsed ? (
            <div className="operator-mini">
              <span className="operator-avatar" aria-hidden="true">
                LO
              </span>
              <div className="operator-mini-meta">
                <b>Local operator</b>
                <small>Authenticated session</small>
              </div>
            </div>
          ) : (
            <span className="operator-avatar" aria-hidden="true">
              LO
            </span>
          )}
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              aria-label="Open navigation"
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen(true)}
            >
              <Icon name="menu" size={18} />
            </button>
            <div className="breadcrumb">
              <span>Local workspace</span>
              <Icon name="chevron" size={14} />
              <strong>
                {match ? "Execution Studio" : current?.[1] ?? "Page"}
              </strong>
            </div>
          </div>

          <div className="topbar-actions">
            <button
              type="button"
              className="command-trigger"
              onClick={() => setPaletteOpen(true)}
              aria-label="Open command navigation"
            >
              <Icon name="search" size={15} />
              <span>Search pages…</span>
              <kbd>⌘K</kbd>
            </button>

            <span className="environment-pill">
              <span className="env-ready-dot" aria-hidden="true" />
              <span>Local MVP · Synthetic business data</span>
            </span>

            <button
              type="button"
              className="icon-button"
              onClick={() => setDark((v) => !v)}
              aria-label={dark ? "Use light theme" : "Use dark theme"}
            >
              <Icon name={dark ? "sun" : "moon"} size={17} />
            </button>

            <button
              type="button"
              className="icon-button"
              aria-label="Sign out"
              title="Sign out"
              onClick={() => void logout()}
              disabled={logoutPending}
            >
              <Icon name="logout" size={17} />
            </button>
          </div>
        </header>

        <div className="content-root">
          <main id="main-content" className="page-container" tabIndex={-1}>
            <ErrorNotice error={logoutError} />
            {match && validDecision ? (
              <ExecutionDetail
                key={match[1]}
                id={match[1]}
                decisionId={decision}
              />
            ) : url.pathname === "/agents" ? (
              <Agents />
            ) : url.pathname === "/executions" ? (
              <Executions />
            ) : url.pathname === "/policies" ? (
              <Policies />
            ) : url.pathname === "/security-events" ? (
              <SecurityEvents />
            ) : url.pathname === "/about" ? (
              <About />
            ) : (
              <div className="empty">
                <h1>Page not found</h1>
                <a href="#/agents" className="button primary">
                  Return to Agents
                </a>
              </div>
            )}
          </main>

          <footer className="page-footer">
            <span>
              VerityOps AI · Local synthetic research MVP (intelligence, governed)
            </span>
            <span>
              Proposals come from the model; authority and receipts live in the
              trusted backend.
            </span>
          </footer>
        </div>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
      />
    </div>
  );
}

function Login({
  expired,
  onLogin,
}: {
  expired: boolean;
  onLogin: (value: { operator_id: string; expires_at: string }) => void;
}) {
  const [secret, setSecret] = useState("");
  const [showSecret, setShowSecret] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError(undefined);
    const value = secret;
    setSecret("");
    try {
      onLogin(await api.login(value));
    } catch (e) {
      setError(e);
    } finally {
      setPending(false);
    }
  };

  return (
    <main className="login-layout">
      <section className="login-story" aria-label="VerityOps architecture overview">
        <Brand />
        <div className="login-copy">
          <span className="eyebrow">Trusted execution, by design</span>
          <h1>Trust every action.</h1>
          <p>
            VerityOps places a deterministic authorization boundary between AI
            tool proposals and protected local tools, requiring exact-action
            approval before sensitive submission.
          </p>
        </div>

        <div className="login-flow" aria-label="Governed execution sequence">
          <div className="login-flow-card">
            <Icon name="spark" size={18} />
            <span>
              AI proposal
              <small>Constrained output</small>
            </span>
          </div>
          <span className="flow-connector" aria-hidden="true" />
          <div className="login-flow-card verified">
            <Icon name="shield" size={18} />
            <span>
              Trusted gateway
              <small>Policy authorized</small>
            </span>
          </div>
          <span className="flow-connector" aria-hidden="true" />
          <div className="login-flow-card">
            <Icon name="receipt" size={18} />
            <span>
              Protected action
              <small>Receipt committed</small>
            </span>
          </div>
        </div>

        <p className="login-tagline">
          Intelligence, governed. · Single-operator trusted-local workspace
        </p>
      </section>

      <section className="login-form-wrap">
        <div className="login-card">
          <span className="local-pill">
            <span className="local-pill-dot" aria-hidden="true" />
            <span>Local research workspace</span>
          </span>

          <h2>Sign in to your workspace</h2>
          <p className="muted">
            Enter the operator bootstrap secret configured for your local
            VerityOps backend.
          </p>

          {expired && (
            <p role="status" className="notice amber">
              <Icon name="clock" size={16} />
              <span>
                Your session expired or the backend restarted. Sign in again.
              </span>
            </p>
          )}

          <form onSubmit={(e) => void submit(e)}>
            <label htmlFor="bootstrap-secret-input">
              Operator bootstrap secret
            </label>
            <div className="secret-input-wrap">
              <Icon name="lock" size={16} />
              <input
                id="bootstrap-secret-input"
                name="bootstrap_secret"
                type={showSecret ? "text" : "password"}
                autoComplete="off"
                spellCheck={false}
                maxLength={256}
                required
                placeholder="Enter bootstrap secret"
                value={secret}
                onChange={(e) => setSecret(e.target.value)}
                disabled={pending}
              />
              <button
                type="button"
                className="secret-toggle"
                aria-label={showSecret ? "Hide secret" : "Show secret"}
                onClick={() => setShowSecret((v) => !v)}
              >
                <Icon name={showSecret ? "eyeOff" : "eye"} size={16} />
              </button>
            </div>

            <ErrorNotice error={error} />

            <div className="button-row">
              <button
                className="button primary full"
                disabled={pending || !secret}
                type="submit"
              >
                {pending ? "Signing in…" : "Sign in securely"}
                <Icon name="arrow" size={16} />
              </button>
            </div>
          </form>

          <div className="login-note">
            <Icon name="lock" size={16} />
            <span>
              Exchanged via same-origin cookie and memory-only CSRF token. Never
              stored in localStorage or URLs. Loopback HTTP assumes a trusted
              host and browser.
            </span>
          </div>
        </div>
      </section>
    </main>
  );
}
