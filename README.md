# Starsh AI

Standalone Agent 1 (`agent_1`) foundation for Smallville AI Society. Agent behavior, the mock world, and decision making are delivered in later phases.

## Colab setup

Run `bash scripts/setup_colab.sh`. The script recreates a Python 3.12 virtual environment, installs dependencies and local services, and pulls Ollama models. It requires package installation and internet access. GPU use must be checked during inference.

Run `.venv/bin/python scripts/smoke_test.py` for a real model response. Run `.venv/bin/python -m pytest` for tests. Run `python3.12 agent.py` to check the entry point.

Configuration defaults are in `config.py`; copy `.env.example` to `.env` and set environment variables as needed. Never commit `.env`.

## Source backup

Mount Google Drive, then run `bash scripts/backup.sh`. It copies source to `/content/drive/MyDrive/Smallville/StarshAI/` while excluding secrets, models, caches, database contents, logs, and virtual environments. It does not delete destination files.

## Integration boundary

The future world provides `observe(agent_id)` and `apply(decision)` and owns authoritative state. See `AGENTS.md` for permanent project limits.
