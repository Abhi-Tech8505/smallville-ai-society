# Recovery guide

If `Runner` raises `ReconciliationRequired`, inspect `Repository.recovery()["pending"]`. Ask the authoritative world whether each action happened and obtain its confirmed outcome. Call `Repository.reconcile(turn_id, confirmed_outcome, world)` only after confirmation; this observes current world state and commits without replaying `apply`. If the world cannot establish the result, keep the turn pending and pause Agent 1. Database connection failures also stop new actions. Restart with `create_agent(world)` after pending actions are resolved.
