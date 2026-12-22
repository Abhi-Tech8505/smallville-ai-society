# Integration guide

Copy the Agent 1 source tree into a package named `starsh_ai` on the team integration branch, or add this branch as a separately reviewed subtree. Do not merge unrelated histories automatically. From the parent directory, import `from starsh_ai.agent import create_agent`, then call `runner = create_agent(external_world)`, `runner.turn()` only while idle, and `runner.close()` when the run ends. The external adapter must implement the contract in HANDOVER_CONTRACT.md. No shared Pygame environment or other agents are part of this branch.
