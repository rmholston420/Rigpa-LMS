import { create } from "zustand";
import type {
  GovernanceAction,
  GovernanceActionResult,
  GovernanceProposal,
  GovernanceSubtab,
} from "./types";

const SEED_PROPOSALS: GovernanceProposal[] = [
  {
    id: "amendment-001",
    title: "Constitution Amendment 001",
    summary: "Clarifies HUMANREQUIRED challenge handling for constitution amendments.",
    status: "pending_review",
    proposedBy: "S5 Governance",
    updatedAt: "2026-07-08",
    policyText:
      'permit(principal, action, resource) when { action == Action::"amend" };',
    actionsAvailable: ["approve", "reject", "challenge"],
  },
  {
    id: "quota-policy-refresh",
    title: "Quota Policy Refresh",
    summary: "Aligns quota reload behavior with constitution.amended propagation rules.",
    status: "challenged",
    proposedBy: "APEX",
    updatedAt: "2026-07-07",
    policyText:
      'forbid(principal, action, resource) unless { resource in principal.allowed };',
    actionsAvailable: ["approve", "challenge"],
  },
];

export interface GovernanceState {
  namespace: "governance";
  activeSubtab: GovernanceSubtab;
  proposals: GovernanceProposal[];
  selectedProposalId: string | null;
  pendingAction: GovernanceAction | null;
  lastActionResult: GovernanceActionResult;

  setActiveSubtab: (tab: GovernanceSubtab) => void;
  setSelectedProposalId: (id: string | null) => void;
  beginAction: (action: GovernanceAction) => void;
  resolveActionSuccess: (action: GovernanceAction, message: string) => void;
  resolveActionError: (action: GovernanceAction, message: string) => void;
  resetActionState: () => void;
}

const INITIAL_RESULT: GovernanceActionResult = {
  status: "idle",
  message: null,
  action: null,
};

export const useGovernanceStore = create<GovernanceState>((set) => ({
  namespace: "governance",
  activeSubtab: "proposals",
  proposals: SEED_PROPOSALS,
  selectedProposalId: SEED_PROPOSALS[0]?.id ?? null,
  pendingAction: null,
  lastActionResult: INITIAL_RESULT,

  setActiveSubtab: (activeSubtab) => set({ activeSubtab }),
  setSelectedProposalId: (selectedProposalId) => set({ selectedProposalId }),
  beginAction: (pendingAction) =>
    set({
      pendingAction,
      lastActionResult: { status: "pending", message: null, action: pendingAction },
    }),
  resolveActionSuccess: (action, message) =>
    set({
      pendingAction: null,
      lastActionResult: { status: "success", message, action },
    }),
  resolveActionError: (action, message) =>
    set({
      pendingAction: null,
      lastActionResult: { status: "error", message, action },
    }),
  resetActionState: () =>
    set({
      pendingAction: null,
      lastActionResult: INITIAL_RESULT,
    }),
}));

export const selectGovernanceSubtab = (s: GovernanceState) => s.activeSubtab;
export const selectGovernanceProposals = (s: GovernanceState) => s.proposals;
export const selectGovernanceSelectedProposalId = (s: GovernanceState) =>
  s.selectedProposalId;
export const selectGovernancePendingAction = (s: GovernanceState) => s.pendingAction;
export const selectGovernanceLastActionResult = (s: GovernanceState) =>
  s.lastActionResult;
export const selectGovernanceSelectedProposal = (s: GovernanceState) =>
  s.proposals.find((p) => p.id === s.selectedProposalId) ?? null;
