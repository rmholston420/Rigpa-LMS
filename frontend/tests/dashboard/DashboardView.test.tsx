/**
 * Phase 9 UI (Slice P1) acceptance: DashboardView behavior.
 *
 *   - renders the loading skeleton on first load, then every widget from a
 *     mock payload (health pills, EEG pill, stats, goals, practice).
 *   - empty active-goals / recent-practice lists render honest empty states.
 *   - nullable EEG quality + practice duration/quality render safely.
 *   - the failure path renders an error panel with a working Retry.
 *   - the ~45s auto-refresh interval clears on unmount (fake timers).
 *
 * The SDK is mocked so tests never hit the network; the view still routes
 * every call through the store's `createRigpaClient` path (ADR-010).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import DashboardView from "@/plugins/dashboard/views/DashboardView";
import { useDashboardStore } from "@/plugins/dashboard/store";

const { getMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
}));

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ GET: getMock }),
  };
});

beforeEach(() => {
  useDashboardStore.getState().reset();
  getMock.mockReset();
});

afterEach(() => {
  vi.clearAllMocks();
  vi.useRealTimers();
});

function payload(overrides: Record<string, unknown> = {}) {
  return {
    data: {
      user_id: "user-1",
      active_goals: [
        {
          id: "g-2",
          title: "Second goal",
          status: "active",
          priority: 2,
          updated_at: "2026-07-02T10:00:00Z",
        },
        {
          id: "g-1",
          title: "First goal",
          status: "degraded",
          priority: 1,
          updated_at: "2026-07-02T11:00:00Z",
        },
      ],
      recent_practice_sessions: [
        {
          id: "p-1",
          practice_type: "shamatha",
          duration_minutes: 20,
          quality_score: 4,
          created_at: "2026-07-02T09:00:00Z",
        },
      ],
      system_health: {
        database: "healthy",
        redis: "healthy",
        qdrant: "healthy",
        neo4j: "degraded",
        llm: "healthy",
        overall: "degraded",
      },
      eeg_status: { connected: true, session_active: false, quality: "good" },
      practice_streak_days: 5,
      total_goals_completed: 12,
      generated_at: "2026-07-02T12:00:00Z",
      ...overrides,
    },
    error: undefined,
  };
}

describe("DashboardView", () => {
  it("shows a loading skeleton on first load", async () => {
    useDashboardStore.setState({ isLoading: true, payload: null });
    getMock.mockResolvedValue(payload());
    render(<DashboardView />);
    expect(screen.getByTestId("dashboard-skeleton")).toBeInTheDocument();
    // Let the mount fetch resolve so we don't leak act() warnings.
    await waitFor(() =>
      expect(useDashboardStore.getState().payload).not.toBeNull(),
    );
  });

  it("renders all widgets once the payload loads", async () => {
    getMock.mockResolvedValue(payload());
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-system-health")).toBeInTheDocument(),
    );

    // System health: pills including Qdrant.
    const healthCard = screen.getByTestId("dashboard-system-health");
    expect(healthCard).toBeInTheDocument();
    expect(healthCard).toHaveTextContent("Qdrant");
    // EEG pill + nullable-safe quality.
    expect(screen.getByTestId("dashboard-eeg")).toBeInTheDocument();
    expect(screen.getByTestId("dashboard-eeg-quality")).toHaveTextContent(
      "good",
    );
    // Stats.
    expect(screen.getByTestId("dashboard-stats-row")).toHaveTextContent("5");
    expect(screen.getByTestId("dashboard-stats-row")).toHaveTextContent("12");
    // Goals sorted by priority (First goal has priority 1 → first row).
    const goalRows = screen.getAllByTestId("dashboard-goal-row");
    expect(goalRows).toHaveLength(2);
    expect(goalRows[0]).toHaveTextContent("First goal");
    expect(goalRows[1]).toHaveTextContent("Second goal");
    // Practice list.
    const practiceRows = screen.getAllByTestId("dashboard-practice-row");
    expect(practiceRows).toHaveLength(1);
    expect(practiceRows[0]).toHaveTextContent("shamatha");
    expect(practiceRows[0]).toHaveTextContent("20 min");
    expect(practiceRows[0]).toHaveTextContent("quality 4");
  });

  it("colors the EEG session pill green when active and muted when idle", async () => {
    getMock.mockResolvedValue(
      payload({
        eeg_status: { connected: true, session_active: true, quality: "good" },
      }),
    );
    const { unmount } = render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-eeg")).toBeInTheDocument(),
    );
    const activePills = within(
      screen.getByTestId("dashboard-eeg"),
    ).getAllByTestId("dashboard-status-pill");
    const activePill = activePills[activePills.length - 1];
    expect(activePill).toHaveTextContent("active");
    expect(activePill).toHaveStyle({
      background: "var(--color-success, #2d6a4f)",
    });

    unmount();
    useDashboardStore.getState().reset();
    getMock.mockResolvedValue(
      payload({
        eeg_status: { connected: true, session_active: false, quality: "good" },
      }),
    );
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-eeg")).toBeInTheDocument(),
    );
    const idlePills = within(
      screen.getByTestId("dashboard-eeg"),
    ).getAllByTestId("dashboard-status-pill");
    const idlePill = idlePills[idlePills.length - 1];
    expect(idlePill).toHaveTextContent("idle");
    expect(idlePill).toHaveStyle({ background: "var(--color-muted)" });
  });

  it("renders honest empty states for empty lists", async () => {
    getMock.mockResolvedValue(
      payload({ active_goals: [], recent_practice_sessions: [] }),
    );
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-goals-empty")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("dashboard-practice-empty")).toBeInTheDocument();
  });

  it("renders nullable EEG quality and practice fields safely", async () => {
    getMock.mockResolvedValue(
      payload({
        eeg_status: { connected: false, session_active: false, quality: null },
        recent_practice_sessions: [
          {
            id: "p-9",
            practice_type: "vipassana",
            duration_minutes: null,
            quality_score: null,
            created_at: "2026-07-02T08:00:00Z",
          },
        ],
      }),
    );
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-eeg-quality")).toBeInTheDocument(),
    );
    expect(screen.getByTestId("dashboard-eeg-quality")).toHaveTextContent("—");
    const row = screen.getByTestId("dashboard-practice-row");
    expect(row).toHaveTextContent("— min");
    expect(row).toHaveTextContent("quality —");
  });

  it("renders an error panel with a working Retry", async () => {
    getMock.mockResolvedValueOnce({ data: undefined, error: { detail: "x" } });
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-error")).toBeInTheDocument(),
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Failed to load dashboard.",
    );

    getMock.mockResolvedValueOnce(payload());
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    });
    await waitFor(() =>
      expect(screen.getByTestId("dashboard-system-health")).toBeInTheDocument(),
    );
  });

  it("fetches on mount, auto-refreshes on the interval, and clears it on unmount", async () => {
    vi.useFakeTimers();
    getMock.mockResolvedValue(payload());

    const { unmount } = render(<DashboardView />);

    // Mount fetch.
    await act(async () => {
      await Promise.resolve();
    });
    expect(getMock).toHaveBeenCalledTimes(1);

    // One ~45s interval tick → a second fetch.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(45_000);
    });
    expect(getMock).toHaveBeenCalledTimes(2);

    // Unmount clears the interval: no further fetches fire.
    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(45_000 * 3);
    });
    expect(getMock).toHaveBeenCalledTimes(2);
  });

  it("refreshes on demand via the Refresh button", async () => {
    getMock.mockResolvedValue(payload());
    render(<DashboardView />);

    await waitFor(() =>
      expect(screen.getByTestId("dashboard-system-health")).toBeInTheDocument(),
    );
    const callsAfterMount = getMock.mock.calls.length;

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Refresh dashboard" }));
    });
    expect(getMock.mock.calls.length).toBeGreaterThan(callsAfterMount);
  });
});
