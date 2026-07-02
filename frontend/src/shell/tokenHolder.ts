// frontend/src/shell/tokenHolder.ts
//
// Lightweight module-level holder for the current access token.
//
// The SDK client's request middleware (see sdk/client.ts) must read the
// current bearer token synchronously, without importing React or the
// Zustand auth store (which would create a circular import: authStore →
// @sdk → client → authStore). The auth store owns the token lifecycle and
// pushes updates here via `setToken`; the client only reads via `getToken`.

let currentToken: string | null = null;

/** Read the current access token, or `null` when unauthenticated. */
export function getToken(): string | null {
  return currentToken;
}

/** Set (or clear, with `null`) the current access token. */
export function setToken(token: string | null): void {
  currentToken = token;
}
