/**
 * Regression coverage for ChatPane:
 * - a new magi thread id must be a bare UUID
 * - when SSE fails, show an inline error banner
 * - retrying the stream preserves the user message and calls runStream again
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, cleanup, waitFor } from "@testing-library/react";

const runStreamMock = vi.fn();

const postMock = vi.fn();

vi.mock("@/sdk/client", () => ({
  createRigpaClient: () => ({
    POST: postMock,
  }),
}));

vi.mock("@/plugins/magi/hooks/useSSEStream", async () => {
  const actual = await vi.importActual<
    typeof import("@/plugins/magi/hooks/useSSEStream")
  >("@/plugins/magi/hooks/useSSEStream");
  return {
    ...actual,
    useSSEStream: () => ({ runStream: runStreamMock }),
  };
});

vi.mock("@/plugins/magi/components/ThreadSidebar", () => ({
  default: () => null,
}));

import ChatPane from "@/plugins/magi/views/ChatPane";
import { useMagiStore } from "@/plugins/magi/store";

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

beforeEach(() => {
  runStreamMock.mockReset();
  postMock.mockReset();
  useMagiStore.getState().setCurrentThreadId(null);
  useMagiStore.getState().setMessages([]);
  useMagiStore.getState().setStreamingBuffer("");
  useMagiStore.getState().setIsStreaming(false);
  useMagiStore.getState().setStreamError(null);

  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ messages: [], next_cursor: null }),
    } as unknown as Response),
  );
  postMock.mockResolvedValue({
    data: { id: "11111111-1111-4111-8111-111111111111" },
    error: undefined,
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useMagiStore.getState().setCurrentThreadId(null);
  useMagiStore.getState().setMessages([]);
  useMagiStore.getState().setStreamingBuffer("");
  useMagiStore.getState().setIsStreaming(false);
  useMagiStore.getState().setStreamError(null);
});

describe("ChatPane", () => {
  it("mints a bare UUID (no `thread-` prefix) when starting a new thread", async () => {
    runStreamMock.mockResolvedValue(undefined);

    render(<ChatPane />);

    fireEvent.change(screen.getByLabelText("Message the council"), {
      target: { value: "hello council" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      const threadId = useMagiStore.getState().currentThreadId;
      expect(threadId).not.toBeNull();
      expect(threadId!.startsWith("thread-")).toBe(false);
      expect(threadId!).toMatch(UUID_RE);
    });
  });

  it("shows an inline error banner and retries without clearing the user message", async () => {
    runStreamMock.mockImplementation(async (_req, handlers) => {
      handlers.onError("Stream failed", 503);
    });

    render(<ChatPane />);

    fireEvent.change(screen.getByLabelText("Message the council"), {
      target: { value: "keep this message" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Stream failed");
    expect(screen.getByRole("button", { name: "Retry stream" })).toBeInTheDocument();
    expect(screen.getByText("keep this message")).toBeInTheDocument();
    expect(runStreamMock).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Retry stream" }));

    await waitFor(() => {
      expect(runStreamMock).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByText("keep this message")).toBeInTheDocument();
  });
});
