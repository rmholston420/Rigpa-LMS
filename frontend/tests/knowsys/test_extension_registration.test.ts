/**
 * Slice 2.8 acceptance: Knowsys extension object satisfies the
 * `RigpaFrontendPlugin` contract per ADR-010, and registers cleanly
 * with the kernel shell.
 */
import { beforeEach, describe, expect, it } from "vitest";
import type { RigpaFrontendPlugin } from "@/shell/RigpaFrontendPlugin";
import {
  PluginRegistrationError,
  _resetRegistryForTests,
  listPlugins,
  registerPlugin,
} from "@/shell/extensions";
import { knowsysPlugin } from "@/plugins/knowsys";

describe("knowsys extension registration", () => {
  beforeEach(() => {
    _resetRegistryForTests();
  });

  it("exports a plugin object matching the ADR-010 contract", () => {
    // Compile-time: this assignment fails typecheck if the shape drifts.
    const p: RigpaFrontendPlugin = knowsysPlugin;
    expect(p.name).toBe("knowsys");
    expect(p.stateNamespace).toBe("knowsys");
    expect(p.name).toBe(p.stateNamespace);
    expect(p.designTokens).toEqual({ "--knowsys-accent": "#2d6a4f" });
  });

  it("contributes the six Knowsys routes with lucide icon names", () => {
    const expected = [
      { path: "/knowsys", label: "Notes", icon: "BookOpen" },
      { path: "/knowsys/search", label: "Search", icon: "Search" },
      { path: "/knowsys/ingest", label: "Ingest", icon: "Upload" },
      { path: "/knowsys/notes/:id", label: "Note", icon: "FileText" },
      { path: "/knowsys/review", label: "Review", icon: "RefreshCw" },
      { path: "/knowsys/graph", label: "Graph", icon: "Share2" },
    ];
    expect(knowsysPlugin.routes).toHaveLength(expected.length);
    for (let i = 0; i < expected.length; i++) {
      const r = knowsysPlugin.routes[i]!;
      expect(r.path).toBe(expected[i]!.path);
      expect(r.label).toBe(expected[i]!.label);
      expect(r.icon).toBe(expected[i]!.icon);
      expect(typeof r.lazy).toBe("function");
    }
  });

  it("registers with the kernel shell and is retrievable", () => {
    registerPlugin(knowsysPlugin);
    const plugins = listPlugins();
    expect(plugins).toHaveLength(1);
    expect(plugins[0]!.name).toBe("knowsys");
  });

  it("rejects double-registration under the same name", () => {
    registerPlugin(knowsysPlugin);
    expect(() => registerPlugin(knowsysPlugin)).toThrow(
      PluginRegistrationError,
    );
  });

  it("rejects a plugin whose stateNamespace differs from name", () => {
    const bad: RigpaFrontendPlugin = {
      ...knowsysPlugin,
      stateNamespace: "not-knowsys",
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });

  it("rejects a plugin with duplicate route paths", () => {
    const bad: RigpaFrontendPlugin = {
      ...knowsysPlugin,
      routes: [knowsysPlugin.routes[0]!, knowsysPlugin.routes[0]!],
    };
    expect(() => registerPlugin(bad)).toThrow(PluginRegistrationError);
  });
});
