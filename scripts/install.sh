#!/usr/bin/env bash
# =============================================================================
# scripts/install.sh
# Rigpa-v3 — Layer 6, Step 6.3 + 6.5 + 6.6
#
# Idempotent full-system bootstrap.  Safe to run multiple times.
#
# Usage:
#   ./scripts/install.sh [--neurolink] [--dev] [--skip-system-packages]
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()    { printf "${GREEN}[install]${NC} %s\n" "$*"; }
warn()    { printf "${YELLOW}[install]${NC} %s\n" "$*"; }
err()     { printf "${RED}[install]${NC} %s\n" "$*" >&2; }

# ---------------------------------------------------------------------------
# Flag parsing
# ---------------------------------------------------------------------------
FLAG_NEUROLINK=false
FLAG_DEV=false
FLAG_SKIP_SYS=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --neurolink)            FLAG_NEUROLINK=true;  shift ;;
    --dev)                  FLAG_DEV=true;        shift ;;
    --skip-system-packages) FLAG_SKIP_SYS=true;   shift ;;
    *) err "Unknown flag: $1"; exit 1 ;;
  esac
done

# ---------------------------------------------------------------------------
# Helper: reliable JSON field extractor via python3
# ---------------------------------------------------------------------------
json_get_str() {
  local key="$1" json="$2"
  printf '%s' "$json" | python3 -c \
    "import sys,json; d=json.load(sys.stdin); print(d.get('${key}','unknown'),end='')"
}

# ---------------------------------------------------------------------------
# Helper: safely read a single variable from .env without executing values
# Uses grep+sed — never `source` or `set -a` which can execute spaced values.
# ---------------------------------------------------------------------------
env_get() {
  local key="$1" envfile="$2"
  grep -E "^${key}=" "$envfile" \
    | head -n1 \
    | sed "s/^${key}=//;s/^['\"]//;s/['\"]$//"
}

# ===========================================================================
# STEP 1 — System packages
# ===========================================================================
if [ "$FLAG_SKIP_SYS" = false ]; then
  info "Installing system packages..."

  UBUNTU_CODENAME=$(lsb_release -cs 2>/dev/null || echo "")
  if [ "$UBUNTU_CODENAME" = "jammy" ]; then
    KUBIC_REPO="https://download.opensuse.org/repositories/home:/alvistack/xUbuntu_22.04/Release.key"
    if ! apt-key list 2>/dev/null | grep -q 'alvistack' && \
       [ ! -f /etc/apt/sources.list.d/podman5.list ]; then
      warn "Adding kubic OBS repo for Podman 5.x (Ubuntu 22.04)..."
      curl -fsSL "$KUBIC_REPO" | sudo gpg --dearmor \
        -o /etc/apt/trusted.gpg.d/podman5-kubic.gpg
      echo "deb https://download.opensuse.org/repositories/home:/alvistack/xUbuntu_22.04 /" \
        | sudo tee /etc/apt/sources.list.d/podman5.list
      sudo apt-get update -qq
    fi
  fi

  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends \
    podman podman-compose uidmap slirp4netns fuse-overlayfs \
    python3.12 python3.12-venv python3.12-dev \
    bluez bluetooth curl openssl git
  info "System packages installed."
else
  warn "--skip-system-packages: skipping apt-get steps."
fi

# ===========================================================================
# STEP 2 — Install uv
# ===========================================================================
if ! command -v uv &>/dev/null; then
  info "Installing uv (Astral)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.cargo/bin:$PATH"
  info "uv installed: $(uv --version)"
else
  info "uv already installed: $(uv --version)"
fi

# ===========================================================================
# STEP 3 — Hardware detection + .env generation
# ===========================================================================
info "Running hardware detection..."
HW_PROFILE=$("$SCRIPT_DIR/detect_hardware.sh")
printf '%s' "$HW_PROFILE" | python3 -m json.tool > /dev/null 2>&1 \
  && info "Hardware probe succeeded." \
  || warn "Hardware probe output may be malformed; proceeding anyway."

info "Generating .env from hardware profile..."
HW_PROFILE_TMP=$(mktemp /tmp/rigpa-hw-profile.XXXXXX.json)
trap 'rm -f "$HW_PROFILE_TMP"' EXIT
printf '%s' "$HW_PROFILE" > "$HW_PROFILE_TMP"

