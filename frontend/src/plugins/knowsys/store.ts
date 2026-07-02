/**
 * Knowsys Zustand slice (per ADR-010 state isolation rule).
 *
 * Namespace: `knowsys` (equal to `RigpaFrontendPlugin.name`).
 *
 * Cross-plugin state access is not allowed via direct imports of this
 * module from other plugins; use the documented selectors exported here.
 *
 * Holds the three live knowsys workflows backed by the mounted SDK
 * endpoints: search (POST /knowsys/search), backlinks
 * (GET /knowsys/graph/{note_id}/backlinks), and ingest upload
 * (POST /knowsys/ingest/upload). Wire shapes come from the generated SDK
 * `components` type (ADR-010: no hand-rolled API contracts). `notes` /
 * `setNotes` remain for the note-list surface, which stays an honest empty
 * state until a list-notes backend endpoint exists.
 */
import { create } from "zustand";
import type { components } from "@sdk";

type SearchHitPayload = components["schemas"]["SearchHitPayload"];
type BacklinkHit = components["schemas"]["BacklinkHit"];
type IngestUploadResponse = components["schemas"]["IngestUploadResponse"];
type PropertyGraphNode = components["schemas"]["PropertyGraphNode"];
type PropertyGraphEdge = components["schemas"]["PropertyGraphEdge"];

/** Shared four-state async lifecycle used by every knowsys workflow. */
export type KnowsysAsyncStatus = "idle" | "loading" | "success" | "error";

export interface KnowsysNoteSummary {
  id: string;
  title: string;
  updatedAt: string;
}

export interface KnowsysState {
  namespace: "knowsys";
  selectedNoteId: string | null;
  notes: KnowsysNoteSummary[];

  // ---- Search (POST /knowsys/search) ----
  searchResults: SearchHitPayload[];
  searchStatus: KnowsysAsyncStatus;
  searchError: string | null;
  retrievalDurationMs: number | null;

  // ---- Backlinks (GET /knowsys/graph/{note_id}/backlinks) ----
  backlinks: BacklinkHit[];
  backlinksStatus: KnowsysAsyncStatus;
  backlinksError: string | null;
  backlinksNoteId: string | null;

  // ---- Property graph (GET /knowsys/graph/property) ----
  propertyGraphNodes: PropertyGraphNode[];
  propertyGraphEdges: PropertyGraphEdge[];
  propertyGraphStatus: KnowsysAsyncStatus;
  propertyGraphError: string | null;

  // ---- Ingest upload (POST /knowsys/ingest/upload) ----
  ingestStatus: KnowsysAsyncStatus;
  ingestError: string | null;
  ingestResult: IngestUploadResponse | null;

  setSelectedNoteId: (id: string | null) => void;
  setNotes: (notes: KnowsysNoteSummary[]) => void;

  setSearchLoading: () => void;
  setSearchSuccess: (results: SearchHitPayload[], durationMs: number) => void;
  setSearchError: (message: string) => void;

  setBacklinksLoading: (noteId: string) => void;
  setBacklinksSuccess: (noteId: string, backlinks: BacklinkHit[]) => void;
  setBacklinksError: (noteId: string, message: string) => void;

  setPropertyGraphLoading: () => void;
  setPropertyGraphSuccess: (
    nodes: PropertyGraphNode[],
    edges: PropertyGraphEdge[],
  ) => void;
  setPropertyGraphError: (message: string) => void;

  setIngestLoading: () => void;
  setIngestSuccess: (result: IngestUploadResponse) => void;
  setIngestError: (message: string) => void;
}

