/**
 * Phase 9 UI (Slice P1) acceptance: the Dashboard store drives the single
 * read-only GET /api/v1/dashboard through the mocked SDK client.
 *
 *   - fetchDashboard GETs and stores the returned payload, clearing loading.
 *   - the failure path stores an error string and clears loading.
 *   - reset returns the slice to its initial shape.
 *
 * The SDK is mocked so tests never hit the network; the store still routes
 * every call through `createRigpaClient` (ADR-010).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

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

import { useDashboardStore } from "@/plugins/dashboard/store";

function samplePayload(overrides: Record<string, unknown> = {}) {
  return {
    user_id: "user-1",
    active_goals: [],
    recent_practice_sessions: [],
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
  };
}

beforeEach(() => {
  useDashboardStore.getState().reset();
  getMock.mockReset();
});

describe("dashboard store", () => {
  it("fetchDashboard GETs and stores the payload, clearing loading", async () => {
    const payload = samplePayload();
    getMock.mockResolvedValue({ data: payload, error: undefined });

    await useDashboardStore.getState().fetchDashboard();

    expect(getMock).toHaveBeenCalledWith("/api/v1/dashboard");
    const s = useDashboardStore.getState();
    expect(s.payload).toEqual(payload);
    expect(s.isLoading).toBe(false);
    expect(s.error).toBeNull();
    expect(s.lastFetchedAt).not.toBeNull();
  });

  it("stores an error string and clears loading on failure", async () => {
    getMock.mockResolvedValue({ data: undefined, error: { detail: "boom" } });

    await useDashboardStore.getState().fetchDashboard();

    const s = useDashboardStore.getState();
    expect(s.payload).toBeNull();
    expect(s.error).toBe("Failed to load dashboard.");
    expect(s.isLoading).toBe(false);
  });

  it("clears a prior error when a subsequent fetch succeeds", async () => {
    getMock.mockResolvedValueOnce({
      data: undefined,
      error: { detail: "boom" },
    });
    await useDashboardStore.getState().fetchDashboard();
    expect(useDashboardStore.getState().error).toBe("Failed to load dashboard.");

    getMock.mockResolvedValueOnce({ data: samplePayload(), error: undefined });
    await useDashboardStore.getState().fetchDashboard();

    const s = useDashboardStore.getState();
    expect(s.error).toBeNull();
    expect(s.payload).not.toBeNull();
  });

  it("reset returns the slice to its initial shape", async () => {
    useDashboardStore.setState({
      payload: samplePayload(),
      isLoading: true,
      error: "x",
      lastFetchedAt: "2026-07-02T12:00:00Z",
    });

    useDashboardStore.getState().reset();

    const s = useDashboardStore.getState();
    expect(s.payload).toBeNull();
    expect(s.isLoading).toBe(false);
    expect(s.error).toBeNull();
    expect(s.lastFetchedAt).toBeNull();
  });
});
