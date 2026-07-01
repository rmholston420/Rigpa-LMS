// frontend/src/sdk/client.ts
//
// Slice 2.9 — Rigpa-LMS typed HTTP client.
//
// Thin factory over openapi-fetch. The `paths` type is generated from the
// backend's openapi.json (see schema.ts); this file itself is hand-written but
// deliberately trivial: it MUST NOT contain per-route logic. All type-safety
// flows through the generated `paths` type.
//
// Consumers (per-plugin UIs, kernel shell) create one client and use its
// `.GET("/api/v1/…")` / `.POST(…)` methods. openapi-fetch enforces path,
// method, query, request body, and response types against the schema at
// compile time.
//
// See ADR-010 (integration plan §10) — "One TypeScript SDK is generated from
// openapi.json at build time; all plugin UIs consume it (no hand-rolled API
// clients)."

import createOpenApiClient, {
  type Client,
  type ClientOptions,
} from "openapi-fetch";

import type { paths } from "./schema";

export type RigpaClient = Client<paths>;

export interface RigpaClientOptions extends Omit<ClientOptions, "baseUrl"> {
  /**
   * Absolute base URL for the Rigpa-LMS backend. Typically
   * `http://127.0.0.1:8000` in development or `""` when the shell is served
   * from the same origin as the backend.
   */
  baseUrl: string;
}

/**
 * Create a typed Rigpa-LMS API client.
 *
 * Example:
 * ```ts
 * import { createRigpaClient } from "@sdk";
 *
 * const api = createRigpaClient({ baseUrl: "http://127.0.0.1:8000" });
 * const { data, error } = await api.POST("/api/v1/knowsys/search", {
 *   body: { query: "meditation", limit: 20 },
 * });
 * ```
 */
export function createRigpaClient(options: RigpaClientOptions): RigpaClient {
  const { baseUrl, ...rest } = options;
  return createOpenApiClient<paths>({ baseUrl, ...rest });
}
