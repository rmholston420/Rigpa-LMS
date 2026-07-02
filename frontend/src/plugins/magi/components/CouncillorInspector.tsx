/**
 * CouncillorInspector — side panel showing the aggregate resolution
 * (Slice 5.11, Option A).
 *
 * Collapsed by default; expands on click. Renders the done-frame aggregate:
 * strategy_used, dissent_summary, and evidence_refs as citation links.
 *
 * Per-councillor breakdown is intentionally NOT fabricated — a dedicated
 * read endpoint lands in a later slice, so we show a clear placeholder
 * where that detail will go. House rule: no emojis, no markdown italics.
 */
import {
  selectMagiInspectorOpen,
  selectMagiLastResolution,
  useMagiStore,
} from "../store";

export default function CouncillorInspector() {
  const open = useMagiStore(selectMagiInspectorOpen);
  const toggle = useMagiStore((s) => s.toggleInspector);
  const resolution = useMagiStore(selectMagiLastResolution);

  return (
    <aside
      aria-label="Councillor inspector"
      style={{
        borderLeft: "1px solid var(--color-border)",
        padding: "var(--space-3)",
        minWidth: open ? 260 : undefined,
      }}
    >
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls="magi-inspector-body"
        style={{
          background: "transparent",
          border: "1px solid var(--color-border)",
          borderRadius: 6,
          padding: "var(--space-1) var(--space-2)",
          cursor: "pointer",
          color: "var(--color-fg)",
        }}
      >
        {open ? "Hide council detail" : "Show council detail"}
      </button>

      {open && (
        <div id="magi-inspector-body" style={{ marginTop: "var(--space-3)" }}>
          {resolution === null ? (
            <p style={{ color: "var(--color-muted)" }}>
              No resolution yet. Send a message to convene the council.
            </p>
          ) : (
            <dl style={{ margin: 0 }}>
              <dt style={{ fontWeight: 600 }}>Strategy used</dt>
              <dd
                data-testid="inspector-strategy"
                style={{ margin: "0 0 var(--space-2) 0" }}
              >
                {resolution.strategy_used}
              </dd>

              <dt style={{ fontWeight: 600 }}>Dissent summary</dt>
              <dd
                data-testid="inspector-dissent"
                style={{ margin: "0 0 var(--space-2) 0" }}
              >
                {resolution.dissent_summary ?? "No dissent recorded."}
              </dd>

              <dt style={{ fontWeight: 600 }}>Evidence</dt>
              <dd style={{ margin: "0 0 var(--space-2) 0" }}>
                {resolution.evidence_refs.length === 0 ? (
                  <span style={{ color: "var(--color-muted)" }}>
                    No evidence cited.
                  </span>
                ) : (
                  <ul
                    style={{
                      listStyle: "none",
                      padding: 0,
                      margin: 0,
                      display: "flex",
                      flexDirection: "column",
                      gap: "var(--space-1)",
                    }}
                  >
                    {resolution.evidence_refs.map((ref, i) => (
                      <li key={`${ref}-${i}`}>
                        <a
                          href={ref}
                          className="magi-citation"
                          data-testid="inspector-citation"
                          rel="noreferrer"
                          target="_blank"
                        >
                          {ref}
                        </a>
                      </li>
                    ))}
                  </ul>
                )}
              </dd>

              <dt style={{ fontWeight: 600 }}>Per-councillor detail</dt>
              <dd style={{ margin: 0, color: "var(--color-muted)" }}>
                Per-councillor detail not yet available.
              </dd>
            </dl>
          )}
        </div>
      )}
    </aside>
  );
}
