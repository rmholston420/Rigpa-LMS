/**
 * Dashboard frontend extension entry point (Phase 9 UI, Slice P1 — final).
 *
 * Exports the `RigpaFrontendPlugin` object per ADR-010 and registers it
 * with the kernel shell at module load. The shell imports this module for
 * its side effects (see frontend/src/App.tsx).
 *
 * Routes contributed:
 *   /dashboard   → DashboardView (LayoutDashboard)
 *
 * `/dashboard` is also the default post-login landing route: the shell
 * redirects the index path to it (see shell/PluginRoutes.tsx).
 *
 * Transport is a single read-only GET /api/v1/dashboard poll through the
 * generated SDK; the view fetches on mount and auto-refreshes on a low
 * frequency interval (ADR-010: no hand-rolled API contracts).
 *
 * Design token override: `--dashboard-accent: #0f766e` scopes a teal accent
 * to the Dashboard route subtree only.
 */
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import { registerPlugin } from "@/shell/extensions";

export const dashboardPlugin: RigpaFrontendPlugin = {
  name: "dashboard",
  stateNamespace: "dashboard",
  designTokens: {
    "--dashboard-accent": "#0f766e",
  },
  routes: [
    {
      path: "/dashboard",
      label: "Dashboard",
      icon: "LayoutDashboard",
      lazy: () => import("./views/DashboardView"),
    },
  ],
};

registerPlugin(dashboardPlugin);

export default dashboardPlugin;
