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
  type Middleware,
} from "openapi-fetch";

import type { paths } from "./schema";
import { getToken } from "../shell/tokenHolder";

/**
 * Attaches `Authorization: Bearer <token>` to every outgoing request when a
 * token is present. The token is read synchronously from the shell's
 * `tokenHolder` (updated by the auth store) so the SDK never imports React
 * or the store. No per-route logic — this single hook authenticates every
 * gated call (dashboard/gnosis/knowsys/magi) uniformly.
 */
const authMiddleware: Middleware = {
  onRequest({ request }) {
    const token = getToken();
    if (token) {
      request.headers.set("Authorization", `Bearer ${token}`);
    }
    return request;
  },
};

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
  const client = createOpenApiClient<paths>({ baseUrl, ...rest });
  client.use(authMiddleware);
  return client;
}
