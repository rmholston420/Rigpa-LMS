# Container Hardening Audit — Rigpa-v3 Quadlet

This document records the security invariants that **must** hold for all
Podman Quadlet `.container` unit files in `deploy/quadlet/`.  Run this
checklist before every production deployment.

> Rigpa-v3 uses **Podman rootless** exclusively.  Docker is not supported.
> All containers run as the unprivileged `rmholston` user (uid ≥ 1000).

---

## Invariant 1 — Network isolation

**Only `rigpa-backend.container` uses `Network=host`.**
All other containers must use `Network=rigpa.network` (the dedicated
bridged Podman network).

```ini
# rigpa-backend.container  ← only file allowed to use host network
[Container]
Network=host

# Every other .container file
[Container]
Network=rigpa.network
```

**Why:** `Network=host` bypasses Podman's network namespace, giving the
container direct access to the host's loopback interface (required for
Ollama on `127.0.0.1:11434` and aiosqlite).  No other service needs this.

**Verify:**

```bash
grep -r 'Network=' deploy/quadlet/*.container
# Expected: exactly ONE line reads 'Network=host' — in rigpa-backend.container
```

---

## Invariant 2 — Port binding to loopback only

All `PublishPort` lines must bind to `127.0.0.1` (never `0.0.0.0`).

```ini
# Correct
PublishPort=127.0.0.1:6333:6333

# WRONG — exposes port to all interfaces
PublishPort=6333:6333
PublishPort=0.0.0.0:6333:6333
```

**Verify:**

```bash
grep 'PublishPort' deploy/quadlet/*.container
# Every match must start with 127.0.0.1:
```

---

## Invariant 3 — No privileged containers

No `.container` file may contain `AddCapability=ALL`, `SecurityLabelDisable=true`
with broad capabilities, or any line that grants root-equivalent access.

```bash
grep -r 'privileged\|AddCapability=ALL' deploy/quadlet/*.container
# Expected: no output
```

Note: `AddDevice=nvidia.com/gpu=all` is **permitted** — it grants GPU
access only, not general privilege.  On CPU-only machines Podman silently
ignores this directive (confirmed: Podman CDI spec §7.4).

---

## Invariant 4 — Secrets only via EnvironmentFile

No secret value (passwords, keys, tokens) may appear hardcoded in any
`.container` unit file.  All secrets arrive through:

```ini
[Container]
EnvironmentFile=%h/rigpa-v3/.env
```

The `%h` specifier expands to the home directory of the unit's owner,
keeping paths portable across users.

**Verify:**

```bash
# Confirm all container files use EnvironmentFile
grep -L 'EnvironmentFile' deploy/quadlet/*.container
# Expected: no output (all files have EnvironmentFile)

# Confirm no bare secrets in unit files
grep -riE '(password|secret|token|key)\s*=' deploy/quadlet/*.container \
  | grep -v 'EnvironmentFile'
# Expected: no output
```

---

## Invariant 5 — GPU device line (CPU-safe)

The `AddDevice=nvidia.com/gpu=all` line may appear in
`rigpa-backend.container`.  On machines without an NVIDIA GPU, Podman
**silently ignores** this directive — the container starts normally.
This is documented behaviour in the CDI (Container Device Interface)
spec and confirmed for Podman ≥ 4.4.

```ini
# rigpa-backend.container
[Container]
# GPU acceleration — silently ignored on CPU-only machines
AddDevice=nvidia.com/gpu=all
```

No action is required on CPU-only machines (Collosus, dev VMs, etc.).

---

## Pre-deployment checklist

```bash
cd ~/rigpa-v3

# 1. Network isolation
echo "=== Network ==="
grep -rn 'Network=' deploy/quadlet/*.container

# 2. Port binding
echo "=== Ports ==="
grep -rn 'PublishPort=' deploy/quadlet/*.container

# 3. No privileged
echo "=== Privileged (expect no output) ==="
grep -rn 'privileged\|AddCapability=ALL' deploy/quadlet/*.container

# 4. Secrets via EnvironmentFile
echo "=== EnvironmentFile ==="
grep -rn 'EnvironmentFile=' deploy/quadlet/*.container

# 5. Podman version
podman --version
```

All invariants must pass before containers are started with
`systemctl --user start rigpa-backend`.
