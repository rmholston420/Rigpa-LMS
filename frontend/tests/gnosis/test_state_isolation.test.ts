/**
 * Phase 9 UI (Slice P4) acceptance: the Gnosis Zustand slice does not bleed
 * into other namespaces (ADR-010 state-isolation rule).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { create } from "zustand";
import { ResearchStatus } from "@sdk";

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ POST: vi.fn(), GET: vi.fn() }),
  };
});

import {
  selectGnosisActiveJobId,
  selectGnosisIsPolling,
  selectGnosisJobStatus,
  selectGnosisStagesCompleted,
  useGnosisStore,
} from "@/plugins/gnosis/store";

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

describe("gnosis state isolation", () => {
  beforeEach(() => {
    useGnosisStore.getState().reset();
    useOtherStore.setState({ value: 0 });
  });

  it("declares its own namespace", () => {
    expect(useGnosisStore.getState().namespace).toBe("gnosis");
    expect(useOtherStore.getState().namespace).toBe("other");
  });

  it("defaults to an idle, non-polling slice", () => {
    const s = useGnosisStore.getState();
    expect(selectGnosisActiveJobId(s)).toBeNull();
    expect(selectGnosisJobStatus(s)).toBeNull();
    expect(selectGnosisStagesCompleted(s)).toHaveLength(0);
    expect(selectGnosisIsPolling(s)).toBe(false);
  });

  it("does not leak writes into another plugin's slice", () => {
    useGnosisStore.setState({
      activeJobId: "job-9",
      jobStatus: ResearchStatus.running,
    });
    expect(useOtherStore.getState().value).toBe(0);
    expect(useGnosisStore.getState().activeJobId).toBe("job-9");
  });

  it("does not receive writes from another plugin's slice", () => {
    useOtherStore.getState().setValue(99);
    expect(useGnosisStore.getState().activeJobId).toBeNull();
    expect(useGnosisStore.getState().jobStatus).toBeNull();
  });
});
