# Colab setup

In a Colab shell, set `STARSH_DB_PASSWORD` using a secret source, then run `bash scripts/setup_colab.sh`. It creates `.venv`, installs dependencies, starts PostgreSQL and Ollama, installs pgvector where available, and pulls `qwen2.5:1.5b` and `all-minilm`. Set `DATABASE_URL` in the process environment for `starsh_agent_1`. Run `bash scripts/migrate.sh`, `.venv/bin/python scripts/smoke_test.py`, and then the commands in TESTING.md. Keep model files, caches, `.venv`, database data, and credentials outside Git and backups.
