/**
 * Shell · Graph dimension toggle (2D/3D) — Slice UI-3.
 *
 * A small radiogroup driving the shared `graphDimensionStore`. Because the
 * store is app-wide, one toggle changes every force-graph view at once; the
 * control is placed in both the Knowsys BacklinkGraph and Gnosis ArgumentGraph
 * so the setting is reachable wherever a graph is shown. Matches the inline
 * radiogroup style of BacklinkGraph's existing "Graph source" control.
 */
import {
  selectGraphDimension,
  useGraphDimensionStore,
  type GraphDimension,
} from "@/shell/graphDimensionStore";

const OPTIONS: GraphDimension[] = ["2d", "3d"];
const LABEL: Record<GraphDimension, string> = { "2d": "2D", "3d": "3D" };

export default function GraphDimensionToggle() {
  const dimension = useGraphDimensionStore(selectGraphDimension);
  const setDimension = useGraphDimensionStore((s) => s.setDimension);

  return (
    <div
      role="radiogroup"
      aria-label="Graph dimension"
      data-testid="graph-dimension-toggle"
      style={{ display: "flex", gap: "var(--space-2)" }}
    >
      {OPTIONS.map((opt) => (
        <label key={opt} style={{ display: "flex", gap: "var(--space-1)" }}>
          <input
            type="radio"
            name="graph-dimension"
            value={opt}
            checked={dimension === opt}
            onChange={() => setDimension(opt)}
          />
          {LABEL[opt]}
        </label>
      ))}
    </div>
  );
}
