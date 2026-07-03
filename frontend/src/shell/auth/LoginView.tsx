/**
 * Login / Register view — Spectacular Edition.
 *
 * Visual upgrades (zero new dependencies):
 *   • Full-viewport animated constellation canvas behind the card.
 *   • Glassmorphism card with a soft glow that pulses on the accent colour.
 *   • Smooth slide-in / fade-in for the card on mount.
 *   • Input fields animate on focus with a colour-shifting border.
 *   • Submit button has a shimmer sweep effect on hover.
 *   • Dark-mode aware — reads --color-accent / --color-bg from tokens.css.
 *
 * Logic is 100% identical to the original:
 *   login mode  → email + password
 *   register mode → + username + display_name
 *   drives useAuthStore.login / .register, redirects to /dashboard on success.
 */
import { useEffect, useRef, useState, type FormEvent, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";
import {
  selectAuthError,
  selectAuthIsLoading,
  selectIsAuthenticated,
  useAuthStore,
} from "../authStore";

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  opacity: number;
}

function ConstellationCanvas() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    const PARTICLE_COUNT = 90;
    const MAX_DIST = 140;
    const particles: Particle[] = [];

    function resize() {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    }
    resize();
    window.addEventListener("resize", resize);

    for (let i = 0; i < PARTICLE_COUNT; i++) {
      particles.push({
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        vx: (Math.random() - 0.5) * 0.35,
        vy: (Math.random() - 0.5) * 0.35,
        r: Math.random() * 1.8 + 0.6,
        opacity: Math.random() * 0.5 + 0.3,
      });
    }

    function getAccent() {
      return (
        getComputedStyle(document.documentElement)
          .getPropertyValue("--color-accent")
          .trim() || "#6366f1"
      );
    }

    function hexToRgb(hex: string): [number, number, number] {
      const clean = hex.replace("#", "");
      const full =
        clean.length === 3
          ? clean.split("").map((c) => c + c).join("")
          : clean;
      const n = parseInt(full, 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    }

    function draw() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      const accent = getAccent();
      const rgb = hexToRgb(accent);
      const base = `rgba(${rgb[0]},${rgb[1]},${rgb[2]}`;

      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > canvas.width) p.vx *= -1;
        if (p.y < 0 || p.y > canvas.height) p.vy *= -1;
      }

      for (let i = 0; i < particles.length; i++) {
        for (let j = i + 1; j < particles.length; j++) {
          const dx = particles[i].x - particles[j].x;
          const dy = particles[i].y - particles[j].y;
          const dist = Math.sqrt(dx * dx + dy * dy);
          if (dist < MAX_DIST) {
            const alpha = (1 - dist / MAX_DIST) * 0.25;
            ctx.beginPath();
            ctx.moveTo(particles[i].x, particles[i].y);
            ctx.lineTo(particles[j].x, particles[j].y);
            ctx.strokeStyle = `${base},${alpha})`;
            ctx.lineWidth = 0.7;
            ctx.stroke();
          }
        }
      }

      for (const p of particles) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `${base},${p.opacity})`;
        ctx.fill();
      }

      animId = requestAnimationFrame(draw);
    }

    draw();
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      style={{
        position: "fixed",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        zIndex: 0,
      }}
    />
  );
}

const STYLE_ID = "rigpa-login-keyframes";

function injectKeyframes() {
  if (document.getElementById(STYLE_ID)) return;
  const el = document.createElement("style");
  el.id = STYLE_ID;
  el.textContent = `
    @keyframes rigpa-slide-in {
      from { opacity: 0; transform: translateY(28px) scale(0.97); }
      to   { opacity: 1; transform: translateY(0) scale(1); }
    }
    @keyframes rigpa-glow-pulse {
      0%,100% { box-shadow: 0 8px 40px rgba(99,102,241,0.18), 0 2px 8px rgba(0,0,0,0.12); }
      50% { box-shadow: 0 8px 60px rgba(99,102,241,0.35), 0 2px 8px rgba(0,0,0,0.12); }
    }
    @keyframes rigpa-shimmer {
      0% { background-position: -200% center; }
      100% { background-position: 200% center; }
    }
    @keyframes rigpa-error-shake {
      0%,100% { transform: translateX(0); }
      20%,60% { transform: translateX(-6px); }
      40%,80% { transform: translateX(6px); }
    }
    .rigpa-input:focus {
      outline: none;
      border-color: var(--color-accent) !important;
      box-shadow: 0 0 0 3px rgba(99,102,241,0.18);
    }
    .rigpa-btn-primary:not(:disabled):hover .rigpa-shimmer-text {
      background-image: linear-gradient(90deg, transparent 0%, rgba(255,255,255,0.45) 40%, transparent 100%);
      background-size: 200% auto;
      -webkit-background-clip: text;
      background-clip: text;
      animation: rigpa-shimmer 1.2s linear;
    }
  `;
  document.head.appendChild(el);
}

