/**
 * Knowsys · Search view.
 *
 * Drives the live three-vector retrieval endpoint
 * (POST /api/v1/knowsys/search) through the generated SDK — no
 * hand-rolled fetch (ADR-010). Renders ranked hits (title, score,
 * snippet) plus the reported retrieval duration, with explicit loading /
 * empty / error states. Whitespace-only queries short-circuit to an empty
 * result set to mirror the backend contract without a needless round-trip.
 * Clicking a hit records `selectedNoteId` in the knowsys store, which the
 * backlink graph consumes.
 */
import { useState, type FormEvent } from "react";
import { Search } from "lucide-react";
import { createRigpaClient } from "@sdk";
import {
  selectKnowsysRetrievalDurationMs,
  selectKnowsysSearchError,
  selectKnowsysSearchResults,
  selectKnowsysSearchStatus,
  selectKnowsysSelectedNoteId,
  useKnowsysStore,
} from "@/plugins/knowsys/store";

const client = createRigpaClient({ baseUrl: "" });

const MIN_TOP_K = 1;
const MAX_TOP_K = 100;

export default function SearchView() {
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(10);

  const status = useKnowsysStore(selectKnowsysSearchStatus);
  const results = useKnowsysStore(selectKnowsysSearchResults);
  const error = useKnowsysStore(selectKnowsysSearchError);
  const durationMs = useKnowsysStore(selectKnowsysRetrievalDurationMs);
  const selectedNoteId = useKnowsysStore(selectKnowsysSelectedNoteId);
  const store = useKnowsysStore;

  async function handleSearch(e: FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    const s = store.getState();

    // Backend contract: whitespace-only queries return no results. Skip
    // the round-trip and surface the same empty success state.
    if (trimmed === "") {
      s.setSearchSuccess([], 0);
      return;
    }

    s.setSearchLoading();
    const { data, error: apiError } = await client.POST(
      "/api/v1/knowsys/search",
      { body: { query: trimmed, top_k: topK } },
    );

    if (apiError !== undefined || data === undefined) {
      store.getState().setSearchError("Search request failed.");
      return;
    }
    store
      .getState()
      .setSearchSuccess(data.results, data.retrieval_duration_ms);
  }

  return (
    <section aria-labelledby="knowsys-search-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
        }}
      >
        <Search
          aria-hidden
          size={20}
          color="var(--knowsys-accent, var(--color-accent))"
        />
        <h2 id="knowsys-search-heading" style={{ margin: 0 }}>
          Search
        </h2>
      </header>

      <form
        onSubmit={handleSearch}
        style={{
          display: "flex",
          gap: "var(--space-2)",
          marginTop: "var(--space-3)",
        }}
      >
        <input
          aria-label="Search query"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search notes"
          style={{
            flex: 1,
            padding: "var(--space-2)",
            borderRadius: 6,
            border: "1px solid var(--color-border)",
          }}
        />
        <input
          aria-label="Result limit (top_k)"
          type="number"
          min={MIN_TOP_K}
          max={MAX_TOP_K}
          value={topK}
          onChange={(e) => {
            const next = Number(e.target.value);
            if (!Number.isNaN(next)) {
              setTopK(Math.min(MAX_TOP_K, Math.max(MIN_TOP_K, next)));
            }
          }}
          style={{
            width: 80,
            padding: "var(--space-2)",
            borderRadius: 6,
            border: "1px solid var(--color-border)",
          }}
        />
        <button
          type="submit"
          disabled={status === "loading"}
          style={{
            padding: "var(--space-2) var(--space-4)",
            borderRadius: 6,
            border: "1px solid var(--knowsys-accent, var(--color-accent))",
            background: "var(--knowsys-accent, var(--color-accent))",
            color: "#fff",
            cursor: "pointer",
          }}
        >
          Search
        </button>
      </form>

      <div style={{ marginTop: "var(--space-3)" }}>
        {status === "loading" && (
          <p style={{ color: "var(--color-muted)" }}>Searching...</p>
        )}

        {status === "error" && (
          <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
            {error}
          </p>
        )}

        {status === "success" && results.length === 0 && (
          <p style={{ color: "var(--color-muted)" }}>No matches</p>
        )}

        {status === "success" && results.length > 0 && (
          <>
            {durationMs !== null && (
              <p
                data-testid="knowsys-search-duration"
                style={{ color: "var(--color-muted)" }}
              >
                {results.length} results in {durationMs} ms
              </p>
            )}
            <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
              {results.map((hit) => (
                <li key={hit.note_id} style={{ marginBottom: "var(--space-2)" }}>
                  <button
                    type="button"
                    data-testid="knowsys-search-result"
                    aria-pressed={selectedNoteId === hit.note_id}
                    onClick={() =>
                      store.getState().setSelectedNoteId(hit.note_id)
                    }
                    style={{
                      display: "block",
                      width: "100%",
                      textAlign: "left",
                      padding: "var(--space-2)",
                      borderRadius: 6,
                      border: "1px solid var(--color-border)",
                      background:
                        selectedNoteId === hit.note_id
                          ? "var(--knowsys-accent, var(--color-accent))"
                          : "transparent",
                      color:
                        selectedNoteId === hit.note_id ? "#fff" : "inherit",
                      cursor: "pointer",
                    }}
                  >
                    <span
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        gap: "var(--space-2)",
                      }}
                    >
                      <strong>{hit.title}</strong>
                      <span data-testid="knowsys-search-score">
                        {hit.score.toFixed(3)}
                      </span>
                    </span>
                    <span style={{ display: "block" }}>{hit.snippet}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
