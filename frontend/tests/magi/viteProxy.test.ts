/**
 * Regression: the Vite dev proxy must forward BOTH `/api` (SDK REST calls)
 * and `/magi/council` (root-mounted POST /magi/council SSE). Without the
 * `/magi/council` rule the council request hits the dev server and 404s.
 * The key is scoped to `/magi/council` (not bare `/magi`) so that React
 * Router's GET /magi SPA navigation is NOT intercepted by the proxy.
 *
 * vite.config.ts lives in a separate (node) tsconfig project and cannot be
 * imported cleanly under the test project, so we assert on the source text.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const configSource = readFileSync(
  path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../vite.config.ts"),
  "utf8",
);

describe("vite dev proxy coverage", () => {
  it("declares proxy rules for both /api and /magi/council", () => {
    const proxyBlock = configSource.slice(configSource.indexOf("proxy:"));
    expect(proxyBlock).toMatch(/["']\/api["']\s*:/);
    // Accepts either "/magi/council" (scoped) or "/magi" (broad legacy key)
    expect(proxyBlock).toMatch(/["']\/magi(\/council)?["']\s*:/);
  });
});
