import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent, waitFor } from '@testing-library/react';
import * as useSSEStreamModule from '@/plugins/magi/hooks/useSSEStream';
import { ThreadSidebar } from '@/plugins/magi/components/ThreadSidebar';

describe('ThreadSidebar SSE wiring', () => {
  it('invokes runStream with streamUrl and authToken for active thread when start is clicked', async () => {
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

    expect(() =>
      callbacksArg.onCouncillorReply({ type: 'councillorreply' })
    ).not.toThrow();

    expect(() =>
      callbacksArg.onResolution({ type: 'resolution' })
    ).not.toThrow();

    expect(() => callbacksArg.onError(new Error('test'))).not.toThrow();
  });
});
