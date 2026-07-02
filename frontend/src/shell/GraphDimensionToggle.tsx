/**
 * Shell · Graph controls cluster (2D/3D + Demo data) — Slice UI-3.
 *
 * A small controls group driving the shared `graphDimensionStore`. Because the
 * store is app-wide, one control changes every force-graph view at once; the
 * cluster is placed in both the Knowsys BacklinkGraph and Gnosis ArgumentGraph
 * so the settings are reachable wherever a graph is shown. Matches the inline
 * radiogroup style of BacklinkGraph's existing "Graph source" control.
 *
 * The "Demo data" checkbox is a dev/verification affordance (default off):
 * when on, views render a dense demo dataset so 3D rotate/zoom can be checked
 * without waiting on sparse live data.
 */
import {
  selectGraphDemo,
  selectGraphDimension,
  useGraphDimensionStore,
  type GraphDimension,
} from "@/shell/graphDimensionStore";

const OPTIONS: GraphDimension[] = ["2d", "3d"];
const LABEL: Record<GraphDimension, string> = { "2d": "2D", "3d": "3D" };

export default function GraphDimensionToggle() {
  const dimension = useGraphDimensionStore(selectGraphDimension);
  const setDimension = useGraphDimensionStore((s) => s.setDimension);
  const demo = useGraphDimensionStore(selectGraphDemo);
  const setDemo = useGraphDimensionStore((s) => s.setDemo);

  return (
    <div style={{ display: "flex", alignItems: "center", gap: "var(--space-4)" }}>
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

      {/* Dev-only verification affordance — never rendered in prod builds. */}
      {import.meta.env.DEV && (
        <label
          data-testid="graph-demo-toggle"
          style={{ display: "flex", gap: "var(--space-1)" }}
        >
          <input
            type="checkbox"
            aria-label="Show demo graph data"
            checked={demo}
            onChange={(e) => setDemo(e.target.checked)}
          />
          Demo data
        </label>
      )}
    </div>
  );
}
