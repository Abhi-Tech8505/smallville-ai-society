# Smallville Phase 4.1 verification

23 December 2026 | feature/qwen-multi-agent-integration | base 7250dab

## Verdict — FAIL for reliable two-agent survival

The full 1× graphical hour ran without worker restarts. The separate simulated
day reached tick 86,400 with one restart and complete accounting. Shivmurti
survived. Indrajeet became incapacitated at tick 41,570. The last decision
change passed focused tests but has not been evaluated for another day.
Do not promote this version on the strength of the infrastructure results.

## Recovery and timeline

The authoritative test run was phase41-272e13bd21bc41cfac0eb19b22c7ca9c.
The normal calendar is 86,400 ticks per day, one tick per simulated second,
starting at 08:00 with speed 1. The headless evaluation advances elapsed time
in 120-second intervals through world.update, including all intermediate
survival and regeneration ticks. Each living agent gets one inference
opportunity per interval. Real inference and checkpoint writes take wall time.
This schedule can miss opportunities that occur in normal real-time gameplay.
There were no synthetic real-time heartbeats.

* The first segment finished 290 intervals with 580 unique world requests.
  At 34,800 both agents timed out on their next inference. PostgreSQL recorded
  one statement timeout during a database size query, and the checkpoint
  recovered on reconnect. No action was attributed to those failed attempts.
  The controller timeout is 25 wall seconds. A separate earlier attempt under
  a different run ID stopped at tick 15,120 after two malformed Llama JSON
  replies. None of that earlier run was added to the day.
* Before resumption the saved state was opened and verified at tick 34,800,
  with 580 completed IDs, 290 successes and no pending packet per character.
  Each private database contained 290 receipts. The next process opened the
  same ID and checked the tick, count and empty outboxes before dispatching.
  It started a new trace. No launch from fresh conditions, revival or survival
  edits occurred on this restart.
* The last pre-restart action trace and the tick-34,800 interval show Q1 at
  (6,13), one Water, zero Apples, 27 drinks, hunger 2, thirst 16.667, energy
  86 and health 100. L1 was at (0,15), no food, 25 drinks, hunger 48, thirst
  56.667, energy 42.8125 and health 100. The first new Qwen observation in
  PostgreSQL matches its location, inventory and rounded needs. First new
  results were an apple collected by Q1 and L1 moving to (0,16).
* All first 290 IDs per worker match the respective first 290 private receipts
  in order. The next 430 Qwen and 57 Llama IDs are disjoint from them and
  match the remaining receipts. The last confirmed world state records one
  restart, tick 86,400 and both outboxes empty. The 720 interval endpoints
  are precisely 120, 240, ... 86,400. Segment traces show 605.172 seconds
  up to failure and 285.922 seconds after restart, excluding downtime.
* The world database stores one rolling snapshot per run. When the request
  to preserve tick 34,800 arrived, the running writer had already advanced
  past it. Its exact historical state blob was not separately exported.
  The archived checkpoint evidence contains the original request sequences,
  positions, inventories, counters and vitals from the logs. It is not a
  bootable copy. The database dump contains the final state.

## Survival and decision quality

| Recorded day | Shivmurti / Q1 | Indrajeet / L1 |
|---|---:|---:|
| Completed actions | 720 | 347 |
| World rejections | 0 | 0 |
| Timed-out decisions | 1 | 1 |
| Successful moves | 4 | 181 |
| Apples collected / eaten | 295 / 295 | 16 / 16 |
| Berries collected / eaten | 0 / 0 | 72 / 29 |
| Water collected / drunk | 1 / 67 | 0 / 26 |
| Rest starts / wakes | 7 / 7 | 4 / 3 |
| Final position | (6,13) | (2,15) |
| Final inventory | 1 Water | 43 Berries |
| Hunger / thirst | 2 / 5 | 100 / 100 |
| Energy / health | 59 / 100 | 100 / 0 |
| Mean completed inference | 607 ms | 720 ms |

Indrajeet collected 43 more berries after restart without eating any, and
drank only once. Global food and water were available. Local food was in
inventory. This was a decision failure. A successful collection does not
mean a successful meal. World events show hunger critical at 36,720, hunger
damage at 37,020, thirst critical at 37,637 and thirst damage at 37,937.
The configured 300-second grace periods were respected. Through tick 41,570,
4,551 hunger damage ticks at 0.01 plus 3,634 thirst damage ticks at 0.015
total 100.02 damage. Health was clamped to zero. The controller stopped
issuing decisions for that character. There was no resurrection. Qwen's
295 apples consumed show continuing waste even though its stockpile stayed
small. It also remained near one food and water source.

