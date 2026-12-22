# Starsh AI — Agent 1

Agent 1 is an independently importable package. Import `starsh_ai.agent.create_agent` from the parent directory; pass a world with `observe(agent_id)` and `apply(decision)`. Importing the package starts no services.

## Run and evaluate

From `/content/starsh_ai`, set `DATABASE_URL` to the Agent 1 PostgreSQL database and ensure Ollama serves `qwen2.5:1.5b` and `all-minilm`. Run `PYTHONPATH=/content .venv/bin/python -m starsh_ai.simulation.cli --world-factory starsh_ai.world.mock_world:create_world --seconds 60 --log logs/smoke_60s.jsonl`. This local mock is for Agent 1 testing only. Replace the factory with a future external world module. Run `PYTHONPATH=/content/starsh_ai:/content .venv/bin/python -m pytest -q` and `PYTHONPATH=. .venv/bin/python evaluation/run_scenarios.py` for tests and scripted evidence.

See [docs/TESTING.md](docs/TESTING.md) for 5, 15, and 60 minute commands and acceptance criteria. `evaluation/results/` contains labeled scripted and real-model evidence. These trajectories are candidates for future human review, not approved training data.

Measured results from this phase are in [docs/ACCEPTANCE_REPORT.md](docs/ACCEPTANCE_REPORT.md). The 60-second and five-minute real-model runs passed their heartbeat and database checks. The 15-minute and one-hour acceptance runs remain unexecuted.

Agent 1 runs independently against an injected world with `observe(agent_id)` and `apply(decision)`. The world owns authoritative state. Model and plan actions are validated against the latest observation. No other agent or shared Pygame world is implemented here.

## Colab setup

Set `STARSH_DB_PASSWORD` in the shell, then run `bash scripts/setup_colab.sh`. The database setup creates `sv_agent_1`, the `starsh_agent_1` login role, and pgvector. It grants that role connection and table data permissions in this database. Set `DATABASE_URL` in the environment to a URL for that role and database. Never put its password in source control. `.env.example` lists the other settings. SQL migrations are in `migrations/`. Run `bash scripts/migrate.sh` after a source update.

The installed all-minilm model returned 384 dimensions during development; the embedding API checks this before storage. Migration 001 defines `vector(384)`. A different embedding model requires a new migration.

The schema has tables for runs, completed turns, state, observations, decisions, outcomes, memories, embeddings, reflections, plans, communication events, and pending world actions. Every row with agent data is constrained to `agent_1`. Run and turn UUIDs identify execution; `(run_id, ordinal)` is also unique. One transaction commits the observation, decision, outcome, resulting world observation, and memories. Queries use parameters, including pgvector search.

## Recovery and limits

`Repository.recovery()` loads the last committed state, completed turn IDs, recent observations and memories, active plan, reflections, and pending actions. The runner refuses new turns when a pending world action exists. An operator must confirm its actual outcome from the world, then call `Repository.reconcile(turn_id, confirmed_outcome, world)`. Reconciliation observes the world again and commits; it never calls `apply` again. PostgreSQL cannot roll back an external world action. If the world cannot establish whether it occurred, leave the turn pending until that is resolved. On a database connection failure, no new world action should be attempted. Call `Runner.close()` for a clean run end.

Memories are concise records from observations and completed outcomes; peer messages are recorded as claims by peers. Retrieval uses Agent 1 records, cosine distance, recency tie breaking, and a maximum of three results. Current observations and action validation take precedence over memories. Failed embedding service calls leave factual memories without vectors and allow decisions to continue. Reflection runs every five committed actions or on a failed action. Plans contain two or three steps, and each action is revalidated. This adapts behavior from memory; it does not train or update Qwen weights.

## Backup and tests

Set `STARSH_DB_BACKUP_DIR` to a directory outside this repository, such as a mounted Drive path, then run `bash scripts/backup_db.sh`. Restore a dump with `bash scripts/restore_db.sh /path/to/dump` as the Colab administrator; it targets `sv_agent_1` by default and replaces matching objects. Set `STARSH_RESTORE_DB` for an isolated test database. `scripts/backup.sh` backs up source separately and excludes credentials, database dumps, models, caches, and virtual environments.

Run `.venv/bin/python -m pytest` for pure tests. Set `TEST_DATABASE_URL` to an isolated PostgreSQL database for real integration tests. Set `EVAL_DATABASE_URL` to a separate empty database and run `PYTHONPATH=. .venv/bin/python evaluation/compare_memory.py` for a controlled Qwen comparison. It reports retrieval accuracy, validated decision feasibility, goal match, and latency for both prompt variants; it does not assume a benefit.
