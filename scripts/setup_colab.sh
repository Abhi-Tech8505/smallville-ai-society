#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v python3.12 >/dev/null || { echo 'Python 3.12 is required.' >&2; exit 1; }
if ! command -v psql >/dev/null || ! command -v zstd >/dev/null || ! python3.12 -m ensurepip --version >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y postgresql postgresql-server-dev-16 build-essential git curl zstd python3.12-venv
fi
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh -o /tmp/starsh-ollama-install.sh
  sh /tmp/starsh-ollama-install.sh
fi
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if ! find /usr/share/postgresql -name vector.control -print -quit 2>/dev/null | grep -q .; then
  apt-get update
  if apt-cache show postgresql-16-pgvector >/dev/null 2>&1; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y postgresql-16-pgvector
  else
    echo 'pgvector package unavailable; vector memory requires extension installation.' >&2
  fi
fi
service postgresql start
if ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='starsh'" | grep -q 1; then
  runuser -u postgres -- psql -c "CREATE ROLE starsh LOGIN PASSWORD 'starsh'"
fi
if ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname='starsh_ai'" | grep -q 1; then
  runuser -u postgres -- createdb -O starsh starsh_ai
fi
if test -f "$(pg_config --sharedir)/extension/vector.control"; then
  runuser -u postgres -- psql -d starsh_ai -c 'CREATE EXTENSION IF NOT EXISTS vector'
fi
if ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  OLLAMA_HOST=127.0.0.1:11434 setsid -f ollama serve > logs/ollama.log 2>&1 < /dev/null
  for _ in {1..30}; do
    curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 1
  done
fi
curl -fsS http://127.0.0.1:11434/api/version >/dev/null
ollama pull qwen2.5:1.5b
ollama pull all-minilm
echo 'Setup complete. Run .venv/bin/python scripts/smoke_test.py.'
