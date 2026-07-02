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

  it("renders structured result_json on completion", () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      result: {
        summary: "The answer is 42.",
        findings: ["fact one", "fact two"],
        sources: ["src://a"],
      },
      isPolling: false,
    });
    render(<ResearchView />);
    expect(screen.getByText("The answer is 42.")).toBeInTheDocument();
    expect(screen.getByText("fact one")).toBeInTheDocument();
    expect(screen.getByText("src://a")).toBeInTheDocument();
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
