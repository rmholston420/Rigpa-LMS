/**
 * Shell authentication store (Zustand).
 *
 * Lives in the shell — not a plugin — and is the single owner of the
 * access-token lifecycle. All network calls flow through the generated SDK
 * (`@sdk`, ADR-010: no hand-rolled API contracts). The token is mirrored
 * into `tokenHolder` so the SDK's request middleware can attach the
 * `Authorization` header synchronously without importing this store.
 *
 * The token is persisted to `localStorage` under `rigpa.token`; `restore()`
 * rehydrates it on app mount and validates it against `GET /auth/me`,
 * clearing it on 401.
 */
import { create } from "zustand";
import { createRigpaClient, type components } from "@sdk";
import { getToken, setToken } from "./tokenHolder";

export type UserResponse = components["schemas"]["UserResponse"];

export const TOKEN_STORAGE_KEY = "rigpa.token";

const client = createRigpaClient({ baseUrl: "" });

export interface RegisterInput {
  email: string;
  username: string;
  display_name: string;
  password: string;
}

export interface AuthState {
  namespace: "auth";
  token: string | null;
  user: UserResponse | null;
  isLoading: boolean;
  error: string | null;

  login: (email: string, password: string) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => void;
  restore: () => Promise<void>;
}

/** Read the current token synchronously (used by the SDK middleware). */
export { getToken };

function persistToken(token: string): void {
  setToken(token);
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // localStorage may be unavailable (private mode / SSR); the in-memory
    // holder still authenticates the session.
  }
}

function clearToken(): void {
  setToken(null);
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore — see persistToken.
  }
}

function readPersistedToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  namespace: "auth",
  token: null,
  user: null,
  isLoading: false,
  error: null,

  login: async (email, password) => {
    set({ isLoading: true, error: null });
    const { data, error } = await client.POST("/api/v1/auth/login", {
      body: { email, password },
    });
    if (error !== undefined || data === undefined) {
      clearToken();
      set({
        isLoading: false,
        token: null,
        user: null,
        error: "Invalid email or password.",
      });
      return;
    }
    persistToken(data.access_token);
    const me = await client.GET("/api/v1/auth/me");
    if (me.error !== undefined || me.data === undefined) {
      clearToken();
      set({
        isLoading: false,
        token: null,
        user: null,
        error: "Failed to load account after login.",
      });
      return;
    }
    set({
      isLoading: false,
      token: data.access_token,
      user: me.data,
      error: null,
    });
  },

  register: async (input) => {
    set({ isLoading: true, error: null });
    const { error } = await client.POST("/api/v1/auth/register", {
      body: input,
    });
    if (error !== undefined) {
      set({
        isLoading: false,
        error: "Registration failed. Check your details and try again.",
      });
      return;
    }
    // Registration succeeded — auto-login with the same credentials.
    await useAuthStore.getState().login(input.email, input.password);
  },

  logout: () => {
    clearToken();
    set({ token: null, user: null, error: null, isLoading: false });
  },

  restore: async () => {
    const persisted = readPersistedToken();
    if (!persisted) {
      set({ token: null, user: null });
      return;
    }
    set({ isLoading: true });
    setToken(persisted);
    const { data, error } = await client.GET("/api/v1/auth/me");
    if (error !== undefined || data === undefined) {
      clearToken();
      set({ isLoading: false, token: null, user: null });
      return;
    }
    set({ isLoading: false, token: persisted, user: data, error: null });
  },
}));

// ---- Documented selectors (external consumers only through these) ----

export const selectAuthToken = (s: AuthState) => s.token;
export const selectAuthUser = (s: AuthState) => s.user;
export const selectAuthIsLoading = (s: AuthState) => s.isLoading;
export const selectAuthError = (s: AuthState) => s.error;
export const selectIsAuthenticated = (s: AuthState) =>
  s.token !== null && s.user !== null;
