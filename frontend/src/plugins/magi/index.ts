/**
 * Magi frontend extension entry point (Slice 5.11).
 *
 * Exports the `RigpaFrontendPlugin` object per ADR-010 and registers it
 * with the kernel shell at module load. The shell imports this module for
 * its side effects (see frontend/src/App.tsx).
 *
 * Routes contributed:
 *   /magi   → ChatPane (MessagesSquare)
 *
 * Design token override: `--magi-accent: #6d28d9` scopes a violet accent
 * to the Magi route subtree only.
 */
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import { registerPlugin } from "@/shell/extensions";

export const magiPlugin: RigpaFrontendPlugin = {
  name: "magi",
  stateNamespace: "magi",
  designTokens: {
    "--magi-accent": "#6d28d9",
  },
  routes: [
    {
      path: "/magi",
      label: "Magi",
      icon: "MessagesSquare",
      lazy: () => import("./views/ChatPane"),
    },
  ],
};

registerPlugin(magiPlugin);

export default magiPlugin;
