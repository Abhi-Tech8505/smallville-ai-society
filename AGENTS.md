# Starsh AI development instructions

- Work only on Agent 1 in branch `agent-1-starsh-dev`. Its internal ID is always `agent_1`.
- Starsh AI is the project name; do not assign a predefined personality, name, profession, social role, money, or memories.
- Do not edit other agents, the shared Pygame world, other branches, or teammates' code. Do not merge automatically or push to main.
- Keep the agent executable independently. Integrate with a replaceable world through `observe(agent_id)` and `apply(decision)`.
- The world owns authoritative state. Model output must be validated before application.
- Keep credentials, tokens, model files, caches, database contents, and virtual environments out of Git and backups.
- Report actual test and inference results; do not infer GPU use from GPU presence alone.
- Run continuous tests with an injected WorldInterface; verify heartbeat rows and database turns before claiming acceptance.
