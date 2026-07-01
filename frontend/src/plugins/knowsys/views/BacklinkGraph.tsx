/**
 * Knowsys · Backlink graph view (skeleton, Slice 2.8).
 *
 * Imports react-force-graph-2d to prove chunk isolation + tree-shaking.
 * Real backlink extraction and interaction (pan/zoom, focus node,
 * cluster) land in a follow-up polish PR.
 */
import { Share2 } from "lucide-react";
import ForceGraph2D from "react-force-graph-2d";
import { createRigpaClient } from "@sdk";

const client = createRigpaClient({ baseUrl: "" });

const EMPTY_GRAPH = { nodes: [], links: [] };

export default function BacklinkGraph() {
  void client;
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
      <p style={{ color: "var(--color-muted)" }}>
        Backlink extraction lands in a follow-up polish PR.
      </p>
      <div
        style={{
          height: 400,
          border: "1px solid var(--color-border)",
          borderRadius: 4,
          marginTop: "var(--space-3)",
        }}
      >
        <ForceGraph2D graphData={EMPTY_GRAPH} width={600} height={400} />
      </div>
    </section>
  );
}
