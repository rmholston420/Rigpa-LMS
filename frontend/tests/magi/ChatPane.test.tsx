/**
 * Regression: a NEW magi thread's id (ChatPane.handleSend) must be a BARE
 * UUID, never `thread-<uuid>`. The same value is used as the
 * `GET /api/v1/magi/threads/{thread_id}/messages` path param, which the
 * backend declares as `uuid.UUID`; a `thread-` prefix → FastAPI 422.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, cleanup } from "@testing-library/react";

// Stub the SSE hook so submitting the composer does not open a real stream,
// while preserving MAGI_BASE_URL (imported by ThreadSidebar).
vi.mock("@/plugins/magi/hooks/useSSEStream", async () => {
  const actual = await vi.importActual<
    typeof import("@/plugins/magi/hooks/useSSEStream")
  >("@/plugins/magi/hooks/useSSEStream");
  return {
    ...actual,
    useSSEStream: () => ({ runStream: vi.fn().mockResolvedValue(undefined) }),
  };
});

// ThreadSidebar fires an SDK GET on thread change; irrelevant here and its
// relative baseUrl can't be parsed in jsdom. Stub it out.
vi.mock("@/plugins/magi/components/ThreadSidebar", () => ({
  default: () => null,
}));

import ChatPane from "@/plugins/magi/views/ChatPane";
import { useMagiStore } from "@/plugins/magi/store";

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

beforeEach(() => {
  // Fresh thread each test, and no real history fetch from ThreadSidebar.
  useMagiStore.getState().setCurrentThreadId(null);
  useMagiStore.getState().setMessages([]);
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ messages: [], next_cursor: null }),
    } as unknown as Response),
  );
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useMagiStore.getState().setCurrentThreadId(null);
});

describe("ChatPane new-thread id", () => {
  it("mints a bare UUID (no `thread-` prefix) when starting a new thread", () => {
    render(<ChatPane />);

    fireEvent.change(screen.getByLabelText("Message the council"), {
      target: { value: "hello council" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    const threadId = useMagiStore.getState().currentThreadId;
    expect(threadId).not.toBeNull();
    expect(threadId!.startsWith("thread-")).toBe(false);
    expect(threadId!).toMatch(UUID_RE);
  });
});
