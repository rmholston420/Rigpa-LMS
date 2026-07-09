import { useMemo, useState } from 'react';
import { useSSEStream } from '@/plugins/magi/hooks/useSSEStream';

/**
 * This wiring assumes the current useSSEStream signature:
 *   const { runStream } = useSSEStream();
 * where runStream(request, callbacks) -> Promise<void>.
 * It does NOT change the hook contract; it only uses it.
 */

type ThreadId = string;

type ThreadSidebarProps = {
  // Optional, to keep ChatPane usage (<ThreadSidebar />) valid.
  activeThreadId?: ThreadId | null;
  // Optional: if you already derive auth token from context/store,
  // replace this prop with whatever source you use in ChatPane.
  authToken?: string | null;
  // Called when new councillor replies arrive so parent can append.
  onCouncillorReply?: (threadId: ThreadId, reply: unknown) => void;
  // Called when a thread resolution arrives.
  onResolution?: (threadId: ThreadId, resolution: unknown) => void;
};

type StreamStateBadgeProps = {
  isStreaming: boolean;
  error: Error | null;
};

function StreamStateBadge(props: StreamStateBadgeProps) {
  const { isStreaming, error } = props;

  if (error) {
    return (
      <span
        data-testid="magi-threadsidebar-state-error"
        style={{ color: '#b91c1c', fontSize: '0.75rem' }}
      >
        Magi stream error
      </span>
    );
  }

  if (isStreaming) {
    return (
      <span
        data-testid="magi-threadsidebar-state-streaming"
        style={{ color: '#047857', fontSize: '0.75rem' }}
      >
        Streaming…
      </span>
    );
  }

  return (
    <span
      data-testid="magi-threadsidebar-state-idle"
      style={{ color: '#4b5563', fontSize: '0.75rem' }}
    >
      Idle
    </span>
  );
}

export function ThreadSidebar(props: ThreadSidebarProps) {
  const {
    activeThreadId = null,
    authToken,
    onCouncillorReply,
    onResolution,
  } = props;

  const [isStreaming, setIsStreaming] = useState(false);
  const [streamError, setStreamError] = useState<Error | null>(null);

  const { runStream } = useSSEStream();

  // Derive streamUrl from the active thread, or null if none.
  const streamUrl = useMemo(() => {
    if (!activeThreadId) return null;
    // IMPORTANT: adjust this to match your actual SSE URL.
    // It should align with what ChatPane uses.
    return `/magi/council/threads/${activeThreadId}/stream`;
  }, [activeThreadId]);

  // For now, ThreadSidebar only tracks state; actual invocation of runStream
  // (e.g., when a thread becomes active) should be done where appropriate
  // in your existing code. This wiring focuses on contract alignment.
  const handleStartStream = async () => {
    if (!streamUrl) return;
    setStreamError(null);
    setIsStreaming(true);

    try {
      await runStream(
        {
          streamUrl,
          authToken: authToken ?? undefined,
        } as any,
        {
          onCouncillorReply: (payload: unknown) => {
            if (activeThreadId && onCouncillorReply) {
              onCouncillorReply(activeThreadId, payload);
            }
          },
          onResolution: (payload: unknown) => {
            if (activeThreadId && onResolution) {
              onResolution(activeThreadId, payload);
            }
          },
          onError: (err: unknown) => {
            const error =
              err instanceof Error ? err : new Error('Unknown Magi SSE error');
            setStreamError(error);
          },
        } as any
      );
    } catch (err) {
      const error =
        err instanceof Error ? err : new Error('Magi SSE stream failed');
      setStreamError(error);
    } finally {
      setIsStreaming(false);
    }
  };

  return (
    <aside
      aria-label="Magi Thread Sidebar"
      data-testid="magi-threadsidebar"
      style={{
        display: 'flex',
        flexDirection: 'column',
        padding: '0.75rem',
        gap: '0.5rem',
        borderLeft: '1px solid rgba(0,0,0,0.05)',
      }}
    >
      <header
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '0.5rem',
        }}
      >
        <span
          style={{
            fontSize: '0.875rem',
            fontWeight: 600,
          }}
        >
          Magi Threads
        </span>
        <StreamStateBadge isStreaming={isStreaming} error={streamError} />
      </header>

      <div
        style={{
          fontSize: '0.75rem',
          color: '#4b5563',
          display: 'flex',
          flexDirection: 'column',
          gap: '0.5rem',
        }}
      >
        <button
          type="button"
          onClick={handleStartStream}
          disabled={!activeThreadId || isStreaming}
          data-testid="magi-threadsidebar-start-stream"
          style={{
            alignSelf: 'flex-start',
            fontSize: '0.75rem',
            padding: '0.25rem 0.5rem',
            borderRadius: '0.375rem',
            border: '1px solid rgba(0,0,0,0.08)',
            backgroundColor: '#f9fafb',
            cursor: !activeThreadId || isStreaming ? 'not-allowed' : 'pointer',
          }}
        >
          {isStreaming ? 'Streaming…' : 'Start Magi stream'}
        </button>

        <span data-testid="magi-threadsidebar-body-placeholder">
          ThreadSidebar SSE wiring in place; UX polish tracked in #82.
        </span>
      </div>
    </aside>
  );
}

export default ThreadSidebar;
