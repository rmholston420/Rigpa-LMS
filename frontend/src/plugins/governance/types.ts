export type GovernanceSubtab = "proposals" | "approvals" | "policy";

export type GovernanceAction = "approve" | "reject" | "challenge";

export type GovernanceActionStatus = "idle" | "pending" | "success" | "error";

export interface GovernanceProposal {
  id: string;
  title: string;
  summary: string;
  status: "draft" | "pending_review" | "approved" | "rejected" | "challenged";
  proposedBy: string;
  updatedAt: string;
  policyText: string;
  actionsAvailable: GovernanceAction[];
}

export interface GovernanceActionResult {
  status: GovernanceActionStatus;
  message: string | null;
  action: GovernanceAction | null;
}
