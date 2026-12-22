#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DATABASE_URL:?Set DATABASE_URL}"
: "${STARSH_DB_BACKUP_DIR:?Set STARSH_DB_BACKUP_DIR outside the repository}"
mkdir -p "$STARSH_DB_BACKUP_DIR"
destination="$(realpath "$STARSH_DB_BACKUP_DIR")"
case "$destination/" in "$PWD/"*) echo 'Backup directory must be outside repository' >&2; exit 1;; esac
file="$destination/sv_agent_1_$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --format=custom --no-owner --no-acl --dbname="$DATABASE_URL" --file="$file"
chmod 600 "$file"
echo "$file"