"$SCRIPT_DIR/configure.sh" --profile "$HW_PROFILE_TMP"

GPU_VENDOR=$(json_get_str 'gpu_vendor' "$HW_PROFILE")

# ===========================================================================
# STEP 4 — NVIDIA CDI (conditional)
# ===========================================================================
if [ "$GPU_VENDOR" = "nvidia" ]; then
  info "NVIDIA GPU detected — configuring CDI passthrough..."

  if ! command -v nvidia-ctk &>/dev/null; then
    info "Installing nvidia-container-toolkit..."
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
      | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
    curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
      | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
      | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
    sudo apt-get update -qq
    sudo apt-get install -y --no-install-recommends nvidia-container-toolkit
  fi

  info "Generating CDI spec..."
  sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml 2>/dev/null || \
    warn "nvidia-ctk cdi generate failed — GPU may not be available inside containers."
  sudo nvidia-ctk runtime configure --runtime=crun 2>/dev/null || true

  if ! groups | grep -qw video; then
    sudo usermod -aG video "$USER"
    warn "Added $USER to 'video' group — log out and back in for group to take effect."
  fi
  info "NVIDIA CDI configuration complete."
else
  info "GPU vendor is '$GPU_VENDOR' — skipping NVIDIA CDI step."
fi

# ===========================================================================
# STEP 5 — Python packages
# ===========================================================================
info "Installing Python packages (uv sync)..."
# Sync from the repo ROOT, not backend/. The workspace root declares the
# always-on members (rigpa + gnosis/knowsys/magi) as dependencies, so a
# root-level `uv sync` installs the kernel AND its plugins editable into the
# shared .venv. Syncing from backend/ would only install the `rigpa` member,
# leaving `rigpa_gnosis` / `rigpa_magi` unimportable (neurolink stays opt-in
# behind the --neurolink flag below).
pushd "$REPO_ROOT" > /dev/null
uv sync
popd > /dev/null

if [ "$FLAG_NEUROLINK" = true ]; then
  info "Installing neurolink plugin..."
  pushd "$REPO_ROOT/plugins/neurolink" > /dev/null
  uv pip install -e . --project "$REPO_ROOT/backend"
  popd > /dev/null
  info "Neurolink plugin installed."
fi

# ===========================================================================
# STEP 6 — Database migrations
# ===========================================================================
# compose.dev.yml uses static dev credentials (not the generated .env ones).
# Export DATABASE_URL override so alembic connects to the dev container:
#   User: rigpa  Password: rigpa-dev  DB: rigpa
info "Running database migrations..."
pushd "$REPO_ROOT" > /dev/null

podman-compose -f compose.dev.yml up -d postgres

info "Waiting for PostgreSQL to be ready (up to 30 s)..."
for i in $(seq 1 30); do
  if podman exec rigpa-postgres-dev \
       pg_isready -U rigpa -d rigpa -q 2>/dev/null; then
    info "PostgreSQL is ready (${i}s)."
    break
  fi
  sleep 1
  if [ "$i" -eq 30 ]; then
    err "PostgreSQL did not become ready in 30 s — aborting migrations."
    podman-compose -f compose.dev.yml down
    exit 1
  fi
done

pushd "$REPO_ROOT/backend" > /dev/null
export DATABASE_URL="postgresql+asyncpg://rigpa:rigpa-dev@127.0.0.1:5432/rigpa"
uv run alembic upgrade head
unset DATABASE_URL
popd > /dev/null

# Plugin migrations: the kernel `alembic upgrade head` above only creates
# kernel tables. Each plugin owns a separate Alembic tree that must also be
# applied or plugin tables (knowsys `notes`, gnosis research tables, …) never
# get created. Plugin env.py reads RIGPA_DATABASE_URL with a SYNC driver, so
# normalize the async DSN (postgresql+asyncpg -> postgresql+psycopg).
info "Running plugin migrations..."
export RIGPA_DATABASE_URL="postgresql+psycopg://rigpa:rigpa-dev@127.0.0.1:5432/rigpa"
for plugin in knowsys gnosis magi scaffold; do
  info "  Applying ${plugin} migrations..."
  uv run alembic --config "plugins/${plugin}/migrations/alembic.ini" upgrade head
