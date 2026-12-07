import type { ReactNode } from "react";
import { errorMessage } from "../api";
import { Icon as VectorIcon } from "./Icons";
import { StatusBadge } from "./StatusBadge";

export { CopyButton } from "./CopyButton";

export function Icon({
  name = "shield",
  size = 20,
}: {
  name?: string;
  size?: number;
}) {
  return <VectorIcon name={name} size={size} />;
}

export function Badge({ value }: { value: string }) {
  return <StatusBadge value={value} />;
}

export function ErrorNotice({ error }: { error: unknown }) {
  return error ? (
    <div role="alert" className="notice danger">
      <VectorIcon name="x" size={16} />
      <span>{errorMessage(error)}</span>
    </div>
  ) : null;
}

export function Loading() {
  return (
    <div role="status" className="empty">
      <span className="spinner" aria-hidden="true" />
      <span>Loading verified server records…</span>
    </div>
  );
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <VectorIcon name="executions" size={28} />
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  );
}

export function Heading({
  eyebrow,
  title,
  children,
  action,
}: {
  eyebrow: string;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1 tabIndex={-1}>{title}</h1>
        <p className="subtitle">{children}</p>
      </div>
      {action}
    </header>
  );
}

export function Panel({
  title,
  kicker,
  children,
  className = "",
}: {
  title?: string;
  kicker?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {title && (
        <div className="panel-heading">
          <div>
            {kicker && <p className="eyebrow">{kicker}</p>}
            <h2>{title}</h2>
          </div>
        </div>
      )}
      {children}
    </section>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="facts">
      {items.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value ?? "Not available"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function JsonView({
  value,
  label = "Structured server record",
}: {
  value: unknown;
  label?: string;
}) {
  return (
    <details className="json">
      <summary>{label}</summary>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </details>
  );
}

export const date = (value: string | null) =>
  value
    ? new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "medium",
      }).format(new Date(value))
    : "—";

export const duration = (start: string, end: string | null) => {
  if (!end) return "In progress";
  const ms = Math.max(0, Date.parse(end) - Date.parse(start));
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)}s`;
};

export const money = (cents: number, currency = "USD") =>
  new Intl.NumberFormat(undefined, { style: "currency", currency }).format(
    cents / 100,
  );

export const pct = (bps: number) => `${(bps / 100).toFixed(bps % 100 ? 2 : 0)}%`;

export const short = (id: string) => id.slice(0, 8) + "…";

export const runLink = (id: string) => `#/executions/${id}`;
