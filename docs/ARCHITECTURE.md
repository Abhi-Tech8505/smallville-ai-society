# Architecture

`agent.create_agent(world)` injects a replaceable world, repository, embedder, and model. `simulation.continuous.ContinuousSimulation` schedules world ticks on a monotonic clock, runs one turn on a single worker, and runs heartbeat logging on a separate thread. The heartbeat samples the authoritative world state and writes allowlisted JSONL fields with UTC timestamps. A decision worker performs memory retrieval, Qwen inference, validation with at most one corrective retry, pending-action persistence, one `apply`, result observation, and a single transaction commit. The runner waits for `duration_s` after a completed action before requesting another decision. A world adapter used concurrently must make `observe`, `apply`, and optional `tick` thread safe.

The world owns coordinates, needs, resources, and outcomes. Pending actions after an interrupted `apply` require operator reconciliation. See RECOVERY_GUIDE.md.
