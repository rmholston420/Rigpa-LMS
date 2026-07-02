/**
 * Gnosis · Argument graph (Layer 3, Slice C.3).
 *
 * Renders the claim→claim argument graph carried in
 * ``result_json.graph`` via the same ``react-force-graph-2d`` library the
 * Knowsys BacklinkGraph uses. Nodes are the finalised claims; directed
 * links are the ARGUE-stage relationships, coloured by relation:
 *
 *   supports    → green
 *   contradicts → red
 *   refines     → amber
 *
 * When the graph is absent, or present with zero edges (ARGUE skipped or
 * degraded), an explicit empty state is shown instead of a bare canvas.
 */
import { useMemo } from "react";
import { readThemeColor, selectTheme, useThemeStore } from "@/shell/themeStore";
import DimensionalForceGraph from "@/shell/DimensionalForceGraph";
import GraphDimensionToggle from "@/shell/GraphDimensionToggle";
import {
  selectGraphDemo,
  useGraphDimensionStore,
} from "@/shell/graphDimensionStore";
import { DEMO_GRAPH } from "@/shell/demoGraph";
import type { ClaimGraph, ClaimRelation } from "@/plugins/gnosis/store";

// Light-mode fallbacks; live values come from the theme tokens
// (--relation-*) via readThemeColor so the edges stay legible on both the
// light and dark force-graph canvas.
const RELATION_FALLBACK: Record<ClaimRelation, string> = {
  supports: "#2d6a4f",
  contradicts: "#b00020",
  refines: "#b8860b",
};

const RELATION_VAR: Record<ClaimRelation, string> = {
  supports: "--relation-supports",
  contradicts: "--relation-contradicts",
  refines: "--relation-refines",
};

function relationColor(rel: ClaimRelation): string {
  return readThemeColor(RELATION_VAR[rel], RELATION_FALLBACK[rel]);
}

const RELATION_LABEL: Record<ClaimRelation, string> = {
  supports: "Supports",
  contradicts: "Contradicts",
  refines: "Refines",
};

const EMPTY_MESSAGE = "No claim relationships extracted for this run";

function Legend() {
  return (
    <ul
      data-testid="gnosis-graph-legend"
      style={{
        display: "flex",
        gap: "var(--space-4)",
        listStyle: "none",
        margin: "0 0 var(--space-2)",
        padding: 0,
        flexWrap: "wrap",
      }}
    >
      {(Object.keys(RELATION_LABEL) as ClaimRelation[]).map((rel) => (
        <li
          key={rel}
          style={{ display: "flex", alignItems: "center", gap: "var(--space-1)" }}
        >
          <span
            aria-hidden
            style={{
              display: "inline-block",
              width: 16,
              height: 3,
              background: relationColor(rel),
            }}
          />
          {RELATION_LABEL[rel]}
        </li>
      ))}
    </ul>
  );
}

export default function ArgumentGraph({ graph }: { graph: ClaimGraph | null }) {
  // Re-render (and re-read the JS-driven canvas colors) on a theme flip.
  useThemeStore(selectTheme);
  // Demo is a dev-only affordance: even if the persisted flag is true, keep it
  // inert in prod builds (where the toggle is hidden and can't be turned off).
  const demo = useGraphDimensionStore(selectGraphDemo) && import.meta.env.DEV;
  const graphBg = readThemeColor("--graph-bg", "#ffffff");
  const graphNode = readThemeColor("--graph-node", "#333333");

  const liveGraphData = useMemo(() => {
    if (graph === null) return { nodes: [], links: [] };
    return {
      nodes: graph.nodes.map((n) => ({ id: n.id, label: n.text || n.id })),
      links: graph.edges.map((e) => ({
        source: e.source,
        target: e.target,
        relation: e.relation,
        label: e.rationale ?? RELATION_LABEL[e.relation],
      })),
    };
  }, [graph]);

  const graphData = demo ? DEMO_GRAPH : liveGraphData;
  const showCanvas = demo || (graph !== null && graph.edges.length > 0);

  return (
    <section data-testid="gnosis-argument-graph" style={{ marginTop: "var(--space-4)" }}>
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "var(--space-2)",
          margin: "0 0 var(--space-2)",
        }}
      >
        <h3 style={{ margin: 0 }}>Argument graph</h3>
        <GraphDimensionToggle />
      </header>

      {!showCanvas && (
        <p data-testid="gnosis-graph-empty" style={{ color: "var(--color-muted)" }}>
          {EMPTY_MESSAGE}
        </p>
      )}

      {showCanvas && (
        <>
          <Legend />
          <div
            data-testid="gnosis-graph-canvas"
            style={{
              height: 400,
              border: "1px solid var(--color-border)",
              borderRadius: 4,
            }}
          >
            <DimensionalForceGraph
              graphData={graphData}
              width={600}
              height={400}
              backgroundColor={graphBg}
              nodeColor={() => graphNode}
              linkColor={(link) =>
                relationColor(
                  (link as { relation?: ClaimRelation }).relation ?? "supports",
                )
              }
              linkLabel={(link) => (link as { label?: string }).label ?? ""}
              linkDirectionalArrowLength={6}
              linkDirectionalArrowRelPos={1}
              linkDirectionalParticles={2}
              nodeLabel={(node) => (node as { label?: string }).label ?? ""}
            />
          </div>
        </>
      )}
    </section>
  );
}
