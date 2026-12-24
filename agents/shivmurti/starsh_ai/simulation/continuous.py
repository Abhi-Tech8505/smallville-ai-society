"""Independent heartbeat, world ticks, and one-at-a-time decision worker."""
import time
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from .heartbeat import Heartbeat
from .logger import JsonlLogger

SENSITIVE_KEY = re.compile(r"password|secret|token|credential|api.?key|authorization", re.I)

def scrub(value):
    if isinstance(value, dict):
        return {k: ("[redacted]" if SENSITIVE_KEY.search(str(k)) else scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, str):
        return re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/-]+", "Bearer [redacted]", value)
    return value

class ContinuousSimulation:
    def __init__(self, runner, log_path, tick_s=0.1):
        self.runner = runner
        self.log = JsonlLogger(log_path)
        self.trajectory_path = Path(log_path).with_suffix(".turns.jsonl")
        self.tick_s = tick_s
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="starsh-turn")
        self.future = None
        self.last_result = None
        self.last_error = None
        self.heartbeat = Heartbeat(self._heartbeat)
        self.world_ticks = 0
        self.next_decision_at = 0.0

    def _heartbeat(self, tick):
        try:
            obs = self.runner.world.observe("agent_1")
            needs = obs.get("needs", {})
            result = self.last_result or {}
            self.log.write(run_id=str(self.runner.run_id), tick=tick, agent_id="agent_1",
                           position=obs.get("position"), hunger=needs.get("hunger"),
                           thirst=needs.get("thirst"), energy=needs.get("energy"),
                           health=needs.get("health", obs.get("health")),
                           inventory={str(k)[:40]: v for k, v in obs.get("inventory", {}).items()
                                      if isinstance(v, (int, float)) and not isinstance(v, bool)},
                           current_action=result.get("decision", {}).get("action"),
                           pending_action_status="running" if self.future and not self.future.done() else "idle",
                           model_status="generating" if self.future and not self.future.done() else "idle",
                           inference_latency_ms=result.get("diagnostics", {}).get("inference_latency_ms"),
                           retrieved_memory_ids=[m["id"] for m in result.get("retrieved_memories", [])],
                           validation_status=result.get("diagnostics", {}).get("final_action_valid"),
                           action_outcome=({k: result.get("outcome", {}).get(k) for k in ("action", "target", "success")}
                                           if result.get("outcome") else None), error_details=self.last_error)
        except Exception as exc:
            self.last_error = type(exc).__name__

    def _record_turn(self, result):
        diagnostics = result.get("diagnostics", {})
        outcome = result.get("outcome", {})
        row = {"timestamp_utc": datetime.now(timezone.utc).isoformat(),
               "run_id": str(self.runner.run_id), "turn_id": str(result.get("turn_id")),
               "observation": result.get("observation"),
               "relevant_memories": result.get("retrieved_memories", []),
               "proposed_decision": diagnostics.get("proposed_decision"),
               "validation_feedback": {k: v for k, v in diagnostics.items() if k != "proposed_decision"},
               "memory_retrieval_latency_ms": result.get("retrieval_latency_ms"),
               "final_decision": result.get("decision"), "action_outcome": outcome,
               "outcome_score": 1 if outcome.get("success") else 0,
               "model_tag": getattr(getattr(self.runner, "model", None), "model", "unknown"),
               "scenario_id": "continuous"}
        self.trajectory_path.parent.mkdir(parents=True, exist_ok=True)
        with self.trajectory_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(scrub(row), default=str, ensure_ascii=False) + "\n")

    def run(self, duration_s, heartbeat_target=None):
        if heartbeat_target is None:
            heartbeat_target = int(duration_s)
        started = time.monotonic()
        next_tick = started
        self.heartbeat.start()
        try:
            while (time.monotonic() - started < duration_s or
                   (heartbeat_target is not None and self.heartbeat.tick < heartbeat_target)):
                if time.monotonic() - started > duration_s + 30:
                    raise TimeoutError("Heartbeat target not reached within 30 seconds of duration")
                now = time.monotonic()
                if now >= next_tick:
                    tick = getattr(self.runner.world, "tick", None)
                    if callable(tick):
                        tick()
                    self.world_ticks += 1
                    next_tick += self.tick_s
                if self.future and self.future.done():
                    try:
                        self.last_result = self.future.result()
                        self._record_turn(self.last_result)
                        self.next_decision_at = time.monotonic() + float(self.last_result.get("decision", {}).get("duration_s", 1))
                        self.last_error = None
                    except Exception as exc:
                        self.last_error = type(exc).__name__
                        raise
                    finally:
                        self.future = None
                if self.future is None and time.monotonic() >= self.next_decision_at:
                    self.future = self.executor.submit(self.runner.turn)
                time.sleep(min(0.02, max(0, next_tick-time.monotonic())))
        finally:
            self.heartbeat.stop()
            if self.future:
                self.last_result = self.future.result()
                self._record_turn(self.last_result)
                self.future = None
            self.executor.shutdown(wait=True)
        return {"duration_s": time.monotonic()-started, "heartbeats": self.heartbeat.tick,
                "world_ticks": self.world_ticks,
                "database_failures": getattr(getattr(self.runner, "repository", None), "database_failures", None)}
