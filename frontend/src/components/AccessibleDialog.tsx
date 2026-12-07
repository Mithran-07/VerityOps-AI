import { useEffect, useRef, type ReactNode } from "react";

const FOCUSABLE =
  'a[href], button:not(:disabled), textarea:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex]:not([tabindex="-1"])';

/**
 * Modal / Drawer container with Escape dismissal, Tab focus trapping (respecting disabled
 * fieldsets), stable polling focus (onClose stored via ref), and focus restoration on close.
 */
export function AccessibleDialog({
  open,
  onClose,
  labelledBy,
  ariaLabel,
  variant = "drawer",
  children,
}: {
  open: boolean;
  onClose: () => void;
  labelledBy?: string;
  ariaLabel?: string;
  variant?: "drawer" | "centered" | "palette";
  children: ReactNode;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const previousFocus = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    previousFocus.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const container = containerRef.current;
    const initial = container?.querySelector<HTMLElement>(FOCUSABLE);
    initial?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !container) return;
      const items = [...container.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
        (el) => {
          if (el.closest("[hidden]") || el.closest("fieldset[disabled]")) return false;
          const style = window.getComputedStyle(el);
          return style.display !== "none" && style.visibility !== "hidden";
        },
      );
      if (!items.length) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (!container.contains(document.activeElement)) {
        event.preventDefault();
        first.focus();
      } else if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      previousFocus.current?.focus();
    };
  }, [open]);

  if (!open) return null;

  const layerClass =
    variant === "palette"
      ? "dialog-layer palette"
      : variant === "centered"
        ? "dialog-layer centered"
        : "dialog-layer";

  const panelClass =
    variant === "palette"
      ? "command-palette"
      : variant === "centered"
        ? "modal-card"
        : "drawer-panel";

  return (
    <div className={layerClass}>
      <button
        type="button"
        className="dialog-scrim"
        aria-label="Close dialog"
        onClick={() => onCloseRef.current()}
      />
      <div
        ref={containerRef}
        className={panelClass}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-label={ariaLabel}
      >
        {children}
      </div>
    </div>
  );
}
