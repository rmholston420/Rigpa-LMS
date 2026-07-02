/**
 * Slice 5.11 mandatory acceptance: the fetch-based SSE reader does NOT
 * duplicate messages when a stream carries duplicate/replayed frames or
 * when a stream is reconnected (superseded).
 *
 * We mock `fetch` to return a ReadableStream of canned SSE frames matching
 * the real POST /magi/council contract:
 *   data: {"delta":"..."}   ...   event: done \n data: {aggregate}
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { useSSEStream } from "@/plugins/magi/hooks/useSSEStream";
import { setToken } from "@/shell/tokenHolder";
import type {
  CouncilResolutionDone,
  ResolutionStrategy,
} from "@/plugins/magi/types";

const encoder = new TextEncoder();

function streamResponse(frames: string[], ok = true, status = 200): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const f of frames) controller.enqueue(encoder.encode(f));
      controller.close();
    },
  });
  return {
    ok,
    status,
    body,
  } as unknown as Response;
}

const doneFrame = (evidence: string[]) =>
  `event: done\ndata: ${JSON.stringify({
    council_id: "c-1",
    strategy_used: "MAJORITY",
    dissent_summary: null,
    evidence_refs: evidence,
  })}\n\n`;

const req = {
  thread_id: "t-1",
  user_message: "hello",
  strategy: "MAJORITY" as ResolutionStrategy,
  councillor_ids: ["caspar", "balthasar", "melchior"],
};

afterEach(() => {
  vi.restoreAllMocks();
  setToken(null);
});

function headersOf(fetchMock: ReturnType<typeof vi.fn>): Record<string, string> {
  return (fetchMock.mock.calls[0]![1] as RequestInit).headers as Record<
    string,
    string
  >;
}

describe("useSSEStream authorization header", () => {
  it("attaches Authorization: Bearer <token> when a token is set (POST /magi/council is JWT-gated)", async () => {
    setToken("jwt-abc.123");
    const fetchMock = vi
      .fn()
      .mockResolvedValue(streamResponse([doneFrame([])]));
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSSEStream());
    await result.current.runStream(req, {
      onDelta: vi.fn(),
      onDone: vi.fn(),
      onError: vi.fn(),
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const headers = headersOf(fetchMock);
    expect(headers.Authorization).toBe("Bearer jwt-abc.123");
    expect(headers.Accept).toBe("text/event-stream");
  });

  it("omits the Authorization header when no token is present", async () => {
    setToken(null);
    const fetchMock = vi
      .fn()
      .mockResolvedValue(streamResponse([doneFrame([])]));
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSSEStream());
    await result.current.runStream(req, {
      onDelta: vi.fn(),
      onDone: vi.fn(),
      onError: vi.fn(),
    });

    const headers = headersOf(fetchMock);
    expect("Authorization" in headers).toBe(false);
  });
});

describe("useSSEStream dedup guard", () => {
  it("applies each delta once and finalizes done exactly once even with a duplicate done frame", async () => {
    const frames = [
      'data: {"delta":"Hello "}\n\n',
      'data: {"delta":"world"}\n\n',
      doneFrame(["ref-1"]),
      // Duplicate/replayed terminal frame must NOT re-finalize.
      doneFrame(["ref-1"]),
    ];
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(streamResponse(frames)),
    );

    const { result } = renderHook(() => useSSEStream());
    const onDelta = vi.fn();
    const onDone = vi.fn();
    const onError = vi.fn();

    await result.current.runStream(req, { onDelta, onDone, onError });

    expect(onDelta).toHaveBeenCalledTimes(2);
    expect(onDelta).toHaveBeenNthCalledWith(1, "Hello ");
    expect(onDelta).toHaveBeenNthCalledWith(2, "world");
    expect(onDone).toHaveBeenCalledTimes(1);
    const resolution = onDone.mock.calls[0]![0] as CouncilResolutionDone;
    expect(resolution.council_id).toBe("c-1");
    expect(resolution.evidence_refs).toEqual(["ref-1"]);
    expect(onError).not.toHaveBeenCalled();
  });

  it("handles frames split across chunk boundaries without duplication", async () => {
    // A single logical delta frame delivered in two network chunks.
    const frames = ['data: {"del', 'ta":"partial"}\n\n', doneFrame([])];
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(streamResponse(frames)),
    );

    const { result } = renderHook(() => useSSEStream());
    const onDelta = vi.fn();
    const onDone = vi.fn();
    const onError = vi.fn();

    await result.current.runStream(req, { onDelta, onDone, onError });

    expect(onDelta).toHaveBeenCalledTimes(1);
    expect(onDelta).toHaveBeenCalledWith("partial");
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("does not re-emit from a superseded (reconnected) stream", async () => {
    // First stream is slow to start; a second runStream supersedes it.
    const firstFrames = [
      'data: {"delta":"STALE"}\n\n',
      doneFrame(["stale"]),
    ];
    const secondFrames = [
      'data: {"delta":"FRESH"}\n\n',
      doneFrame(["fresh"]),
    ];

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(streamResponse(firstFrames))
      .mockResolvedValueOnce(streamResponse(secondFrames));
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useSSEStream());

    const firstDelta = vi.fn();
    const firstDone = vi.fn();
    const secondDelta = vi.fn();
    const secondDone = vi.fn();
    const onError = vi.fn();

    // Kick off both; the second call increments the active-stream id so the
    // first stream's reader callbacks are ignored once superseded.
    const p1 = result.current.runStream(req, {
      onDelta: firstDelta,
      onDone: firstDone,
      onError,
    });
    const p2 = result.current.runStream(req, {
      onDelta: secondDelta,
      onDone: secondDone,
      onError,
    });
    await Promise.all([p1, p2]);

    // The fresh stream fully applied.
    expect(secondDelta).toHaveBeenCalledWith("FRESH");
    expect(secondDone).toHaveBeenCalledTimes(1);
    // The superseded stream never finalized (no duplicate assistant turn).
    expect(firstDone).not.toHaveBeenCalled();
  });
});
