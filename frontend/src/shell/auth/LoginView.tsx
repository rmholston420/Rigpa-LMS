/**
 * Login / Register view (shell).
 *
 * A single form that toggles between "login" and "register" modes. Login
 * needs email + password; register adds username + display name. Submitting
 * drives `useAuthStore.login` / `.register` (register auto-logs-in). On
 * success the effect below redirects to `/dashboard` — the DEFAULT_ROUTE
 * pinned by Slice P1. Styling mirrors App.tsx: inline styles + design-token
 * CSS vars, no CSS framework.
 */
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  selectAuthError,
  selectAuthIsLoading,
  selectIsAuthenticated,
  useAuthStore,
} from "../authStore";

type Mode = "login" | "register";

const inputStyle = {
  display: "block",
  width: "100%",
  padding: "var(--space-2)",
  marginTop: "var(--space-1)",
  boxSizing: "border-box" as const,
  border: "1px solid var(--color-border)",
  borderRadius: 4,
  background: "var(--color-bg)",
  color: "var(--color-fg)",
};

const labelStyle = {
  display: "block",
  marginBottom: "var(--space-3)",
  fontSize: 14,
};

export function LoginView() {
  const navigate = useNavigate();
  const isAuthenticated = useAuthStore(selectIsAuthenticated);
  const isLoading = useAuthStore(selectAuthIsLoading);
  const error = useAuthStore(selectAuthError);
  const login = useAuthStore((s) => s.login);
  const register = useAuthStore((s) => s.register);

  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");

  useEffect(() => {
    if (isAuthenticated) {
      navigate("/dashboard", { replace: true });
    }
  }, [isAuthenticated, navigate]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (mode === "login") {
      await login(email, password);
    } else {
      await register({
        email,
        username,
        display_name: displayName,
        password,
      });
    }
  }

  return (
    <div
      style={{
        maxWidth: 360,
        margin: "var(--space-6) auto",
        padding: "var(--space-6)",
        border: "1px solid var(--color-border)",
        borderRadius: 8,
      }}
    >
      <h1 style={{ fontSize: 22, margin: "0 0 var(--space-4) 0" }}>
        {mode === "login" ? "Sign in" : "Create account"}
      </h1>

      <form onSubmit={handleSubmit}>
        <label style={labelStyle}>
          Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            style={inputStyle}
            autoComplete="email"
          />
        </label>

        {mode === "register" && (
          <>
            <label style={labelStyle}>
              Username
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                style={inputStyle}
                autoComplete="username"
              />
            </label>
            <label style={labelStyle}>
              Display name
              <input
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                style={inputStyle}
                autoComplete="name"
              />
            </label>
          </>
        )}

        <label style={labelStyle}>
          Password
          <input
            type="password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            style={inputStyle}
            autoComplete={
              mode === "login" ? "current-password" : "new-password"
            }
          />
        </label>

        {mode === "register" && (
          <p style={{ fontSize: 12, color: "var(--color-muted)", marginTop: 0 }}>
            At least 8 characters, one uppercase letter and one digit.
          </p>
        )}

        {error && (
          <p
            role="alert"
            style={{
              color: "var(--color-danger, #b00020)",
              fontSize: 14,
              margin: "var(--space-2) 0",
            }}
          >
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={isLoading}
          style={{
            width: "100%",
            padding: "var(--space-2)",
            marginTop: "var(--space-2)",
            border: "none",
            borderRadius: 4,
            background: "var(--color-accent, #3b5bdb)",
            color: "var(--on-accent, #fff)",
            cursor: isLoading ? "default" : "pointer",
            opacity: isLoading ? 0.7 : 1,
          }}
        >
          {isLoading
            ? "Please wait…"
            : mode === "login"
              ? "Sign in"
              : "Create account"}
        </button>
      </form>

      <button
        type="button"
        onClick={() => setMode(mode === "login" ? "register" : "login")}
        style={{
          marginTop: "var(--space-4)",
          background: "none",
          border: "none",
          color: "var(--color-accent, #3b5bdb)",
          cursor: "pointer",
          padding: 0,
          fontSize: 14,
        }}
      >
        {mode === "login"
          ? "Need an account? Register"
          : "Have an account? Sign in"}
      </button>
    </div>
  );
}
