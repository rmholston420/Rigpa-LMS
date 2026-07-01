/**
 * Kernel shell extension registry (per ADR-010).
 *
 * Plugins call `registerPlugin(plugin)` at import time. The shell reads
 * the registry via `listPlugins()` when building the router.
 *
 * Invariants enforced here:
 *   - `plugin.name === plugin.stateNamespace` (ADR-010 §Consequences)
 *   - No two plugins register the same `name`
 *   - No two plugins register the same route `path`
 *
 * These are runtime assertions so misconfiguration fails loud in dev
 * and in the extension-registration vitest suite, rather than silently
 * shadowing routes at render time.
 */
import type { RigpaFrontendPlugin } from "./RigpaFrontendPlugin";

const registry = new Map<string, RigpaFrontendPlugin>();

export class PluginRegistrationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PluginRegistrationError";
  }
}

export function registerPlugin(plugin: RigpaFrontendPlugin): void {
  if (plugin.name !== plugin.stateNamespace) {
    throw new PluginRegistrationError(
      `Plugin ${plugin.name}: name must equal stateNamespace ` +
        `(got name="${plugin.name}", stateNamespace="${plugin.stateNamespace}")`,
    );
  }
  if (registry.has(plugin.name)) {
    throw new PluginRegistrationError(
      `Plugin ${plugin.name}: already registered`,
    );
  }
  const seenPaths = new Set<string>();
  for (const route of plugin.routes) {
    if (seenPaths.has(route.path)) {
      throw new PluginRegistrationError(
        `Plugin ${plugin.name}: duplicate route path "${route.path}"`,
      );
    }
    seenPaths.add(route.path);
  }
  registry.set(plugin.name, plugin);
}

export function listPlugins(): RigpaFrontendPlugin[] {
  return Array.from(registry.values());
}

export function getPlugin(name: string): RigpaFrontendPlugin | undefined {
  return registry.get(name);
}

/** Test-only helper. Clears the registry between vitest cases. */
export function _resetRegistryForTests(): void {
  registry.clear();
}
