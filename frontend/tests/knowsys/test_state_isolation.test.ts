/**
 * Slice 2.8 acceptance: Knowsys Zustand slice does not bleed into
 * other namespaces (ADR-010 state-isolation rule).
 *
 * We verify:
 *   1. The slice self-identifies with namespace "knowsys" only.
 *   2. Updating the Knowsys store does not mutate an unrelated store
 *      created by another (simulated) plugin.
 *   3. The documented selectors return the expected slice shape.
 */
import { beforeEach, describe, expect, it } from "vitest";
import { create } from "zustand";
import {
  selectKnowsysBacklinks,
  selectKnowsysBacklinksStatus,
  selectKnowsysIngestStatus,
  selectKnowsysNotes,
  selectKnowsysSearchResults,
  selectKnowsysSearchStatus,
  selectKnowsysSelectedNoteId,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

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

describe("knowsys state isolation", () => {
  beforeEach(() => {
    useKnowsysStore.setState({
      notes: [],
      selectedNoteId: null,
      searchResults: [],
      searchStatus: "idle",
      searchError: null,
      retrievalDurationMs: null,
      backlinks: [],
      backlinksStatus: "idle",
      backlinksError: null,
      backlinksNoteId: null,
      ingestStatus: "idle",
      ingestError: null,
      ingestResult: null,
    });
    useOtherStore.setState({ value: 0 });
  });

  it("declares its own namespace", () => {
    expect(useKnowsysStore.getState().namespace).toBe("knowsys");
    expect(useOtherStore.getState().namespace).toBe("other");
  });

  it("does not leak writes into another plugin's slice", () => {
    useKnowsysStore.getState().setSelectedNoteId("note-42");
    useKnowsysStore
      .getState()
      .setNotes([{ id: "note-42", title: "Test", updatedAt: "2026-07-01" }]);

    // Other plugin's state is untouched.
    expect(useOtherStore.getState().value).toBe(0);
    // Knowsys state is updated.
    expect(useKnowsysStore.getState().selectedNoteId).toBe("note-42");
    expect(useKnowsysStore.getState().notes).toHaveLength(1);
  });

  it("does not receive writes from another plugin's slice", () => {
    useOtherStore.getState().setValue(99);
    expect(useKnowsysStore.getState().notes).toHaveLength(0);
    expect(useKnowsysStore.getState().selectedNoteId).toBeNull();
  });

  it("exposes documented selectors that return the expected shape", () => {
    useKnowsysStore
      .getState()
      .setNotes([
        { id: "n1", title: "One", updatedAt: "2026-07-01" },
        { id: "n2", title: "Two", updatedAt: "2026-07-01" },
      ]);
    useKnowsysStore.getState().setSelectedNoteId("n2");
    const state = useKnowsysStore.getState();
    expect(selectKnowsysNotes(state)).toHaveLength(2);
    expect(selectKnowsysSelectedNoteId(state)).toBe("n2");
  });

  it("defaults the search/backlinks/ingest workflows to idle", () => {
    const state = useKnowsysStore.getState();
    expect(selectKnowsysSearchStatus(state)).toBe("idle");
    expect(selectKnowsysSearchResults(state)).toHaveLength(0);
    expect(selectKnowsysBacklinksStatus(state)).toBe("idle");
    expect(selectKnowsysBacklinks(state)).toHaveLength(0);
    expect(selectKnowsysIngestStatus(state)).toBe("idle");
  });

  it("keeps the new workflow writes inside the knowsys slice", () => {
    useKnowsysStore
      .getState()
      .setSearchSuccess(
        [
          {
            note_id: "n1",
            title: "One",
            score: 0.5,
            snippet: "s",
          },
        ],
        12,
      );
    useKnowsysStore
      .getState()
      .setBacklinksSuccess("n1", [
        {
          source_note_id: "n2",
          anchor_text: "a",
          raw_target: "[[n1]]",
          is_broken: false,
        },
      ]);
    useKnowsysStore.getState().setIngestSuccess({
      job_id: "job-1",
      state: "QUEUED",
      dedup_hit: false,
      content_hash: "h",
    });

    // Other plugin untouched.
    expect(useOtherStore.getState().value).toBe(0);
    // Knowsys workflows updated via selectors.
    const state = useKnowsysStore.getState();
    expect(selectKnowsysSearchResults(state)).toHaveLength(1);
    expect(selectKnowsysSearchStatus(state)).toBe("success");
    expect(selectKnowsysBacklinks(state)).toHaveLength(1);
    expect(selectKnowsysIngestStatus(state)).toBe("success");
  });
});
