import { beforeEach, describe, expect, it } from "vitest";
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import {
  PluginRegistrationError,
  _resetRegistryForTests,
  listPlugins,
  registerPlugin,
} from "@/shell/extensions";
import { governancePlugin } from "@/plugins/governance";

describe("governance extension registration", () => {
  beforeEach(() => {
    _resetRegistryForTests();
  });

  it("exports a plugin object matching the ADR-010 contract", () => {
    const p: RigpaFrontendPlugin = governancePlugin;
    expect(p.name).toBe("governance");
    expect(p.stateNamespace).toBe("governance");
    expect(p.name).toBe(p.stateNamespace);
    expect(p.designTokens).toEqual({ "--governance-accent": "#0f766e" });
  });

  it("contributes the governance route with a lucide icon name", () => {
    expect(governancePlugin.routes).toHaveLength(1);
    const r = governancePlugin.routes[0]!;
    expect(r.path).toBe("/governance");
    expect(r.label).toBe("Governance");
    expect(r.icon).toBe("Scale");
    expect(typeof r.lazy).toBe("function");
  });

  it("registers with the kernel shell and is retrievable", () => {
    registerPlugin(governancePlugin);
    const plugins = listPlugins();
    expect(plugins).toHaveLength(1);
    expect(plugins[0]!.name).toBe("governance");
  });

  it("rejects double-registration under the same name", () => {
    registerPlugin(governancePlugin);
    expect(() => registerPlugin(governancePlugin)).toThrow(
      PluginRegistrationError,
    );
  });

  it("rejects a plugin whose stateNamespace differs from name", () => {
    const bad: RigpaFrontendPlugin = {
      ...governancePlugin,
      stateNamespace: "not-governance",
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });
});
