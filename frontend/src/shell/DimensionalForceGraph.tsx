/**
 * Shell · Dimensional force-graph wrapper — Slice UI-3.
 *
 * Renders a force-graph in either 2D or 3D depending on the shared
 * `graphDimensionStore`. Both `react-force-graph-2d` and `react-force-graph-3d`
 * ship the same author's near-identical prop API, so the shared subset of
 * props below spreads unchanged onto whichever renderer is active.
 *
 * Consolidating the ~15-prop invocation here keeps the three call sites
 * (Knowsys BacklinkGraph ×2, Gnosis ArgumentGraph ×1) in lockstep and gives a
 * single place to swap renderers.
 */
import ForceGraph2D from "react-force-graph-2d";
import ForceGraph3D from "react-force-graph-3d";
import {
  selectGraphDimension,
  useGraphDimensionStore,
} from "@/shell/graphDimensionStore";

/** The subset of props shared identically by both force-graph libraries. */
export interface DimensionalForceGraphProps {
  graphData: { nodes: unknown[]; links: unknown[] };
  width?: number;
  height?: number;
  backgroundColor?: string;
  nodeColor?: (node: unknown) => string;
  linkColor?: (link: unknown) => string;
  linkLabel?: (link: unknown) => string;
  nodeLabel?: (node: unknown) => string;
  linkDirectionalArrowLength?: number;
  linkDirectionalArrowRelPos?: number;
  linkDirectionalParticles?: number;
}

export default function DimensionalForceGraph(
  props: DimensionalForceGraphProps,
) {
  const dimension = useGraphDimensionStore(selectGraphDimension);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const Graph = (dimension === "3d" ? ForceGraph3D : ForceGraph2D) as any;
  return <Graph {...props} />;
}
