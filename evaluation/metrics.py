"""Metric definitions for actual trajectory rows; missing values stay unreported."""
from statistics import mean

def report(rows):
    n = len(rows)
    count = lambda key: sum(bool(row.get(key)) for row in rows)
    latencies = sorted(row["inference_latency_ms"] for row in rows if row.get("inference_latency_ms") is not None)
    percentile = lambda p: latencies[min(len(latencies)-1, round((len(latencies)-1)*p))] if latencies else None
    return {"scenarios": n, "denominators": {
        "decision_rates": "one first decision per scenario",
        "final_rates": "one final decision per scenario",
        "latency": "scenarios with measured inference latency",
        "survival": "elapsed seconds of each executed scenario; scripted scenarios have no simulated lifetime",
        "heartbeat": "expected one per elapsed full monotonic second"},
        "first_json_validity": count("first_json_valid")/n if n else None,
        "first_action_validity": count("first_action_valid")/n if n else None,
        "final_action_validity": count("final_action_valid")/n if n else None,
        "feasible_action_rate": count("feasible")/n if n else None,
        "successful_action_rate": count("success")/n if n else None,
        "retry_rate": count("retried")/n if n else None,
        "idle_fallback_rate": count("idle_fallback")/n if n else None,
        "inference_latency_ms": {"mean":mean(latencies) if latencies else None,
                                 "p50":percentile(.5),"p95":percentile(.95),"p99":percentile(.99)},
        "memory_retrieval_latency_ms": None, "survival_duration_s": None,
        "health_over_time": None, "resource_consumption": None,
        "database_failures": None, "duplicate_turn_commits": None,
        "missing_heartbeat_records": None}
