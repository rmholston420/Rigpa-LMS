import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import ThreadSidebar from '@/plugins/magi/components/ThreadSidebar';
import { useMagiStore } from '@/plugins/magi/store';

vi.mock('@sdk', () => ({
  createRigpaClient: () => ({
    GET: vi.fn().mockResolvedValue({
      data: { messages: [], next_cursor: null },
      error: undefined,
    }),
  }),
}));

describe('ThreadSidebar history sidebar', () => {
  beforeEach(() => {
    useMagiStore.setState({
      currentThreadId: null,
      messages: [],
      historyCursor: null,
    } as any);
  });

  it('shows no active thread state', () => {
    render(<ThreadSidebar />);
    expect(screen.getByText(/No active thread/i)).toBeDefined();
  });

  it('shows empty thread state when active thread has no messages', () => {
    useMagiStore.setState({
      currentThreadId: 'thread-123',
      messages: [],
      historyCursor: null,
    } as any);

    render(<ThreadSidebar />);
    expect(screen.getByText(/No messages in this thread yet/i)).toBeDefined();
  });

  it('renders existing message history entries', () => {
    useMagiStore.setState({
      currentThreadId: 'thread-123',
      messages: [
        {
          id: 'm1',
          role: 'user',
          content: 'Question',
          evidenceRefs: [],
        },
        {
          id: 'm2',
          role: 'assistant',
          content: 'Answer',
          evidenceRefs: [],
        },
      ],
      historyCursor: null,
    } as any);

    const { container } = render(<ThreadSidebar />);
    const items = Array.from(container.querySelectorAll('li')).map((el) =>
      (el.textContent ?? '').replace(/\s+/g, ' ').trim()
    );

    expect(items).toContain('You: Question');
    expect(items).toContain('Council: Answer');
  });

  it('shows load older button when cursor exists', () => {
    useMagiStore.setState({
      currentThreadId: 'thread-123',
      messages: [
        {
          id: 'm1',
          role: 'user',
          content: 'Question',
          evidenceRefs: [],
        },
      ],
      historyCursor: 'cursor-1',
    } as any);

    render(<ThreadSidebar />);
    expect(screen.getByRole('button', { name: /Load older/i })).toBeDefined();
  });
});
