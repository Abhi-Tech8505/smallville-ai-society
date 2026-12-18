# Smallville Agent 2: Memory, Recall, and Experience-Based Decisions

This is a standalone Python simulation agent. It has no assigned job or role and stores/retrieves only memories belonging to `agent_2`.

## Requirements

- Python 3.12+
- PostgreSQL with permission to create the `vector` extension
- Ollama with `llama3.2:1b` and `all-minilm` available

## Setup (PowerShell)

From this directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
ollama pull llama3.2:1b
ollama pull all-minilm
```

Configure PostgreSQL credentials before running the application. Defaults are `localhost:5432`, database `sv_agent_2`, user `postgres`, and an empty password.

```powershell
$env:DB_HOST = "localhost"
$env:DB_PORT = "5432"
$env:DB_NAME = "sv_agent_2"
$env:DB_USER = "postgres"
$env:DB_PASSWORD = "your-local-postgres-password"
```

The database `sv_agent_2` must already exist. The application creates the `vector` extension and its own tables on startup.

## Database schema

`state` stores the latest JSON state for the agent:

- `agent_id` (primary key)
- `updated_at`
- `state` (`JSONB`)

`memories` stores private episodic memory:

- `id` (primary key)
- `agent_id`
- `memory_type`
- `created_at`
- `text`
- `importance` (0.0-1.0)
- `embedding` (`vector(384)`)

Each turn writes its current state and all generated memories within one PostgreSQL transaction. Retrieval filters to `agent_id = 'agent_2'`, ranks by cosine similarity, recency, and importance, and returns at most three memories. Retrieved IDs are logged.

## Tests

```powershell
pytest
```

The unit tests cover the strict decision contract, starting state, grid rules, and private memory scoping without requiring a running database or Ollama server.

## Memory-on vs. memory-off experiment

```powershell
python runner.py --experiment
```

The experiment records an observation that agent_2 found water beside the rocks, then asks the model to choose a target for a high-thirst observation both with the retrieved memory and without memories. It prints a side-by-side comparison.

## Heartbeat

One hour (3,600 one-second snapshots):

```powershell
python runner.py --heartbeat
```

Quick 10-second test:

```powershell
python runner.py --heartbeat --duration 10
```

Heartbeat output is appended to `logs/heartbeat.jsonl` by default. Each JSONL row includes a UTC timestamp, snapshot number, retrieved memory IDs, prompt/context character length, and response time in seconds. Use `--log-file path\to\file.jsonl` to choose another output file.
