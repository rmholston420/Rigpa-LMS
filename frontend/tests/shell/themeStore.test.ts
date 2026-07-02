/**
 * Shell theme-store acceptance (Slice UI-1).
 *
 *   - initTheme() hydrates from a persisted choice when present.
 *   - initTheme() falls back to the OS `prefers-color-scheme` when unset.
 *   - setTheme() / toggleTheme() update the <html data-theme> attribute
 *     and persist the choice to localStorage.
 *   - readThemeColor() falls back to the supplied hex when the custom
 *     property can't be resolved (as in jsdom).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  readThemeColor,
  THEME_STORAGE_KEY,
  useThemeStore,
} from "@/shell/themeStore";

/** Install a matchMedia stub whose (prefers-color-scheme: dark) matches `dark`. */
function stubPrefersColorScheme(dark: boolean) {
  vi.stubGlobal(
    "matchMedia",
    (query: string) =>
      ({
        matches: dark && query.includes("dark"),
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList,
  );
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  stubPrefersColorScheme(false);
  useThemeStore.setState({ theme: "light" });
});

describe("theme store", () => {
  it("initializes from a persisted theme when present", () => {
    localStorage.setItem(THEME_STORAGE_KEY, "dark");

    useThemeStore.getState().initTheme();

    expect(useThemeStore.getState().theme).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("defaults to the system preference when nothing is persisted", () => {
    stubPrefersColorScheme(true);

    useThemeStore.getState().initTheme();

    expect(useThemeStore.getState().theme).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("defaults to light when unset and the system prefers light", () => {
    stubPrefersColorScheme(false);

    useThemeStore.getState().initTheme();

    expect(useThemeStore.getState().theme).toBe("light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("setTheme updates the document attribute and persists the choice", () => {
    useThemeStore.getState().setTheme("dark");

    expect(useThemeStore.getState().theme).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
  });

  it("toggleTheme flips light↔dark and persists each flip", () => {
    useThemeStore.getState().setTheme("light");

    useThemeStore.getState().toggleTheme();
    expect(useThemeStore.getState().theme).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");

    useThemeStore.getState().toggleTheme();
    expect(useThemeStore.getState().theme).toBe("light");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("readThemeColor returns the fallback when the property is unresolved", () => {
    // jsdom does not apply the linked stylesheet, so custom properties read
    // empty — the fallback (light-mode value) must be used.
    expect(readThemeColor("--graph-link", "#2d6a4f")).toBe("#2d6a4f");
  });

  it("readThemeColor returns an inline custom property when set", () => {
    document.documentElement.style.setProperty("--graph-link", "#123456");
    try {
      expect(readThemeColor("--graph-link", "#2d6a4f")).toBe("#123456");
    } finally {
      document.documentElement.style.removeProperty("--graph-link");
    }
  });
});
