/**
 * Knowsys Zustand slice (per ADR-010 state isolation rule).
 *
 * Namespace: `knowsys` (equal to `RigpaFrontendPlugin.name`).
 *
 * Cross-plugin state access is not allowed via direct imports of this
 * module from other plugins; use documented selectors exported here.
 * Right now the exported selectors are intentionally minimal — Slice
 * 2.8 lands the skeleton, follow-up slices flesh out real CRUD state.
 */
import { create } from "zustand";

export interface KnowsysNoteSummary {
  id: string;
  title: string;
  updatedAt: string;
}

export interface KnowsysState {
  namespace: "knowsys";
  selectedNoteId: string | null;
  notes: KnowsysNoteSummary[];
  setSelectedNoteId: (id: string | null) => void;
  setNotes: (notes: KnowsysNoteSummary[]) => void;
}

export const useKnowsysStore = create<KnowsysState>((set) => ({
  namespace: "knowsys",
  selectedNoteId: null,
  notes: [],
  setSelectedNoteId: (id) => set({ selectedNoteId: id }),
  setNotes: (notes) => set({ notes }),
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectKnowsysNotes = (s: KnowsysState) => s.notes;
export const selectKnowsysSelectedNoteId = (s: KnowsysState) =>
  s.selectedNoteId;
