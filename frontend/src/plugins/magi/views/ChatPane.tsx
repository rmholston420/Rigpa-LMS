/**
 * ChatPane — Magi root route view (Slice 5.11 + SSE error UX).
 *
 * Composes the thread sidebar, message list, composer, strategy selector,
 * and the councillor inspector. The send handler drives the fetch-based
 * SSE stream (POST /magi/council) and updates the magi store: user turn is
 * appended immediately, assistant deltas accumulate into the streaming
 * buffer, and the terminal done frame finalizes the assistant message plus
 * the aggregate resolution for the inspector.
 *
 * Error UX:
 * - Preserve user messages if SSE fails.
 * - Show an inline error banner in the chat pane.
 * - Offer a Retry stream action that reconnects without clearing messages.
 */
import { useState, type FormEvent } from "react";
import { AlertTriangle, MessagesSquare } from "lucide-react";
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
  const [lastRequest, setLastRequest] = useState<StreamRequest | null>(null);
  const { runStream } = useSSEStream();
  type StreamRequest = Parameters<typeof runStream>[0];

  const messages = useMagiStore(selectMagiMessages);
  const streamingBuffer = useMagiStore(selectMagiStreamingBuffer);
  const isStreaming = useMagiStore(selectMagiIsStreaming);
  const streamError = useMagiStore(selectMagiStreamError);
  const strategy = useMagiStore((s) => s.selectedStrategy);
  const ensureBackendThread = useMagiStore((s) => s.ensureBackendThread);

  const store = useMagiStore;

  async function startStream(req: StreamRequest) {
    setLastRequest(req);
    await runStream(req, {
      onDelta: (delta) => {
        const cur = store.getState();
        cur.appendStreamingDelta(delta);
      },
      onDone: (resolution) => {
        const cur = store.getState();
        const finalContent = cur.streamingBuffer.trim();

        if (finalContent !== "") {
          cur.appendMessage({
            id: newId("msg"),
            role: "assistant",
            content: finalContent,
            evidenceRefs: [],
          });
        }

        cur.setLastResolution(resolution);
        cur.setStreamingBuffer("");
        cur.setIsStreaming(false);
      },
      onError: (message, status) => {
        const cur = store.getState();
        cur.setStreamError({ message, status });
        cur.setIsStreaming(false);
      },
    });
  }

  async function handleRetry() {
    if (lastRequest === null || isStreaming) return;
    const s = store.getState();
    s.resetStream();
    s.setIsStreaming(true);
    await startStream(lastRequest);
  }

  async function handleSend(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (text === "" || isStreaming) return;

    const s = store.getState();
    const threadId = await ensureBackendThread();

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

    await startStream({
      councilId: threadId,
      threadId,
      userMessage: text,
      strategy,
      councillorIds: [...DEFAULT_COUNCILLOR_IDS],
    });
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
            <div
              role="alert"
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "var(--space-2)",
                marginTop: "var(--space-2)",
                padding: "var(--space-2)",
                borderRadius: 8,
                border: "1px solid var(--color-danger, #b00020)",
                background: "color-mix(in srgb, var(--color-danger, #b00020) 10%, transparent)",
                color: "var(--color-danger, #b00020)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
                <AlertTriangle aria-hidden size={16} />
                <span>{streamError.message}</span>
              </div>
              <button
                type="button"
                onClick={handleRetry}
                disabled={lastRequest === null || isStreaming}
                style={{
                  padding: "var(--space-1) var(--space-2)",
                  borderRadius: 6,
                  border: "1px solid currentColor",
                  background: "transparent",
                  color: "inherit",
                  cursor: lastRequest === null || isStreaming ? "not-allowed" : "pointer",
                }}
              >
                Retry stream
              </button>
            </div>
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
