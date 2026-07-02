/**
 * ChatPane — Magi root route view (Slice 5.11).
 *
 * Composes the thread sidebar, message list, composer, strategy selector,
 * and the councillor inspector. The send handler drives the fetch-based
 * SSE stream (POST /magi/council) and updates the magi store: user turn is
 * appended immediately, assistant deltas accumulate into the streaming
 * buffer, and the terminal done frame finalizes the assistant message plus
 * the aggregate resolution for the inspector.
 */
import { useState, type FormEvent } from "react";
import { MessagesSquare } from "lucide-react";
import ChatMessage from "../components/ChatMessage";
import CouncillorInspector from "../components/CouncillorInspector";
import StrategySelector from "../components/StrategySelector";
import ThreadSidebar from "../components/ThreadSidebar";
import { useSSEStream } from "../hooks/useSSEStream";
import {
  selectMagiIsStreaming,
  selectMagiMessages,
  selectMagiStreamError,
  selectMagiStreamingBuffer,
  useMagiStore,
} from "../store";
import {
  DEFAULT_COUNCILLOR_IDS,
  type ChatMessageView,
  type CouncilResolutionDone,
} from "../types";

function newId(prefix: string): string {
  const rand =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : Math.random().toString(36).slice(2);
  return `${prefix}-${rand}`;
}

export default function ChatPane() {
  const [input, setInput] = useState("");
  const { runStream } = useSSEStream();

  const messages = useMagiStore(selectMagiMessages);
  const streamingBuffer = useMagiStore(selectMagiStreamingBuffer);
  const isStreaming = useMagiStore(selectMagiIsStreaming);
  const streamError = useMagiStore(selectMagiStreamError);
  const strategy = useMagiStore((s) => s.selectedStrategy);

  const store = useMagiStore;

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (text === "" || isStreaming) return;

    const s = store.getState();
    // The thread id is sent as the council `thread_id` AND used as the
    // `{thread_id}` path param on GET /api/v1/magi/threads/{thread_id}/messages,
    // which the backend declares as `uuid.UUID`. It must be a BARE UUID (no
    // `thread-` prefix), else FastAPI rejects the messages fetch with 422.
    const threadId = s.currentThreadId ?? crypto.randomUUID();
    if (s.currentThreadId === null) s.setCurrentThreadId(threadId);

    const userMessage: ChatMessageView = {
      id: newId("msg"),
      role: "user",
      content: text,
      evidenceRefs: [],
    };
    s.appendMessage(userMessage);
    setInput("");
    s.resetStream();
    s.setIsStreaming(true);

    await runStream(
      {
        thread_id: threadId,
        user_message: text,
        strategy,
        councillor_ids: [...DEFAULT_COUNCILLOR_IDS],
      },
      {
        onDelta: (delta) => store.getState().appendStreamingDelta(delta),
        onDone: (resolution: CouncilResolutionDone) => {
          const cur = store.getState();
          cur.appendMessage({
            id: resolution.council_id || newId("council"),
            role: "assistant",
            content: cur.streamingBuffer,
            evidenceRefs: resolution.evidence_refs,
          });
          cur.setLastResolution(resolution);
          cur.setStreamingBuffer("");
          cur.setIsStreaming(false);
        },
        onError: (message, status) => {
          const cur = store.getState();
          cur.setStreamError({ message, status });
          cur.setIsStreaming(false);
        },
      },
    );
  }

  return (
    <section
      aria-labelledby="magi-heading"
      style={{ display: "flex", gap: "var(--space-3)", minHeight: "70vh" }}
    >
      <ThreadSidebar />

      <div style={{ flex: 1, display: "flex", flexDirection: "column" }}>
        <header
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "var(--space-2)",
            marginBottom: "var(--space-2)",
          }}
        >
          <div
            style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}
          >
            <MessagesSquare
              aria-hidden
              size={20}
              color="var(--magi-accent, var(--color-accent))"
            />
            <h2 id="magi-heading" style={{ margin: 0 }}>
              Magi Council
            </h2>
          </div>
          <StrategySelector />
        </header>

        <div
          role="log"
          aria-label="Council conversation"
          style={{ flex: 1, overflowY: "auto" }}
        >
          {messages.length === 0 && !isStreaming && (
            <p style={{ color: "var(--color-muted)" }}>
              Ask the council a question to begin.
            </p>
          )}
          {messages.map((m) => (
            <ChatMessage key={m.id} message={m} />
          ))}
          {isStreaming && (
            <ChatMessage
              message={{
                id: "streaming",
                role: "assistant",
                content: streamingBuffer || "Convening the council...",
                evidenceRefs: [],
              }}
            />
          )}
          {streamError !== null && (
            <p role="alert" style={{ color: "var(--color-danger, #b00020)" }}>
              {streamError.message}
            </p>
          )}
        </div>

        <form
          onSubmit={handleSend}
          style={{
            display: "flex",
            gap: "var(--space-2)",
            marginTop: "var(--space-2)",
          }}
        >
          <input
            aria-label="Message the council"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Message the council"
            disabled={isStreaming}
            style={{
              flex: 1,
              padding: "var(--space-2)",
              borderRadius: 6,
              border: "1px solid var(--color-border)",
            }}
          />
          <button
            type="submit"
            disabled={isStreaming || input.trim() === ""}
            style={{
              padding: "var(--space-2) var(--space-4)",
              borderRadius: 6,
              border: "1px solid var(--magi-accent, var(--color-accent))",
              background: "var(--magi-accent, var(--color-accent))",
              color: "#fff",
              cursor: "pointer",
            }}
          >
            Send
          </button>
        </form>
      </div>

      <CouncillorInspector />
    </section>
  );
}
