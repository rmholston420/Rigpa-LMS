/**
 * Gnosis frontend extension entry point (Phase 9 UI, Slice P4).
 *
 * Exports the `RigpaFrontendPlugin` object per ADR-010 and registers it
 * with the kernel shell at module load. The shell imports this module for
 * its side effects (see frontend/src/App.tsx).
 *
 * Routes contributed:
 *   /gnosis   → ResearchView (Telescope)
 *
 * Transport is poll-based (POST to start, GET to poll); the deferred
 * WebSocket `stream_research` surface is intentionally not wired here.
 *
 * Design token override: `--gnosis-accent: #1d4ed8` scopes a blue accent
 * to the Gnosis route subtree only.
 */
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import { registerPlugin } from "@/shell/extensions";

export const gnosisPlugin: RigpaFrontendPlugin = {
  name: "gnosis",
  stateNamespace: "gnosis",
  designTokens: {
    "--gnosis-accent": "#1d4ed8",
  },
  routes: [
    {
      path: "/gnosis",
      label: "Research",
      icon: "Telescope",
      lazy: () => import("./views/ResearchView"),
    },
  ],
};

registerPlugin(gnosisPlugin);

export default gnosisPlugin;
