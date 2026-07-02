/**
 * Shell route-guard acceptance.
 *
 *   - An unauthenticated visit to a plugin route (/dashboard) redirects to
 *     /login (the LoginView renders).
 *   - An authenticated visit to "/" redirects to the DEFAULT_ROUTE
 *     (/dashboard), preserving Slice P1 behaviour.
 *
 * The SDK is mocked so nothing hits the network; a stub plugin supplies a
 * /dashboard route so the authenticated redirect has a target to resolve.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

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
  registerPlugin,
} from "@/shell/extensions";
import { useAuthStore } from "@/shell/authStore";

function DashboardStub() {
  return <div>dashboard-stub</div>;
}

beforeEach(() => {
  _resetRegistryForTests();
  registerPlugin({
    name: "dashboard",
    stateNamespace: "dashboard",
    routes: [
      {
        path: "/dashboard",
        label: "Dashboard",
        icon: "LayoutDashboard",
        lazy: async () => ({ default: DashboardStub }),
      },
    ],
  });
  useAuthStore.setState({
    token: null,
    user: null,
    isLoading: false,
    error: null,
  });
});

const sampleUser = {
  id: "user-1",
  email: "zoe@example.com",
  username: "zoe",
  display_name: "Zoe",
  is_active: true,
  is_superuser: false,
  created_at: "2026-07-02T12:00:00Z",
  updated_at: "2026-07-02T12:00:00Z",
};

describe("route guard", () => {
  it("redirects an unauthenticated plugin-route visit to /login", async () => {
    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <PluginRoutes />
      </MemoryRouter>,
    );

    expect(
      await screen.findByRole("heading", { name: "Sign in" }),
    ).toBeInTheDocument();
  });

  it("redirects an authenticated visit to / to the dashboard", async () => {
    useAuthStore.setState({ token: "tok", user: sampleUser });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <PluginRoutes />
      </MemoryRouter>,
    );

    expect(await screen.findByText("dashboard-stub")).toBeInTheDocument();
  });
});
