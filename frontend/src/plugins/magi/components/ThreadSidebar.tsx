/**
 * ThreadSidebar — thread history via the SDK (Slice 5.11).
 *
 * Loads the current thread's message history through the generated SDK
 * (`GET /api/v1/magi/threads/{id}/messages`, cursor-paginated) and lazy-
 * loads the next page via `next_cursor`. Handles the no-thread / empty
 * states. All REST flows through `createRigpaClient` per ADR-010 (the
 * missing path is declaration-merged in sdk-augment.d.ts).
 */
import { useCallback, useEffect } from "react";
import { createRigpaClient } from "@sdk";
import {
  selectMagiCurrentThreadId,
  selectMagiHistoryCursor,
  selectMagiMessages,
  useMagiStore,
} from "../store";
import { MAGI_BASE_URL } from "../hooks/useSSEStream";
import type { ChatMessageView } from "../types";

const client = createRigpaClient({ baseUrl: MAGI_BASE_URL });

interface HistoryMessage {
  id: string;
  role: string;
  content: string;
  evidence_refs?: string[] | null;
}

function toView(m: HistoryMessage): ChatMessageView {
  return {
    id: m.id,
    role: m.role === "assistant" ? "assistant" : "user",
    content: m.content,
    evidenceRefs: Array.isArray(m.evidence_refs) ? m.evidence_refs : [],
  };
}

export default function ThreadSidebar() {
  const threadId = useMagiStore(selectMagiCurrentThreadId);
  const messages = useMagiStore(selectMagiMessages);
  const cursor = useMagiStore(selectMagiHistoryCursor);
  const appendHistoryPage = useMagiStore((s) => s.appendHistoryPage);
  const setHistoryCursor = useMagiStore((s) => s.setHistoryCursor);

  const loadPage = useCallback(
    async (nextCursor: string | null) => {
      if (threadId === null) return;
      const { data, error } = await client.GET(
        "/api/v1/magi/threads/{thread_id}/messages",
        {
          params: {
            path: { thread_id: threadId },
            query: nextCursor !== null ? { cursor: nextCursor } : {},
          },
        },
      );
      if (error !== undefined || data === undefined) return;
      const page = data as {
        messages: HistoryMessage[];
        next_cursor?: string | null;
      };
      appendHistoryPage(page.messages.map(toView));
      setHistoryCursor(page.next_cursor ?? null);
    },
    [threadId, appendHistoryPage, setHistoryCursor],
  );

  useEffect(() => {
    if (threadId !== null) void loadPage(null);
    // Load the first page whenever the active thread changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threadId]);

  return (
    <aside
      aria-label="Thread history"
      style={{
        width: 220,
        borderRight: "1px solid var(--color-border)",
        padding: "var(--space-3)",
      }}
    >
      <h3 style={{ margin: "0 0 var(--space-2) 0", fontSize: 14 }}>History</h3>
      {threadId === null ? (
        <p style={{ color: "var(--color-muted)", fontSize: 13 }}>
          No active thread. Send a message to start one.
        </p>
      ) : messages.length === 0 ? (
        <p style={{ color: "var(--color-muted)", fontSize: 13 }}>
          No messages in this thread yet.
        </p>
      ) : (
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {messages.map((m) => (
            <li
              key={m.id}
              style={{
                fontSize: 13,
                padding: "var(--space-1) 0",
                color: "var(--color-fg)",
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              <span style={{ color: "var(--color-muted)" }}>
                {m.role === "assistant" ? "Council: " : "You: "}
              </span>
              {m.content}
            </li>
          ))}
        </ul>
      )}
      {cursor !== null && (
        <button
          type="button"
          onClick={() => void loadPage(cursor)}
          style={{
            marginTop: "var(--space-2)",
            background: "transparent",
            border: "1px solid var(--color-border)",
            borderRadius: 6,
            padding: "var(--space-1) var(--space-2)",
            cursor: "pointer",
            color: "var(--color-fg)",
          }}
        >
          Load older
        </button>
      )}
    </aside>
  );
}