During recovery I changed the primary Llama choice format to letters in an
attempt to bound grammar variation. That change coincided with the failure
and is a plausible contributor. The two segments ran different decision code.
Later isolation tests did not support grammar variation as the main memory
cause. The final code therefore restores semantic action names, keeps tile
details in the prompt and uses short letters only on a final JSON repair
attempt. It hides redundant food collection when at least two edible items
are held and eating is legal. No action is selected by Basic Auto.
Six separate real Llama model probes with 1, 3 and 43 berries chose eating
for the hunger goal and a water approach for the water goal. They did not
execute world actions. They do not supersede the recorded death.

## Uninterrupted graphical hour

Run phase41-4cb075ce98794d4e8f1c0ae205bc7768 was separate from the
accelerated run. The first failed pilot stopped after 365.5 seconds with a
Llama JSON error and repeated Qwen messages. It was excluded. After the
message and retry fixes a new Pygame process rendered 204,702 frames over
3,601.937 seconds including shutdown, approximately 56.83 FPS. The monitor
recorded 3,601 contiguous unique log IDs with tick equal to log ID, zero missed
heartbeats, zero database errors, zero worker restarts and no disconnections.
Both characters finished at 100 health.

| Measurement | Qwen | Llama |
|---|---:|---:|
| Successful / rejected | 1,353 / 0 | 285 / 0 |
| Inference median / p95 | 578 / 937 ms | 544 / 959 ms |
| Decisions with retrieval hits | 1,352 | 284 |
| Retained memory rows | 1,553 | 50 |

Mean sampled world-process CPU was 47.48% of a core. Sampled world working
set averaged 57.77 MiB and peaked at 82.5 MiB. World checkpoint latency
had median 7.51 ms, p95 23.96 ms and max 342.01 ms. The 360 NVIDIA samples
averaged 15.4% GPU utilization, with 100% peak. GPU memory averaged 2,895
MiB and peaked at 3,101 of 4,096 MiB. CPU and RAM here exclude worker and
inference processes. The hour predates the final decision changes. All 523
Qwen waits were during rest. Qwen ended with 712 Water, and 127 Llama moves
returned to the position from two actions earlier. This motivated the water
reserve filter and backtrack filter, both regression tested.

## Memory pressure and concurrency

These measurements refer to different points in time. Private process
allocations, resident working sets, and GPU allocations are distinct.

* Windows returned error 1455 when the temporary PostgreSQL instance tried to
  spawn a connection during setup. The largest Ollama model runner had about
  9,794 MiB private allocation. After unloading only the three test models,
  free virtual memory was about 14.3 GiB. The models remained installed.
* In the segment ending at 34,800, Llama private allocation grew from
  approximately 5,071 to 7,171 MiB between sampled checks. Qwen was about
  2,130 MiB and the embedding process about 831 MiB. One system sample
  showed about 105 MiB physical memory free. Checkpoint p95 was 597 ms and
  the maximum was 1,252 ms before interruption. The runner was unloaded
  before restarting. There was no continuous per-process trace at the exact
  timeout, so exclusive attribution to a single process is not established.
* During the recovered segment, Ollama runner private allocations sampled
  at 3,307–3,342 MiB for Llama, 2,033–2,062 for Qwen, and about 826 for
  all-minilm. The Ollama host stayed below 67 MiB. The first detailed
  sample was at tick 41,400. Llama was idle after incapacitation, so its
  subsequent plateau is not evidence of stability under full load.
* Separate Python child PID samples showed 37.70–37.82 MiB for Qwen,
  39.25–39.31 for Llama and 26.66–27.23 for the benchmark process.
  The initial combined Python counter included virtual-environment launchers.
  PostgreSQL samples typically saw one Qwen pooled session, one world session,
  and the observer. Llama opens short-lived connections, which can be missed
  by sampling. There is no measured peak concurrent connection count.
* Inference-only Llama checks after the day used one request at a time.
  With short prompts, three batches of 24 fixed, changing and fixed label
  schemas respectively changed private memory by +2.63, 0 and +0.67 MiB.
  A 16-request longer-prompt batch increased it by 466.53 MiB, followed by a
  220.78 MiB reduction with varied lengths. Another series of 12-request
  long-prompt batches grew by 378.22, 0.45 and 0 MiB. These results support
  workload-dependent allocation and caching. They do not prove a leak,
  disprove one under sustained dual inference or justify a claim that the
  underlying memory problem is fixed.
