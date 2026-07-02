/**
 * Phase 9 UI (Slice P1) acceptance: the Dashboard Zustand slice does not
 * bleed into other namespaces (ADR-010 state-isolation rule).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { create } from "zustand";

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ GET: vi.fn() }),
  };
});

import {
  selectDashboardError,
  selectDashboardIsLoading,
  selectDashboardLastFetchedAt,
  selectDashboardPayload,
  useDashboardStore,
} from "@/plugins/dashboard/store";

interface OtherPluginState {
  namespace: "other";
  value: number;
  setValue: (v: number) => void;
}

const useOtherStore = create<OtherPluginState>((set) => ({
  namespace: "other",
  value: 0,
  setValue: (v) => set({ value: v }),
}));

describe("dashboard state isolation", () => {
  beforeEach(() => {
    useDashboardStore.getState().reset();
    useOtherStore.setState({ value: 0 });
  });

  it("declares its own namespace", () => {
    expect(useDashboardStore.getState().namespace).toBe("dashboard");
    expect(useOtherStore.getState().namespace).toBe("other");
  });

  it("defaults to an idle, empty slice", () => {
    const s = useDashboardStore.getState();
    expect(selectDashboardPayload(s)).toBeNull();
    expect(selectDashboardIsLoading(s)).toBe(false);
    expect(selectDashboardError(s)).toBeNull();
    expect(selectDashboardLastFetchedAt(s)).toBeNull();
  });

  it("does not leak writes into another plugin's slice", () => {
    useDashboardStore.setState({ isLoading: true, error: "x" });
    expect(useOtherStore.getState().value).toBe(0);
    expect(useDashboardStore.getState().isLoading).toBe(true);
  });

  it("does not receive writes from another plugin's slice", () => {
    useOtherStore.getState().setValue(99);
    expect(useDashboardStore.getState().payload).toBeNull();
    expect(useDashboardStore.getState().isLoading).toBe(false);
  });
});
