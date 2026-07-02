/**
 * Rigpa-LMS kernel shell root.
 *
 * Boots the router, mounts the plugin route table, and renders a
 * minimal nav strip built from the registered plugins. Views themselves
 * are lazy chunks — see shell/PluginRoutes.tsx.
 */
import { BrowserRouter, NavLink } from "react-router-dom";
import { listPlugins } from "./shell/extensions";
import { PluginRoutes } from "./shell/PluginRoutes";

// Side-effect import: each plugin's index.ts calls registerPlugin() at
// module load. Adding an import here is the only place the kernel
// wires in a plugin's entry point.
import "./plugins/knowsys";
import "./plugins/magi";
import "./plugins/gnosis";
import "./plugins/dashboard";

export function App() {
  const plugins = listPlugins();
  return (
    <BrowserRouter>
      <div style={{ display: "flex", minHeight: "100vh" }}>
        <nav
          style={{
            width: 200,
            padding: "var(--space-4)",
            borderRight: "1px solid var(--color-border)",
          }}
        >
          <h1 style={{ fontSize: 18, margin: "0 0 var(--space-4) 0" }}>
            Rigpa-LMS
          </h1>
          <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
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
        </nav>
        <main style={{ flex: 1, padding: "var(--space-6)" }}>
          <PluginRoutes />
        </main>
      </div>
    </BrowserRouter>
  );
}
