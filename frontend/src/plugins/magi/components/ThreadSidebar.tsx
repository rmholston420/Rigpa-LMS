import { useMemo, useState } from 'react';
import { useSSEStream } from '@/plugins/magi/hooks/useSSEStream';

type ThreadId = string;

type ThreadSidebarProps = {
  activeThreadId?: ThreadId | null;
  authToken?: string | null;
  onCouncillorReply?: (threadId: ThreadId, reply: unknown) => void;
  onResolution?: (threadId: ThreadId, resolution: unknown) => void;
};

type StreamLifecycleState =
  | 'idle'
  | 'connecting'
  | 'streaming'
  | 'done'
  | 'error';

type StreamStateBadgeProps = {
  lifecycle: StreamLifecycleState;
};

function StreamStateBadge(props: StreamStateBadgeProps) {
  const { lifecycle } = props;

  const labelMap: Record<StreamLifecycleState, string> = {
    idle: 'Idle',
    connecting: 'Connecting…',
    streaming: 'Streaming…',
    done: 'Done',
    error: 'Error',
  };

  const colorMap: Record<StreamLifecycleState, string> = {
    idle: '#4b5563',
    connecting: '#0f766e',
    streaming: '#047857',
    done: '#4b5563',
    error: '#b91c1c',
  };

  return (
    <span
      data-testid="magi-threadsidebar-state-badge"
      style={{
        color: colorMap[lifecycle],
        fontSize: '0.75rem',
        borderRadius: '9999px',
        border: '1px solid rgba(0,0,0,0.06)',
        padding: '0.125rem 0.5rem',
      }}
    >
      {labelMap[lifecycle]}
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

  const [lifecycle, setLifecycle] = useState<StreamLifecycleState>('idle');
  const [lastError, setLastError] = useState<Error | null>(null);

  const { runStream } = useSSEStream();

  const streamUrl = useMemo(() => {
    if (!activeThreadId) return null;
    return `/magi/council/threads/${activeThreadId}/stream`;
  }, [activeThreadId]);

  const canStart = !!activeThreadId && lifecycle !== 'connecting';

  const handleStartOrRetry = async () => {
    if (!streamUrl) return;

    setLastError(null);
    setLifecycle('connecting');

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
            setLifecycle('streaming');
          },
          onResolution: (payload: unknown) => {
            if (activeThreadId && onResolution) {
              onResolution(activeThreadId, payload);
            }
            setLifecycle('done');
          },
          onError: (err: unknown) => {
            const error =
              err instanceof Error ? err : new Error('Unknown Magi SSE error');
            setLastError(error);
            setLifecycle('error');
          },
        } as any
      );
    } catch (err) {
      const error =
        err instanceof Error ? err : new Error('Magi SSE stream failed');
      setLastError(error);
      setLifecycle('error');
    }
  };

  const buttonLabel =
    lifecycle === 'error'
      ? 'Retry stream'
      : lifecycle === 'connecting'
      ? 'Connecting…'
      : lifecycle === 'streaming'
      ? 'Streaming…'
      : 'Start Magi stream';

  const isButtonDisabled =
    !canStart || lifecycle === 'streaming' || lifecycle === 'done';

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
        <StreamStateBadge lifecycle={lifecycle} />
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
          onClick={handleStartOrRetry}
          disabled={isButtonDisabled}
          data-testid="magi-threadsidebar-start-stream"
          style={{
            alignSelf: 'flex-start',
            fontSize: '0.75rem',
            padding: '0.25rem 0.5rem',
            borderRadius: '0.375rem',
            border: '1px solid rgba(0,0,0,0.08)',
            backgroundColor: '#f9fafb',
            cursor: isButtonDisabled ? 'not-allowed' : 'pointer',
          }}
        >
          {buttonLabel}
        </button>

        {lastError && (
          <span
            data-testid="magi-threadsidebar-error-message"
            style={{ color: '#b91c1c' }}
          >
            Magi stream error. You can retry.
          </span>
        )}

        <span data-testid="magi-threadsidebar-body-placeholder">
          ThreadSidebar SSE wiring and UX in place; further polish tracked in #82.
        </span>
      </div>
    </aside>
  );
}

export default ThreadSidebar;
