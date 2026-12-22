# Acceptance report

Status is based on actual evidence only. The scripted evaluation is a mocked test, not real Qwen performance. The one hour acceptance test is NOT RUN until 3600 actual heartbeat records and the database turn count are checked.

| Requirement | Status | Evidence or limit |
|---|---|---|
| Neutral Agent 1 initialization | PASS | `config.py` and external adapter test, no persona fields |
| Qwen2.5:1.5b inference | PASS | real smoke response in 3.939 s |
| Structured JSON decisions | PASS | scripted invalid JSON retry case and Qwen model `format=json` |
| Seven allowed actions, duration limits | PASS | `validation.py`, pure tests and scripted scenarios |
| Grounded validation, one corrective retry, idle fallback | PASS | pure tests and 12 scripted cases; retry loop bounded at 2 attempts |
| PostgreSQL persistence, pgvector, all-minilm | PASS | isolated database suite, 10 passed; installed embedding dimension 384 |
| Top-three cosine retrieval and recency tie break | PASS | `test_retrieval_ranking_limit_and_reflection` on real PostgreSQL |
| Reflection, planning, communication | PASS | pure and real database tests |
| Restart recovery | PASS | `test_runner_restart_and_pending` on real PostgreSQL |
| WorldInterface and package-safe import | PASS | fake external adapter and package import tests |
| Environment authoritative state | PASS | external adapter test, runner reobserves before and after apply |
| Continuous simulation and one-second heartbeat | PASS | slow worker test and 60-second real-model smoke |
| Scripted evaluation, metrics, separate trajectories | PASS | 12 evaluation and 2 training scripted cases |
| Real successful and failed trajectory export | PASS | four Qwen successes in one short run; one world-rejected failure followed by one success in another |
| 60-second continuous real-model smoke | PASS | 60.198 s, 60 unique heartbeats, 601 world ticks, 45 unique committed turns, 45 successful outcomes |
| 5-minute stability | PASS | 300.021 s, 300 unique heartbeats, 3,001 world ticks, 221 unique committed turns |
| 15-minute intermediate and one-hour acceptance | NOT RUN | duration not completed in this audit |
| Real-model decision quality across all scenarios | NOT RUN | scripted evaluation does not measure this |
| Inference and retrieval latency distribution for 5-minute run | PASS | 221 per-turn samples in `starsh_stability_5m_report.json` |
| Survival duration and health over time | PASS | 300.021 s run with all 300 heartbeat health samples at 100 |
| Resource consumption units | NOT RUN | mock world reports actions and needs, not consumed units |
| Database failure counter | NOT RUN | failed retrieval calls are currently degraded to empty results without a counter |
| Dependency lock and reproducible clean Colab provisioning | NOT RUN | broad version constraints; setup not rerun from clean Colab |
| Security scan: secrets, SQL, output, retries | PASS | source scan, parameterized data queries, scrubbed trajectory fields, bounded retries |
| Google Drive evidence copy | PASS | seven non-sensitive files in `/content/drive/MyDrive/Smallville/StarshAI/evaluation_evidence/` |

See `evaluation/results/scripted_report.json` for exact scripted rates and denominators. No LoRA training was performed.

The Qwen smoke response was “Starsh is ready.” in 3.939 s. The scripted evaluation measured first JSON validity 11/12, first action validity 8/12, final action validity 12/12, retry rate 4/12, and successful scripted outcomes 11/12. The verified 60-second run had no missing heartbeat records, no duplicate ticks, no heartbeat errors, and no duplicate committed turns. Four real Qwen trajectories succeeded in a normal run; one world-rejected trajectory failed and a subsequent turn succeeded in a separate 5-second run. Real inference latency distributions and memory retrieval latency distributions were not captured for the 60-second run. The short real trajectory records include per-turn latency fields for future reports.

Across the six short real-model trajectory turns, first JSON and action validity were 6/6, retries were 0/6, successful outcomes were 5/6, and mean inference latency was 209.15 ms. Two turns recorded memory retrieval latency; their mean was 34.58 ms. These short-run values do not represent the long-run latency distribution.

The five-minute real-model run recorded 221 turns: first JSON validity 221/221, first action validity 220/221, final model action validity 221/221, feasible final actions 221/221, successful actions 221/221, corrective retries 1/221, and idle fallbacks 0/221. Mean inference latency was 182.51 ms (p50 172.33, p95 247.77, p99 293.83). Mean retrieval latency was 23.44 ms (p50 22.59, p95 34.31, p99 47.42). These percentiles use the nearest observed rank over 221 measured turns. The 300 heartbeat samples had health 100 throughout, 75 samples while the model was generating, zero missing ticks, zero duplicate ticks, and zero heartbeat errors. The database recorded 221 distinct turn ordinals, zero duplicate commits, 14 eat actions, and 14 drink actions. Resource quantities consumed are not exposed by this mock world, so those counts are action counts rather than physical consumption units. The 15-minute and one-hour tests remain NOT RUN; full acceptance is incomplete.

Known limits: the runner has an in-process turn lock, but simultaneous independent Agent 1 processes are not coordinated by a durable lease. An injected world must implement thread-safe `observe`, `apply`, and optional `tick`. Prompt text labels peer messages and memories as untrusted, and grounded validation blocks unobserved targets, but a persuasive message could still influence a feasible action. Dependency versions are constrained by ranges and clean Colab provisioning was not rerun. Model and database logs redact sensitive field names, but external adapters should keep credentials out of observations and outcomes. A final one-hour acceptance claim requires a completed 3600-heartbeat run and verification of its database turns.
