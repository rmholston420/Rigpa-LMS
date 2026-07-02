/**
 * Renders the registered plugin routes into the shell router.
 *
 * Each plugin route is wrapped in a wrapper `<div>` that applies the
 * plugin's `designTokens` as inline CSS variables. That's the mechanism
 * that enforces "design-token overrides live in the plugin's route
 * subtree only" (ADR-010).
 */
import {
  Suspense,
  lazy,
  type ComponentType,
  type CSSProperties,
  type LazyExoticComponent,
  type ReactElement,
} from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { listPlugins } from "./extensions";
import { LoginView } from "./auth/LoginView";
import { selectIsAuthenticated, useAuthStore } from "./authStore";

type RouteLoader = () => Promise<{ default: ComponentType }>;

/**
 * Cache of `lazy()` components keyed by each route's loader function.
 *
 * `<PluginRoutes>` re-renders on every client-side navigation (the shell
 * subscribes to the router location via `useNavigate`). Calling `lazy()`
 * inline during render would mint a fresh component type on each render,
 * whose module payload starts out unresolved — so navigating to a sibling
 * route would recreate its view as an unresolved lazy on the very render
 * meant to show it, and React would never commit the resolved module,
 * leaving the previous route's view mounted. Memoizing by loader keeps the
 * component identity stable so React can commit the resolved view.
 */
const lazyComponents = new Map<RouteLoader, LazyExoticComponent<ComponentType>>();

function getLazyComponent(loader: RouteLoader): LazyExoticComponent<ComponentType> {
  let component = lazyComponents.get(loader);
  if (component === undefined) {
    component = lazy(loader);
    lazyComponents.set(loader, component);
  }
  return component;
}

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

/**
 * Gate for authenticated routes. Unauthenticated visitors (no token/user)
 * are redirected to `/login`; the single wrapper covers every plugin route
 * plus the index redirect, so no per-plugin change is needed.
 */
function RequireAuth({ children }: { children: ReactElement }): ReactElement {
  const isAuthenticated = useAuthStore(selectIsAuthenticated);
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export function PluginRoutes() {
  const plugins = listPlugins();
  return (
    <Routes>
      <Route path="/login" element={<LoginView />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <Navigate to={DEFAULT_ROUTE} replace />
          </RequireAuth>
        }
      />
      {plugins.flatMap((plugin) =>
        plugin.routes.map((route) => {
          const LazyView = getLazyComponent(route.lazy as RouteLoader);
          return (
            <Route
              key={`${plugin.name}:${route.path}`}
              path={route.path}
              element={
                <RequireAuth>
                  <PluginScope designTokens={plugin.designTokens}>
                    <Suspense fallback={<div>Loading…</div>}>
                      <LazyView />
                    </Suspense>
                  </PluginScope>
                </RequireAuth>
              }
            />
          );
        }),
      )}
    </Routes>
  );
}