export const useKnowsysStore = create<KnowsysState>((set) => ({
  namespace: "knowsys",
  selectedNoteId: null,
  notes: [],

  searchResults: [],
  searchStatus: "idle",
  searchError: null,
  retrievalDurationMs: null,

  backlinks: [],
  backlinksStatus: "idle",
  backlinksError: null,
  backlinksNoteId: null,

  propertyGraphNodes: [],
  propertyGraphEdges: [],
  propertyGraphStatus: "idle",
  propertyGraphError: null,

  ingestStatus: "idle",
  ingestError: null,
  ingestResult: null,

  setSelectedNoteId: (id) => set({ selectedNoteId: id }),
  setNotes: (notes) => set({ notes }),

  setSearchLoading: () => set({ searchStatus: "loading", searchError: null }),
  setSearchSuccess: (searchResults, retrievalDurationMs) =>
    set({
      searchResults,
      retrievalDurationMs,
      searchStatus: "success",
      searchError: null,
    }),
  setSearchError: (message) =>
    set({
      searchStatus: "error",
      searchError: message,
      searchResults: [],
      retrievalDurationMs: null,
    }),

  setBacklinksLoading: (noteId) =>
    set({
      backlinksStatus: "loading",
      backlinksError: null,
      backlinksNoteId: noteId,
    }),
  setBacklinksSuccess: (noteId, backlinks) =>
    set({
      backlinks,
      backlinksNoteId: noteId,
      backlinksStatus: "success",
      backlinksError: null,
    }),
  setBacklinksError: (noteId, message) =>
    set({
      backlinksStatus: "error",
      backlinksError: message,
      backlinksNoteId: noteId,
      backlinks: [],
    }),

  setPropertyGraphLoading: () =>
    set({ propertyGraphStatus: "loading", propertyGraphError: null }),
  setPropertyGraphSuccess: (propertyGraphNodes, propertyGraphEdges) =>
    set({
      propertyGraphNodes,
      propertyGraphEdges,
      propertyGraphStatus: "success",
      propertyGraphError: null,
    }),
  setPropertyGraphError: (message) =>
    set({
      propertyGraphStatus: "error",
      propertyGraphError: message,
      propertyGraphNodes: [],
      propertyGraphEdges: [],
    }),

  setIngestLoading: () =>
    set({ ingestStatus: "loading", ingestError: null, ingestResult: null }),
  setIngestSuccess: (ingestResult) =>
    set({ ingestStatus: "success", ingestResult, ingestError: null }),
  setIngestError: (message) =>
    set({ ingestStatus: "error", ingestError: message, ingestResult: null }),
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectKnowsysNotes = (s: KnowsysState) => s.notes;
export const selectKnowsysSelectedNoteId = (s: KnowsysState) =>
  s.selectedNoteId;

export const selectKnowsysSearchResults = (s: KnowsysState) => s.searchResults;
export const selectKnowsysSearchStatus = (s: KnowsysState) => s.searchStatus;
export const selectKnowsysSearchError = (s: KnowsysState) => s.searchError;
export const selectKnowsysRetrievalDurationMs = (s: KnowsysState) =>
  s.retrievalDurationMs;

export const selectKnowsysBacklinks = (s: KnowsysState) => s.backlinks;
export const selectKnowsysBacklinksStatus = (s: KnowsysState) =>
  s.backlinksStatus;
export const selectKnowsysBacklinksError = (s: KnowsysState) =>
  s.backlinksError;
export const selectKnowsysBacklinksNoteId = (s: KnowsysState) =>
  s.backlinksNoteId;

export const selectKnowsysPropertyGraphNodes = (s: KnowsysState) =>
  s.propertyGraphNodes;
export const selectKnowsysPropertyGraphEdges = (s: KnowsysState) =>
  s.propertyGraphEdges;
export const selectKnowsysPropertyGraphStatus = (s: KnowsysState) =>
  s.propertyGraphStatus;
export const selectKnowsysPropertyGraphError = (s: KnowsysState) =>
  s.propertyGraphError;

export const selectKnowsysIngestStatus = (s: KnowsysState) => s.ingestStatus;
export const selectKnowsysIngestError = (s: KnowsysState) => s.ingestError;
export const selectKnowsysIngestResult = (s: KnowsysState) => s.ingestResult;
