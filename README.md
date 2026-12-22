# Smallville Agent 2: Memory, Recall, and Experience-Based Decisions

This is a standalone Python simulation agent. It has no assigned job or role and stores/retrieves only memories belonging to `agent_2`.

## Requirements

- Python 3.12+
- PostgreSQL with the `pgvector` server extension installed (the Python `pgvector` package is only the client adapter; server files such as `vector.dll` and `vector.control` must be installed in your PostgreSQL server first) and permission to run `CREATE EXTENSION IF NOT EXISTS vector`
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

Configure PostgreSQL credentials before running the application. Defaults are `localhost:5432`, database `sv_agent_2`, user `postgres`, and an empty password. If your target database has another name (for example `sv_agent`), set `$env:DB_NAME` to match in the same PowerShell session:

```powershell
$env:DB_HOST = "localhost"
$env:DB_PORT = "5432"
$env:DB_NAME = "sv_agent_2"
$env:DB_USER = "postgres"
$env:DB_PASSWORD = "your-local-postgres-password"
```

Prerequisites before running `runner.py`:

1. Create the target database (for example `sv_agent` or `sv_agent_2`) in PostgreSQL/DBeaver.
2. Ensure the `pgvector` extension files are installed in your PostgreSQL server (on Windows, build/install from source with Visual Studio C++ tools and `nmake /F Makefile.win` against your PostgreSQL directory, or install compatible server binaries).
3. On startup, the application connects without registering vector types, runs `CREATE EXTENSION IF NOT EXISTS vector`, registers `vector` on the connection, and creates the `state` and `memories` tables. You can also pre-check in SQL against your target database:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
SELECT current_database();
SELECT extname FROM pg_extension WHERE extname = 'vector';
```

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

The unit tests cover the strict decision contract, starting state, grid rules, database initialization order, console output formatting, and private memory scoping without requiring a running database or Ollama server.

## Memory-on vs. memory-off experiment

```powershell
python runner.py --experiment
```

The experiment records an observation that agent_2 found water beside the rocks, then asks the model to choose a target for a high-thirst observation both with the retrieved memory and without memories. It prints a side-by-side comparison along with each condition's reason and any chat message.

## Heartbeat

One hour (3,600 one-second snapshots):

```powershell
python runner.py --heartbeat
```

Quick 10-second test:

```powershell
python runner.py --heartbeat --duration 10
```

Heartbeat output prints each snapshot's chosen action and target, reason, any `talk`/`share` message, outcome, updated position and needs, retrieved memory IDs, and response time to the terminal, and appends timing/context metadata to `logs/heartbeat.jsonl` by default. Each JSONL row includes a UTC timestamp, snapshot number, retrieved memory IDs, prompt/context character length, and response time in seconds. Use `--log-file path\to\file.jsonl` to choose another output file.
