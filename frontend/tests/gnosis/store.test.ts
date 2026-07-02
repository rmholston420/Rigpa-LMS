/**
 * Phase 9 UI (Slice P4) acceptance: the Gnosis store drives the poll-based
 * research workflow through the mocked SDK client.
 *
 *   - startResearch POSTs and stores the returned id + pending status.
 *   - pollJob transitions pending → running → completed, storing result_json.
 *   - the failed path stores error_message and stops polling.
 *
 * The SDK is mocked so tests never hit the network; the store still routes
 * every call through `createRigpaClient` (ADR-010).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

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

import { ResearchStatus } from "@sdk";
import {
  isTerminalStatus,
  useGnosisStore,
} from "@/plugins/gnosis/store";

function resetStore() {
  useGnosisStore.getState().reset();
}

beforeEach(() => {
  resetStore();
  postMock.mockReset();
  getMock.mockReset();
});

describe("gnosis store", () => {
  it("startResearch POSTs and stores the returned id + pending status", async () => {
    postMock.mockResolvedValue({
      data: {
        id: "job-1",
        question: "why?",
        status: "pending",
        stages_completed: [],
        result_json: null,
        error_message: null,
      },
      error: undefined,
    });

    await useGnosisStore.getState().startResearch("why?", 4);

    expect(postMock).toHaveBeenCalledWith("/api/v1/gnosis/research", {
      body: { question: "why?", depth: 4 },
    });
    const s = useGnosisStore.getState();
    expect(s.activeJobId).toBe("job-1");
    expect(s.jobStatus).toBe("pending");
    expect(s.isSubmitting).toBe(false);
    expect(s.isPolling).toBe(true);
  });

  it("pollJob transitions pending → running → completed, storing result_json", async () => {
    useGnosisStore.setState({ activeJobId: "job-1", isPolling: true });

    getMock.mockResolvedValueOnce({
      data: {
        id: "job-1",
        question: "why?",
        status: "running",
        stages_completed: ["plan"],
        result_json: null,
        error_message: null,
      },
      error: undefined,
    });
    await useGnosisStore.getState().pollJob("job-1");
    let s = useGnosisStore.getState();
    expect(s.jobStatus).toBe("running");
    expect(s.stagesCompleted).toEqual(["plan"]);
    expect(s.isPolling).toBe(true);

    getMock.mockResolvedValueOnce({
      data: {
        id: "job-1",
        question: "why?",
        status: "completed",
        stages_completed: ["plan", "gather", "synthesize"],
        result_json: { summary: "done" },
        error_message: null,
      },
      error: undefined,
    });
    await useGnosisStore.getState().pollJob("job-1");
    s = useGnosisStore.getState();
    expect(s.jobStatus).toBe("completed");
    expect(s.stagesCompleted).toEqual(["plan", "gather", "synthesize"]);
    expect(s.result).toEqual({ summary: "done" });
    // Terminal state stops the poll loop.
    expect(s.isPolling).toBe(false);
    expect(isTerminalStatus(s.jobStatus)).toBe(true);
  });

  it("stores error_message and stops polling on the failed path", async () => {
    useGnosisStore.setState({ activeJobId: "job-1", isPolling: true });

    getMock.mockResolvedValue({
      data: {
        id: "job-1",
        question: "why?",
        status: "failed",
        stages_completed: ["plan"],
        result_json: null,
        error_message: "model exploded",
      },
      error: undefined,
    });
    await useGnosisStore.getState().pollJob("job-1");

    const s = useGnosisStore.getState();
    expect(s.jobStatus).toBe("failed");
    expect(s.errorMessage).toBe("model exploded");
    expect(s.isPolling).toBe(false);
  });

  it("surfaces a request error when startResearch fails", async () => {
    postMock.mockResolvedValue({ data: undefined, error: { detail: "boom" } });

    await useGnosisStore.getState().startResearch("why?", 3);

    const s = useGnosisStore.getState();
    expect(s.jobStatus).toBe("failed");
    expect(s.errorMessage).toBe("Research request failed.");
    expect(s.isSubmitting).toBe(false);
    expect(s.isPolling).toBe(false);
  });

  it("reset returns the slice to its initial shape", async () => {
    useGnosisStore.setState({
      activeJobId: "job-1",
      jobStatus: ResearchStatus.completed,
      stagesCompleted: ["a"],
      result: { summary: "x" },
      isPolling: true,
    });

    useGnosisStore.getState().reset();

    const s = useGnosisStore.getState();
    expect(s.activeJobId).toBeNull();
    expect(s.jobStatus).toBeNull();
    expect(s.stagesCompleted).toEqual([]);
    expect(s.result).toBeNull();
    expect(s.isPolling).toBe(false);
  });
});
