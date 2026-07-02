import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, NavLink, useNavigate } from "react-router-dom";

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ GET: vi.fn(), POST: vi.fn() }),
  };
});

import { PluginRoutes } from "@/shell/PluginRoutes";
import {
  _resetRegistryForTests,
  listPlugins,
  registerPlugin,
} from "@/shell/extensions";
import { useAuthStore } from "@/shell/authStore";

function DashboardStub() {
  return <div>dashboard-stub</div>;
}
function GnosisStub() {
  return <div>gnosis-stub</div>;
}
function MagiStub() {
  return <div>magi-stub</div>;
}

// Deferred module loaders so we can control when the dynamic import resolves,
// mirroring real network-backed code-splitting (jsdom resolves microtasks too
// fast to expose the recreate-lazy-on-render regression otherwise).
function deferred<T>() {
  let resolve!: (v: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

const sampleUser = {
  id: "user-1",
  email: "z@example.com",
  username: "z",
  display_name: "Z",
  is_active: true,
  is_superuser: false,
  created_at: "2026-07-02T12:00:00Z",
  updated_at: "2026-07-02T12:00:00Z",
};

beforeEach(() => {
  _resetRegistryForTests();
  useAuthStore.setState({ token: "tok", user: sampleUser, isLoading: false, error: null });
});

/**
 * Faithful stand-in for App's Shell: it calls useNavigate() (as the real
 * Shell does for logout), which subscribes to location and therefore
 * re-renders on every client-side navigation — re-rendering PluginRoutes.
 */
function ShellLike() {
  useNavigate();
  return (
    <div>
      <nav>
        {listPlugins().flatMap((p) =>
          p.routes.map((r) => (
            <NavLink key={`${p.name}:${r.path}`} to={r.path}>
              {r.label}
            </NavLink>
          )),
        )}
      </nav>
      <main>
        <PluginRoutes />
      </main>
    </div>
  );
}

describe("shell sibling navigation with a useNavigate-subscribed parent", () => {
  it("renders the target plugin view when navigating between authenticated routes", async () => {
    // Dashboard resolves immediately; gnosis/magi are deferred to widen the
    // window during which a parent re-render can recreate their lazy().
    const gnosis = deferred<{ default: React.ComponentType }>();
    const magi = deferred<{ default: React.ComponentType }>();

    registerPlugin({
      name: "dashboard",
      stateNamespace: "dashboard",
      routes: [{ path: "/dashboard", label: "Dashboard", icon: "x", lazy: async () => ({ default: DashboardStub }) }],
    });
    registerPlugin({
      name: "gnosis",
      stateNamespace: "gnosis",
      routes: [{ path: "/gnosis", label: "Research", icon: "x", lazy: () => gnosis.promise }],
    });
    registerPlugin({
      name: "magi",
      stateNamespace: "magi",
      routes: [{ path: "/magi", label: "Magi", icon: "x", lazy: () => magi.promise }],
    });

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ShellLike />
      </MemoryRouter>,
    );

    expect(await screen.findByText("dashboard-stub")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: "Research" }));
    // Resolve the module only after navigation has kicked off.
    gnosis.resolve({ default: GnosisStub });
    await waitFor(() => expect(screen.getByText("gnosis-stub")).toBeInTheDocument());
    expect(screen.queryByText("dashboard-stub")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: "Magi" }));
    magi.resolve({ default: MagiStub });
    await waitFor(() => expect(screen.getByText("magi-stub")).toBeInTheDocument());
  });
});
