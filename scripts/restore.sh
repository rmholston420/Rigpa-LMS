#!/usr/bin/env bash
# scripts/restore.sh - Restore a Postgres backup produced by scripts/backup.sh.
#
# Usage:
#   scripts/restore.sh path/to/rigpa-lms-YYYYMMDD-HHMMSS.sql.gz
#
# Environment overrides match scripts/backup.sh.
set -euo pipefail

if [[ "${1:-}" == "" ]]; then
    echo "Usage: $0 <backup.sql.gz>" >&2
    exit 2
fi

BACKUP_PATH="$1"
if [[ ! -f "$BACKUP_PATH" ]]; then
    echo "Backup file not found: $BACKUP_PATH" >&2
    exit 1
fi

RUNTIME="${RUNTIME:-$(command -v podman >/dev/null 2>&1 && echo podman || echo docker)}"
BACKUP_CONTAINER="${BACKUP_CONTAINER:-rigpa-postgres}"
BACKUP_DB="${BACKUP_DB:-rigpa_lms}"
BACKUP_USER="${BACKUP_USER:-rigpa}"

gunzip -c "$BACKUP_PATH" \
    | "$RUNTIME" exec -i "$BACKUP_CONTAINER" \
        psql -U "$BACKUP_USER" -d "$BACKUP_DB"

echo "Restored ${BACKUP_DB} from ${BACKUP_PATH}"
