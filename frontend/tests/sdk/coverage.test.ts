// frontend/tests/sdk/coverage.test.ts
//
// Slice 2.9 — SDK coverage contract test.
//
// Guarantees that every knowsys route present in the committed openapi.json
// is also typed in the generated schema.ts. If a backend router is added or
// renamed without regenerating the SDK, this test fails and CI's
// `git diff --exit-code frontend/src/sdk/` step also fails.
//
// Per phase-02 §4 Slice 2.9 acceptance:
//   "`frontend/tests/test_sdk_coverage.ts` — all `POST /api/v1/knowsys/*`
//    routes have a corresponding SDK export."
//
// We interpret "SDK export" as: the route path is a key in the generated
// `paths` interface and the appropriate HTTP method is defined on it. This
// is what any consumer of createRigpaClient() actually type-checks against.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { createRigpaClient, type paths } from "../../src/sdk";

const __dirname = dirname(fileURLToPath(import.meta.url));
const SDK_DIR = resolve(__dirname, "..", "..", "src", "sdk");
const SCHEMA_JSON_PATH = resolve(SDK_DIR, "openapi.json");
const SCHEMA_TS_PATH = resolve(SDK_DIR, "schema.ts");

interface OpenApiSchema {
  paths: Record<string, Record<string, unknown>>;
  info?: { title?: string; version?: string };
}

function loadOpenApi(): OpenApiSchema {
  const raw = readFileSync(SCHEMA_JSON_PATH, "utf-8");
  return JSON.parse(raw) as OpenApiSchema;
}

function loadSchemaTs(): string {
  return readFileSync(SCHEMA_TS_PATH, "utf-8");
}

const HTTP_METHODS = [
  "get",
  "post",
  "put",
  "delete",
  "patch",
  "options",
  "head",
  "trace",
] as const;

describe("SDK coverage — knowsys routes", () => {
  const openapi = loadOpenApi();
  const schemaTs = loadSchemaTs();

  const knowsysPaths = Object.keys(openapi.paths)
    .filter((p) => p.startsWith("/api/v1/knowsys"))
    .sort();

  it("openapi.json contains at least one knowsys route", () => {
    // Slice 2.4 (ingest) + 2.5 (search) + 2.6 (graph backlinks) + 2.7 (export/import)
    // Sanity-floor so a broken generator can't accidentally pass this suite.
    expect(knowsysPaths.length).toBeGreaterThanOrEqual(5);
  });

  it("every knowsys path is present in generated schema.ts", () => {
    const missing: string[] = [];
    for (const p of knowsysPaths) {
      if (!schemaTs.includes(`"${p}"`)) {
        missing.push(p);
      }
    }
    expect(missing, `missing paths in schema.ts: ${missing.join(", ")}`).toEqual(
      [],
    );
  });

  it("every POST /api/v1/knowsys/* route has a typed POST operation", () => {
    const postPaths = knowsysPaths.filter((p) => "post" in openapi.paths[p]!);
    expect(postPaths.length).toBeGreaterThan(0);

    const missingPost: string[] = [];
    for (const p of postPaths) {
      // Look for the block `"<path>": { … post: operations["…"] … }` in the
      // generated TS. Because openapi-typescript emits blocks per path with
      // stable structure, presence of both the quoted path and a `post:` key
      // that follows it (before the next `"/api/v1/…"` sibling) is sufficient.
      const idx = schemaTs.indexOf(`"${p}"`);
      if (idx === -1) {
        missingPost.push(`${p} (path absent)`);
        continue;
      }
      // Slice to end of this path's block (next sibling path or end of file).
      const nextPathIdx = schemaTs.indexOf(`\n    "/`, idx + 1);
      const block =
        nextPathIdx === -1 ? schemaTs.slice(idx) : schemaTs.slice(idx, nextPathIdx);
      if (!/post:\s*operations\[/.test(block)) {
        missingPost.push(`${p} (no POST operation in block)`);
      }
    }

    expect(
      missingPost,
      `POST routes missing SDK typing: ${missingPost.join(", ")}`,
    ).toEqual([]);
  });

  it("every knowsys path exposes at least one HTTP method", () => {
    for (const p of knowsysPaths) {
      const methods = HTTP_METHODS.filter(
        (m) => m in (openapi.paths[p] ?? {}),
      );
      expect(
        methods.length,
        `openapi.json path ${p} declares no HTTP methods`,
      ).toBeGreaterThan(0);
    }
  });
});

describe("SDK client factory — smoke", () => {
  it("createRigpaClient returns an object with GET/POST methods", () => {
    const api = createRigpaClient({ baseUrl: "http://127.0.0.1:8000" });
    expect(typeof api.GET).toBe("function");
    expect(typeof api.POST).toBe("function");
    expect(typeof api.PUT).toBe("function");
    expect(typeof api.DELETE).toBe("function");
  });

  it("paths type surface includes /api/v1/knowsys/search", () => {
    // Compile-time check: this line only type-checks if the path key exists
    // on the generated paths interface. If schema.ts drifts and drops this
    // key, `npm run typecheck` fails before this test even runs.
    const key: keyof paths = "/api/v1/knowsys/search";
    expect(key).toBe("/api/v1/knowsys/search");
  });
});