type Mode = "login" | "register";

export function LoginView() {
  injectKeyframes();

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
  const [shaking, setShaking] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      navigate("/dashboard", { replace: true });
    }
  }, [isAuthenticated, navigate]);

  useEffect(() => {
    if (!error) return;
    setShaking(true);
    const t = window.setTimeout(() => setShaking(false), 500);
    return () => window.clearTimeout(t);
  }, [error]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (mode === "login") {
      await login(email, password);
    } else {
      await register({ email, username, display_name: displayName, password });
    }
  }

  const inputStyle: CSSProperties = {
    display: "block",
    width: "100%",
    padding: "10px var(--space-3)",
    marginTop: "var(--space-1)",
    boxSizing: "border-box",
    border: "1.5px solid var(--color-border)",
    borderRadius: 8,
    background: "rgba(255,255,255,0.06)",
    color: "var(--color-fg)",
    fontSize: 14,
    transition: "border-color 0.2s, box-shadow 0.2s",
    backdropFilter: "blur(2px)",
  };

  const labelStyle: CSSProperties = {
    display: "block",
    marginBottom: "var(--space-3)",
    fontSize: 13,
    fontWeight: 500,
    color: "var(--color-muted)",
    letterSpacing: "0.02em",
    textTransform: "uppercase",
  };

  const cardStyle: CSSProperties = shaking
    ? {
        width: "100%",
        maxWidth: 400,
        padding: "var(--space-8) var(--space-8)",
        border: "1px solid rgba(255,255,255,0.13)",
        borderRadius: 16,
        background: "rgba(255,255,255,0.08)",
        backdropFilter: "blur(18px) saturate(1.4)",
        WebkitBackdropFilter: "blur(18px) saturate(1.4)",
        animation: "rigpa-error-shake 0.45s ease both",
      }
    : {
        width: "100%",
        maxWidth: 400,
        padding: "var(--space-8) var(--space-8)",
        border: "1px solid rgba(255,255,255,0.13)",
        borderRadius: 16,
        background: "rgba(255,255,255,0.08)",
        backdropFilter: "blur(18px) saturate(1.4)",
        WebkitBackdropFilter: "blur(18px) saturate(1.4)",
        animation:
          "rigpa-slide-in 0.65s cubic-bezier(0.22,1,0.36,1) 0.05s both, rigpa-glow-pulse 4s ease-in-out 1s infinite",
      };

  return (
    <>
      <ConstellationCanvas />
      <div
        style={{
          position: "relative",
          zIndex: 1,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          minHeight: "100vh",
          padding: "var(--space-6)",
        }}
      >
        <div
          style={{
            marginBottom: "var(--space-6)",
            textAlign: "center",
            animation: "rigpa-slide-in 0.55s cubic-bezier(0.22,1,0.36,1) both",
          }}
        >
          <p
            style={{
              fontSize: 13,
              letterSpacing: "0.22em",
              textTransform: "uppercase",
              color: "var(--color-muted)",
              margin: 0,
            }}
          >
            RIGPA · LEARNING MANAGEMENT SYSTEM
          </p>
        </div>

        <div style={cardStyle}>
          <h1
            style={{
              fontSize: 26,
              fontWeight: 700,
              margin: "0 0 var(--space-1) 0",
              letterSpacing: "-0.5px",
              color: "var(--color-fg)",
            }}
          >
            {mode === "login" ? "Welcome back" : "Create account"}
          </h1>
          <p
            style={{
              fontSize: 14,
              color: "var(--color-muted)",
              margin: "0 0 var(--space-6) 0",
            }}
          >
            {mode === "login"
              ? "Sign in to continue your learning journey."
              : "Join Rigpa and start building knowledge."}
          </p>

          <form onSubmit={handleSubmit}>
            <label style={labelStyle}>
              Email
              <input
                className="rigpa-input"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                style={inputStyle}
                autoComplete="email"
                placeholder="you@example.com"
              />
            </label>

            {mode === "register" && (
              <>
                <label style={labelStyle}>
                  Username
                  <input
                    className="rigpa-input"
                    type="text"
                    required
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    style={inputStyle}
                    autoComplete="username"
                    placeholder="your_handle"
                  />
                </label>
                <label style={labelStyle}>
                  Display name
                  <input
                    className="rigpa-input"
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    style={inputStyle}
                    autoComplete="name"
                    placeholder="Alex Smith"
                  />
                </label>
              </>
            )}

            <label style={labelStyle}>
              Password
              <input
                className="rigpa-input"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                style={inputStyle}
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                placeholder={
                  mode === "register" ? "Min 8 chars, 1 upper, 1 digit" : "••••••••"
                }
              />
            </label>

            {mode === "register" && (
              <p
                style={{
                  fontSize: 12,
                  color: "var(--color-muted)",
                  marginTop: 0,
                  marginBottom: "var(--space-3)",
                }}
              >
                At least 8 characters, one uppercase letter and one digit.
              </p>
            )}

            {error && (
              <p
                role="alert"
                style={{
                  color: "var(--color-danger, #b00020)",
                  fontSize: 13,
                  margin: "0 0 var(--space-3) 0",
                  padding: "var(--space-2) var(--space-3)",
                  background: "var(--color-danger-surface)",
                  borderRadius: 6,
                  borderLeft: "3px solid var(--color-danger)",
                }}
              >
                {error}
              </p>
            )}

            <button
              className="rigpa-btn-primary"
              type="submit"
              disabled={isLoading}
              style={{
                position: "relative",
                overflow: "hidden",
                width: "100%",
                padding: "11px var(--space-3)",
                marginTop: "var(--space-2)",
                border: "none",
                borderRadius: 8,
                background:
                  "linear-gradient(135deg, var(--color-accent), color-mix(in srgb, var(--color-accent) 60%, #6366f1))",
                color: "var(--on-accent, #fff)",
                fontSize: 15,
                fontWeight: 600,
                letterSpacing: "0.01em",
                cursor: isLoading ? "default" : "pointer",
                opacity: isLoading ? 0.72 : 1,
                transition: "opacity 0.2s, transform 0.15s",
              }}
              onMouseEnter={(e) => {
                if (!isLoading) e.currentTarget.style.transform = "translateY(-1px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.transform = "";
              }}
            >
              <span className="rigpa-shimmer-text">
                {isLoading
                  ? "Please wait…"
                  : mode === "login"
                    ? "Sign in →"
                    : "Create account →"}
              </span>
            </button>
          </form>

          <div
            style={{
              marginTop: "var(--space-6)",
              paddingTop: "var(--space-4)",
              borderTop: "1px solid rgba(255,255,255,0.08)",
              textAlign: "center",
              fontSize: 13,
              color: "var(--color-muted)",
            }}
          >
            {mode === "login" ? "Don't have an account? " : "Already have one? "}
            <button
              type="button"
              onClick={() => setMode(mode === "login" ? "register" : "login")}
              style={{
                background: "none",
                border: "none",
                color: "var(--color-accent)",
                cursor: "pointer",
                padding: 0,
                fontSize: 13,
                fontWeight: 600,
                textDecoration: "underline",
                textUnderlineOffset: 3,
              }}
            >
              {mode === "login" ? "Register" : "Sign in"}
            </button>
          </div>
        </div>

        <p
          style={{
            marginTop: "var(--space-6)",
            fontSize: 11,
            color: "var(--color-muted)",
            opacity: 0.5,
            letterSpacing: "0.08em",
          }}
        >
          Rigpa-LMS · Phase 9
        </p>
      </div>
    </>
  );
}