* Each controller permits one outstanding request. Two genuine models can
  infer concurrently. No unbounded inference queue was observed. Prompts
  use at most three retrieved records, three inbox messages, six recent
  moves and bounded site histories. World inboxes, processed request IDs,
  database receipts and turn logs still grow. Inboxes reached 75 messages
  in the hour and 44 in the day. No historical records were purged.
  The test trace tracks seen request IDs in memory as well.

## PostgreSQL audit

The permanent local PostgreSQL 17 instance on port 55437 now has a dedicated
phase4_qwen database, restricted login, vector extension and Starsh migrations
001 and 002. QWEN_DATABASE_URL is in the ignored local configuration. Use
SMALLVILLE_LOCAL=1 with the existing Llama DB_* settings for the local profile.
No credentials are in this report. A real Qwen turn wrote 21 embeddings and a
new Python process recovered the turn and retrieved three matches. The
restricted login lacked SELECT on both existing private Llama memories and
the world state table. Original world state and Llama memory counts remained
2 and 52. These are count checks, not a byte comparison.

The evaluations used the independent cluster on port 58564. The test roles
could not connect to each other's private databases. No other agent's rows
appeared in either store. Audit results follow.

| Check | Graphical hour | Recovered day |
|---|---:|---:|
| Unique world actions / private receipts | 1,638 / 1,638 | 1,067 / 1,067 |
| Unique world events | 2,100 | 1,761 |
| Qwen committed turns / distinct observation IDs | 1,353 / 1,353 | 720 / 720 |
| Qwen memories / 384-D embeddings | 1,553 / 1,553 | 1,116 / 1,116 |
| Qwen reflections / invalid source references | 270 / 0 | 144 / 0 |
| Llama durable request IDs | 285 | 347 |
| Llama retained memories / 384-D embeddings | 50 / 50 | 95 / 95 |
| Pending feedback / unmatched IDs | 0 / 0 | 0 / 0 |

Llama deduplicates episode text and retains at most 128 world memories.
Its latest reflection plan is stored in state, without a separate historical
reflection table. Qwen returned retrieval matches on 719 day turns and Llama
on 346. No duplicate confirmed requests, negative inventories or mismatched
final positions were found. Inventory was checked against each collection and
meal in the traces. No shares occurred. The audit checks logical consistency,
not physical disk integrity.

## Implementation and regression verification

* Qwen's isolated requirements, memory/repository.py, worker and storage
  tests add a checked Psycopg connection pool, transaction rollback,
  replacement of closed connections, role separation and orderly shutdown.
* controllers.py, agents/indarjeet/database.py and its world_worker.py
  validate acknowledgements, record Llama request IDs transactionally and
  protect newer state from stale feedback. Existing checkpointed outboxes
  release results after world commit. Legacy Llama save acknowledgements
  remain supported.
* agents/shivmurti/world_worker.py, Starsh cognition/planner.py and
  agents/indarjeet/survival_context.py refine priorities, failed target and
  loop handling, response validation, retries and optional message generation.
* reliability.py provides graphical and accelerated measurements. audit41.py
  reads the Phase 4.1 test traces and test databases. test_duo.py and the
  isolated agent test files add regression coverage.
* World unittest discovery with SMALLVILLE_DB_TESTS=1 passed 172 tests.
  Qwen pytest with TEST_DATABASE_URL passed 25. Llama pytest with
  P31_MEMORY_TEST=1 passed 36 in one fresh isolated database after correcting
  the new replay test's transaction isolation. Total 233 passed, zero failed
  or skipped. Earlier setup failures included missing test credentials and
  a fixture that left a memory row visible to a later test. No original
  assertions were removed or weakened.

The local evidence directory .pg-test/phase41-272e13bd contains the JSONL
traces, performance logs, PostgreSQL dumps, verified file hashes and separate
checkpoint evidence. Keep this directory private. The originals remain in
the temporary lab. The test cluster uses the original temporary lab data
directory and is independent of the permanent server. The phase branch
retains the prior uncommitted Phase 4 implementation and these changes.
No commit, push, merge, source-worktree edit or production world reset occurred.

A new, separately named survival evaluation with the final decision code
and continuous process telemetry is needed before declaring readiness.
The recorded failure must remain part of the verification history.
