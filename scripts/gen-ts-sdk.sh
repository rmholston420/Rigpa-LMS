#!/usr/bin/env bash
# scripts/gen-ts-sdk.sh
#
# Slice 2.9 — Generated TypeScript SDK pipeline.
#
# Emits a deterministic, typed TypeScript SDK into frontend/src/sdk/schema.ts
# from the running kernel's openapi.json.
#
# Strategy (hybrid, per user decision 2026-07-01):
#   1. In-process dump via TestClient(app) so plugin lifespan runs and every
#      plugin router (knowsys, gnosis, biolink, …) is mounted. No sockets, no
#      real DB, deterministic in CI.
#   2. Fallback: live uvicorn on an ephemeral port + curl /openapi.json. Used
#      only when in-process boot raises (e.g. missing env, required service).
#
# Output:
#   frontend/src/sdk/schema.ts        — openapi-typescript emitted types
#   frontend/src/sdk/openapi.json     — raw schema (for test_sdk_coverage)
#
# The two output files are committed to the repo. CI enforces:
#   make gen-sdk && git diff --exit-code frontend/src/sdk/

set -euo pipefail

# ---------------------------------------------------------------------------
# Resolve paths
# ---------------------------------------------------------------------------
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" &>/dev/null && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/.." &>/dev/null && pwd)"
FRONTEND_DIR="${REPO_ROOT}/frontend"
SDK_DIR="${FRONTEND_DIR}/src/sdk"
SCHEMA_TS="${SDK_DIR}/schema.ts"
SCHEMA_JSON="${SDK_DIR}/openapi.json"

mkdir -p "${SDK_DIR}"

# ---------------------------------------------------------------------------
# Environment defaults (offline, deterministic, no external services)
# ---------------------------------------------------------------------------
export RIGPA_ENV="${RIGPA_ENV:-test}"
export SECRET_KEY="${SECRET_KEY:-sdk-gen-secret-key-minimum-32chars!}"
export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///:memory:}"
export RIGPA_PLUGIN_NEUROLINK_ENABLED="${RIGPA_PLUGIN_NEUROLINK_ENABLED:-false}"
# Some subsystems inspect these at import time; supply harmless defaults.
export NEO4J_URI="${NEO4J_URI:-bolt://localhost:7687}"
export REDIS_URL="${REDIS_URL:-redis://localhost:6379}"

# uv 0.11.19 lives in ~/.local/bin on the author sandbox; harmless elsewhere.
export PATH="${HOME}/.local/bin:${PATH}"

TMP_SCHEMA="$(mktemp -t rigpa-openapi.XXXXXX.json)"
cleanup() { rm -f "${TMP_SCHEMA}"; }
trap cleanup EXIT

echo "[gen-ts-sdk] repo root:   ${REPO_ROOT}"
echo "[gen-ts-sdk] output dir:  ${SDK_DIR}"

# ---------------------------------------------------------------------------
# Step 1 — dump openapi.json (in-process first, live server fallback)
# ---------------------------------------------------------------------------
INPROC_OK=1
echo "[gen-ts-sdk] dumping openapi.json in-process via TestClient(app)…"
# Run from the uv-workspace root so plugin packages (rigpa-knowsys, etc.)
# resolve alongside rigpa. Using --project backend/ only syncs the backend
# member and misses plugins on a clean CI checkout.
if ! uv run --project "${REPO_ROOT}" python - "$TMP_SCHEMA" <<'PY'
import json
import os
import sys

os.environ.setdefault("RIGPA_ENV", "test")
os.environ.setdefault("SECRET_KEY", "sdk-gen-secret-key-minimum-32chars!")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("RIGPA_PLUGIN_NEUROLINK_ENABLED", "false")

out_path = sys.argv[1]
from fastapi.testclient import TestClient  # noqa: E402

from rigpa.main import app  # noqa: E402

with TestClient(app) as _client:
    schema = app.openapi()

with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(schema, fh, indent=2, sort_keys=True, ensure_ascii=False)
    fh.write("\n")

paths = schema.get("paths", {})
knowsys = sum(1 for p in paths if p.startswith("/api/v1/knowsys"))
print(f"[gen-ts-sdk] in-process ok — {len(paths)} paths, {knowsys} knowsys")
PY
then
    INPROC_OK=0
    echo "[gen-ts-sdk] in-process dump failed; falling back to live uvicorn." >&2
fi

if [[ "${INPROC_OK}" == "0" ]]; then
    # Pick an ephemeral port.
    PORT="$(python - <<'PY'
import socket
s = socket.socket()
s.bind(("127.0.0.1", 0))
print(s.getsockname()[1])
s.close()
PY
)"
    echo "[gen-ts-sdk] starting uvicorn on 127.0.0.1:${PORT}…"
    (
        cd "${REPO_ROOT}"
        uv run --project "${REPO_ROOT}" uvicorn rigpa.main:app \
            --host 127.0.0.1 --port "${PORT}" --log-level warning &
        echo $! > "${REPO_ROOT}/.gen-ts-sdk.pid"
    )
    UV_PID="$(cat "${REPO_ROOT}/.gen-ts-sdk.pid")"
    stop_uv() {
        if kill -0 "${UV_PID}" 2>/dev/null; then
            kill "${UV_PID}" 2>/dev/null || true
            wait "${UV_PID}" 2>/dev/null || true
        fi
        rm -f "${REPO_ROOT}/.gen-ts-sdk.pid"
    }
    trap 'stop_uv; cleanup' EXIT

    # Wait up to 30s for /healthz.
    for _ in $(seq 1 60); do
        if curl -sf "http://127.0.0.1:${PORT}/healthz" >/dev/null 2>&1; then
            break
        fi
        sleep 0.5
    done

    if ! curl -sf "http://127.0.0.1:${PORT}/openapi.json" \
            | python -c "import json,sys; json.dump(json.load(sys.stdin), open(sys.argv[1],'w'), indent=2, sort_keys=True, ensure_ascii=False); open(sys.argv[1],'a').write('\n')" \
                "${TMP_SCHEMA}"; then
        echo "[gen-ts-sdk] live server fallback also failed." >&2
        stop_uv
        exit 1
    fi
    stop_uv
fi

# Move canonicalised schema into place. mktemp created it 0600; normalise
# to 0644 so committed permissions match cross-platform git behaviour.
mv "${TMP_SCHEMA}" "${SCHEMA_JSON}"
chmod 0644 "${SCHEMA_JSON}"

# ---------------------------------------------------------------------------
# Step 2 — invoke openapi-typescript to emit schema.ts
# ---------------------------------------------------------------------------
if [[ ! -d "${FRONTEND_DIR}/node_modules/openapi-typescript" ]]; then
    echo "[gen-ts-sdk] npm ci in frontend/ (missing devDeps)…"
    (cd "${FRONTEND_DIR}" && npm ci --no-audit --no-fund)
fi

echo "[gen-ts-sdk] emitting schema.ts via openapi-typescript…"
(
    cd "${FRONTEND_DIR}"
    npx --no-install openapi-typescript "src/sdk/openapi.json" \
        --output "src/sdk/schema.ts" \
        --root-types \
        --enum
)

echo "[gen-ts-sdk] done."
echo "[gen-ts-sdk]   ${SCHEMA_JSON}"
echo "[gen-ts-sdk]   ${SCHEMA_TS}"
