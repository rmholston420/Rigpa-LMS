#!/usr/bin/env bash
# =============================================================================
# scripts/uninstall.sh
# Rigpa-v3 — Layer 6, Step 6.4
#
# Gracefully removes Rigpa-v3 runtime artefacts from the current user account.
#
# What this script DOES:
#   - Stops and disables all Quadlet / systemd units
#   - Removes Quadlet unit files from ~/.config/containers/systemd/
#   - Optionally removes Podman named volumes (with confirmation)
#
# What this script does NOT do:
#   - Remove system packages (podman, bluez, python3.12, …)
#   - Remove Podman itself
#   - Remove uv, Ollama, or any user-wide tools
# =============================================================================
set -euo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info()  { printf "${GREEN}[uninstall]${NC} %s\n" "$*"; }
warn()  { printf "${YELLOW}[uninstall]${NC} %s\n" "$*"; }
err()   { printf "${RED}[uninstall]${NC} %s\n" "$*" >&2; }

# ---------------------------------------------------------------------------
# Rigpa unit names (must stay in sync with infra/quadlet/)
# ---------------------------------------------------------------------------
RIGPA_UNITS=(
  rigpa.target
  rigpa-backend.service
  rigpa-postgres.service
  rigpa-redis.service
  rigpa-qdrant.service
  rigpa-neo4j.service
)

RIGPA_VOLUMES=(
  rigpa-postgres
  rigpa-redis
  rigpa-qdrant
  rigpa-neo4j
  rigpa-lancedb
  rigpa-worktrees
)

QUADLET_DIR="$HOME/.config/containers/systemd"
OLLAMA_USER_SERVICE="$HOME/.config/systemd/user/ollama.service"

# ===========================================================================
# STEP 1 — Stop and disable Quadlet units
# ===========================================================================
info "Stopping Rigpa units..."
for unit in "${RIGPA_UNITS[@]}"; do
  if systemctl --user is-active --quiet "$unit" 2>/dev/null; then
    systemctl --user stop "$unit" && info "  Stopped: $unit" || warn "  Failed to stop $unit"
  else
    info "  Already stopped: $unit"
  fi
done

info "Disabling Rigpa units..."
for unit in "${RIGPA_UNITS[@]}"; do
  if systemctl --user is-enabled --quiet "$unit" 2>/dev/null; then
    systemctl --user disable "$unit" 2>/dev/null || true
    info "  Disabled: $unit"
  fi
done

# Stop Ollama service
if systemctl --user is-active --quiet ollama.service 2>/dev/null; then
  systemctl --user stop ollama.service && info "  Stopped: ollama.service"
fi
if systemctl --user is-enabled --quiet ollama.service 2>/dev/null; then
  systemctl --user disable ollama.service 2>/dev/null || true
  info "  Disabled: ollama.service"
fi

# ===========================================================================
# STEP 2 — Remove Quadlet unit files
# ===========================================================================
info "Removing Quadlet unit files from $QUADLET_DIR ..."
RIGPA_FILE_PATTERNS=(
  rigpa.target
  rigpa-backend.container
  rigpa-postgres.container
  rigpa-redis.container
  rigpa-qdrant.container
  rigpa-neo4j.container
  rigpa.network
  rigpa-postgres.volume
  rigpa-redis.volume
  rigpa-qdrant.volume
  rigpa-neo4j.volume
  rigpa-lancedb.volume
  rigpa-worktrees.volume
)

for f in "${RIGPA_FILE_PATTERNS[@]}"; do
  target="$QUADLET_DIR/$f"
  if [ -f "$target" ]; then
    rm -f "$target"
    info "  Removed: $target"
  fi
done

# Remove Ollama user service file
if [ -f "$OLLAMA_USER_SERVICE" ]; then
  rm -f "$OLLAMA_USER_SERVICE"
  info "  Removed: $OLLAMA_USER_SERVICE"
fi

# Reload systemd to pick up removals
systemctl --user daemon-reload
info "systemd user daemon reloaded."

# ===========================================================================
# STEP 3 — Optionally remove Podman volumes
# ===========================================================================
echo
warn "The following Podman volumes contain ALL persistent Rigpa data"
warn "(database, vector store, knowledge graph, LanceDB, work trees):"
for v in "${RIGPA_VOLUMES[@]}"; do
  echo "  - $v"
done
echo

read -r -p "Delete these volumes? This is IRREVERSIBLE. [y/N] " confirm
case "$confirm" in
  [yY][eE][sS]|[yY])
    info "Removing Podman volumes..."
    for vol in "${RIGPA_VOLUMES[@]}"; do
      if podman volume exists "$vol" 2>/dev/null; then
        podman volume rm "$vol" && info "  Removed volume: $vol"
      else
        info "  Volume not found (skipped): $vol"
      fi
    done
    ;;
  *)
    warn "Volume removal skipped. Volumes are still intact."
    ;;
esac

# ===========================================================================
# Done
# ===========================================================================
echo
info "Uninstall complete."
info "System packages (podman, bluez, python3.12, etc.) were NOT removed."
info "Re-install at any time with: ./scripts/install.sh"
echo
