import { beforeEach, describe, expect, it } from "vitest";
import { create } from "zustand";
import {
  selectGovernanceSelectedProposal,
  selectGovernanceSubtab,
  useGovernanceStore,
} from "@/plugins/governance/store";

interface OtherPluginState {
  namespace: "other";
  value: number;
  setValue: (v: number) => void;
}

const useOtherStore = create<OtherPluginState>((set) => ({
  namespace: "other",
  value: 0,
  setValue: (v) => set({ value: v }),
}));

describe("governance state isolation", () => {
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
    useOtherStore.setState({ value: 0 });
  });

  it("declares its own namespace", () => {
    expect(useGovernanceStore.getState().namespace).toBe("governance");
    expect(useOtherStore.getState().namespace).toBe("other");
  });

  it("does not leak writes into another plugin's slice", () => {
    const first = useGovernanceStore.getState().proposals[0];
    useGovernanceStore.getState().setSelectedProposalId(first?.id ?? null);

    expect(useOtherStore.getState().value).toBe(0);
    expect(selectGovernanceSelectedProposal(useGovernanceStore.getState())?.id).toBe(
      first?.id ?? null,
    );
  });

  it("does not receive writes from another plugin's slice", () => {
    useOtherStore.getState().setValue(99);
    expect(selectGovernanceSubtab(useGovernanceStore.getState())).toBe(
      "proposals",
    );
  });
});
