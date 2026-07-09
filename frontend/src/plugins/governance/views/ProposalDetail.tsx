import type { ReactElement } from "react";
import {
  selectGovernanceLastActionResult,
  selectGovernancePendingAction,
  selectGovernanceSelectedProposal,
  useGovernanceStore,
} from "../store";
import type { GovernanceAction } from "../types";

interface ProposalDetailProps {
  mode?: "default" | "approvals";
}

function labelForAction(action: GovernanceAction): string {
  if (action === "approve") return "Approve";
  if (action === "reject") return "Reject";
  return "Challenge";
}

export function ProposalDetail({
  mode = "default",
}: ProposalDetailProps): ReactElement {
  const proposal = useGovernanceStore(selectGovernanceSelectedProposal);
  const pending = useGovernanceStore(selectGovernancePendingAction);
  const result = useGovernanceStore(selectGovernanceLastActionResult);
  const begin = useGovernanceStore((s) => s.beginAction);
  const resolveOk = useGovernanceStore((s) => s.resolveActionSuccess);
  const reset = useGovernanceStore((s) => s.resetActionState);

  if (!proposal) {
    return (
      <section aria-label="Proposal detail">
        <p style={{ color: "var(--color-text-muted, var(--color-fg))" }}>
          Select a proposal to see its details.
        </p>
      </section>
    );
  }

  function handleAction(action: GovernanceAction) {
    begin(action);
    window.setTimeout(() => {
      resolveOk(action, `Action ${action} recorded locally.`);
    }, 100);
  }

  return (
    <section aria-label="Proposal detail">
      <h2 style={{ fontSize: "var(--text-lg)", marginBottom: "var(--space-2)" }}>
        {proposal.title}
      </h2>
      <p style={{ color: "var(--color-text-muted, var(--color-fg))" }}>
        Status: {proposal.status} · Proposed by {proposal.proposedBy} · Updated{" "}
        {proposal.updatedAt}
      </p>
      <p style={{ marginTop: "var(--space-3)" }}>{proposal.summary}</p>

      {(mode === "default" || mode === "approvals") && (
        <div
          style={{
            marginTop: "var(--space-4)",
            display: "flex",
            flexDirection: "column",
            gap: "var(--space-2)",
          }}
        >
          <div style={{ fontWeight: 600 }}>Change approval flow</div>
          <div style={{ display: "flex", gap: "var(--space-2)" }}>
            {proposal.actionsAvailable.map((action) => (
              <button
                key={action}
                type="button"
                onClick={() => handleAction(action)}
                disabled={pending !== null}
                style={{
                  padding: "var(--space-2) var(--space-3)",
                  border: "1px solid var(--color-border)",
                  borderRadius: 4,
                }}
              >
                {labelForAction(action)}
              </button>
            ))}
          </div>
          <div style={{ fontSize: "var(--text-sm)" }}>
            {pending && <span>Pending action: {pending}</span>}
            {!pending && result.status === "success" && result.message && (
              <span>{result.message}</span>
            )}
            {!pending && result.status !== "idle" && (
              <button
                type="button"
                onClick={reset}
                style={{
                  marginLeft: "var(--space-3)",
                  padding: "var(--space-1) var(--space-2)",
                  border: "1px solid var(--color-border)",
                  borderRadius: 4,
                }}
              >
                Clear
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
