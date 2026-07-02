/**
 * Shell graph-dimension-store acceptance (Slice UI-3).
 *
 *   - default dimension is "2d".
 *   - setDimension() / toggleDimension() update state and persist to
 *     localStorage.
 *   - the persisted choice reads back on the next store hydration.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  GRAPH_DEMO_STORAGE_KEY,
  GRAPH_DIMENSION_STORAGE_KEY,
  selectGraphDemo,
  selectGraphDimension,
  useGraphDimensionStore,
} from "@/shell/graphDimensionStore";

beforeEach(() => {
  localStorage.clear();
  useGraphDimensionStore.setState({ dimension: "2d", demo: false });
});

describe("graph dimension store", () => {
  it("defaults to 2d", () => {
    expect(selectGraphDimension(useGraphDimensionStore.getState())).toBe("2d");
  });

  it("setDimension updates state and persists the choice", () => {
    useGraphDimensionStore.getState().setDimension("3d");

    expect(useGraphDimensionStore.getState().dimension).toBe("3d");
    expect(localStorage.getItem(GRAPH_DIMENSION_STORAGE_KEY)).toBe("3d");
  });

  it("toggleDimension flips 2d↔3d and persists each flip", () => {
    useGraphDimensionStore.getState().toggleDimension();
    expect(useGraphDimensionStore.getState().dimension).toBe("3d");
    expect(localStorage.getItem(GRAPH_DIMENSION_STORAGE_KEY)).toBe("3d");

    useGraphDimensionStore.getState().toggleDimension();
    expect(useGraphDimensionStore.getState().dimension).toBe("2d");
    expect(localStorage.getItem(GRAPH_DIMENSION_STORAGE_KEY)).toBe("2d");
  });

  it("reads a persisted 3d choice back on re-import", async () => {
    localStorage.setItem(GRAPH_DIMENSION_STORAGE_KEY, "3d");

    // Reset the module registry so the store re-runs its eager hydration.
    vi.resetModules();
    const mod = await import("@/shell/graphDimensionStore");

    expect(mod.useGraphDimensionStore.getState().dimension).toBe("3d");
  });

  it("defaults demo to false", () => {
    expect(selectGraphDemo(useGraphDimensionStore.getState())).toBe(false);
  });

  it("setDemo / toggleDemo update state and persist the flag", () => {
    useGraphDimensionStore.getState().setDemo(true);
    expect(useGraphDimensionStore.getState().demo).toBe(true);
    expect(localStorage.getItem(GRAPH_DEMO_STORAGE_KEY)).toBe("true");

    useGraphDimensionStore.getState().toggleDemo();
    expect(useGraphDimensionStore.getState().demo).toBe(false);
    expect(localStorage.getItem(GRAPH_DEMO_STORAGE_KEY)).toBe("false");
  });

  it("reads a persisted demo flag back on re-import", async () => {
    localStorage.setItem(GRAPH_DEMO_STORAGE_KEY, "true");

    vi.resetModules();
    const mod = await import("@/shell/graphDimensionStore");

    expect(mod.useGraphDimensionStore.getState().demo).toBe(true);
  });
});
