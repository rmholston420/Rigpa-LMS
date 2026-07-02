/**
 * Regression: the Vite dev proxy must forward BOTH `/api` (SDK REST calls)
 * and `/magi` (root-mounted POST /magi/council SSE). Without the `/magi`
 * rule the council request hits the dev server and 404s.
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
  it("declares proxy rules for both /api and /magi", () => {
    const proxyBlock = configSource.slice(configSource.indexOf("proxy:"));
    expect(proxyBlock).toMatch(/["']\/api["']\s*:/);
    expect(proxyBlock).toMatch(/["']\/magi["']\s*:/);
  });
});
