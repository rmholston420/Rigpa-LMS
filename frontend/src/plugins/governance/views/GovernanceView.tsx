import type { ReactElement } from "react";
import {
  selectGovernanceSelectedProposal,
  selectGovernanceSubtab,
  useGovernanceStore,
} from "../store";
import { PolicyViewer } from "./PolicyViewer";
import { ProposalDetail } from "./ProposalDetail";
import { ProposalList } from "./ProposalList";

export default function GovernanceView(): ReactElement {
  const activeSubtab = useGovernanceStore(selectGovernanceSubtab);
  const setActiveSubtab = useGovernanceStore((s) => s.setActiveSubtab);
  const selected = useGovernanceStore(selectGovernanceSelectedProposal);

  return (
    <div
      data-plugin="governance"
      style={{ display: "flex", flexDirection: "column", gap: "var(--space-4)" }}
    >
      <header>
        <h1 style={{ fontSize: 24, marginBottom: "var(--space-2)" }}>
          Governance
        </h1>
        <p style={{ color: "var(--color-text-muted, var(--color-fg))" }}>
          View and act on constitution amendments and related policies.
        </p>
      </header>

      <div
        role="tablist"
        aria-label="Governance sections"
        style={{ display: "flex", gap: "var(--space-2)" }}
      >
        {[
          { id: "proposals", label: "Proposals" },
          { id: "approvals", label: "Approvals" },
          { id: "policy", label: "Policy" },
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeSubtab === tab.id}
            onClick={() =>
              setActiveSubtab(tab.id as "proposals" | "approvals" | "policy")
            }
            style={{
              padding: "var(--space-2) var(--space-3)",
              border: "1px solid var(--color-border)",
              borderRadius: 4,
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeSubtab === "proposals" && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "280px 1fr",
            gap: "var(--space-6)",
          }}
        >
          <ProposalList />
          <ProposalDetail />
        </div>
      )}

      {activeSubtab === "approvals" && (
        <section>
          <h2 style={{ fontSize: 18, marginBottom: "var(--space-2)" }}>
            Change approval flow
          </h2>
          <p
            style={{
              marginBottom: "var(--space-3)",
              color: "var(--color-text-muted, var(--color-fg))",
            }}
          >
            Approve, reject, or challenge the selected amendment.
          </p>
          <ProposalDetail mode="approvals" />
        </section>
      )}

      {activeSubtab === "policy" && (
        <section>
          <h2 style={{ fontSize: 18, marginBottom: "var(--space-2)" }}>
            Policy viewer
          </h2>
          <PolicyViewer proposal={selected} />
        </section>
      )}
    </div>
  );
}
