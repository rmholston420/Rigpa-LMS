import type { ReactElement } from "react";
import {
  selectGovernanceProposals,
  selectGovernanceSelectedProposalId,
  useGovernanceStore,
} from "../store";

export function ProposalList(): ReactElement {
  const proposals = useGovernanceStore(selectGovernanceProposals);
  const selectedId = useGovernanceStore(selectGovernanceSelectedProposalId);
  const setSelected = useGovernanceStore((s) => s.setSelectedProposalId);

  return (
    <aside aria-label="Governance proposals">
      <h2 style={{ fontSize: "var(--text-lg)", marginBottom: "var(--space-2)" }}>
        Proposals
      </h2>
      <ul
        style={{
          listStyle: "none",
          padding: 0,
          margin: 0,
          display: "flex",
          flexDirection: "column",
          gap: "var(--space-2)",
        }}
      >
        {proposals.map((p) => {
          const isSelected = p.id === selectedId;
          return (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => setSelected(p.id)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  padding: "var(--space-2) var(--space-3)",
                  borderRadius: 4,
                  border: "1px solid var(--color-border)",
                  backgroundColor: isSelected
                    ? "var(--color-surface-offset, var(--color-surface))"
                    : "var(--color-surface)",
                }}
              >
                <div
                  style={{
                    fontSize: "var(--text-sm)",
                    fontWeight: 600,
                    marginBottom: "var(--space-1)",
                  }}
                >
                  {p.title}
                </div>
                <div
                  style={{
                    fontSize: "var(--text-xs)",
                    color: "var(--color-text-muted, var(--color-muted, var(--color-fg)))",
                  }}
                >
                  {p.status} · {p.proposedBy}
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
