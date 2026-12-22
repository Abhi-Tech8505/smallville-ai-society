# Testing and soak commands

From `/content/starsh_ai`:

```bash
PYTHONPATH=/content/starsh_ai:/content .venv/bin/python -m pytest -q
PYTHONPATH=. .venv/bin/python evaluation/run_scenarios.py
PYTHONPATH=/content .venv/bin/python -m starsh_ai.simulation.cli --world-factory starsh_ai.world.mock_world:create_world --seconds 60 --log logs/smoke_60s.jsonl
PYTHONPATH=/content .venv/bin/python -m starsh_ai.simulation.cli --world-factory starsh_ai.world.mock_world:create_world --seconds 300 --log logs/stability_5m.jsonl
PYTHONPATH=/content .venv/bin/python -m starsh_ai.simulation.cli --world-factory starsh_ai.world.mock_world:create_world --seconds 900 --log logs/intermediate_15m.jsonl
PYTHONPATH=/content .venv/bin/python -m starsh_ai.simulation.cli --world-factory starsh_ai.world.mock_world:create_world --seconds 3600 --heartbeats 3600 --log logs/acceptance_1h.jsonl
```

Set `DATABASE_URL` and start Ollama before continuous tests. Use a fresh log file per run. The one hour acceptance target is 3600 heartbeat rows with unique ticks 1 through 3600, zero duplicate turn commits, and no missing rows. `--heartbeats` allows up to 30 seconds beyond the requested duration for scheduling jitter. Check rows with `wc -l logs/acceptance_1h.jsonl`; inspect tick uniqueness and sequence with a JSONL parser. A long run is accepted only if its actual duration and database evidence support it.

Generate a run report with `PYTHONPATH=. .venv/bin/python evaluation/analyze_run.py logs/acceptance_1h.jsonl --output evaluation/results/acceptance_1h_report.json`. With `DATABASE_URL` set, this joins heartbeat evidence to completed turns and outcomes. The runner also writes `logs/acceptance_1h.turns.jsonl` with actual observations, memories, model decisions, validation feedback, and outcomes. Preserve reviewed non-sensitive evidence in Drive separately; logs and model files stay out of Git.

Metric denominators: first attempt validity and retry are per first decision request; final validity, feasibility, success, and fallback are per completed scenario or turn; latency percentiles use measured inference requests; retrieval latency uses retrieval calls; survival duration is elapsed world time until health reaches zero or run ends; health and consumption are per sampled tick and world reported resource delta; database failures count attempted operations; duplicate commits count rejected turn commits; missing heartbeats equal expected monotonic second ticks minus distinct logged ticks. Scripted evaluations report unavailable metrics as null.
