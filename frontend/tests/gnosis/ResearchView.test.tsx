/**
 * Phase 9 UI (Slice P4) acceptance: ResearchView poll-based behavior.
 *
 *   - submit is disabled while polling.
 *   - pending/running renders the ordered stages_completed progress list.
 *   - completed renders result_json (structured + raw JSON fallback).
 *   - failed renders error_message.
 *   - the setInterval poll loop clears on the terminal transition.
 *
 * The SDK is mocked so tests never hit the network; the view still routes
 * every call through the store's `createRigpaClient` path (ADR-010).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ResearchStatus } from "@sdk";
import ResearchView from "@/plugins/gnosis/views/ResearchView";
import { useGnosisStore } from "@/plugins/gnosis/store";

const { postMock, getMock } = vi.hoisted(() => ({
  postMock: vi.fn(),
  getMock: vi.fn(),
}));

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ POST: postMock, GET: getMock }),
  };
});

function forceGraphMock(testid: string) {
  return (props: {
    graphData: { nodes: unknown[]; links: Record<string, unknown>[] };
    linkColor?: (l: unknown) => string;
  }) => {
    const links = props.graphData.links.map((l) => ({
      ...l,
      color: props.linkColor ? props.linkColor(l) : null,
    }));
    return (
      <div
        data-testid={testid}
        data-nodes={JSON.stringify(props.graphData.nodes)}
        data-links={JSON.stringify(links)}
      />
    );
  };
}

vi.mock("react-force-graph-2d", () => ({ default: forceGraphMock("force-graph") }));

// WebGL is unavailable under jsdom; mock the 3D renderer so the wrapper's
// import never boots three.js.
vi.mock("react-force-graph-3d", () => ({
  default: forceGraphMock("force-graph-3d"),
}));

beforeEach(() => {
  useGnosisStore.getState().reset();
  postMock.mockReset();
  getMock.mockReset();
});

afterEach(() => {
  vi.clearAllMocks();
  vi.useRealTimers();
});

function jobResponse(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      id: "job-1",
      question: "why?",
      status: "pending",
      stages_completed: [],
      result_json: null,
      error_message: null,
      ...overrides,
    },
    error: undefined,
  };
}

describe("ResearchView", () => {
  it("disables submit while a job is polling", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.running,
      isPolling: true,
    });
    render(<ResearchView />);
    expect(screen.getByRole("button", { name: "Researching..." })).toBeDisabled();
  });

  it("renders the ordered progress list from stages_completed", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.running,
      stagesCompleted: ["plan", "gather"],
      isPolling: true,
    });
    render(<ResearchView />);
    const stages = screen.getAllByTestId("gnosis-stage");
    expect(stages.map((n) => n.textContent)).toEqual(["plan", "gather"]);
    expect(screen.getByTestId("gnosis-status-badge")).toHaveTextContent(
      "running",
    );
    expect(screen.getByTestId("gnosis-running")).toBeInTheDocument();
  });

  it("renders structured result_json from the real backend keys", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: {
        title: "Gamma report",
        executive_summary: "The answer is 42.",
        sections: [{ heading: "Overview", prose: "fact one" }],
        claims: [{ claim_id: "c1", text: "claim one", citation_index: 1 }],
        sources: [{ source: "knowsys", url: "https://a", title: "Source A" }],
      },
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByText("Gamma report")).toBeInTheDocument();
    expect(screen.getByText("The answer is 42.")).toBeInTheDocument();
    expect(screen.getByText("Overview")).toBeInTheDocument();
    expect(screen.getByText("fact one")).toBeInTheDocument();
    expect(screen.getByText("claim one")).toBeInTheDocument();
    expect(screen.getByText("Source A")).toBeInTheDocument();
  });

  it("renders the argument graph with directed edges and a legend", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: {
        executive_summary: "summary",
        graph: {
          nodes: [
            { id: "c1", text: "Claim one" },
            { id: "c2", text: "Claim two" },
          ],
          edges: [
            {
              source: "c1",
              target: "c2",
              relation: "supports",
              rationale: "c1 backs c2",
            },
          ],
        },
      },
      isPolling: false,
    });
    render(<ResearchView />);

    expect(screen.getByTestId("gnosis-argument-graph")).toBeInTheDocument();
    expect(screen.getByTestId("gnosis-graph-legend")).toBeInTheDocument();

    const graph = screen.getByTestId("force-graph");
    const nodes = JSON.parse(graph.getAttribute("data-nodes")!);
    const links = JSON.parse(graph.getAttribute("data-links")!);
    expect(nodes).toHaveLength(2);
    expect(links).toHaveLength(1);
    expect(links[0].source).toBe("c1");
    expect(links[0].target).toBe("c2");
    // supports → green
    expect(links[0].color).toBe("#2d6a4f");
  });

  it("shows the empty argument-graph state when there are no edges", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: {
        executive_summary: "summary",
        graph: { nodes: [{ id: "c1", text: "Claim one" }], edges: [] },
      },
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByTestId("gnosis-graph-empty")).toHaveTextContent(
      "No claim relationships extracted for this run",
    );
    expect(screen.queryByTestId("force-graph")).not.toBeInTheDocument();
  });

  it("shows the empty argument-graph state when result has no graph block", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: { executive_summary: "summary" },
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByTestId("gnosis-graph-empty")).toBeInTheDocument();
  });

  it("pretty-prints unrecognized result_json", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: { weird: { nested: true } },
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByTestId("gnosis-result-json")).toHaveTextContent(
      '"weird"',
    );
  });

  it("renders error_message on failure", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.failed,
      errorMessage: "model exploded",
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByRole("alert")).toHaveTextContent("model exploded");
  });

  it("polls on an interval and clears it once the job is terminal", async () => {
    vi.useFakeTimers();
    postMock.mockResolvedValue(jobResponse({ status: "pending" }));
    getMock
      .mockResolvedValueOnce(jobResponse({ status: "running", stages_completed: ["plan"] }))
      .mockResolvedValueOnce(
        jobResponse({
          status: "completed",
          stages_completed: ["plan", "done"],
          result_json: { summary: "ok" },
        }),
      );

    render(<ResearchView />);

    fireEvent.change(screen.getByLabelText("Research question"), {
      target: { value: "why?" },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Submit" }));
    });
    expect(useGnosisStore.getState().isPolling).toBe(true);

    // First interval tick → running.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1700);
    });
    expect(getMock).toHaveBeenCalledTimes(1);
    expect(useGnosisStore.getState().jobStatus).toBe("running");

    // Second interval tick → completed (terminal); loop must stop.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1700);
    });
    expect(getMock).toHaveBeenCalledTimes(2);
    expect(useGnosisStore.getState().jobStatus).toBe("completed");
    expect(useGnosisStore.getState().isPolling).toBe(false);

    // No further polls fire after the terminal state.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1700 * 3);
    });
    expect(getMock).toHaveBeenCalledTimes(2);
  });

  it("resets back to the idle form via the new-research affordance", async () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: { summary: "x" },
      isPolling: false,
    });
    render(<ResearchView />);
    fireEvent.click(screen.getByRole("button", { name: "New research" }));
    await waitFor(() => {
      expect(useGnosisStore.getState().jobStatus).toBeNull();
    });
  });
});
