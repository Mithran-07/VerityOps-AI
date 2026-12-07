import { useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { AccessibleDialog } from "./AccessibleDialog";
import { Icon } from "./Icons";
import { short } from "./ui";

export type CommandItem = {
  id: string;
  label: string;
  subtitle: string;
  href: string;
  icon: string;
};

const defaultDestinations: CommandItem[] = [
  {
    id: "dest-agents",
    label: "Agents",
    subtitle: "Agent registry, guidance vs permission, and task launch",
    href: "#/agents",
    icon: "agents",
  },
  {
    id: "dest-executions",
    label: "Executions",
    subtitle: "Monitored runs, workflow studio, and committed receipts",
    href: "#/executions",
    icon: "executions",
  },
  {
    id: "dest-policies",
    label: "Policies",
    subtitle: "Read-only sales-policy-v1 constraints and digest",
    href: "#/policies",
    icon: "policies",
  },
  {
    id: "dest-security",
    label: "Security Events",
    subtitle: "Denials, approvals, recovery, and interruption records",
    href: "#/security-events",
    icon: "events",
  },
  {
    id: "dest-about",
    label: "About / Getting Started",
    subtitle: "Local architecture explorer, goals, and trust boundaries",
    href: "#/about",
    icon: "about",
  },
];

/** Read-only keyboard navigation palette (Cmd+K / Ctrl+K). Never dispatches mutations. */
export function CommandPalette({
  open,
  onClose,
  recentExecutions = [],
}: {
  open: boolean;
  onClose: () => void;
  recentExecutions?: { execution_id: string; status: string }[];
}) {
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const items = useMemo<CommandItem[]>(() => {
    const runs: CommandItem[] = recentExecutions.slice(0, 6).map((run) => ({
      id: `exec-${run.execution_id}`,
      label: `Execution ${short(run.execution_id)}`,
      subtitle: `Status: ${run.status.replaceAll("_", " ")} · Read-only inspect`,
      href: `#/executions/${run.execution_id}`,
      icon: "executions",
    }));
    const all = [...defaultDestinations, ...runs];
    const needle = query.trim().toLowerCase();
    if (!needle) return all;
    return all.filter(
      (item) =>
        item.label.toLowerCase().includes(needle) ||
        item.subtitle.toLowerCase().includes(needle) ||
        item.id.toLowerCase().includes(needle),
    );
  }, [query, recentExecutions]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
    }
  }, [open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  const selectItem = (item: CommandItem) => {
    window.location.hash = item.href.replace(/^#/, "");
    onClose();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (items.length ? (prev + 1) % items.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) =>
        items.length ? (prev - 1 + items.length) % items.length : 0,
      );
    } else if (event.key === "Enter" && items[activeIndex]) {
      event.preventDefault();
      selectItem(items[activeIndex]);
    }
  };

  const activeItem = items[activeIndex];

  return (
    <AccessibleDialog
      open={open}
      onClose={onClose}
      ariaLabel="Command navigation"
      variant="palette"
    >
      <div className="command-input-row">
        <Icon name="search" size={16} />
        <input
          type="text"
          role="combobox"
          aria-expanded={open}
          aria-haspopup="listbox"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Search destinations or loaded executions…"
          aria-label="Search destinations or loaded executions"
          aria-controls="command-palette-results"
          aria-activedescendant={activeItem ? `cmd-${activeItem.id}` : undefined}
        />
        <kbd>ESC</kbd>
      </div>
      <span className="command-group-label">Go to (read-only navigation)</span>
      <div
        id="command-palette-results"
        className="command-results"
        role="listbox"
        aria-label="Navigation destinations"
      >
        {items.length ? (
          items.map((item, index) => (
            <button
              key={item.id}
              id={`cmd-${item.id}`}
              type="button"
              role="option"
              aria-selected={activeIndex === index}
              className={`command-option ${activeIndex === index ? "active" : ""}`}
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => selectItem(item)}
            >
              <Icon name={item.icon} size={16} />
              <span className="command-option-text">
                <b>{item.label}</b>
                <small>{item.subtitle}</small>
              </span>
              <Icon name="arrow" size={14} />
            </button>
          ))
        ) : (
          <div className="empty">
            <Icon name="search" size={22} />
            <h3>No matching destination</h3>
            <p className="muted">Try “agents”, “executions”, “policies”, or “about”.</p>
          </div>
        )}
      </div>
    </AccessibleDialog>
  );
}
