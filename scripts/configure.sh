#!/usr/bin/env bash
# =============================================================================
# scripts/configure.sh
# Rigpa-v3 — Layer 6, Step 6.2
#
# Generates .env from .env.template using live or pre-computed hardware data.
#
# Usage:
#   ./scripts/configure.sh                          # detect hardware live
#   ./scripts/configure.sh --profile path/hw.json   # use pre-computed JSON
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------
PROFILE_FILE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile)
      PROFILE_FILE="$2"
      shift 2
      ;;
    *)
      echo "[configure] Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

# ---------------------------------------------------------------------------
# Acquire hardware profile
# ---------------------------------------------------------------------------
if [ -n "$PROFILE_FILE" ]; then
  if [ ! -f "$PROFILE_FILE" ]; then
    echo "[configure] ERROR: profile file not found: $PROFILE_FILE" >&2
    exit 1
  fi
  PROFILE=$(cat "$PROFILE_FILE")
  echo "[configure] Using pre-computed hardware profile: $PROFILE_FILE"
else
  echo "[configure] Running hardware detection..."
  PROFILE=$("$SCRIPT_DIR/detect_hardware.sh")
fi

# ---------------------------------------------------------------------------
# JSON extraction
# python3 is guaranteed present on the target platform (Ubuntu 22.04/24.04).
# We use it for reliable string parsing that handles spaces, colons, and
# special characters inside values (MAC addresses, GPU names, etc.).
# ---------------------------------------------------------------------------
json_get_str() {
  # json_get_str <key> <json>  -> string value, empty string on missing key
  local key="$1"
  local json="$2"
  printf '%s' "$json" | python3 -c \
    "import sys,json; d=json.load(sys.stdin); print(d.get('${key}','unknown'),end='')"
}

json_get_int() {
  # json_get_int <key> <json>  -> integer value, 0 on missing key
  local key="$1"
  local json="$2"
  printf '%s' "$json" | python3 -c \
    "import sys,json; d=json.load(sys.stdin); print(int(d.get('${key}',0)),end='')"
}

GPU_VENDOR=$(json_get_str 'gpu_vendor' "$PROFILE")
GPU_MODEL=$(json_get_str  'gpu_model'  "$PROFILE")
RAM_GB=$(json_get_int     'ram_gb'     "$PROFILE")
BT_ADAPTER=$(json_get_str 'bluetooth_adapter' "$PROFILE")

# Sanitise RAM_GB — must be an integer for arithmetic
if ! [[ "$RAM_GB" =~ ^[0-9]+$ ]]; then
  RAM_GB=0
fi

# ---------------------------------------------------------------------------
# Model selection based on RAM
# ---------------------------------------------------------------------------
if   [ "$RAM_GB" -ge 64 ]; then
  OLLAMA_DEFAULT_MODEL="mistral:32b-instruct"
elif [ "$RAM_GB" -ge 32 ]; then
  OLLAMA_DEFAULT_MODEL="mistral:7b-instruct"
elif [ "$RAM_GB" -ge 16 ]; then
  OLLAMA_DEFAULT_MODEL="llama3.2:3b"
else
  OLLAMA_DEFAULT_MODEL="phi3:mini"
fi

# ---------------------------------------------------------------------------
# GPU device flag for Podman
# ---------------------------------------------------------------------------
case "$GPU_VENDOR" in
  nvidia)
    PODMAN_GPU_DEVICE_FLAG="--device nvidia.com/gpu=all"
    ;;
  amd)
    PODMAN_GPU_DEVICE_FLAG="--device /dev/kfd --device /dev/dri"
    ;;
  *)
    PODMAN_GPU_DEVICE_FLAG=""
    ;;
esac

# ---------------------------------------------------------------------------
# Neurolink / BLE detection
# ---------------------------------------------------------------------------
if [ "$BT_ADAPTER" != "none" ] && [ "$BT_ADAPTER" != "unknown" ] && [ -n "$BT_ADAPTER" ]; then
  RIGPA_PLUGIN_NEUROLINK_ENABLED="true"
  RIGPA_PLUGIN_NEUROLINK_HARDWARE="true"
  NEUROLINK_STATUS="enabled (adapter: $BT_ADAPTER)"
else
  RIGPA_PLUGIN_NEUROLINK_ENABLED="false"
  RIGPA_PLUGIN_NEUROLINK_HARDWARE="false"
  NEUROLINK_STATUS="disabled (no BLE adapter detected)"
fi

# ---------------------------------------------------------------------------
# Secret generation
# ---------------------------------------------------------------------------
POSTGRES_PASSWORD=$(openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 32)
SECRET_KEY=$(openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 48)

# ---------------------------------------------------------------------------
# Write .env  (NEVER overwrite an existing file)
# ---------------------------------------------------------------------------
ENV_FILE="$REPO_ROOT/.env"
TEMPLATE_FILE="$REPO_ROOT/.env.template"

if [ -f "$ENV_FILE" ]; then
  echo "[configure] WARNING: .env already exists — skipping write." \
    "Delete $ENV_FILE and re-run to regenerate."
else
  if [ ! -f "$TEMPLATE_FILE" ]; then
    echo "[configure] ERROR: .env.template not found at $TEMPLATE_FILE" >&2
    exit 1
  fi

  sed \
    -e "s|CHANGEME-run-configure.sh|${SECRET_KEY}|g" \
    -e "s|CHANGEME|${POSTGRES_PASSWORD}|g" \
    -e "s|OLLAMA_DEFAULT_MODEL=.*|OLLAMA_DEFAULT_MODEL=${OLLAMA_DEFAULT_MODEL}|g" \
    -e "s|PODMAN_GPU_DEVICE_FLAG=.*|PODMAN_GPU_DEVICE_FLAG=${PODMAN_GPU_DEVICE_FLAG}|g" \
    -e "s|RIGPA_PLUGIN_NEUROLINK_ENABLED=.*|RIGPA_PLUGIN_NEUROLINK_ENABLED=${RIGPA_PLUGIN_NEUROLINK_ENABLED}|g" \
    -e "s|RIGPA_PLUGIN_NEUROLINK_HARDWARE=.*|RIGPA_PLUGIN_NEUROLINK_HARDWARE=${RIGPA_PLUGIN_NEUROLINK_HARDWARE}|g" \
    "$TEMPLATE_FILE" > "$ENV_FILE"

  chmod 600 "$ENV_FILE"
  echo "[configure] .env written."
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo
echo "======================================================="
echo " Rigpa-v3 Configuration Summary"
echo "======================================================="
printf "  GPU       : %s (%s)\n" "$GPU_VENDOR" "$GPU_MODEL"
printf "  RAM       : %d GB\n"     "$RAM_GB"
printf "  Model     : %s\n"        "$OLLAMA_DEFAULT_MODEL"
printf "  Neurolink : %s\n"        "$NEUROLINK_STATUS"
echo "======================================================="
echo
