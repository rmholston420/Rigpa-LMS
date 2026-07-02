/**
 * Dashboard · overview view.
 *
 * Read-only aggregate of the signed-in user's state, fetched through the
 * generated SDK — no hand-rolled fetch (ADR-010). The store's
 * `fetchDashboard` GETs /api/v1/dashboard on mount; a setInterval loop then
 * refreshes it on a low frequency (~45s). The interval clears on unmount and
 * an in-flight ref guards against overlapping fetches. A manual Refresh
 * button triggers the same fetch on demand.
 *
 * Visual lineage: the color-coded system-health bar, the neuro/EEG status
 * pill, and the headline stat cards are rebuilt from the archived Rigpa-v2
 * Shell widgets (SystemHealthBar, GUToEStatsWidget, NeuroStatusPill),
 * translated onto Rigpa's CSS design-token system (`--dashboard-accent` +
 * inline styles), matching the gnosis/knowsys/magi approach. No Tailwind.
 */
import { useEffect, useRef } from "react";
import { LayoutDashboard, RefreshCw } from "lucide-react";
import {
  selectDashboardError,
  selectDashboardIsLoading,
  selectDashboardLastFetchedAt,
  selectDashboardPayload,
  useDashboardStore,
  type DashboardPayload,
} from "@/plugins/dashboard/store";

const REFRESH_INTERVAL_MS = 45_000;

type SystemHealth = DashboardPayload["system_health"];
type EEGStatus = DashboardPayload["eeg_status"];
type ActiveGoal = DashboardPayload["active_goals"][number];
type PracticeSession = DashboardPayload["recent_practice_sessions"][number];

const ACCENT = "var(--dashboard-accent, var(--color-accent))";

// Color-coded status → token mapping (healthy / degraded / down).
const STATUS_COLOR: Record<string, string> = {
  healthy: "var(--color-success, #2d6a4f)",
  ok: "var(--color-success, #2d6a4f)",
  up: "var(--color-success, #2d6a4f)",
  connected: "var(--color-success, #2d6a4f)",
  active: "var(--color-success, #2d6a4f)",
  degraded: "var(--color-warning, #b7791f)",
  warning: "var(--color-warning, #b7791f)",
  down: "var(--color-danger, #b00020)",
  error: "var(--color-danger, #b00020)",
  disconnected: "var(--color-danger, #b00020)",
};

function statusColor(status: string): string {
  return STATUS_COLOR[status.toLowerCase()] ?? "var(--color-muted)";
}

function relativeTime(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return iso;
  const diffMs = Date.now() - then;
  const sec = Math.round(diffMs / 1000);
  if (sec < 60) return "just now";
  const min = Math.round(sec / 60);
  if (min < 60) return `${min}m ago`;
  const hr = Math.round(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.round(hr / 24);
  return `${day}d ago`;
}

const cardStyle: React.CSSProperties = {
  padding: "var(--space-4)",
  borderRadius: 8,
  border: "1px solid var(--color-border)",
  background: "var(--color-bg)",
};

function Card({
  title,
  children,
  testId,
}: {
  title: string;
  children: React.ReactNode;
  testId: string;
}) {
  return (
    <section data-testid={testId} style={cardStyle}>
      <h3
        style={{
          margin: "0 0 var(--space-3)",
          fontSize: "0.9rem",
          textTransform: "uppercase",
          letterSpacing: "0.04em",
          color: "var(--color-muted)",
        }}
      >
        {title}
      </h3>
      {children}
    </section>
  );
}

function StatusPill({ label, status }: { label: string; status: string }) {
  return (
    <span
      data-testid="dashboard-status-pill"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "var(--space-1)",
        padding: "2px var(--space-2)",
        borderRadius: 999,
        fontSize: "0.75rem",
        fontWeight: 600,
        color: "#fff",
        background: statusColor(status),
      }}
    >
      <span style={{ opacity: 0.85 }}>{label}</span>
      <span style={{ textTransform: "uppercase" }}>{status}</span>
    </span>
  );
}

