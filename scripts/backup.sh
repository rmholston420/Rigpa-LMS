#!/usr/bin/env bash
# scripts/backup.sh - Postgres-only timestamped dump (ADR-014).
#
# Writes ``backups/rigpa-lms-YYYYMMDD-HHMMSS.sql.gz`` by running ``pg_dump``
# inside the running Postgres container. Override container/db/user via env:
#   BACKUP_CONTAINER (default: rigpa-postgres)
#   BACKUP_DB        (default: rigpa_lms)
#   BACKUP_USER      (default: rigpa)
#   RUNTIME          (auto-detected: podman -> docker)
set -euo pipefail

RUNTIME="${RUNTIME:-$(command -v podman >/dev/null 2>&1 && echo podman || echo docker)}"
BACKUP_CONTAINER="${BACKUP_CONTAINER:-rigpa-postgres}"
BACKUP_DB="${BACKUP_DB:-rigpa_lms}"
BACKUP_USER="${BACKUP_USER:-rigpa}"

mkdir -p backups
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
DEST="backups/rigpa-lms-${TIMESTAMP}.sql.gz"

"$RUNTIME" exec "$BACKUP_CONTAINER" pg_dump -U "$BACKUP_USER" "$BACKUP_DB" \
    | gzip > "$DEST"

echo "Backup written to $DEST"
