#!/usr/bin/env bash
# scripts/install.sh — Full Rigpa-v3 system bootstrap
# Supports: Ubuntu 20.04 (focal), 22.04 (jammy), 24.04 (noble), 26.04 (questing)
# Usage: ./scripts/install.sh
set -euo pipefail

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[install]${NC} $*"; }
warn()  { echo -e "${YELLOW}[warn]${NC} $*"; }
error() { echo -e "${RED}[error]${NC} $*" >&2; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"

# ── 0. Detect Ubuntu version ────────────────────────────────────────────────
UBUNTU_CODENAME=$(. /etc/os-release && echo "${VERSION_CODENAME:-}" 2>/dev/null || echo "unknown")
UBUNTU_VERSION=$(. /etc/os-release && echo "${VERSION_ID:-0}" 2>/dev/null || echo "0")
info "Detected Ubuntu ${UBUNTU_VERSION} (${UBUNTU_CODENAME})"

# Ubuntu 26.04 questing ships Python 3.13 as default and Python 3.12 in main repos.
# Ubuntu 24.04 noble ships Python 3.12 in main repos.
# deadsnakes PPA does NOT support questing or noble for 3.12 (already in repos).
# deadsnakes is only needed for jammy (22.04) and focal (20.04).
NEEDS_DEADSNAKES=false
case "${UBUNTU_CODENAME}" in
    focal|jammy) NEEDS_DEADSNAKES=true ;;
    noble|questing|resolute|*) NEEDS_DEADSNAKES=false ;;
esac

# ── 1. Base apt deps ─────────────────────────────────────────────────────────────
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

# ── 2. Python 3.12 ───────────────────────────────────────────────────────────────
if command -v python3.12 &>/dev/null; then
    info "Python 3.12 already installed: $(python3.12 --version)"
else
    if [ "${NEEDS_DEADSNAKES}" = true ]; then
        info "Adding deadsnakes PPA for Python 3.12 (${UBUNTU_CODENAME})..."
        sudo add-apt-repository -y ppa:deadsnakes/ppa
        sudo apt-get update -qq
    else
        info "Python 3.12 should be in default repos for ${UBUNTU_CODENAME} — updating apt..."
        sudo apt-get update -qq
    fi

    info "Installing python3.12..."
    sudo apt-get install -y --no-install-recommends \
        python3.12 \
        python3.12-venv \
        python3.12-dev \
        python3-pip || error "Failed to install Python 3.12. Try manually: sudo apt install python3.12"
fi

python3.12 --version

# ── 3. Podman ────────────────────────────────────────────────────────────────
if command -v podman &>/dev/null; then
    info "Podman already installed: $(podman --version)"
else
    info "Installing Podman..."
    sudo add-apt-repository -y universe 2>/dev/null || true
    sudo apt-get update -qq
    if apt-cache show podman &>/dev/null 2>&1; then
        sudo apt-get install -y --no-install-recommends podman
    else
        # Fallback: Kubic OBS repo (mainly needed for focal 20.04)
        info "Podman not in apt — adding Kubic OBS repo for ${UBUNTU_CODENAME}..."
        echo "deb https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/ /" \
            | sudo tee /etc/apt/sources.list.d/kubic-containers.list
        curl -fsSL "https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/Release.key" \
            | sudo gpg --dearmor | sudo tee /etc/apt/trusted.gpg.d/kubic-containers.gpg > /dev/null
        sudo apt-get update -qq
        sudo apt-get install -y --no-install-recommends podman
    fi
fi

podman --version

# ── 4. podman-compose ────────────────────────────────────────────────────────
if command -v podman-compose &>/dev/null; then
    info "podman-compose already installed: $(podman-compose --version)"
else
    # Try apt first (Ubuntu 22.04+ universe), then pip fallback
    if apt-cache show podman-compose &>/dev/null 2>&1; then
        info "Installing podman-compose via apt..."
        sudo apt-get install -y --no-install-recommends podman-compose
    else
        info "Installing podman-compose via pip (apt package not found)..."
        pip3 install --user podman-compose
        export PATH="$HOME/.local/bin:$PATH"
    fi
fi

podman-compose --version

# ── 5. uv ────────────────────────────────────────────────────────────────────
if command -v uv &>/dev/null; then
    info "uv already installed: $(uv --version)"
else
    info "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi

uv --version

# ── 6. Rootless Podman setup ─────────────────────────────────────────────────
info "Configuring rootless Podman..."

if ! grep -q "^$(whoami):" /etc/subuid 2>/dev/null; then
    warn "No subuid entry found — adding (requires sudo)"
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
    warn "systemctl --user not available. If on WSL2: add '[boot]\nsystemd=true' to /etc/wsl.conf and restart."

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
info "✓ Bootstrap complete!"
info "  Reload your shell:  source ~/.bashrc"
info "  Then run:           make db-up && make migrate && make dev"
