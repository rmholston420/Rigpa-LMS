import { useCallback, useEffect, useRef, useState } from "react";
import type { CouncilResolutionDone } from "@/plugins/magi/types";
import { getToken } from "@/shell/tokenHolder";

export type CouncilStreamRequest = {
  strategy: string;
  [key: string]: unknown;
};

type SSEParsedFrame =
  | { event: "message"; data: unknown }
  | { event: "done"; data: CouncilResolutionDone };

export interface UseSSEStreamOptions {
  streamUrl?: string;
  authToken?: string | null;
}

export interface RunStreamHandlers {
  onDelta?: (delta: string) => void;
  onDone?: (resolution: CouncilResolutionDone) => void;
  onError?: (message: string, status?: number) => void;
}

export interface UseSSEStreamResult {
  isStreaming: boolean;
  runStream: (req: CouncilStreamRequest, handlers?: RunStreamHandlers) => Promise<void>;
}

const DEFAULT_STREAM_URL = "/magi/council";
const DEFAULT_COUNCILLOR_IDS = ["caspar", "balthasar", "melchior"];

function normalizeError(err: unknown): string {
  if (err instanceof DOMException && err.name === "AbortError") {
    return "Request was aborted";
  }
  if (err instanceof Error) {
    return err.message;
  }
  return "Unexpected error while streaming";
}

function buildFrameKey(frame: SSEParsedFrame): string | null {
  if (frame.event === "message") {
    const data = frame.data as { delta?: unknown };
    if (typeof data.delta === "string") {
      return `delta|${data.delta}`;
    }
    return null;
  }

  return `done|${JSON.stringify(frame.data)}`;
}

async function* parseSSE(response: Response): AsyncGenerator<SSEParsedFrame> {
  const reader = response.body?.getReader();
  if (!reader) return;

  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    buffer = buffer.replace(/\r\n/g, "\n");

    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const rawFrame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);

      let eventName = "message";
      const dataLines: string[] = [];

      for (const line of rawFrame.split("\n")) {
        if (line.startsWith("event:")) {
          eventName = line.slice("event:".length).trim() || "message";
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice("data:".length).trimStart());
        }
      }

      const dataText = dataLines.join("\n").trim();
      if (!dataText) {
        boundary = buffer.indexOf("\n\n");
        continue;
      }

      try {
        const parsed = JSON.parse(dataText) as unknown;
        if (eventName === "done") {
          yield { event: "done", data: parsed as CouncilResolutionDone };
        } else {
          yield { event: "message", data: parsed };
        }
      } catch {
        // ignore malformed frame
      }

      boundary = buffer.indexOf("\n\n");
    }
  }

  const trailing = buffer.replace(/\r\n/g, "\n").trim();
  if (!trailing) return;

  let eventName = "message";
  const dataLines: string[] = [];

  for (const line of trailing.split("\n")) {
    if (line.startsWith("event:")) {
      eventName = line.slice("event:".length).trim() || "message";
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trimStart());
    }
  }

  const dataText = dataLines.join("\n").trim();
  if (!dataText) return;

  try {
    const parsed = JSON.parse(dataText) as unknown;
    if (eventName === "done") {
      yield { event: "done", data: parsed as CouncilResolutionDone };
    } else {
      yield { event: "message", data: parsed };
    }
  } catch {
    // ignore malformed trailing frame
  }
}

export function useSSEStream(options: UseSSEStreamOptions = {}): UseSSEStreamResult {
  const { streamUrl = DEFAULT_STREAM_URL, authToken } = options;

  const [isStreaming, setIsStreaming] = useState(false);
  const activeStreamIdRef = useRef(0);
  const activeAbortRef = useRef<AbortController | null>(null);
  const appliedFrameKeysRef = useRef<Set<string>>(new Set());

  const runStream = useCallback(
    async (req: CouncilStreamRequest, handlers: RunStreamHandlers = {}) => {
      const { onDelta, onDone, onError } = handlers;

      activeAbortRef.current?.abort();

      const controller = new AbortController();
      activeAbortRef.current = controller;
      activeStreamIdRef.current += 1;
      const streamId = activeStreamIdRef.current;
      appliedFrameKeysRef.current = new Set();
      setIsStreaming(true);

      try {
        const headers: Record<string, string> = {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        };

        const token = authToken ?? getToken();
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }

        const wireRequest = {
          thread_id: req.thread_id ?? req.threadId,
          user_message: req.user_message ?? req.userMessage,
          strategy: req.strategy,
          councillor_ids: req.councillor_ids ?? DEFAULT_COUNCILLOR_IDS,
        };

        const res = await fetch(streamUrl, {
          method: "POST",
          headers,
          body: JSON.stringify(wireRequest),
          signal: controller.signal,
        });

        if (controller.signal.aborted || streamId !== activeStreamIdRef.current) {
          return;
        }

        if (!res.ok) {
          onError?.(`Stream failed with status ${res.status}`, res.status);
          return;
        }

        for await (const frame of parseSSE(res)) {
          if (controller.signal.aborted || streamId !== activeStreamIdRef.current) {
            return;
          }

          const key = buildFrameKey(frame);
          if (key) {
            if (appliedFrameKeysRef.current.has(key)) {
              continue;
            }
            appliedFrameKeysRef.current.add(key);
          }

          if (frame.event === "done") {
            onDone?.(frame.data);
            continue;
          }

          const payload = frame.data as { delta?: unknown };
          if (typeof payload.delta === "string") {
            onDelta?.(payload.delta);
          }
        }
      } catch (err) {
        if (controller.signal.aborted || streamId !== activeStreamIdRef.current) {
          return;
        }
        onError?.(normalizeError(err));
      } finally {
        if (streamId === activeStreamIdRef.current) {
          setIsStreaming(false);
        }
      }
    },
    [authToken, streamUrl],
  );

  useEffect(() => {
    return () => {
      activeAbortRef.current?.abort();
    };
  }, []);

  return { isStreaming, runStream };
}
