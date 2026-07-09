import type { ReactElement } from "react";
import type { GovernanceProposal } from "../types";

interface PolicyViewerProps {
  proposal: GovernanceProposal | null;
}

export function PolicyViewer({
  proposal,
}: PolicyViewerProps): ReactElement {
  if (!proposal) {
    return (
      <div style={{ color: "var(--color-text-muted, var(--color-fg))" }}>
        Select a proposal to view its associated Cedar policy in read-only mode.
      </div>
    );
  }

  return (
    <article
      aria-label="Cedar policy viewer"
      style={{
        marginTop: "var(--space-3)",
        padding: "var(--space-3)",
        borderRadius: 8,
        border: "1px solid var(--color-border)",
        backgroundColor: "var(--color-surface)",
      }}
    >
      <header
        style={{
          marginBottom: "var(--space-2)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
        }}
      >
        <h3 style={{ fontSize: "var(--text-sm)" }}>Cedar policy (read-only)</h3>
        <span
          style={{
            fontSize: "var(--text-xs)",
            color: "var(--color-text-muted, var(--color-fg))",
          }}
        >
          Linked to {proposal.id}
        </span>
      </header>
      <pre
        style={{
          margin: 0,
          padding: "var(--space-2)",
          borderRadius: 4,
          backgroundColor: "var(--color-bg)",
          fontFamily: "monospace",
          fontSize: "var(--text-xs)",
          overflowX: "auto",
        }}
      >
        {proposal.policyText}
      </pre>
    </article>
  );
}
