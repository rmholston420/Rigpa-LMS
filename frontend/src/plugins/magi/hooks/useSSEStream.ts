/**
 * useSSEStream — POST /magi/council fetch-based SSE reader (Slice 5.11).
 *
 * The REAL council contract (spec §5.K is wrong here) is:
 *   POST /magi/council  (NO /api/v1 prefix, NOT a GET-by-id)
 *   body: CouncilRequest { thread_id, user_message, strategy, councillor_ids }
 *   response: text/event-stream —
 *     repeated `data: {"delta":"<chunk>"}\n\n` frames, then a terminal
 *     `event: done\ndata: {council_id,strategy_used,dissent_summary,evidence_refs}\n\n`
 *
 * Native EventSource is GET-only, so this hook uses `fetch(POST)` +
 * `response.body` ReadableStream, decoding with TextDecoder and splitting
 * frames on the SSE `\n\n` boundary.
 *
 * DEDUP GUARD (mandatory acceptance): each `runStream` call mints a fresh
 * stream id and installs it as the active stream. Any reader callback that
 * belongs to a superseded stream id is ignored, so a re-invoked or
 * reconnected stream can never double-append deltas or re-finalize. Frame
 * ordinals within a stream are also tracked so a replayed buffer cannot
 * re-apply already-seen frames.
 *
 * On non-2xx response or reader error the hook enters a TERMINAL error
 * state — there is no automatic retry loop.
 */
import { useCallback, useRef } from "react";
import type {
  CouncilResolutionDone,
  ResolutionStrategy,
  SSEDeltaFrame,
} from "../types";
// Read the bearer token the SAME way the SDK does — via the shell's
// module-level tokenHolder (never the auth store) to avoid a store↔SDK
// circular import. POST /magi/council is gated by JWTMiddleware, so the
// hand-written SSE fetch must attach Authorization itself.
import { getToken } from "../../../shell/tokenHolder";

// Base URL sourced the SAME way the SDK client is configured across the
// shell — same-origin "" (see NoteList/ThreadSidebar `createRigpaClient({
// baseUrl: "" })`). Kept in one place so the SSE POST and the SDK REST
// calls never diverge onto different origins.
export const MAGI_BASE_URL = "";

export interface CouncilStreamRequest {
  thread_id: string;
  user_message: string;
  strategy: ResolutionStrategy;
  councillor_ids: string[];
}

export interface StreamCallbacks {
  onDelta: (delta: string) => void;
  onDone: (resolution: CouncilResolutionDone) => void;
  onError: (message: string, status?: number) => void;
}

interface ParsedFrame {
  event: string | null;
  data: string | null;
}

/** Parse one raw SSE frame (already split on the blank-line boundary). */
function parseFrame(raw: string): ParsedFrame {
  let event: string | null = null;
  const dataLines: string[] = [];
  for (const line of raw.split("\n")) {
    if (line.startsWith("event:")) {
      event = line.slice("event:".length).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trim());
    }
  }
  return {
    event,
    data: dataLines.length > 0 ? dataLines.join("\n") : null,
  };
}

export function useSSEStream() {
  // Monotonic id of the stream currently allowed to mutate state. Any
  // callback carrying a different id is a superseded/reconnected stream.
  const activeStreamId = useRef(0);

  const runStream = useCallback(
    async (req: CouncilStreamRequest, cb: StreamCallbacks): Promise<void> => {
      const streamId = ++activeStreamId.current;
      const isCurrent = () => activeStreamId.current === streamId;

      // Per-stream ordinal of applied frames. A replayed/duplicated buffer
      // cannot re-apply frames at or below the high-water mark.
      let appliedFrames = 0;
      let finalized = false;

      try {
        const headers: Record<string, string> = {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        };
        const token = getToken();
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }

        const response = await fetch(`${MAGI_BASE_URL}/magi/council`, {
          method: "POST",
          headers,
          body: JSON.stringify(req),
        });

        if (!isCurrent()) return;

        if (!response.ok || response.body === null) {
          cb.onError(
            `Council request failed (${response.status})`,
            response.status,
          );
          return;
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let frameOrdinal = 0;

        // eslint-disable-next-line no-constant-condition
        while (true) {
          const { done, value } = await reader.read();
          if (!isCurrent()) {
            // A newer stream superseded us mid-read; abandon quietly.
            void reader.cancel().catch(() => undefined);
            return;
          }
          if (done) break;

          buffer += decoder.decode(value, { stream: true });

          let boundary = buffer.indexOf("\n\n");
          while (boundary !== -1) {
            const rawFrame = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            const ordinal = ++frameOrdinal;

            if (rawFrame.trim() !== "") {
              // DEDUP: skip any frame at or below the high-water mark.
              if (ordinal > appliedFrames) {
                appliedFrames = ordinal;
                const { event, data } = parseFrame(rawFrame);
                if (data !== null) {
                  if (event === "done") {
                    if (!finalized) {
                      finalized = true;
                      cb.onDone(JSON.parse(data) as CouncilResolutionDone);
                    }
                  } else {
                    const { delta } = JSON.parse(data) as SSEDeltaFrame;
                    if (typeof delta === "string") cb.onDelta(delta);
                  }
                }
              }
            }
            boundary = buffer.indexOf("\n\n");
          }
        }
      } catch (err) {
        if (!isCurrent()) return;
        cb.onError(err instanceof Error ? err.message : "Stream read error");
      }
    },
    [],
  );

  return { runStream };
}
