import { beforeEach, describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import GovernanceView from "@/plugins/governance/views/GovernanceView";
import { useGovernanceStore } from "@/plugins/governance/store";

describe("GovernanceView", () => {
  beforeEach(() => {
    const proposals = useGovernanceStore.getState().proposals;
    useGovernanceStore.setState({
      activeSubtab: "proposals",
      selectedProposalId: proposals[0]?.id ?? null,
      pendingAction: null,
      lastActionResult: {
        status: "idle",
        message: null,
        action: null,
      },
    });
  });

  it("renders proposals by default", () => {
    render(<GovernanceView />);

    expect(screen.getByRole("tab", { name: "Proposals" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("heading", { name: "Proposals" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /Constitution Amendment 001/i }),
    ).toBeInTheDocument();
  });

  it("switches to policy view", () => {
    render(<GovernanceView />);

    fireEvent.click(screen.getByRole("tab", { name: "Policy" }));

    expect(screen.getByRole("tab", { name: "Policy" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByLabelText("Cedar policy viewer")).toBeInTheDocument();
    expect(
      screen.getByText(/permit\(principal, action, resource\)/i),
    ).toBeInTheDocument();
  });
});
