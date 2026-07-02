/**
 * Shell auth-store acceptance.
 *
 *   - login success stores token + user and persists the token to localStorage.
 *   - login failure sets an error and leaves no token/user.
 *   - restore with a valid persisted token hydrates the user.
 *   - restore with a 401 clears the persisted token.
 *   - logout clears token, user, and localStorage.
 *
 * The SDK is mocked so tests never hit the network; the store still routes
 * every call through `createRigpaClient` (ADR-010).
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

const { getMock, postMock } = vi.hoisted(() => ({
  getMock: vi.fn(),
  postMock: vi.fn(),
}));

vi.mock("@sdk", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@sdk")>();
  return {
    ...actual,
    createRigpaClient: () => ({ GET: getMock, POST: postMock }),
  };
});

import { TOKEN_STORAGE_KEY, useAuthStore } from "@/shell/authStore";
import { getToken } from "@/shell/tokenHolder";

const sampleUser = {
  id: "user-1",
  email: "zoe@example.com",
  username: "zoe",
  display_name: "Zoe",
  is_active: true,
  is_superuser: false,
  created_at: "2026-07-02T12:00:00Z",
  updated_at: "2026-07-02T12:00:00Z",
};

beforeEach(() => {
  localStorage.clear();
  getMock.mockReset();
  postMock.mockReset();
  useAuthStore.setState({
    token: null,
    user: null,
    isLoading: false,
    error: null,
  });
});

describe("auth store", () => {
  it("login success stores token + user and persists to localStorage", async () => {
    postMock.mockResolvedValue({
      data: { access_token: "tok-123", token_type: "bearer" },
      error: undefined,
    });
    getMock.mockResolvedValue({ data: sampleUser, error: undefined });

    await useAuthStore.getState().login("zoe@example.com", "Password1");

    expect(postMock).toHaveBeenCalledWith("/api/v1/auth/login", {
      body: { email: "zoe@example.com", password: "Password1" },
    });
    const s = useAuthStore.getState();
    expect(s.token).toBe("tok-123");
    expect(s.user).toEqual(sampleUser);
    expect(s.error).toBeNull();
    expect(s.isLoading).toBe(false);
    expect(localStorage.getItem(TOKEN_STORAGE_KEY)).toBe("tok-123");
    expect(getToken()).toBe("tok-123");
  });

  it("login failure sets error and stores no token", async () => {
    postMock.mockResolvedValue({
      data: undefined,
      error: { detail: "bad creds" },
    });

    await useAuthStore.getState().login("zoe@example.com", "wrong");

    const s = useAuthStore.getState();
    expect(s.token).toBeNull();
    expect(s.user).toBeNull();
    expect(s.error).toBe("Invalid email or password.");
    expect(s.isLoading).toBe(false);
    expect(localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull();
    expect(getToken()).toBeNull();
  });

  it("restore with a valid token hydrates the user", async () => {
    localStorage.setItem(TOKEN_STORAGE_KEY, "tok-persisted");
    getMock.mockResolvedValue({ data: sampleUser, error: undefined });

    await useAuthStore.getState().restore();

    expect(getMock).toHaveBeenCalledWith("/api/v1/auth/me");
    const s = useAuthStore.getState();
    expect(s.token).toBe("tok-persisted");
    expect(s.user).toEqual(sampleUser);
    expect(getToken()).toBe("tok-persisted");
  });

  it("restore with a 401 clears the persisted token", async () => {
    localStorage.setItem(TOKEN_STORAGE_KEY, "tok-stale");
    getMock.mockResolvedValue({
      data: undefined,
      error: { detail: "unauthorized" },
    });

    await useAuthStore.getState().restore();

    const s = useAuthStore.getState();
    expect(s.token).toBeNull();
    expect(s.user).toBeNull();
    expect(localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull();
    expect(getToken()).toBeNull();
  });

  it("logout clears token, user, and localStorage", async () => {
    postMock.mockResolvedValue({
      data: { access_token: "tok-123", token_type: "bearer" },
      error: undefined,
    });
    getMock.mockResolvedValue({ data: sampleUser, error: undefined });
    await useAuthStore.getState().login("zoe@example.com", "Password1");

    useAuthStore.getState().logout();

    const s = useAuthStore.getState();
    expect(s.token).toBeNull();
    expect(s.user).toBeNull();
    expect(localStorage.getItem(TOKEN_STORAGE_KEY)).toBeNull();
    expect(getToken()).toBeNull();
  });

  it("register auto-logs-in on success", async () => {
    postMock
      .mockResolvedValueOnce({ data: sampleUser, error: undefined }) // register
      .mockResolvedValueOnce({
        data: { access_token: "tok-reg", token_type: "bearer" },
        error: undefined,
      }); // login
    getMock.mockResolvedValue({ data: sampleUser, error: undefined });

    await useAuthStore.getState().register({
      email: "zoe@example.com",
      username: "zoe",
      display_name: "Zoe",
      password: "Password1",
    });

    expect(postMock).toHaveBeenNthCalledWith(1, "/api/v1/auth/register", {
      body: {
        email: "zoe@example.com",
        username: "zoe",
        display_name: "Zoe",
        password: "Password1",
      },
    });
    const s = useAuthStore.getState();
    expect(s.token).toBe("tok-reg");
    expect(s.user).toEqual(sampleUser);
  });
});
