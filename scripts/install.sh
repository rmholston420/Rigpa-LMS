#!/usr/bin/env bash
# scripts/install.sh — Full Rigpa-v3 system bootstrap
# Run once on a fresh Ubuntu/Debian machine.
# Usage: ./scripts/install.sh
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[install]${NC} $*"; }
warn()  { echo -e "${YELLOW}[warn]${NC} $*"; }
error() { echo -e "${RED}[error]${NC} $*" >&2; exit 1; }

REQUIRED_PYTHON="3.12"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

# ── 1. System deps ──────────────────────────────────────────────────────────
info "Installing system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    podman \
    podman-compose \
    python3.12 \
    python3.12-venv \
    python3.12-dev \
    python3-pip \
    curl \
    git \
    git-lfs \
    build-essential \
    libssl-dev \
    libffi-dev \
    jq \
    uidmap \
    slirp4netns \
    fuse-overlayfs

# ── 2. uv ───────────────────────────────────────────────────────────────────
if ! command -v uv &>/dev/null; then
    info "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    # Add uv to PATH for the rest of this script
    export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
else
    info "uv already installed: $(uv --version)"
fi

# ── 3. Rootless Podman setup ────────────────────────────────────────────────
info "Configuring rootless Podman..."

# Ensure subuid/subgid entries exist for current user
if ! grep -q "^$(whoami):" /etc/subuid 2>/dev/null; then
    warn "No subuid entry found — adding one (requires sudo)"
    sudo usermod --add-subuids 100000-165535 "$(whoami)"
    sudo usermod --add-subgids 100000-165535 "$(whoami)"
fi

podman system migrate 2>/dev/null || true

# Ensure containers.conf exists with sensible defaults
mkdir -p "$HOME/.config/containers"
if [ ! -f "$HOME/.config/containers/containers.conf" ]; then
    cat > "$HOME/.config/containers/containers.conf" <<'EOF'
[containers]
default_ulimits = [
    "nofile=65536:65536",
]

[engine]
events_logger = "file"
cgroup_manager = "cgroupfs"
EOF
    info "Created ~/.config/containers/containers.conf"
fi

# ── 4. Podman socket for compose ────────────────────────────────────────────
info "Enabling Podman socket (user service)..."
systemctl --user enable --now podman.socket 2>/dev/null || \
    warn "systemctl --user not available (WSL2?). Skipping socket enable."

# ── 5. Backend Python deps ──────────────────────────────────────────────────
info "Installing backend Python dependencies..."
cd "$REPO_ROOT/backend"
uv sync --extra dev

# ── 6. .env setup ───────────────────────────────────────────────────────────
if [ ! -f "$REPO_ROOT/.env" ]; then
    info "Creating .env from template — running configure.sh next..."
    "$SCRIPT_DIR/configure.sh"
else
    warn ".env already exists — skipping configure.sh"
fi

info "✓ Install complete. Run: make db-up && make migrate && make dev"
