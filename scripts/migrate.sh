#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for migration in migrations/[0-9]*.sql; do
  version="$(basename "$migration" | cut -d_ -f1)"
  if ! runuser -u postgres -- psql -d sv_agent_1 -tAc "SELECT 1 FROM schema_migrations WHERE version=$((10#$version))" 2>/dev/null | grep -q 1; then
    runuser -u postgres -- psql -v ON_ERROR_STOP=1 -d sv_agent_1 -f "$PWD/$migration"
  fi
done
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -d sv_agent_1 <<'SQL'
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO starsh_agent_1;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO starsh_agent_1;
SQL
