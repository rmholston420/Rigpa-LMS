/**
 * Phase 9 UI (Slice P4) acceptance: the Gnosis extension object satisfies
 * the `RigpaFrontendPlugin` contract per ADR-010 and registers cleanly with
 * the kernel shell.
 */
import { beforeEach, describe, expect, it } from "vitest";
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import {
  PluginRegistrationError,
  _resetRegistryForTests,
  listPlugins,
  registerPlugin,
} from "@/shell/extensions";
import { gnosisPlugin } from "@/plugins/gnosis";

describe("gnosis extension registration", () => {
  beforeEach(() => {
    _resetRegistryForTests();
  });

  it("exports a plugin object matching the ADR-010 contract", () => {
    const p: RigpaFrontendPlugin = gnosisPlugin;
    expect(p.name).toBe("gnosis");
    expect(p.stateNamespace).toBe("gnosis");
    expect(p.name).toBe(p.stateNamespace);
    expect(p.designTokens).toEqual({ "--gnosis-accent": "#1d4ed8" });
  });

  it("contributes the research route with a lucide icon name", () => {
    expect(gnosisPlugin.routes).toHaveLength(1);
    const r = gnosisPlugin.routes[0]!;
    expect(r.path).toBe("/gnosis");
    expect(r.label).toBe("Research");
    expect(r.icon).toBe("Telescope");
    expect(typeof r.lazy).toBe("function");
  });

  it("registers with the kernel shell and is retrievable", () => {
    registerPlugin(gnosisPlugin);
    const plugins = listPlugins();
    expect(plugins).toHaveLength(1);
    expect(plugins[0]!.name).toBe("gnosis");
  });

  it("rejects double-registration under the same name", () => {
    registerPlugin(gnosisPlugin);
    expect(() => registerPlugin(gnosisPlugin)).toThrow(
      PluginRegistrationError,
    );
  });

  it("rejects a plugin whose stateNamespace differs from name", () => {
    const bad: RigpaFrontendPlugin = {
      ...gnosisPlugin,
      stateNamespace: "not-gnosis",
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });
});
