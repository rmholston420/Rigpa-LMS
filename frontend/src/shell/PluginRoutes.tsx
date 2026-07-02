/**
 * Renders the registered plugin routes into the shell router.
 *
 * Each plugin route is wrapped in a wrapper `<div>` that applies the
 * plugin's `designTokens` as inline CSS variables. That's the mechanism
 * that enforces "design-token overrides live in the plugin's route
 * subtree only" (ADR-010).
 */
import { Suspense, lazy, type ComponentType, type CSSProperties } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { listPlugins } from "./extensions";

/**
 * Default post-login landing route (Phase 9 UI, Slice P1). The index path
 * redirects to the Dashboard plugin route; this is the single place the
 * shell pins a default, leaving every plugin's own route table untouched.
 */
const DEFAULT_ROUTE = "/dashboard";

interface PluginScopeProps {
  designTokens?: Record<string, string>;
  children: React.ReactNode;
}

function PluginScope({ designTokens, children }: PluginScopeProps) {
  const style = (designTokens ?? {}) as CSSProperties;
  return <div style={style}>{children}</div>;
}

export function PluginRoutes() {
  const plugins = listPlugins();
  return (
    <Routes>
      <Route
        path="/"
        element={<Navigate to={DEFAULT_ROUTE} replace />}
      />
      {plugins.flatMap((plugin) =>
        plugin.routes.map((route) => {
          const LazyView = lazy(
            route.lazy as () => Promise<{ default: ComponentType }>,
          );
          return (
            <Route
              key={`${plugin.name}:${route.path}`}
              path={route.path}
              element={
                <PluginScope designTokens={plugin.designTokens}>
                  <Suspense fallback={<div>Loading…</div>}>
                    <LazyView />
                  </Suspense>
                </PluginScope>
              }
            />
          );
        }),
      )}
    </Routes>
  );
}
