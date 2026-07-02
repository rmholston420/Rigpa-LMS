/**
 * Shell · Demo graph dataset — Slice UI-3 (dev/verification affordance).
 *
 * A deterministic, dense graph in the shared shape every
 * `DimensionalForceGraph` call site consumes. Live data is usually only 2–3
 * nodes, which looks flat in 3D and never appears at all for the Gnosis
 * argument graph until a research run completes — so there's nothing to
 * rotate/zoom when verifying the 3D renderer. Toggling "Demo data" on feeds
 * this graph into any view instead, purely at view time (no store/SDK
 * mutation).
 *
 * The dataset intentionally exercises BOTH colour schemes:
 *   - `relation` ("supports"/"contradicts"/"refines") drives the Gnosis
 *     ArgumentGraph edge colours + legend.
 *   - `broken` drives the Knowsys BacklinkGraph broken-link colour.
 */

export interface DemoNode {
  id: string;
  label: string;
}

export interface DemoLink {
  source: string;
  target: string;
  label?: string;
  relation?: "supports" | "contradicts" | "refines";
  broken?: boolean;
}

export interface DemoGraph {
  nodes: DemoNode[];
  links: DemoLink[];
}

const NODE_COUNT = 20;
const RELATIONS = ["supports", "contradicts", "refines"] as const;

function buildDemoGraph(): DemoGraph {
  const nodes: DemoNode[] = Array.from({ length: NODE_COUNT }, (_, i) => ({
    id: `demo-${i}`,
    label: `Demo ${i}`,
  }));

  // Deterministic edge list: a spanning backbone (keeps the graph connected)
  // plus fixed cross-links so it fills a 3D volume rather than a flat ring.
  const edges: Array<[number, number]> = [];

  // Backbone: each node links to the next (1→2→…→19).
  for (let i = 1; i < NODE_COUNT; i++) edges.push([i, i - 1]);

  // Cross-links: deterministic hub + skip connections for density/spread.
  const crossOffsets = [2, 3, 5, 7];
  for (let i = 0; i < NODE_COUNT; i++) {
    for (const off of crossOffsets) {
      const j = (i + off) % NODE_COUNT;
      if (j !== i && (i * off + j) % 3 === 0) edges.push([i, j]);
    }
  }

  const links: DemoLink[] = edges.map(([s, t], idx) => ({
    source: `demo-${s}`,
    target: `demo-${t}`,
    relation: RELATIONS[idx % RELATIONS.length],
    // Every 6th edge is "broken" so the Knowsys broken-link colour appears.
    broken: idx % 6 === 0,
    label: `edge ${s}→${t}`,
  }));

  return { nodes, links };
}

/** The frozen demo graph (deterministic — computed once at module load). */
export const DEMO_GRAPH: DemoGraph = buildDemoGraph();
