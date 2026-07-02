/**
 * Phase 9 UI (Slice P1) acceptance: the Dashboard extension object satisfies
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
import { dashboardPlugin } from "@/plugins/dashboard";

describe("dashboard extension registration", () => {
  beforeEach(() => {
    _resetRegistryForTests();
  });

  it("exports a plugin object matching the ADR-010 contract", () => {
    const p: RigpaFrontendPlugin = dashboardPlugin;
    expect(p.name).toBe("dashboard");
    expect(p.stateNamespace).toBe("dashboard");
    expect(p.name).toBe(p.stateNamespace);
    expect(p.designTokens).toEqual({ "--dashboard-accent": "#0f766e" });
  });

  it("contributes the dashboard route with a lucide icon name", () => {
    expect(dashboardPlugin.routes).toHaveLength(1);
    const r = dashboardPlugin.routes[0]!;
    expect(r.path).toBe("/dashboard");
    expect(r.label).toBe("Dashboard");
    expect(r.icon).toBe("LayoutDashboard");
    expect(typeof r.lazy).toBe("function");
  });

  it("registers with the kernel shell and is retrievable", () => {
    registerPlugin(dashboardPlugin);
    const plugins = listPlugins();
    expect(plugins).toHaveLength(1);
    expect(plugins[0]!.name).toBe("dashboard");
  });

  it("rejects double-registration under the same name", () => {
    registerPlugin(dashboardPlugin);
    expect(() => registerPlugin(dashboardPlugin)).toThrow(
      PluginRegistrationError,
    );
  });

  it("rejects a plugin whose stateNamespace differs from name", () => {
    const bad: RigpaFrontendPlugin = {
      ...dashboardPlugin,
      stateNamespace: "not-dashboard",
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });
});
