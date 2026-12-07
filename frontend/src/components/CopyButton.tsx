import { useEffect, useState } from "react";
import { Icon } from "./Icons";

/** Accessible clipboard button copying full exact identifiers/digests with honest error fallback. */
export function CopyButton({
  value,
  label = "Copy complete value",
}: {
  value: string;
  label?: string;
}) {
  const [status, setStatus] = useState<"idle" | "copied" | "error">("idle");

  useEffect(() => {
    if (status === "idle") return;
    const timer = window.setTimeout(() => setStatus("idle"), 2000);
    return () => window.clearTimeout(timer);
  }, [status]);

  const handleCopy = async () => {
    try {
      if (!navigator.clipboard?.writeText) {
        setStatus("error");
        return;
      }
      await navigator.clipboard.writeText(value);
      setStatus("copied");
    } catch {
      setStatus("error");
    }
  };

  return (
    <span className="inline">
      <button
        type="button"
        className={`copy-btn ${status === "copied" ? "copied" : status === "error" ? "error" : ""}`}
        aria-label={label}
        onClick={() => void handleCopy()}
      >
        <Icon name={status === "copied" ? "check" : status === "error" ? "x" : "copy"} size={13} />
        <span>
          {status === "copied" ? "Copied" : status === "error" ? "Copy unavailable" : "Copy"}
        </span>
      </button>
      <span className="sr-only" aria-live="polite">
        {status === "copied"
          ? `${label} succeeded`
          : status === "error"
            ? `${label} unavailable in this browser context`
            : ""}
      </span>
    </span>
  );
}
