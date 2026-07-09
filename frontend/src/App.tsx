/**
 * Rigpa-LMS kernel shell root.
 *
 * Boots the router, mounts the plugin route table, and renders a
 * minimal nav strip built from the registered plugins. Views themselves
 * are lazy chunks — see shell/PluginRoutes.tsx.
 *
 * On mount the shell calls `authStore.restore()` once to rehydrate any
 * persisted token (validated against GET /auth/me) before rendering the
 * guarded routes; a brief "Loading…" is shown while that resolves. The nav
 * strip (and its Logout control) only render for authenticated users.
 */
import { useEffect, useState } from "react";
import { BrowserRouter, NavLink, useNavigate } from "react-router-dom";
import { Moon, Sun } from "lucide-react";
import { listPlugins } from "./shell/extensions";
import { PluginRoutes } from "./shell/PluginRoutes";
import { selectIsAuthenticated, useAuthStore } from "./shell/authStore";
import { selectTheme, useThemeStore } from "./shell/themeStore";

// Side-effect import: each plugin's index.ts calls registerPlugin() at
// module load. Adding an import here is the only place the kernel
// wires in a plugin's entry point.
import "./plugins/knowsys";
import "./plugins/magi";
import "./plugins/gnosis";
import "./plugins/dashboard";
import "./plugins/governance";

function ThemeToggle() {
  const theme = useThemeStore(selectTheme);
  const toggleTheme = useThemeStore((s) => s.toggleTheme);
  const isDark = theme === "dark";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      aria-pressed={isDark}
      data-testid="theme-toggle"
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "var(--space-2)",
        marginTop: "var(--space-2)",
        padding: "var(--space-2) 0",
        justifyContent: "center",
        background: "none",
        border: "1px solid var(--color-border)",
        borderRadius: 4,
        color: "var(--color-fg)",
        cursor: "pointer",
      }}
    >
      {isDark ? <Sun aria-hidden size={16} /> : <Moon aria-hidden size={16} />}
      {isDark ? "Light" : "Dark"}
    </button>
  );
}

function Shell() {
  const navigate = useNavigate();
  const plugins = listPlugins();
  const isAuthenticated = useAuthStore(selectIsAuthenticated);
  const logout = useAuthStore((s) => s.logout);

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      {isAuthenticated && (
        <nav
          style={{
            width: 200,
            padding: "var(--space-4)",
            borderRight: "1px solid var(--color-border)",
            display: "flex",
            flexDirection: "column",
          }}
        >
          <h1 style={{ fontSize: 18, margin: "0 0 var(--space-4) 0" }}>
            Rigpa-LMS
          </h1>
          <ul style={{ listStyle: "none", padding: 0, margin: 0, flex: 1 }}>
            {plugins.flatMap((plugin) =>
              plugin.routes.map((route) => (
                <li key={`${plugin.name}:${route.path}`}>
                  <NavLink
                    to={route.path}
                    style={{
                      display: "block",
                      padding: "var(--space-2) 0",
                      color: "var(--color-fg)",
                      textDecoration: "none",
                    }}
                  >
                    {route.label}
                  </NavLink>
                </li>
              )),
            )}
          </ul>
          <button
            type="button"
            onClick={handleLogout}
            style={{
              marginTop: "var(--space-4)",
              padding: "var(--space-2) 0",
              background: "none",
              border: "1px solid var(--color-border)",
              borderRadius: 4,
              color: "var(--color-fg)",
              cursor: "pointer",
            }}
          >
            Log out
          </button>
          <ThemeToggle />
        </nav>
      )}
      <main style={{ flex: 1, padding: "var(--space-6)" }}>
        <PluginRoutes />
      </main>
    </div>
  );
}

export function App() {
  const restore = useAuthStore((s) => s.restore);
  const initTheme = useThemeStore((s) => s.initTheme);
  const [restored, setRestored] = useState(false);

  useEffect(() => {
    initTheme();
  }, [initTheme]);

  useEffect(() => {
    void restore().finally(() => setRestored(true));
  }, [restore]);

  // Hold rendering of the guarded routes until the initial token restore
  // completes — otherwise a returning authenticated user would briefly see
  // the login screen before /auth/me resolves.
  if (!restored) {
    return <div style={{ padding: "var(--space-6)" }}>Loading…</div>;
  }

  return (
    <BrowserRouter>
      <Shell />
    </BrowserRouter>
  );
}
