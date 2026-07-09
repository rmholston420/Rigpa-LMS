import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import { registerPlugin } from "@/shell/extensions";

export const governancePlugin: RigpaFrontendPlugin = {
  name: "governance",
  stateNamespace: "governance",
  designTokens: {
    "--governance-accent": "#0f766e",
  },
  routes: [
    {
      path: "/governance",
      label: "Governance",
      icon: "Scale",
      lazy: () => import("./views/GovernanceView"),
    },
  ],
};

registerPlugin(governancePlugin);

export default governancePlugin;
