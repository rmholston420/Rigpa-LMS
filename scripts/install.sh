#!/usr/bin/env bash
# scripts/install.sh — Full Rigpa-v3 system bootstrap
# Supports: Ubuntu 20.04 (focal), 22.04 (jammy), 24.04 (noble), 25.10 (questing)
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

# deadsnakes only needed on focal/jammy — all newer Ubuntu ships Python 3.12+ natively
NEEDS_DEADSNAKES=false
case "${UBUNTU_CODENAME}" in
    focal|jammy) NEEDS_DEADSNAKES=true ;;
    *) NEEDS_DEADSNAKES=false ;;
esac

# PEP 668 enforced on Ubuntu 23.04+ — pip3 --user is blocked; use pipx for CLI tools
# Compare version numerically: 23.04 = 23.04
UBUNTU_MAJOR=$(echo "${UBUNTU_VERSION}" | cut -d. -f1)
UBUNTU_MINOR=$(echo "${UBUNTU_VERSION}" | cut -d. -f2)
USE_PIPX=false
if [ "${UBUNTU_MAJOR}" -gt 23 ] || { [ "${UBUNTU_MAJOR}" -eq 23 ] && [ "${UBUNTU_MINOR}" -ge 4 ]; }; then
    USE_PIPX=true
fi
info "PEP 668 enforcement: ${USE_PIPX} (Ubuntu ${UBUNTU_VERSION})"

# ── 1. Purge stale deadsnakes PPA on incompatible releases ──────────────────────
if [ "${NEEDS_DEADSNAKES}" = false ]; then
    if ls /etc/apt/sources.list.d/*deadsnakes* &>/dev/null 2>&1; then
        warn "Stale deadsnakes PPA found — removing..."
        sudo add-apt-repository --remove ppa:deadsnakes/ppa -y 2>/dev/null || true
        sudo rm -f /etc/apt/sources.list.d/*deadsnakes* 2>/dev/null || true
        info "Deadsnakes PPA removed."
    fi
fi

# ── 2. Base apt deps ────────────────────────────────────────────────────────────
info "Installing base system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    software-properties-common \
    pipx \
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

# ── 3. Python (3.12 or 3.13) ───────────────────────────────────────────────────────
# uv will use whatever Python 3.x is available. We just need >=3.12.
# questing ships 3.13; noble ships 3.12; jammy/focal need deadsnakes for 3.12.
PYTHON_BIN=""
for v in python3.13 python3.12; do
    if command -v "$v" &>/dev/null; then
        PYTHON_BIN="$v"
        break
    fi
done

if [ -n "${PYTHON_BIN}" ]; then
    info "Found ${PYTHON_BIN}: $(${PYTHON_BIN} --version)"
else
    # Try to install — figure out which version to target
    if [ "${UBUNTU_MAJOR}" -ge 25 ]; then
        PY_VER="3.13"
    else
        PY_VER="3.12"
    fi

    if [ "${NEEDS_DEADSNAKES}" = true ]; then
        info "Adding deadsnakes PPA for Python ${PY_VER} (${UBUNTU_CODENAME})..."
        sudo add-apt-repository -y ppa:deadsnakes/ppa
        sudo apt-get update -qq
    fi

    info "Installing python${PY_VER}..."
    sudo apt-get install -y --no-install-recommends \
        "python${PY_VER}" \
        "python${PY_VER}-venv" \
        "python${PY_VER}-dev" \
        || error "Failed to install Python ${PY_VER}."
    PYTHON_BIN="python${PY_VER}"
fi

"${PYTHON_BIN}" --version

# ── 4. Podman ────────────────────────────────────────────────────────────────────
if command -v podman &>/dev/null; then
    info "Podman already installed: $(podman --version)"
else
    info "Installing Podman..."
    sudo add-apt-repository -y universe 2>/dev/null || true
    sudo apt-get update -qq
    if apt-cache show podman &>/dev/null 2>&1; then
        sudo apt-get install -y --no-install-recommends podman
    else
        info "Podman not in apt — adding Kubic OBS repo for ${UBUNTU_CODENAME}..."
        echo "deb https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/ /" \
            | sudo tee /etc/apt/sources.list.d/kubic-containers.list
        curl -fsSL "https://download.opensuse.org/repositories/devel:/kubic:/libcontainers:/stable/xUbuntu_${UBUNTU_CODENAME}/Release.key" \
            | sudo gpg --dearmor \
            | sudo tee /etc/apt/trusted.gpg.d/kubic-containers.gpg > /dev/null
        sudo apt-get update -qq
        sudo apt-get install -y --no-install-recommends podman
    fi
fi
podman --version

# ── 5. podman-compose ─────────────────────────────────────────────────────────
if command -v podman-compose &>/dev/null; then
    info "podman-compose already installed: $(podman-compose --version)"
else
    # Try apt first; fall back to pipx (PEP 668 safe) or pip3 --user for older Ubuntu
    if apt-cache show podman-compose &>/dev/null 2>&1; then
        info "Installing podman-compose via apt..."
        sudo apt-get install -y --no-install-recommends podman-compose
    elif [ "${USE_PIPX}" = true ]; then
        info "Installing podman-compose via pipx (PEP 668 system)..."
        pipx install podman-compose
        pipx ensurepath
        export PATH="$HOME/.local/bin:$PATH"
    else
        info "Installing podman-compose via pip3 --user..."
        pip3 install --user podman-compose
        export PATH="$HOME/.local/bin:$PATH"
    fi
fi

# Ensure ~/.local/bin is in PATH for this session
export PATH="$HOME/.local/bin:$PATH"
podman-compose --version

# ── 6. uv ─────────────────────────────────────────────────────────────────────
if command -v uv &>/dev/null; then
    info "uv already installed: $(uv --version)"
else
    info "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

# Persist PATH additions to .bashrc if not already present
if ! grep -q '.local/bin' "$HOME/.bashrc" 2>/dev/null; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    info "Added ~/.local/bin to ~/.bashrc"
fi

# ── 7. Rootless Podman ───────────────────────────────────────────────────────────
info "Configuring rootless Podman..."
if ! grep -q "^$(whoami):" /etc/subuid 2>/dev/null; then
    warn "No subuid entry — adding (requires sudo)"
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

# ── 8. Podman socket ──────────────────────────────────────────────────────────
info "Enabling Podman user socket..."
systemctl --user enable --now podman.socket 2>/dev/null || \
    warn "systemctl --user not available. WSL2: add '[boot]\nsystemd=true' to /etc/wsl.conf"

# ── 9. Backend Python deps ───────────────────────────────────────────────────
info "Installing backend Python dependencies via uv..."
cd "$REPO_ROOT/backend"
uv sync --extra dev

# ── 10. .env ──────────────────────────────────────────────────────────────────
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
