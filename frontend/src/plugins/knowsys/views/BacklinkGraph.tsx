/**
 * Knowsys · Graph view (Layer 1 backlinks + Layer 2 property graph).
 *
 * A source toggle switches the same force-graph between two backends:
 *
 *   "Backlinks"      → GET /api/v1/knowsys/graph/{note_id}/backlinks (Layer 1,
 *                      per-note incoming wikilinks; default, unchanged).
 *   "Property graph" → GET /api/v1/knowsys/graph/property (Layer 2, the whole
 *                      embedded Kuzu property graph — all Note nodes + LINKS_TO
 *                      edges). No note id is needed in this mode.
 *
 * Both are wired through the generated SDK — no hand-rolled fetch (ADR-010).
 * Explicit loading / empty / error states are surfaced for each mode.
 */
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Share2 } from "lucide-react";
import { createRigpaClient } from "@sdk";
import { readThemeColor, selectTheme, useThemeStore } from "@/shell/themeStore";
import DimensionalForceGraph from "@/shell/DimensionalForceGraph";
import GraphDimensionToggle from "@/shell/GraphDimensionToggle";
import {
  selectGraphDemo,
  useGraphDimensionStore,
} from "@/shell/graphDimensionStore";
import { DEMO_GRAPH } from "@/shell/demoGraph";
import {
  selectKnowsysBacklinks,
  selectKnowsysBacklinksError,
  selectKnowsysBacklinksNoteId,
  selectKnowsysBacklinksStatus,
  selectKnowsysPropertyGraphEdges,
  selectKnowsysPropertyGraphError,
  selectKnowsysPropertyGraphNodes,
  selectKnowsysPropertyGraphStatus,
  selectKnowsysSelectedNoteId,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

const client = createRigpaClient({ baseUrl: "" });

// Light-mode fallbacks; the live values come from the theme tokens
// (--graph-link / --graph-link-broken) via readThemeColor so both graphs
// stay legible on the dark canvas.
const BROKEN_COLOR = "#b00020";
const LINK_COLOR = "#2d6a4f";

type GraphSource = "backlinks" | "property";

export default function BacklinkGraph() {
  const [noteIdInput, setNoteIdInput] = useState("");
  const [source, setSource] = useState<GraphSource>("backlinks");

  // Subscribe to the theme so the canvas re-renders (and re-reads its
  // JS-driven colors) whenever the user flips light/dark.
  useThemeStore(selectTheme);
  // Demo is a dev-only affordance: even if the persisted flag is true, keep it
  // inert in prod builds (where the toggle is hidden and can't be turned off).
  const demo = useGraphDimensionStore(selectGraphDemo) && import.meta.env.DEV;
  const graphBg = readThemeColor("--graph-bg", "#ffffff");
  const graphNode = readThemeColor("--graph-node", "#333333");
  const linkColor = readThemeColor("--graph-link", LINK_COLOR);
  const brokenColor = readThemeColor("--graph-link-broken", BROKEN_COLOR);

  const selectedNoteId = useKnowsysStore(selectKnowsysSelectedNoteId);
  const status = useKnowsysStore(selectKnowsysBacklinksStatus);
  const backlinks = useKnowsysStore(selectKnowsysBacklinks);
  const error = useKnowsysStore(selectKnowsysBacklinksError);
  const focusNoteId = useKnowsysStore(selectKnowsysBacklinksNoteId);

  const pgStatus = useKnowsysStore(selectKnowsysPropertyGraphStatus);
  const pgNodes = useKnowsysStore(selectKnowsysPropertyGraphNodes);
  const pgEdges = useKnowsysStore(selectKnowsysPropertyGraphEdges);
  const pgError = useKnowsysStore(selectKnowsysPropertyGraphError);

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

  async function loadPropertyGraph() {
    store.getState().setPropertyGraphLoading();
    const { data, error: apiError } = await client.GET(
      "/api/v1/knowsys/graph/property",
    );

    if (apiError !== undefined || data === undefined) {
      store
        .getState()
        .setPropertyGraphError("Property graph request failed.");
      return;
    }
    store.getState().setPropertyGraphSuccess(data.nodes, data.edges);
  }

  // Auto-load backlinks when the search view records a fresh selection.
  useEffect(() => {
    if (source === "backlinks" && selectedNoteId !== null) {
      setNoteIdInput(selectedNoteId);
      void loadBacklinks(selectedNoteId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedNoteId]);

  // Auto-load the whole property graph on entering property mode.
  useEffect(() => {
    if (source === "property") {
      void loadPropertyGraph();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source]);

  const backlinkGraphData = useMemo(() => {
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

  const propertyGraphData = useMemo(() => {
    const nodes = pgNodes.map((n) => ({ id: n.id, label: n.id }));
    const links = pgEdges.map((e) => ({
      source: e.src,
      target: e.dst,
      label: e.anchor_text ?? "",
      broken: false,
    }));
    return { nodes, links };
  }, [pgNodes, pgEdges]);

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
          Graph
        </h2>
      </header>

      <div
        role="radiogroup"
        aria-label="Graph source"
        style={{
          display: "flex",
          gap: "var(--space-2)",
          marginTop: "var(--space-3)",
        }}
      >
        <label style={{ display: "flex", gap: "var(--space-1)" }}>
          <input
            type="radio"
            name="knowsys-graph-source"
            value="backlinks"
            checked={source === "backlinks"}
            onChange={() => setSource("backlinks")}
          />
          Backlinks
        </label>
        <label style={{ display: "flex", gap: "var(--space-1)" }}>
          <input
            type="radio"
            name="knowsys-graph-source"
            value="property"
            checked={source === "property"}
            onChange={() => setSource("property")}
          />
          Property graph
        </label>
        <GraphDimensionToggle />
      </div>

      {source === "backlinks" && (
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
      )}

      {source === "backlinks" && (
        <div style={{ marginTop: "var(--space-3)" }}>
          {!demo && status === "loading" && (
            <p style={{ color: "var(--color-muted)" }}>Loading backlinks...</p>
          )}

          {!demo && status === "error" && (
            <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
              {error}
            </p>
          )}

          {!demo && status === "success" && backlinks.length === 0 && (
            <p style={{ color: "var(--color-muted)" }}>No backlinks</p>
          )}

          {(demo || (status === "success" && backlinks.length > 0)) && (
            <div
              data-testid="knowsys-backlink-graph"
              style={{
                height: 400,
                border: "1px solid var(--color-border)",
                borderRadius: 4,
              }}
            >
              <DimensionalForceGraph
                graphData={demo ? DEMO_GRAPH : backlinkGraphData}
                width={600}
                height={400}
                backgroundColor={graphBg}
                nodeColor={() => graphNode}
                linkColor={(link) =>
                  (link as { broken?: boolean }).broken
                    ? brokenColor
                    : linkColor
                }
                linkLabel={(link) => (link as { label?: string }).label ?? ""}
              />
            </div>
          )}
        </div>
      )}

      {source === "property" && (
        <div style={{ marginTop: "var(--space-3)" }}>
          {!demo && pgStatus === "loading" && (
            <p style={{ color: "var(--color-muted)" }}>
              Loading property graph...
            </p>
          )}

          {!demo && pgStatus === "error" && (
            <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
              {pgError}
            </p>
          )}

          {!demo && pgStatus === "success" && pgNodes.length === 0 && (
            <p style={{ color: "var(--color-muted)" }}>
              No property-graph edges yet — ingest cross-linked notes
            </p>
          )}

          {(demo || (pgStatus === "success" && pgNodes.length > 0)) && (
            <div
              data-testid="knowsys-property-graph"
              style={{
                height: 400,
                border: "1px solid var(--color-border)",
                borderRadius: 4,
              }}
            >
              <DimensionalForceGraph
                graphData={demo ? DEMO_GRAPH : propertyGraphData}
                width={600}
                height={400}
                backgroundColor={graphBg}
                nodeColor={() => graphNode}
                linkColor={() => linkColor}
                linkLabel={(link) => (link as { label?: string }).label ?? ""}
              />
            </div>
          )}
        </div>
      )}
    </section>
  );
}
