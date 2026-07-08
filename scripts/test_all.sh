#!/usr/bin/env bash
set -euo pipefail

PYTHON="${PYTHON:-.venv/bin/python}"

run_suite() {
  local label="$1"
  local path="$2"
  echo "=== $label ==="
  "$PYTHON" -m pytest "$path" -q --tb=short
}

run_suite backend   backend/tests/
run_suite gnosis    plugins/gnosis/tests/
run_suite knowsys   plugins/knowsys/tests/
run_suite magi      plugins/magi/tests/
run_suite neurolink plugins/neurolink/tests/
run_suite scaffold  plugins/scaffold/tests/
