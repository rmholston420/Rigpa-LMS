/**
 * Gnosis · Research view.
 *
 * Drives the poll-based deep-research workflow through the generated SDK —
 * no hand-rolled fetch (ADR-010). The submit handler POSTs the question +
 * depth via the gnosis store's `startResearch`; a setInterval loop then
 * polls GET /gnosis/research/{job_id} (`pollJob`) roughly every 1.7s until
 * the job reaches a terminal state. The interval is cleared on the terminal
 * transition and on unmount. WebSocket streaming is deferred.
 *
 * Status-driven body: pending/running shows the ordered completed-stage
 * list plus a running affordance; completed renders `result_json`
 * defensively (structured executive summary / sections / claims / sources
 * when recognizable, else a pretty-printed JSON panel), followed by the
 * Layer-3 argument graph; failed shows the `error_message`.
 */
import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Telescope } from "lucide-react";
import { ResearchStatus } from "@sdk";
import {
  isTerminalStatus,
  selectGnosisActiveJobId,
  selectGnosisErrorMessage,
  selectGnosisGraph,
  selectGnosisIsPolling,
  selectGnosisIsSubmitting,
  selectGnosisJobStatus,
  selectGnosisResult,
  selectGnosisStagesCompleted,
  useGnosisStore,
  type ClaimGraph,
  type GnosisState,
  type ResearchResult,
} from "@/plugins/gnosis/store";
import ArgumentGraph from "@/plugins/gnosis/views/ArgumentGraph";

const POLL_INTERVAL_MS = 1700;
const MIN_DEPTH = 1;
const MAX_DEPTH = 5;
const DEFAULT_DEPTH = 3;

const STATUS_COLOR: Record<string, string> = {
  pending: "var(--color-muted)",
  running: "var(--gnosis-accent, var(--color-accent))",
  completed: "var(--color-success, #2d6a4f)",
  failed: "var(--color-danger, #b00020)",
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span
      data-testid="gnosis-status-badge"
      style={{
        display: "inline-block",
        padding: "2px var(--space-2)",
        borderRadius: 999,
        fontSize: "0.75rem",
        fontWeight: 600,
        textTransform: "uppercase",
        letterSpacing: "0.04em",
        color: "#fff",
        background: STATUS_COLOR[status] ?? "var(--color-muted)",
      }}
    >
      {status}
    </span>
  );
}

interface ReportSection {
  heading: string;
  prose: string;
}

interface ReportClaim {
  text: string;
  citation_index?: number;
}

interface ReportSource {
  source?: string;
  url?: string;
  title?: string;
  snippet?: string;
}

function asString(v: unknown): string | null {
  return typeof v === "string" && v.length > 0 ? v : null;
}

function asSections(v: unknown): ReportSection[] {
  if (!Array.isArray(v)) return [];
  return v.flatMap((s) => {
    if (s === null || typeof s !== "object") return [];
    const { heading, prose } = s as { heading?: unknown; prose?: unknown };
    if (typeof heading !== "string") return [];
    return [{ heading, prose: typeof prose === "string" ? prose : "" }];
  });
}

function asClaims(v: unknown): ReportClaim[] {
  if (!Array.isArray(v)) return [];
  return v.flatMap((c) => {
    if (c === null || typeof c !== "object") return [];
    const { text, citation_index } = c as {
      text?: unknown;
      citation_index?: unknown;
    };
    if (typeof text !== "string") return [];
    return [
      {
        text,
        citation_index:
          typeof citation_index === "number" ? citation_index : undefined,
      },
    ];
  });
}

function asSources(v: unknown): ReportSource[] {
  if (!Array.isArray(v)) return [];
  return v.flatMap((s) => {
    if (s === null || typeof s !== "object") return [];
    const { source, url, title, snippet } = s as Record<string, unknown>;
    return [
      {
        source: typeof source === "string" ? source : undefined,
        url: typeof url === "string" ? url : undefined,
        title: typeof title === "string" ? title : undefined,
        snippet: typeof snippet === "string" ? snippet : undefined,
      },
    ];
  });
}

