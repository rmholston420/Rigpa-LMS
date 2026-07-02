/**
 * Slice 5.11 acceptance: the Magi extension object satisfies the
 * `RigpaFrontendPlugin` contract per ADR-010 and registers cleanly with
 * the kernel shell. Mirrors the Knowsys registration suite.
 */
import { beforeEach, describe, expect, it } from "vitest";
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import {
  PluginRegistrationError,
  _resetRegistryForTests,
  listPlugins,
  registerPlugin,
} from "@/shell/extensions";
import { magiPlugin } from "@/plugins/magi";

describe("magi extension registration", () => {
  beforeEach(() => {
    _resetRegistryForTests();
  });

  it("exports a plugin object matching the ADR-010 contract", () => {
    const p: RigpaFrontendPlugin = magiPlugin;
    expect(p.name).toBe("magi");
    expect(p.stateNamespace).toBe("magi");
    expect(p.name).toBe(p.stateNamespace);
    expect(p.designTokens).toEqual({ "--magi-accent": "#6d28d9" });
  });

  it("contributes the /magi route with a lucide icon name and lazy chunk", () => {
    expect(magiPlugin.routes).toHaveLength(1);
    const r = magiPlugin.routes[0]!;
    expect(r.path).toBe("/magi");
    expect(r.label).toBe("Magi");
    expect(r.icon).toBe("MessagesSquare");
    expect(typeof r.lazy).toBe("function");
  });

  it("registers with the kernel shell and is retrievable", () => {
    registerPlugin(magiPlugin);
    const plugins = listPlugins();
    expect(plugins).toHaveLength(1);
    expect(plugins[0]!.name).toBe("magi");
    expect(plugins[0]!.routes[0]!.path).toBe("/magi");
  });

  it("rejects double-registration under the same name", () => {
    registerPlugin(magiPlugin);
    expect(() => registerPlugin(magiPlugin)).toThrow(PluginRegistrationError);
  });

  it("rejects a plugin whose stateNamespace differs from name", () => {
    const bad: RigpaFrontendPlugin = {
      ...magiPlugin,
      stateNamespace: "not-magi",
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });
});
