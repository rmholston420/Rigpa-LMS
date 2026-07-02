/**
 * Slice 5.11 acceptance: the Magi Zustand slice self-identifies as the
 * "magi" namespace and does not bleed into other plugins' slices
 * (ADR-010 state-isolation rule). Mirrors the Knowsys isolation suite.
 */
import { beforeEach, describe, expect, it } from "vitest";
import { create } from "zustand";
import {
  selectMagiMessages,
  selectMagiSelectedStrategy,
  useMagiStore,
} from "@/plugins/magi/store";
import type { ChatMessageView } from "@/plugins/magi/types";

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

const sampleMessage: ChatMessageView = {
  id: "m1",
  role: "user",
  content: "hello",
  evidenceRefs: [],
};

describe("magi state isolation", () => {
  beforeEach(() => {
    useMagiStore.setState({
      messages: [],
      currentThreadId: null,
      lastResolution: null,
      inspectorOpen: false,
    });
    useOtherStore.setState({ value: 0 });
  });

  it("declares its own namespace", () => {
    expect(useMagiStore.getState().namespace).toBe("magi");
    expect(useOtherStore.getState().namespace).toBe("other");
  });

  it("does not leak writes into another plugin's slice", () => {
    useMagiStore.getState().appendMessage(sampleMessage);
    useMagiStore.getState().setCurrentThreadId("thread-1");

    expect(useOtherStore.getState().value).toBe(0);
    expect(useMagiStore.getState().currentThreadId).toBe("thread-1");
    expect(useMagiStore.getState().messages).toHaveLength(1);
  });

  it("does not receive writes from another plugin's slice", () => {
    useOtherStore.getState().setValue(99);
    expect(useMagiStore.getState().messages).toHaveLength(0);
    expect(useMagiStore.getState().currentThreadId).toBeNull();
  });

  it("exposes documented selectors returning the expected shape", () => {
    useMagiStore.getState().appendMessage(sampleMessage);
    const state = useMagiStore.getState();
    expect(selectMagiMessages(state)).toHaveLength(1);
    expect(typeof selectMagiSelectedStrategy(state)).toBe("string");
  });
});
