#!/usr/bin/env bash
# scripts/install.sh — Full Rigpa-v3 system bootstrap
# Run once on a fresh Ubuntu/Debian machine.
# Usage: ./scripts/install.sh
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[install]${NC} $*"; }
warn()  { echo -e "${YELLOW}[warn]${NC} $*"; }
error() { echo -e "${RED}[error]${NC} $*" >&2; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

# ── 0. Detect Ubuntu version ────────────────────────────────────────────────
UBUNTU_CODENAME=$(. /etc/os-release && echo "$VERSION_CODENAME" 2>/dev/null || echo "unknown")
info "Detected Ubuntu codename: ${UBUNTU_CODENAME}"

# ── 1. Base apt deps (no Python yet) ────────────────────────────────────────
info "Installing base system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    software-properties-common \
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

# ── 2. Python 3.12 via deadsnakes PPA ───────────────────────────────────────
# The default Ubuntu repos (focal/jammy) don't ship python3.12.
# deadsnakes PPA provides it for all Ubuntu LTS releases.
if ! command -v python3.12 &>/dev/null; then
    info "Adding deadsnakes PPA for Python 3.12..."
    sudo add-apt-repository -y ppa:deadsnakes/ppa
    sudo apt-get update -qq
fi

info "Installing Python 3.12..."
sudo apt-get install -y --no-install-recommends \
    python3.12 \
    python3.12-venv \
    python3.12-dev \
    python3-pip

python3.12 --version

# ── 3. Podman ────────────────────────────────────────────────────────────────
# Ubuntu 22.04+ ships podman in universe; older releases need the
# kubic OBS repo. We try apt first, then fall back to the OBS repo.
if ! command -v podman &>/dev/null; then
    info "Installing Podman..."
    # Enable universe (no-op if already enabled)
    sudo add-apt-repository -y universe 2>/dev/null || true
    sudo apt-get update -qq
    if apt-cache show podman &>/dev/null; then
        sudo apt-get install -y --no-install-recommends podman
    else
        # Fallback: Kubic OBS repo (Ubuntu 20.04 focal)
        info "Podman not in apt — adding Kubic OBS repo..."
        echo "deb https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/ /" \
            | sudo tee /etc/apt/sources.list.d/devel:kubic:libcontainers:stable.list
        curl -fsSL "https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/Release.key" \
            | sudo gpg --dearmor | sudo tee /etc/apt/trusted.gpg.d/kubic-containers.gpg > /dev/null
        sudo apt-get update -qq
        sudo apt-get install -y --no-install-recommends podman
    fi
else
    info "Podman already installed: $(podman --version)"
fi

# ── 4. podman-compose ────────────────────────────────────────────────────────
if ! command -v podman-compose &>/dev/null; then
    info "Installing podman-compose via pip..."
    pip3 install --user podman-compose
    export PATH="$HOME/.local/bin:$PATH"
else
    info "podman-compose already installed: $(podman-compose --version)"
fi

# ── 5. uv ────────────────────────────────────────────────────────────────────
if ! command -v uv &>/dev/null; then
    info "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$HOME/.local/bin:$PATH"
else
    info "uv already installed: $(uv --version)"
fi

# ── 6. Rootless Podman setup ─────────────────────────────────────────────────
info "Configuring rootless Podman..."

if ! grep -q "^$(whoami):" /etc/subuid 2>/dev/null; then
    warn "No subuid entry found — adding one (requires sudo)"
    sudo usermod --add-subuids 100000-165535 "$(whoami)"
    sudo usermod --add-subgids 100000-165535 "$(whoami)"
fi

podman system migrate 2>/dev/null || true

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

# ── 7. Podman socket ─────────────────────────────────────────────────────────
info "Enabling Podman user socket..."
systemctl --user enable --now podman.socket 2>/dev/null || \
    warn "systemctl --user not available (WSL2 without systemd). Skipping."

# ── 8. Backend Python deps ───────────────────────────────────────────────────
info "Installing backend Python dependencies via uv..."
cd "$REPO_ROOT/backend"
uv sync --extra dev

# ── 9. .env ──────────────────────────────────────────────────────────────────
if [ ! -f "$REPO_ROOT/.env" ]; then
    info "Generating .env..."
    "$SCRIPT_DIR/configure.sh"
else
    warn ".env already exists — skipping configure.sh"
fi

info ""
info "✓ Install complete!"
info "  Next steps:"
info "    source ~/.bashrc   # reload PATH"
info "    make db-up         # start Postgres, Redis, Qdrant, Neo4j"
info "    make migrate       # run Alembic against PostgreSQL"
info "    make dev           # start uvicorn"
