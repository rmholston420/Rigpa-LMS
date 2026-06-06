#!/usr/bin/env bash
# =============================================================================
# scripts/detect_hardware.sh
# Rigpa-v3 — Layer 6, Step 6.1
#
# Probes the local machine and emits a single JSON object to stdout.
# Every field degrades gracefully to "unknown" when the required tool is
# absent — the caller must never receive a non-zero exit code due to a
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

json_string() {
  # Escape a value for embedding in a JSON string literal.
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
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
  gpu_model=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null \
    | head -n1 \
    | tr -d '\r' \
    || echo "unknown")
  cuda_driver=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader \
    2>/dev/null \
    | head -n1 \
    | tr -d '\r' \
    || echo "unknown")
  # compute capability (major.minor) — requires nvidia-smi ≥ 520
  compute_capability=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader \
    2>/dev/null \
    | head -n1 \
    | tr -d '\r' \
    || echo "unknown")
elif cmd_exists rocm-smi; then
  gpu_vendor="amd"
  gpu_model=$(rocm-smi --showproductname 2>/dev/null \
    | grep -i 'GPU\[' \
    | head -n1 \
    | sed 's/.*: //' \
    | tr -d '\r' \
    || echo "unknown")
fi

# ---------------------------------------------------------------------------
# Bluetooth / BlueZ detection (critical for Athena BLE 5.3 check)
# ---------------------------------------------------------------------------
bluetooth_adapter="none"
bluez_version="unknown"

if cmd_exists hciconfig; then
  bluetooth_adapter=$(hciconfig 2>/dev/null \
    | grep -i 'BD Address' \
    | head -n1 \
    | awk '{print $3}' \
    || echo "none")
  [ -z "$bluetooth_adapter" ] && bluetooth_adapter="none"
fi

if cmd_exists bluetoothctl; then
  # Try to get first adapter name from bluetoothctl list
  bt_name=$(bluetoothctl list 2>/dev/null \
    | head -n1 \
    | sed 's/Controller [0-9A-F:]* //' \
    | tr -d '\r' \
    || echo "")
  [ -n "$bt_name" ] && bluetooth_adapter="$bt_name"
fi

if cmd_exists bluetoothd; then
  bluez_version=$(bluetoothd --version 2>/dev/null \
    | tr -d '\r' \
    || echo "unknown")
fi

# ---------------------------------------------------------------------------
# RAM (GB, integer floor)
# ---------------------------------------------------------------------------
ram_gb="unknown"
if [ -f /proc/meminfo ]; then
  ram_kb=$(grep -i '^MemTotal:' /proc/meminfo | awk '{print $2}' || echo "0")
  ram_gb=$(( ram_kb / 1024 / 1024 ))
fi

# ---------------------------------------------------------------------------
# CPU cores
# ---------------------------------------------------------------------------
cpu_cores="unknown"
if cmd_exists nproc; then
  cpu_cores=$(nproc --all 2>/dev/null || echo "unknown")
elif [ -f /proc/cpuinfo ]; then
  cpu_cores=$(grep -c '^processor' /proc/cpuinfo || echo "unknown")
fi

# ---------------------------------------------------------------------------
# Free disk space (GB, integer floor, on the filesystem hosting $HOME)
# ---------------------------------------------------------------------------
disk_free_gb="unknown"
if cmd_exists df; then
  disk_free_kb=$(df --block-size=1K "$HOME" 2>/dev/null \
    | tail -n1 \
    | awk '{print $4}' \
    || echo "0")
  disk_free_gb=$(( disk_free_kb / 1024 / 1024 ))
fi

# ---------------------------------------------------------------------------
# Podman version
# ---------------------------------------------------------------------------
podman_version="unknown"
if cmd_exists podman; then
  podman_version=$(podman --version 2>/dev/null \
    | awk '{print $NF}' \
    | tr -d '\r' \
    || echo "unknown")
fi

# ---------------------------------------------------------------------------
# Emit JSON
# ---------------------------------------------------------------------------
cat <<EOF
{
  "gpu_vendor": "$(json_string "$gpu_vendor")",
  "gpu_model": "$(json_string "$gpu_model")",
  "cuda_driver": "$(json_string "$cuda_driver")",
  "compute_capability": "$(json_string "$compute_capability")",
  "bluetooth_adapter": "$(json_string "$bluetooth_adapter")",
  "bluez_version": "$(json_string "$bluez_version")",
  "ram_gb": $ram_gb,
  "cpu_cores": $cpu_cores,
  "disk_free_gb": $disk_free_gb,
  "podman_version": "$(json_string "$podman_version")"
}
EOF
