/**
 * Shell theme store (Zustand) — Slice UI-1.
 *
 * Owns the light/dark theme lifecycle for the whole app. Lives in the shell
 * (not a plugin), mirroring `authStore`'s pattern: a small `create()` store,
 * localStorage persistence, and documented selectors.
 *
 * The active theme is applied by setting `data-theme` on the document root
 * (`<html>`); `design/tokens.css` keys its dark overrides off that attribute,
 * so a single flip re-themes every plugin view. The choice is persisted to
 * `localStorage` under `rigpa.theme`; `initTheme()` rehydrates it on app
 * mount, falling back to the OS `prefers-color-scheme` when nothing is stored.
 */
import { create } from "zustand";

export type Theme = "light" | "dark";

export const THEME_STORAGE_KEY = "rigpa.theme";

function systemPrefersDark(): boolean {
  try {
    return (
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
    );
  } catch {
    return false;
  }
}

function readPersistedTheme(): Theme | null {
  try {
    const value = localStorage.getItem(THEME_STORAGE_KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null;
  }
}

function persistTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // localStorage may be unavailable (private mode / SSR); the in-memory
    // store still drives the current session's theme.
  }
}

/** Apply the theme to the document root so tokens.css can react to it. */
function applyTheme(theme: Theme): void {
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
}

/** Resolve the theme to use on first load: stored choice, else OS pref. */
function resolveInitialTheme(): Theme {
  return readPersistedTheme() ?? (systemPrefersDark() ? "dark" : "light");
}

export interface ThemeState {
  namespace: "theme";
  theme: Theme;
  /** Rehydrate from localStorage / OS pref and apply to the document root. */
  initTheme: () => void;
  /** Set an explicit theme, persist it, and apply it. */
  setTheme: (theme: Theme) => void;
  /** Flip between light and dark. */
  toggleTheme: () => void;
}

export const useThemeStore = create<ThemeState>((set, get) => ({
  namespace: "theme",
  // Resolve eagerly so the store's initial value matches the DOM even before
  // the App effect calls initTheme() (avoids a light→dark flash for returning
  // dark-mode users).
  theme: resolveInitialTheme(),

  initTheme: () => {
    const theme = resolveInitialTheme();
    applyTheme(theme);
    set({ theme });
  },

  setTheme: (theme) => {
    persistTheme(theme);
    applyTheme(theme);
    set({ theme });
  },

  toggleTheme: () => {
    get().setTheme(get().theme === "dark" ? "light" : "dark");
  },
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectTheme = (s: ThemeState) => s.theme;

/**
 * Resolve a semantic color token to its current computed value.
 *
 * Used by the `react-force-graph-2d` canvases (Knowsys BacklinkGraph, Gnosis
 * ArgumentGraph), whose node/link/background colors are set in JS props, not
 * CSS — so they can't inherit `data-theme` overrides automatically. Callers
 * read the live custom-property value here (subscribing to `selectTheme` so
 * they re-render on a theme flip). Falls back to the supplied hex when the
 * property can't be resolved (e.g. jsdom, where linked stylesheets aren't
 * applied), keeping the light-mode value as the deterministic default.
 */
export function readThemeColor(varName: string, fallback: string): string {
  try {
    if (typeof getComputedStyle !== "function") return fallback;
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue(varName)
      .trim();
    return value === "" ? fallback : value;
  } catch {
    return fallback;
  }
}