function SystemHealthBar({ health }: { health: SystemHealth }) {
  const fields: Array<[string, string]> = [
    ["Database", health.database],
    ["Redis", health.redis],
    ["Qdrant", health.qdrant],
    ["Neo4j", health.neo4j],
    ["LLM", health.llm],
    ["Overall", health.overall],
  ];
  return (
    <Card title="System Health" testId="dashboard-system-health">
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "var(--space-2)",
        }}
      >
        {fields.map(([label, status]) => (
          <StatusPill key={label} label={label} status={status} />
        ))}
      </div>
    </Card>
  );
}

function EEGStatusPill({ eeg }: { eeg: EEGStatus }) {
  return (
    <Card title="Neuro / EEG" testId="dashboard-eeg">
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "var(--space-2)",
          alignItems: "center",
        }}
      >
        <StatusPill
          label="Device"
          status={eeg.connected ? "connected" : "disconnected"}
        />
        <StatusPill
          label="Session"
          status={eeg.session_active ? "active" : "idle"}
        />
        <span
          data-testid="dashboard-eeg-quality"
          style={{ color: "var(--color-muted)", fontSize: "0.85rem" }}
        >
          Quality: {eeg.quality ?? "—"}
        </span>
      </div>
    </Card>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div data-testid="dashboard-stat" style={cardStyle}>
      <div
        style={{ fontSize: "2rem", fontWeight: 700, color: ACCENT }}
      >
        {value}
      </div>
      <div style={{ color: "var(--color-muted)", fontSize: "0.85rem" }}>
        {label}
      </div>
    </div>
  );
}

function StatsRow({
  streakDays,
  goalsCompleted,
}: {
  streakDays: number;
  goalsCompleted: number;
}) {
  return (
    <div
      data-testid="dashboard-stats-row"
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
        gap: "var(--space-3)",
      }}
    >
      <StatCard label="Practice streak (days)" value={streakDays} />
      <StatCard label="Goals completed" value={goalsCompleted} />
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  return (
    <span
      style={{
        display: "inline-block",
        padding: "1px var(--space-2)",
        borderRadius: 999,
        fontSize: "0.7rem",
        fontWeight: 600,
        textTransform: "uppercase",
        letterSpacing: "0.03em",
        color: "#fff",
        background: statusColor(status),
      }}
    >
      {status}
    </span>
  );
}

