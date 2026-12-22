"""Analyze actual heartbeat and database evidence for one run."""
import argparse
import json
import os
from pathlib import Path
from statistics import mean

def analyze(path, dsn=None):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    if not rows:
        raise ValueError("No heartbeat records")
    run_ids = {row["run_id"] for row in rows}
    if len(run_ids) != 1:
        raise ValueError("Log contains multiple runs")
    ticks = [row["tick"] for row in rows]
    unique = set(ticks)
    report = {"run_id": rows[0]["run_id"], "heartbeat_records": len(rows),
              "unique_ticks": len(unique), "duplicate_ticks": len(ticks)-len(unique),
              "missing_heartbeat_records": len(set(range(1, max(ticks)+1))-unique),
              "first_tick": min(ticks), "last_tick": max(ticks),
              "generating_heartbeat_records": sum(row["model_status"] == "generating" for row in rows),
              "heartbeat_error_records": sum(bool(row["error_details"]) for row in rows),
              "health_over_time": [[row["tick"], row["health"]] for row in rows],
              "inference_latency_ms": None, "memory_retrieval_latency_ms": None,
              "database_failures": None, "survival_duration_s": None,
              "denominators": {"heartbeat_errors":"all heartbeat records",
                               "turn_success":"all committed turns in this run",
                               "duplicates":"all committed turns in this run"}}
    trajectory_path = Path(path).with_suffix(".turns.jsonl")
    if trajectory_path.exists():
        from validation import validate
        trajectories = [json.loads(line) for line in trajectory_path.read_text().splitlines()]
        n = len(trajectories)
        def rate(predicate):
            return sum(bool(predicate(row)) for row in trajectories)/n if n else None
        def latency(key):
            values = sorted(value for row in trajectories
                            if (value := (row.get("validation_feedback", {}).get(key)
                                          if key == "inference_latency_ms" else row.get(key))) is not None)
            if not values:
                return None
            return {"n": len(values), "mean": mean(values),
                    "p50": values[round((len(values)-1)*.5)],
                    "p95": values[round((len(values)-1)*.95)],
                    "p99": values[round((len(values)-1)*.99)]}
        report.update({"recorded_trajectories": n,
                       "first_attempt_json_validity": rate(lambda r: r["validation_feedback"].get("first_json_valid")),
                       "first_attempt_action_validity": rate(lambda r: r["validation_feedback"].get("first_action_valid")),
                       "final_model_action_validity": rate(lambda r: r["validation_feedback"].get("final_action_valid")),
                       "retry_rate": rate(lambda r: r["validation_feedback"].get("retried")),
                       "idle_fallback_rate": rate(lambda r: r["validation_feedback"].get("idle_fallback")),
                       "feasible_action_rate": rate(lambda r: validate(r["final_decision"], r["observation"]) == r["final_decision"]),
                       "inference_latency_ms": latency("inference_latency_ms"),
                       "memory_retrieval_latency_ms": latency("memory_retrieval_latency_ms")})
        report["denominators"].update({"decision_rates":"recorded trajectories",
                                       "inference_latency":"trajectories with measured model latency",
                                       "memory_retrieval_latency":"trajectories with measured retrieval latency"})
    if dsn:
        from memory.database import connect
        with connect(dsn) as conn:
            turn_rows = conn.execute("""SELECT t.ordinal,d.payload,o.payload FROM completed_turns t
                JOIN decisions d USING(turn_id) JOIN action_outcomes o USING(turn_id)
                WHERE t.run_id=%s ORDER BY t.ordinal""", (rows[0]["run_id"],)).fetchall()
        actions = [row[1].get("action") for row in turn_rows]
        report.update({"committed_turns":len(turn_rows),
                       "duplicate_turn_commits":len(turn_rows)-len({row[0] for row in turn_rows}),
                       "successful_turns":sum(bool(row[2].get("success")) for row in turn_rows),
                       "successful_action_rate": (sum(bool(row[2].get("success")) for row in turn_rows)/len(turn_rows)
                                                  if turn_rows else None),
                       "resource_action_counts":{"eat":actions.count("eat"),"drink":actions.count("drink"),
                                                 "share":actions.count("share")}})
    return report

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("log")
    parser.add_argument("--output")
    args = parser.parse_args()
    report = analyze(args.log, os.getenv("DATABASE_URL"))
    result = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(result + "\n")
    print(result)

if __name__ == "__main__":
    main()
