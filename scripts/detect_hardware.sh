#!/usr/bin/env bash
# =============================================================================
# scripts/detect_hardware.sh
# Rigpa-v3 — Layer 6, Step 6.1
#
# Probes the local machine and emits a single JSON object to stdout.
# Every field degrades gracefully to "unknown" / 0 when the required tool
# is absent — the caller must never receive a non-zero exit code due to a
# missing optional tool.
#
# Usage:
#   ./scripts/detect_hardware.sh
#   PROFILE=$(./scripts/detect_hardware.sh)
# =============================================================================
set -euo pipefail

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
cmd_exists() { command -v "$1" &>/dev/null; }

# Sanitise a string for safe embedding inside a JSON double-quoted value:
#   1. Strip ANSI/VT escape sequences (e.g. colour codes from bluetoothctl)
#   2. Strip carriage-returns, newlines, tabs
#   3. Escape backslashes, then double-quotes
clean() {
  printf '%s' "$1" \
    | sed 's/\x1b\[[0-9;]*[a-zA-Z]//g' \
    | tr -d '\r\n\t' \
    | sed 's/\\/\\\\/g; s/"/\\"/g'
}

# Ensure a value used as a JSON *number* is a plain non-negative integer.
safe_int() {
  local v
  v=$(printf '%s' "$1" | tr -d '\r\n\t ' | grep -o '^[0-9]*' || true)
  printf '%s' "${v:-0}"
}

# Run nvidia-smi query, capturing ONLY lines that look like the actual
# csv value (no 'Failed'/'Error' prefix).  Both stdout and stderr are
# captured; if the line contains any NVML error text we discard it.
nvsmi_query() {
  # $1 = --query-gpu field name
  local result
  result=$(nvidia-smi --query-gpu="$1" --format=csv,noheader 2>&1 \
    | head -n1 \
    | tr -d '\r\n' \
    || true)
  # If the result contains known NVML error phrases, return "nvml-error"
  case "$result" in
    *"Failed to initialize"*|*"NVML"*|*"Unable to"*|*"Error"*)
      echo "nvml-error"
      ;;
    "")
      echo "unknown"
      ;;
    *)
      echo "$result"
      ;;
  esac
}

# ---------------------------------------------------------------------------
# GPU detection
# ---------------------------------------------------------------------------
gpu_vendor="cpu"
gpu_model="unknown"
cuda_driver="unknown"
compute_capability="unknown"

if cmd_exists nvidia-smi; then
  gpu_vendor="nvidia"
  # NOTE: if you see "nvml-error" below, your kernel driver and userspace
  # libcuda/libnvidia-ml are out of sync.  Fix with:
  #   sudo apt-get install --reinstall nvidia-driver-<version>
  # or reboot after a driver update.  The script still records vendor=nvidia
  # so configure.sh will apply the correct GPU device flag.
  gpu_model=$(nvsmi_query "name")
  cuda_driver=$(nvsmi_query "driver_version")
  compute_capability=$(nvsmi_query "compute_cap")
elif cmd_exists rocm-smi; then
  gpu_vendor="amd"
  gpu_model=$(rocm-smi --showproductname 2>/dev/null \
    | grep -i 'GPU\[' | head -n1 \
    | sed 's/.*: //' | tr -d '\r\n' || echo "unknown")
fi

# ---------------------------------------------------------------------------
# Bluetooth / BlueZ detection
# ---------------------------------------------------------------------------
bluetooth_adapter="none"
bluez_version="unknown"

if cmd_exists hciconfig; then
  _bt=$(hciconfig 2>/dev/null \
    | grep -i 'BD Address' | head -n1 \
    | awk '{print $3}' | tr -d '\r\n' || true)
  [ -n "$_bt" ] && bluetooth_adapter="$_bt"
fi

if cmd_exists bluetoothctl; then
  _bt_name=$(bluetoothctl --no-color list 2>/dev/null \
    | grep -v '^\[' \
    | grep -i 'Controller' \
    | head -n1 \
    | sed 's/Controller[[:space:]][0-9A-Fa-f:]*[[:space:]]*//' \
    | tr -d '\r\n' \
    || true)
  if [ -n "$_bt_name" ]; then
    bluetooth_adapter="$_bt_name"
  elif [ "$bluetooth_adapter" = "none" ] && cmd_exists hciconfig; then
    _hci=$(hciconfig 2>/dev/null | grep '^hci' | head -n1 | cut -d: -f1 || true)
    [ -n "$_hci" ] && bluetooth_adapter="$_hci"
  fi
fi

if cmd_exists bluetoothd; then
  bluez_version=$(bluetoothd --version 2>/dev/null \
    | tr -d '\r\n' || echo "unknown")
fi

# ---------------------------------------------------------------------------
# RAM (GB, integer floor)
# ---------------------------------------------------------------------------
ram_gb=0
if [ -f /proc/meminfo ]; then
  _ram_kb=$(grep -i '^MemTotal:' /proc/meminfo | awk '{print $2}' || echo "0")
  _ram_kb=$(safe_int "$_ram_kb")
  ram_gb=$(( _ram_kb / 1024 / 1024 ))
fi

# ---------------------------------------------------------------------------
# CPU cores
# ---------------------------------------------------------------------------
cpu_cores=0
if cmd_exists nproc; then
  cpu_cores=$(safe_int "$(nproc --all 2>/dev/null || echo 0)")
elif [ -f /proc/cpuinfo ]; then
  cpu_cores=$(grep -c '^processor' /proc/cpuinfo || echo 0)
fi

# ---------------------------------------------------------------------------
# Free disk space (GB, integer floor, on the filesystem hosting $HOME)
# ---------------------------------------------------------------------------
disk_free_gb=0
if cmd_exists df; then
  _dk=$(df --block-size=1K "$HOME" 2>/dev/null \
    | tail -n1 | awk '{print $4}' || echo "0")
  _dk=$(safe_int "$_dk")
  disk_free_gb=$(( _dk / 1024 / 1024 ))
fi

# ---------------------------------------------------------------------------
# Podman version
# ---------------------------------------------------------------------------
podman_version="unknown"
if cmd_exists podman; then
  podman_version=$(podman --version 2>/dev/null \
    | awk '{print $NF}' | tr -d '\r\n' || echo "unknown")
fi

# ---------------------------------------------------------------------------
# Emit JSON  (all string values pass through clean())
# ---------------------------------------------------------------------------
cat <<EOF
{
  "gpu_vendor": "$(clean "$gpu_vendor")",
  "gpu_model": "$(clean "$gpu_model")",
  "cuda_driver": "$(clean "$cuda_driver")",
  "compute_capability": "$(clean "$compute_capability")",
  "bluetooth_adapter": "$(clean "$bluetooth_adapter")",
  "bluez_version": "$(clean "$bluez_version")",
  "ram_gb": $ram_gb,
  "cpu_cores": $cpu_cores,
  "disk_free_gb": $disk_free_gb,
  "podman_version": "$(clean "$podman_version")"
}
EOF