function ActiveGoalsList({ goals }: { goals: ActiveGoal[] }) {
  const sorted = [...goals].sort((a, b) => a.priority - b.priority);
  return (
    <Card title="Active Goals" testId="dashboard-goals">
      {sorted.length === 0 ? (
        <p
          data-testid="dashboard-goals-empty"
          style={{ margin: 0, color: "var(--color-muted)" }}
        >
          No active goals.
        </p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {sorted.map((goal) => (
            <li
              key={goal.id}
              data-testid="dashboard-goal-row"
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "var(--space-2)",
                padding: "var(--space-2) 0",
                borderBottom: "1px solid var(--color-border)",
              }}
            >
              <span style={{ fontWeight: 500 }}>{goal.title}</span>
              <span
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-2)",
                }}
              >
                <StatusBadge status={goal.status} />
                <span
                  style={{
                    color: "var(--color-muted)",
                    fontSize: "0.8rem",
                  }}
                >
                  {relativeTime(goal.updated_at)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function RecentPracticeList({ sessions }: { sessions: PracticeSession[] }) {
  return (
    <Card title="Recent Practice" testId="dashboard-practice">
      {sessions.length === 0 ? (
        <p
          data-testid="dashboard-practice-empty"
          style={{ margin: 0, color: "var(--color-muted)" }}
        >
          No recent practice sessions.
        </p>
      ) : (
        <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
          {sessions.map((session) => (
            <li
              key={session.id}
              data-testid="dashboard-practice-row"
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: "var(--space-2)",
                padding: "var(--space-2) 0",
                borderBottom: "1px solid var(--color-border)",
              }}
            >
              <span style={{ fontWeight: 500 }}>{session.practice_type}</span>
              <span
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-3)",
                  color: "var(--color-muted)",
                  fontSize: "0.8rem",
                }}
              >
                <span>
                  {session.duration_minutes === null
                    ? "— min"
                    : `${session.duration_minutes} min`}
                </span>
                <span>
                  {session.quality_score === null
                    ? "quality —"
                    : `quality ${session.quality_score}`}
                </span>
                <span>{relativeTime(session.created_at)}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function LoadingSkeleton() {
  return (
    <div data-testid="dashboard-skeleton" aria-busy="true">
      {[0, 1, 2].map((i) => (
        <div
          key={i}
          style={{
            height: 72,
            marginBottom: "var(--space-3)",
            borderRadius: 8,
            border: "1px solid var(--color-border)",
            background:
              "linear-gradient(90deg, var(--color-bg), var(--color-border), var(--color-bg))",
            opacity: 0.6,
          }}
        />
      ))}
    </div>
  );
}

export default function DashboardView() {
  const payload = useDashboardStore(selectDashboardPayload);
  const isLoading = useDashboardStore(selectDashboardIsLoading);
  const error = useDashboardStore(selectDashboardError);
  const lastFetchedAt = useDashboardStore(selectDashboardLastFetchedAt);
  const store = useDashboardStore;

  // Guards against overlapping fetches: the interval skips a tick while a
  // request is already in flight.
  const inFlightRef = useRef(false);

  useEffect(() => {
    async function refresh() {
      if (inFlightRef.current) return;
      inFlightRef.current = true;
      try {
        await store.getState().fetchDashboard();
      } finally {
        inFlightRef.current = false;
      }
    }

    void refresh();
    const id = setInterval(() => {
      void refresh();
    }, REFRESH_INTERVAL_MS);

    return () => clearInterval(id);
  }, [store]);

  function handleRefresh() {
    if (inFlightRef.current) return;
    inFlightRef.current = true;
    void store
      .getState()
      .fetchDashboard()
      .finally(() => {
        inFlightRef.current = false;
      });
  }

  const firstLoad = isLoading && payload === null;

  return (
    <section aria-labelledby="dashboard-heading">
      <header
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
          marginBottom: "var(--space-4)",
        }}
      >
        <LayoutDashboard aria-hidden size={20} color={ACCENT} />
        <h2 id="dashboard-heading" style={{ margin: 0 }}>
          Dashboard
        </h2>
        <span
          data-testid="dashboard-generated-at"
          style={{
            marginLeft: "auto",
            color: "var(--color-muted)",
            fontSize: "0.8rem",
          }}
        >
          {payload !== null
            ? `Updated ${relativeTime(payload.generated_at)}`
            : lastFetchedAt !== null
              ? `Updated ${relativeTime(lastFetchedAt)}`
              : ""}
        </span>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={isLoading}
          aria-label="Refresh dashboard"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "var(--space-1)",
            padding: "var(--space-2) var(--space-3)",
            borderRadius: 6,
            border: `1px solid ${ACCENT}`,
            background: isLoading ? "var(--color-muted)" : ACCENT,
            color: "#fff",
            cursor: isLoading ? "not-allowed" : "pointer",
          }}
        >
          <RefreshCw aria-hidden size={14} />
          Refresh
        </button>
      </header>

      {firstLoad ? (
        <LoadingSkeleton />
      ) : error !== null && payload === null ? (
        <div
          role="alert"
          data-testid="dashboard-error"
          style={{
            padding: "var(--space-4)",
            borderRadius: 8,
            border: "1px solid var(--color-danger, #b00020)",
            background: "var(--color-danger-surface, rgba(176, 0, 32, 0.06))",
            color: "var(--color-danger, #b00020)",
          }}
        >
          <p style={{ margin: "0 0 var(--space-3)" }}>{error}</p>
          <button
            type="button"
            onClick={handleRefresh}
            style={{
              padding: "var(--space-2) var(--space-4)",
              borderRadius: 6,
              border: "1px solid var(--color-danger, #b00020)",
              background: "transparent",
              color: "inherit",
              cursor: "pointer",
            }}
          >
            Retry
          </button>
        </div>
      ) : payload !== null ? (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "var(--space-4)",
          }}
        >
          <SystemHealthBar health={payload.system_health} />
          <EEGStatusPill eeg={payload.eeg_status} />
          <StatsRow
            streakDays={payload.practice_streak_days}
            goalsCompleted={payload.total_goals_completed}
          />
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
              gap: "var(--space-4)",
            }}
          >
            <ActiveGoalsList goals={payload.active_goals} />
            <RecentPracticeList
              sessions={payload.recent_practice_sessions}
            />
          </div>
        </div>
      ) : null}
    </section>
  );
}
