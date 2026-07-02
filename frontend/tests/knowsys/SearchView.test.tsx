/**
 * Knowsys SearchView acceptance: loading / empty / error / results states,
 * the whitespace-query short-circuit, and result clicks recording
 * `selectedNoteId` in the knowsys store.
 *
 * The SDK is mocked so tests never hit the network; the view still routes
 * every call through `createRigpaClient` (ADR-010).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import SearchView from "@/plugins/knowsys/views/SearchView";
import { useKnowsysStore } from "@/plugins/knowsys/store";

const { postMock, getMock } = vi.hoisted(() => ({
  postMock: vi.fn(),
  getMock: vi.fn(),
}));

vi.mock("@sdk", () => ({
  createRigpaClient: () => ({ POST: postMock, GET: getMock }),
}));

function resetStore() {
  useKnowsysStore.setState({
    selectedNoteId: null,
    searchResults: [],
    searchStatus: "idle",
    searchError: null,
    retrievalDurationMs: null,
  });
}

const sampleHit = {
  note_id: "11111111-1111-1111-1111-111111111111",
  title: "Meditation notes",
  score: 0.9123,
  snippet: "A snippet about calm abiding.",
};

beforeEach(() => {
  resetStore();
  postMock.mockReset();
});

afterEach(() => {
  vi.clearAllMocks();
});

function submitQuery(query: string) {
  fireEvent.change(screen.getByLabelText("Search query"), {
    target: { value: query },
  });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
}

describe("SearchView", () => {
  it("renders ranked results with score, snippet, and duration", async () => {
    postMock.mockResolvedValue({
      data: { results: [sampleHit], retrieval_duration_ms: 42, degraded: false },
      error: undefined,
    });
    render(<SearchView />);
    submitQuery("calm abiding");

    expect(await screen.findByText("Meditation notes")).toBeInTheDocument();
    expect(screen.getByText("A snippet about calm abiding.")).toBeInTheDocument();
    expect(screen.getByTestId("knowsys-search-score")).toHaveTextContent(
      "0.912",
    );
    expect(screen.getByTestId("knowsys-search-duration")).toHaveTextContent(
      "42 ms",
    );
    expect(postMock).toHaveBeenCalledWith("/api/v1/knowsys/search", {
      body: { query: "calm abiding", top_k: 10 },
    });
  });

  it("shows the empty state when the backend returns no matches", async () => {
    postMock.mockResolvedValue({
      data: { results: [], retrieval_duration_ms: 3, degraded: false },
      error: undefined,
    });
    render(<SearchView />);
    submitQuery("no such note");

    expect(await screen.findByText("No matches")).toBeInTheDocument();
  });

  it("short-circuits a whitespace-only query without calling the SDK", async () => {
    render(<SearchView />);
    submitQuery("   ");

    expect(await screen.findByText("No matches")).toBeInTheDocument();
    expect(postMock).not.toHaveBeenCalled();
  });

  it("renders an error state when the request fails", async () => {
    postMock.mockResolvedValue({ data: undefined, error: { detail: "boom" } });
    render(<SearchView />);
    submitQuery("boom");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Search request failed.",
    );
  });

  it("shows a loading state while the request is in flight", async () => {
    let resolve!: (v: unknown) => void;
    postMock.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    render(<SearchView />);
    submitQuery("calm");

    expect(await screen.findByText("Searching...")).toBeInTheDocument();

    resolve({
      data: { results: [sampleHit], retrieval_duration_ms: 1, degraded: false },
      error: undefined,
    });
    expect(await screen.findByText("Meditation notes")).toBeInTheDocument();
  });

  it("records selectedNoteId in the store when a result is clicked", async () => {
    postMock.mockResolvedValue({
      data: { results: [sampleHit], retrieval_duration_ms: 5, degraded: false },
      error: undefined,
    });
    render(<SearchView />);
    submitQuery("calm");

    const result = await screen.findByTestId("knowsys-search-result");
    fireEvent.click(result);

    await waitFor(() => {
      expect(useKnowsysStore.getState().selectedNoteId).toBe(
        sampleHit.note_id,
      );
    });
  });
});
