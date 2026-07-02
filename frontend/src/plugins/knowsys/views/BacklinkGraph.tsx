/**
 * Knowsys · Backlink graph view.
 *
 * Wired to the live backlinks endpoint
 * (GET /api/v1/knowsys/graph/{note_id}/backlinks) through the generated
 * SDK — no hand-rolled fetch (ADR-010). The focus note is the
 * `selectedNoteId` recorded by the search view, or a note id typed
 * directly. Each incoming wikilink becomes a source node with an edge to
 * the focus note labeled by its anchor text; broken links are marked in a
 * distinct color. Explicit loading / empty / error states are surfaced.
 */
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Share2 } from "lucide-react";
import ForceGraph2D from "react-force-graph-2d";
import { createRigpaClient } from "@sdk";
import {
  selectKnowsysBacklinks,
  selectKnowsysBacklinksError,
  selectKnowsysBacklinksNoteId,
  selectKnowsysBacklinksStatus,
  selectKnowsysSelectedNoteId,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

const client = createRigpaClient({ baseUrl: "" });

const BROKEN_COLOR = "#b00020";
const LINK_COLOR = "#2d6a4f";

export default function BacklinkGraph() {
  const [noteIdInput, setNoteIdInput] = useState("");

  const selectedNoteId = useKnowsysStore(selectKnowsysSelectedNoteId);
  const status = useKnowsysStore(selectKnowsysBacklinksStatus);
  const backlinks = useKnowsysStore(selectKnowsysBacklinks);
  const error = useKnowsysStore(selectKnowsysBacklinksError);
  const focusNoteId = useKnowsysStore(selectKnowsysBacklinksNoteId);
  const store = useKnowsysStore;

  async function loadBacklinks(noteId: string) {
    const trimmed = noteId.trim();
    if (trimmed === "") return;

    store.getState().setBacklinksLoading(trimmed);
    const { data, error: apiError } = await client.GET(
      "/api/v1/knowsys/graph/{note_id}/backlinks",
      { params: { path: { note_id: trimmed } } },
    );

    if (apiError !== undefined || data === undefined) {
      store.getState().setBacklinksError(trimmed, "Backlink request failed.");
      return;
    }
    store.getState().setBacklinksSuccess(trimmed, data.backlinks);
  }

  // Auto-load when the search view records a fresh selection.
  useEffect(() => {
    if (selectedNoteId !== null) {
      setNoteIdInput(selectedNoteId);
      void loadBacklinks(selectedNoteId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedNoteId]);

  const graphData = useMemo(() => {
    if (focusNoteId === null) {
      return { nodes: [], links: [] };
    }
    const nodes = new Map<string, { id: string; label: string }>();
    nodes.set(focusNoteId, { id: focusNoteId, label: focusNoteId });
    const links = backlinks.map((b) => {
      if (!nodes.has(b.source_note_id)) {
        nodes.set(b.source_note_id, {
          id: b.source_note_id,
          label: b.source_note_id,
        });
      }
      return {
        source: b.source_note_id,
        target: focusNoteId,
        label: b.anchor_text,
        broken: b.is_broken,
      };
    });
    return { nodes: [...nodes.values()], links };
  }, [focusNoteId, backlinks]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    await loadBacklinks(noteIdInput);
  }

  return (
    <section aria-labelledby="knowsys-graph-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <Share2
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-graph-heading" style={{ margin: 0 }}>
          Backlink graph
        </h2>
      </header>

      <form
        onSubmit={handleSubmit}
        style={{
          display: "flex",
          gap: "var(--space-2)",
          marginTop: "var(--space-3)",
        }}
      >
        <input
          aria-label="Note id"
          value={noteIdInput}
          onChange={(e) => setNoteIdInput(e.target.value)}
          placeholder="Note id (or pick a search result)"
          style={{
            flex: 1,
            padding: "var(--space-2)",
            borderRadius: 6,
            border: "1px solid var(--color-border)",
          }}
        />
        <button
          type="submit"
          disabled={status === "loading" || noteIdInput.trim() === ""}
          style={{
            padding: "var(--space-2) var(--space-4)",
            borderRadius: 6,
            border: "1px solid var(--knowsys-accent, var(--color-accent))",
            background: "var(--knowsys-accent, var(--color-accent))",
            color: "#fff",
            cursor: "pointer",
          }}
        >
          Load
        </button>
      </form>

      <div style={{ marginTop: "var(--space-3)" }}>
        {status === "loading" && (
          <p style={{ color: "var(--color-muted)" }}>Loading backlinks...</p>
        )}

        {status === "error" && (
          <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
            {error}
          </p>
        )}

        {status === "success" && backlinks.length === 0 && (
          <p style={{ color: "var(--color-muted)" }}>No backlinks</p>
        )}

        {status === "success" && backlinks.length > 0 && (
          <div
            data-testid="knowsys-backlink-graph"
            style={{
              height: 400,
              border: "1px solid var(--color-border)",
              borderRadius: 4,
            }}
          >
            <ForceGraph2D
              graphData={graphData}
              width={600}
              height={400}
              linkColor={(link) =>
                (link as { broken?: boolean }).broken
                  ? BROKEN_COLOR
                  : LINK_COLOR
              }
              linkLabel={(link) => (link as { label?: string }).label ?? ""}
            />
          </div>
        )}
      </div>
    </section>
  );
}
