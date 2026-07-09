import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent, waitFor } from '@testing-library/react';
import * as useSSEStreamModule from '@/plugins/magi/hooks/useSSEStream';
import { ThreadSidebar } from '@/plugins/magi/components/ThreadSidebar';

describe('ThreadSidebar SSE UX', () => {
  it('shows lifecycle badge and calls runStream with streamUrl and authToken when start is clicked', async () => {
    const runStream = vi.fn().mockResolvedValue(undefined);

    const useSSEStreamSpy = vi
      .spyOn(useSSEStreamModule, 'useSSEStream')
      .mockReturnValue({ runStream } as any);

    const activeThreadId = 'thread-123';
    const authToken = 'fake-jwt-token';

    const onCouncillorReply = vi.fn();
    const onResolution = vi.fn();

    const { getByTestId } = render(
      <ThreadSidebar
        activeThreadId={activeThreadId}
        authToken={authToken}
        onCouncillorReply={onCouncillorReply}
        onResolution={onResolution}
      />
    );

    expect(useSSEStreamSpy).toHaveBeenCalledTimes(1);

    const stateBadge = getByTestId('magi-threadsidebar-state-badge');
    expect(stateBadge.textContent).toBe('Idle');

    const startButton = getByTestId('magi-threadsidebar-start-stream');

    fireEvent.click(startButton);

    await waitFor(() => {
      expect(runStream).toHaveBeenCalledTimes(1);
    });

    const [requestArg, callbacksArg] = runStream.mock.calls[0];

    expect(requestArg).toMatchObject({
      streamUrl: `/magi/council/threads/${activeThreadId}/stream`,
      authToken,
    });

    // Simulate councillor reply, resolution, and error callbacks
    expect(() =>
      callbacksArg.onCouncillorReply({ type: 'councillorreply' })
    ).not.toThrow();

    expect(() =>
      callbacksArg.onResolution({ type: 'resolution' })
    ).not.toThrow();

    expect(() => callbacksArg.onError(new Error('test'))).not.toThrow();
  });

  it('shows error message and retry label when stream fails', async () => {
    const runStream = vi
      .fn()
      .mockRejectedValueOnce(new Error('network error'));

    vi.spyOn(useSSEStreamModule, 'useSSEStream').mockReturnValue({
      runStream,
    } as any);

    const activeThreadId = 'thread-err';
    const authToken = 'fake-jwt-token';

    const { getByTestId, findByTestId } = render(
      <ThreadSidebar
        activeThreadId={activeThreadId}
        authToken={authToken}
      />
    );

    const startButton = getByTestId('magi-threadsidebar-start-stream');

    fireEvent.click(startButton);

    await findByTestId('magi-threadsidebar-error-message');

    const stateBadge = getByTestId('magi-threadsidebar-state-badge');
    expect(stateBadge.textContent).toBe('Error');

    expect(startButton.textContent).toBe('Retry stream');
  });
});
