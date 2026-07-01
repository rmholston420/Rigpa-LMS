# Rigpa-LMS Security One-Pager (G-16)

Operator-facing summary of the security posture, trust boundaries, and
incident-response expectations. This is the front door for anyone trying
to understand "is this safe to run?". Detailed designs live in the ADRs
referenced at the bottom.

---

## TL;DR

- **Constitution** is the single root of trust. It is JCS-canonicalised
  and Ed25519-signed (ADR-006 / ADR-006a). Hardware-key signing is
  available (ADR-023, see `CONSTITUTION_HARDWARE_KEYS.md`).
- **Secrets** never live in environment variables or `.env` files. They
  live encrypted in `infra/secrets/secrets.age` and are loaded once at
  boot via `rigpa.core.secrets.load_secrets()` (ADR-012).
- **MCP auth** is short-lived JWTs (HS256 today, RS256 path documented)
  issued by `POST /api/v1/governance/mcp/tokens` and verified by the
  `require_mcp_token` dependency (ADR-011 / ADR-011a).
- **Raw EEG never leaves the device** for per-frame data (ADR-034). Only
  session summaries cross the kernel event boundary.
- **No cross-plugin foreign keys** (ADR-007). Cross-domain coupling is
  through events or service interfaces.
- **Observability** is the auditable substrate: every event carries the
  five mandatory log keys (`plugin`, `request_id`, `user_id`,
  `trace_id`, `event`) and an OpenTelemetry span.

---

## Trust boundaries

| Boundary                            | Crossing rule                                      |
| ----------------------------------- | -------------------------------------------------- |
| Device ↔ BioLink plugin             | Bluetooth GATT (ADR-034). Raw EEG terminates here. |
| BioLink plugin ↔ kernel event bus   | Only session summaries; rate-limited at 4 Hz.      |
| Kernel ↔ MCP client / external tool | Bearer JWT (`require_mcp_token`); scope-gated.     |
| Kernel ↔ governance / constitution  | Ed25519 signature verification on every read.      |
| Operator ↔ secrets file             | age identity owned by operator; never in git.      |

Anything that crosses two of these boundaries is a review-block until an
ADR amendment documents it.

---

## Threat model (Phase 1 scope)

We assume:

- The host runs known software the operator controls.
- The operator has physical control of any YubiKey or age identity file.
- Postgres, Valkey, and any LLM proxy are reachable only on the local
  network or via mTLS-fronted tunnels.

We protect against:

- **Accidental disclosure** of secrets through commits or environment
  dumps (mitigations: age-encrypted secrets file, single-env-var loader,
  pre-commit guards).
- **Tampering** with the constitution or signed governance documents
  (mitigation: Ed25519 signatures + Cedar policy reload).
- **Replay or scope-escalation** on MCP tools (mitigation: short-lived
  scoped JWTs, audience + scope checks on every request).
- **Privacy leakage** of raw biometric data (mitigation: per-frame data
  never leaves device; published summaries are explicitly enumerated).

We **do not** protect against (Phase 1):

- A compromised host with code-execution as the Rigpa-LMS process owner.
  Hardware keys (ADR-023) reduce blast radius but do not eliminate it.
- A user voluntarily exporting their own data through documented APIs.

---

## Cryptography

- **Signatures:** Ed25519 over JCS-canonicalised JSON. No alternatives.
- **JWTs:** HS256 in Phase 1 with a ≥ 32-byte secret loaded from
  `secrets.age`. RS256 upgrade path tracked in
  `docs/JWT_RS256_UPGRADE.md`.
- **At-rest encryption:** age (X25519 recipients). The identity file is
  the single secret the operator manages.
- **Transport:** TLS 1.2+ for every external endpoint. mTLS for kernel
  ↔ Postgres / Valkey on shared networks.

---

## Audit and observability

- Every request carries a `request_id` propagated through the structlog
  `bind_contextvars` machinery (see `docs/SLOS.md`).
- Every OpenTelemetry span includes the `request_id` and `user_id` when
  available; spans flow to the OTLP collector (Grafana LGTM stack).
- Constitution amendments and MCP-token mints write structured audit
  events with `event="constitution.amended"` and
  `event="mcp.token.minted"` respectively.

---

## Reporting

Security issues go to the operator email recorded in `IDENTITY.toml`.
For Rigpa-LMS as a project, file a private GitHub security advisory
on the upstream repository. Do **not** open public issues for
exploitable bugs.

---

## References

- ADR-006 / ADR-006a — Constitution signing (Ed25519 + JCS)
- ADR-007 — No cross-plugin foreign keys
- ADR-011 / ADR-011a — MCP auth + OAuth-style JWTs
- ADR-012 — age secrets
- ADR-013a — OpenTelemetry + Grafana LGTM
- ADR-021 — Cedar policy engine
- ADR-023 — YubiKey optional signing
- ADR-034 — BLE protocol freeze (privacy boundary)
- `docs/SLOS.md` — service-level objectives
- `docs/CONSTITUTION_HARDWARE_KEYS.md` — hardware-key operator guide
- `docs/JWT_RS256_UPGRADE.md` — JWT algorithm upgrade plan
