/**
 * Rigpa-LMS frontend extension contract (per ADR-010).
 *
 * Every plugin that contributes UI to the kernel shell exports an object
 * satisfying `RigpaFrontendPlugin` as its module default (or as `plugin`),
 * and registers it with `registerPlugin` from `shell/extensions`.
 *
 * The contract is deliberately small:
 *   - `name` MUST equal the backend plugin name AND the Zustand slice
 *     namespace, so state, routes, and API prefixes all key off the same
 *     identifier.
 *   - `routes[].icon` is a string naming a `lucide-react` export (not a
 *     component). The shell resolves it at render time.
 *   - `routes[].lazy` is a dynamic import so each route becomes its own
 *     Rollup chunk (`plugin-<name>-*.js` after `vite build`).
 *   - `designTokens` may override CSS variables, but overrides apply
 *     only inside the plugin's route subtree (enforced by the shell).
 *
 * See docs/adr/0010-frontend-extension-contract.md for the full text.
 */
import type { ComponentType } from "react";

export interface RigpaPluginRoute {
  /** URL path (React Router v6/v7 pattern). */
  path: string;
  /** Human label used in nav / tabs. */
  label: string;
  /** Name of a `lucide-react` icon export (e.g. "BookOpen"). */
  icon: string;
  /** Dynamic import returning a module whose default is the view. */
  lazy: () => Promise<{ default: ComponentType }>;
}

export interface RigpaFrontendPlugin {
  /** Plugin name — MUST match backend plugin.name and stateNamespace. */
  name: string;
  /** Contributed routes (each becomes a lazy chunk). */
  routes: RigpaPluginRoute[];
  /** Zustand slice key — MUST equal `name`. */
  stateNamespace: string;
  /** Optional CSS variable overrides, plugin-scoped only. */
  designTokens?: Record<string, string>;
}
