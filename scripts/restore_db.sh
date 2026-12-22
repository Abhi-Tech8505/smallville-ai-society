#!/usr/bin/env bash
set -euo pipefail
: "${1:?Pass a database dump path}"
database="${STARSH_RESTORE_DB:-sv_agent_1}"
case "$database" in sv_agent_1|sv_agent_1_*);; *) echo 'Refusing unrelated database' >&2; exit 1;; esac
runuser -u postgres -- pg_restore --dbname="$database" --clean --if-exists --no-owner --no-acl "$1"
