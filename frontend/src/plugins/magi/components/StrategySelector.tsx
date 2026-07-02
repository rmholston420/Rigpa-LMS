/**
 * StrategySelector — resolution-strategy dropdown (Slice 5.11).
 *
 * Offers the real backend `ResolutionStrategy` values. Selection persists
 * to localStorage (handled in the store) and updates the magi slice.
 */
import {
  selectMagiSelectedStrategy,
  useMagiStore,
} from "../store";
import { RESOLUTION_STRATEGIES, type ResolutionStrategy } from "../types";

export default function StrategySelector() {
  const strategy = useMagiStore(selectMagiSelectedStrategy);
  const setStrategy = useMagiStore((s) => s.setSelectedStrategy);

  return (
    <label
      style={{
        display: "flex",
        alignItems: "center",
        gap: "var(--space-2)",
        fontSize: 14,
      }}
    >
      <span>Strategy</span>
      <select
        aria-label="Resolution strategy"
        value={strategy}
        onChange={(e) =>
          setStrategy(e.target.value as ResolutionStrategy)
        }
        style={{
          padding: "var(--space-1) var(--space-2)",
          borderRadius: 6,
          border: "1px solid var(--color-border)",
        }}
      >
        {RESOLUTION_STRATEGIES.map((s) => (
          <option key={s} value={s}>
            {s}
          </option>
        ))}
      </select>
    </label>
  );
}