done
unset RIGPA_DATABASE_URL

podman-compose -f compose.dev.yml down
popd > /dev/null
info "Migrations complete."

# ===========================================================================
# STEP 7 — Quadlet units
# ===========================================================================
info "Installing Podman Quadlet units..."
QUADLET_SRC="$REPO_ROOT/infra/quadlet"
QUADLET_DEST="$HOME/.config/containers/systemd"
mkdir -p "$QUADLET_DEST"

if [ -d "$QUADLET_SRC" ]; then
  while IFS= read -r f; do
    cp "$f" "$QUADLET_DEST/"
    info "  Installed: $(basename "$f")"
  done < <(find "$QUADLET_SRC" -maxdepth 1 -type f \
    \( -name '*.container' -o -name '*.network' -o -name '*.volume' \
       -o -name '*.target'  -o -name '*.kube'   -o -name '*.service' \) \
    | sort)
else
  warn "infra/quadlet/ directory not found — skipping Quadlet install."
fi

systemctl --user daemon-reload
info "systemd user daemon reloaded."

if command -v loginctl &>/dev/null; then
  loginctl enable-linger "$USER" 2>/dev/null || true
  info "loginctl linger enabled for $USER."
fi

# ===========================================================================
# STEP 5b — Ollama native service (Step 6.6)
# ===========================================================================
if ! command -v ollama &>/dev/null; then
  info "Installing Ollama (native)..."
  curl -fsSL https://ollama.ai/install.sh | sh
else
  info "Ollama already installed: $(ollama --version 2>/dev/null || echo 'unknown version')"
fi

OLLAMA_SERVICE_SRC="$REPO_ROOT/infra/quadlet/ollama.service"
OLLAMA_SYSTEMD_DIR="$HOME/.config/systemd/user"
mkdir -p "$OLLAMA_SYSTEMD_DIR"

if [ -f "$OLLAMA_SERVICE_SRC" ]; then
  cp "$OLLAMA_SERVICE_SRC" "$OLLAMA_SYSTEMD_DIR/ollama.service"
  systemctl --user daemon-reload
  systemctl --user enable --now ollama.service
  info "Ollama systemd user service enabled and started."
else
  warn "infra/quadlet/ollama.service not found — skipping Ollama service install."
fi

# Pull the model selected by configure.sh
# Use env_get() to safely read OLLAMA_DEFAULT_MODEL without executing the value.
if [ -f "$REPO_ROOT/.env" ]; then
  OLLAMA_MODEL=$(env_get 'OLLAMA_DEFAULT_MODEL' "$REPO_ROOT/.env")
  OLLAMA_MODEL="${OLLAMA_MODEL:-phi3:mini}"
  info "Pulling Ollama model: $OLLAMA_MODEL ..."
  ollama pull "$OLLAMA_MODEL" || warn "ollama pull failed — run manually: ollama pull $OLLAMA_MODEL"
else
  warn ".env not found — skipping ollama pull."
fi

# ===========================================================================
# STEP 8 — Validate lsl_api.cfg (Step 6.5)
# ===========================================================================
LSL_CFG="$REPO_ROOT/lsl_api.cfg"
LSL_TEMPLATE="$REPO_ROOT/lsl_api.cfg.template"

if [ ! -f "$LSL_CFG" ]; then
  if [ -f "$LSL_TEMPLATE" ]; then
    cp "$LSL_TEMPLATE" "$LSL_CFG"
    info "lsl_api.cfg created from template."
  else
    warn "Neither lsl_api.cfg nor lsl_api.cfg.template found — LSL multicast may not work."
  fi
else
  info "lsl_api.cfg already present — no change."
fi

# ===========================================================================
# Completion banner
# ===========================================================================
echo
printf "${GREEN}"
echo "================================================================"
echo " Rigpa-v3 installation complete!"
echo "================================================================"
echo " Start:  systemctl --user start rigpa.target"
echo " Stop:   systemctl --user stop  rigpa.target"
echo " Logs:   journalctl --user -u rigpa-backend -f"
echo
echo " Backend API:   http://localhost:8000"
echo " API Docs:      http://localhost:8000/docs"
echo " Qdrant UI:     http://localhost:6333/dashboard"
echo " Neo4j Browser: http://localhost:7474"
echo "================================================================"
printf "${NC}"
echo