function CompletedResult({
  result,
  graph,
}: {
  result: ResearchResult | null;
  graph: ClaimGraph | null;
}) {
  if (result === null) {
    return (
      <p style={{ color: "var(--color-muted)" }}>
        Research completed with no result payload.
      </p>
    );
  }

  const title = asString(result.title);
  const executiveSummary =
    asString(result.executive_summary) ?? asString(result.synthesis);
  const sections = asSections(result.sections);
  const claims = asClaims(result.claims);
  const sources = asSources(result.sources);
  const hasStructured =
    title !== null ||
    executiveSummary !== null ||
    sections.length > 0 ||
    claims.length > 0 ||
    sources.length > 0;

  if (!hasStructured) {
    return (
      <>
        <pre
          data-testid="gnosis-result-json"
          style={{
            margin: 0,
            padding: "var(--space-3)",
            borderRadius: 6,
            border: "1px solid var(--color-border)",
            background: "var(--color-bg)",
            overflowX: "auto",
            fontSize: "0.85rem",
          }}
        >
          {JSON.stringify(result, null, 2)}
        </pre>
        <ArgumentGraph graph={graph} />
      </>
    );
  }

  return (
    <div data-testid="gnosis-result-structured">
      {title !== null && (
        <h3 style={{ margin: "0 0 var(--space-2)" }}>{title}</h3>
      )}
      {executiveSummary !== null && (
        <section style={{ marginBottom: "var(--space-3)" }}>
          <h3 style={{ margin: "0 0 var(--space-1)" }}>Summary</h3>
          <p style={{ margin: 0 }}>{executiveSummary}</p>
        </section>
      )}
      {sections.length > 0 && (
        <section style={{ marginBottom: "var(--space-3)" }}>
          <h3 style={{ margin: "0 0 var(--space-1)" }}>Findings</h3>
          {sections.map((s, i) => (
            <div key={`${s.heading}-${i}`} style={{ marginBottom: "var(--space-2)" }}>
              <h4 style={{ margin: "0 0 var(--space-1)" }}>{s.heading}</h4>
              <p style={{ margin: 0 }}>{s.prose}</p>
            </div>
          ))}
        </section>
      )}
      {claims.length > 0 && (
        <section style={{ marginBottom: "var(--space-3)" }}>
          <h3 style={{ margin: "0 0 var(--space-1)" }}>Claims</h3>
          <ul style={{ margin: 0, paddingLeft: "var(--space-6)" }}>
            {claims.map((c, i) => (
              <li key={i}>{c.text}</li>
            ))}
          </ul>
        </section>
      )}
      {sources.length > 0 && (
        <section>
          <h3 style={{ margin: "0 0 var(--space-1)" }}>Sources</h3>
          <ul style={{ margin: 0, paddingLeft: "var(--space-6)" }}>
            {sources.map((src, i) => (
              <li key={i}>
                {src.url ? (
                  <a href={src.url} target="_blank" rel="noreferrer">
                    {src.title ?? src.url}
                  </a>
                ) : (
                  src.title ?? src.snippet ?? src.source ?? "Untitled source"
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      <ArgumentGraph graph={graph} />
    </div>
  );
}

export default function ResearchView() {
  const [question, setQuestion] = useState("");
  const [depth, setDepth] = useState(DEFAULT_DEPTH);

  const activeJobId = useGnosisStore(selectGnosisActiveJobId);
  const jobStatus = useGnosisStore(selectGnosisJobStatus);
  const stagesCompleted = useGnosisStore(selectGnosisStagesCompleted);
  const result = useGnosisStore(selectGnosisResult);
  // ``selectGnosisGraph`` derives a fresh object each call, so it can't be a
  // live zustand selector (reference inequality → render loop). Memoise on
  // the raw result instead.
  const graph = useMemo(
    () => selectGnosisGraph({ result } as GnosisState),
    [result],
  );
  const errorMessage = useGnosisStore(selectGnosisErrorMessage);
  const isSubmitting = useGnosisStore(selectGnosisIsSubmitting);
  const isPolling = useGnosisStore(selectGnosisIsPolling);
  const store = useGnosisStore;

  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Poll loop: runs while a job is active and non-terminal. Clears on the
  // terminal transition and on unmount (ADR-010 poll-based transport).
  useEffect(() => {
    function clear() {
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    }

    if (!isPolling || activeJobId === null) {
      clear();
      return clear;
    }

    intervalRef.current = setInterval(() => {
      void store.getState().pollJob(activeJobId);
    }, POLL_INTERVAL_MS);

    return clear;
  }, [isPolling, activeJobId, store]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (trimmed === "" || isSubmitting || isPolling) return;
    await store.getState().startResearch(trimmed, depth);
  }

  function handleReset() {
    store.getState().reset();
    setQuestion("");
    setDepth(DEFAULT_DEPTH);
  }

  const busy = isSubmitting || isPolling;
  const inProgress =
    jobStatus === ResearchStatus.pending ||
    jobStatus === ResearchStatus.running;
  const terminal = isTerminalStatus(jobStatus);

  return (
    <section aria-labelledby="gnosis-research-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <Telescope
          aria-hidden
          size={20}
          color="var(--gnosis-accent, var(--color-accent))"
        />
        <h2 id="gnosis-research-heading" style={{ margin: 0 }}>
          Research
        </h2>
        {jobStatus !== null && <StatusBadge status={jobStatus} />}
      </header>

      <form
        onSubmit={handleSubmit}
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "var(--space-2)",
          marginTop: "var(--space-3)",
        }}
      >
        <textarea
          aria-label="Research question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a research question"
          rows={3}
          style={{
            padding: "var(--space-2)",
            borderRadius: 6,
            border: "1px solid var(--color-border)",
            resize: "vertical",
            fontFamily: "inherit",
          }}
        />
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "var(--space-2)",
          }}
        >
          <label
            htmlFor="gnosis-depth"
            style={{ color: "var(--color-muted)" }}
          >
            Depth
          </label>
          <input
            id="gnosis-depth"
            aria-label="Research depth"
            type="number"
            min={MIN_DEPTH}
            max={MAX_DEPTH}
            value={depth}
            onChange={(e) => {
              const next = Number(e.target.value);
              if (!Number.isNaN(next)) {
                setDepth(Math.min(MAX_DEPTH, Math.max(MIN_DEPTH, next)));
              }
            }}
            style={{
              width: 72,
              padding: "var(--space-2)",
              borderRadius: 6,
              border: "1px solid var(--color-border)",
            }}
          />
          <button
            type="submit"
            disabled={busy}
            style={{
              padding: "var(--space-2) var(--space-4)",
              borderRadius: 6,
              border: "1px solid var(--gnosis-accent, var(--color-accent))",
              background: busy
                ? "var(--color-muted)"
                : "var(--gnosis-accent, var(--color-accent))",
              color: "#fff",
              cursor: busy ? "not-allowed" : "pointer",
            }}
          >
            {busy ? "Researching..." : "Submit"}
          </button>
          {jobStatus !== null && (
            <button
              type="button"
              onClick={handleReset}
              style={{
                padding: "var(--space-2) var(--space-4)",
                borderRadius: 6,
                border: "1px solid var(--color-border)",
                background: "transparent",
                color: "inherit",
                cursor: "pointer",
              }}
            >
              New research
            </button>
          )}
        </div>
      </form>

      <div style={{ marginTop: "var(--space-4)" }}>
        {inProgress && (
          <div data-testid="gnosis-progress">
            <ol
              style={{
                margin: 0,
                paddingLeft: "var(--space-6)",
                color: "var(--color-fg)",
              }}
            >
              {stagesCompleted.map((stage, i) => (
                <li key={`${stage}-${i}`} data-testid="gnosis-stage">
                  {stage}
                </li>
              ))}
            </ol>
            <p
              data-testid="gnosis-running"
              style={{
                display: "flex",
                alignItems: "center",
                gap: "var(--space-2)",
                marginTop: "var(--space-2)",
                color: "var(--color-muted)",
              }}
            >
              <span
                aria-hidden
                style={{
                  display: "inline-block",
                  width: 12,
                  height: 12,
                  borderRadius: "50%",
                  border: "2px solid var(--color-border)",
                  borderTopColor:
                    "var(--gnosis-accent, var(--color-accent))",
                  animation: "gnosis-spin 0.8s linear infinite",
                }}
              />
              {stagesCompleted.length === 0
                ? "Starting research..."
                : "Working on the next stage..."}
            </p>
          </div>
        )}

        {terminal && jobStatus === ResearchStatus.completed && (
          <div data-testid="gnosis-completed">
            <CompletedResult result={result} graph={graph} />
          </div>
        )}

        {terminal && jobStatus === ResearchStatus.failed && (
          <div
            role="alert"
            data-testid="gnosis-error"
            style={{
              padding: "var(--space-3)",
              borderRadius: 6,
              border: "1px solid var(--color-danger, #b00020)",
              background: "var(--color-danger-surface, rgba(176, 0, 32, 0.06))",
              color: "var(--color-danger, #b00020)",
            }}
          >
            {errorMessage ?? "Research failed."}
          </div>
        )}
      </div>

      <style>{`@keyframes gnosis-spin { to { transform: rotate(360deg); } }`}</style>
    </section>
  );
}
