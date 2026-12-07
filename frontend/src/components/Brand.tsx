/** Geometric VerityOps AI brand mark and wordmark. */
export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className="brand">
      <span className="logomark" aria-hidden="true">
        <span className="logomark-check" />
        <span className="logomark-dot" />
      </span>
      {!compact && (
        <span>
          VerityOps <b>AI</b>
        </span>
      )}
    </span>
  );
}
