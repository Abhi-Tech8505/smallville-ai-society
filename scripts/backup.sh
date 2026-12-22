#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
destination=/content/drive/MyDrive/Smallville/StarshAI
mountpoint -q /content/drive || { echo 'Google Drive is not mounted.' >&2; exit 1; }
mkdir -p "$destination"
rsync -a --exclude='.git/' --exclude='.venv/' --exclude='.env' --include='.env.example' --exclude='.env.*' \
  --exclude='**/__pycache__/' --exclude='.pytest_cache/' \
  --exclude='logs/' --exclude='models/' --exclude='*.dump' --exclude='*.sqlite3' \
  --exclude='postgres_data/' --include='migrations/***' --exclude='*.sql' --exclude='*.backup' \
  --exclude='*.gguf' --exclude='*.safetensors' --exclude='*.log' --exclude='*.pem' --exclude='*.key' \
  --exclude='*token*' --exclude='*credential*' ./ "$destination/"
echo "Source backup written to $destination"
