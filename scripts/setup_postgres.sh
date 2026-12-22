#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${STARSH_DB_PASSWORD:?Set STARSH_DB_PASSWORD in the environment}"
service postgresql start
runuser -u postgres -- psql -v ON_ERROR_STOP=1 <<'SQL'
\getenv role_password STARSH_DB_PASSWORD
SELECT format('CREATE ROLE starsh_agent_1 LOGIN PASSWORD %L', :'role_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='starsh_agent_1') \gexec
SELECT format('ALTER ROLE starsh_agent_1 PASSWORD %L', :'role_password') \gexec
SQL
if ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname='sv_agent_1'" | grep -q 1; then
  runuser -u postgres -- createdb sv_agent_1
fi
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -d sv_agent_1 <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;
GRANT CONNECT ON DATABASE sv_agent_1 TO starsh_agent_1;
GRANT USAGE ON SCHEMA public TO starsh_agent_1;
SQL
bash scripts/migrate.sh
echo 'Set DATABASE_URL using your role password; do not store it in Git.'
