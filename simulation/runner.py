"""Agent 1 turns. Pending actions block restart until world state is reconciled."""
import uuid
from threading import Lock
import psycopg
try:
    from ..cognition.planner import plan, needs_replan
    from ..cognition.reflection import reflect
    from ..decision_engine import decide
    from ..memory.repository import AGENT_ID
    from ..memory.retrieval import retrieve
    from ..validation import validate
except ImportError:
    from cognition.planner import plan, needs_replan
    from cognition.reflection import reflect
    from decision_engine import decide
    from memory.repository import AGENT_ID
    from memory.retrieval import retrieve
    from validation import validate

class ReconciliationRequired(RuntimeError):
    pass

def factual_memories(observation, outcome, embedder):
    facts = []
    for item in observation.get("visible", []):
        if item.get("type") in {"water", "food"} and item.get("available", True):
            position = item.get("position", item.get("id"))
            if isinstance(position, (list, tuple)):
                position = ",".join(map(str, position))
            facts.append(("observation", "resource", f"Observed {item['type']} at {position}."))
    for event in observation.get("events", []):
        if event.get("type") == "message":
            facts.append(("observation", "peer_message", f"Peer {event.get('peer_id')} said: {event.get('message', '')[:160]}"))
    if outcome.get("success") and outcome.get("action") in {"drink", "eat", "share"}:
        facts.append(("outcome", "action", f"{outcome['action']} from {outcome.get('target', 'target')} succeeded."))
    if not outcome.get("success"):
        facts.append(("outcome", "failure", f"{outcome.get('action','Action')} failed: {outcome.get('reason','unknown reason')}."))
    result = []
    for kind, type_, text in facts:
        memory = {"source_kind":kind, "type":type_, "text":text}
        try:
            memory.update({"embedding":embedder.embed(text), "model":embedder.model})
        except Exception:
            pass
        result.append(memory)
    return result

class Runner:
    def __init__(self, world, repository, embedder, model, reflection_interval=5):
        self.world, self.repository, self.embedder, self.model = world, repository, embedder, model
        self.reflection_interval = reflection_interval
        self.recovered = repository.recovery()
        if self.recovered["pending"]:
            raise ReconciliationRequired("Unresolved world action; inspect current world state and reconcile before new turns")
        self.run_id = repository.start_run()
        self.ordinal = 0
        self.completed_count = self.recovered.get("completed_count", len(self.recovered["completed_turn_ids"]))
        self.current_plan = self.recovered["plan"][1] if self.recovered["plan"] else None
        self.blocked = False
        self._turn_lock = Lock()

    def turn(self, use_memory=True):
        if not self._turn_lock.acquire(blocking=False):
            raise ReconciliationRequired("A decision is already in progress")
        try:
            return self._turn(use_memory)
        except psycopg.Error:
            self.repository.database_failures += 1
            raise
        finally:
            self._turn_lock.release()

    def _turn(self, use_memory=True):
        if self.blocked or self.repository.recovery()["pending"]:
            raise ReconciliationRequired("Pending world action requires reconciliation")
        observation = self.world.observe(AGENT_ID)
        last = self.repository.recent_outcomes(1)
        previous_outcome = last[0][1] if last else None
        if (not self.current_plan or needs_replan(previous_outcome, observation) or
                validate(self.current_plan[0], observation) != self.current_plan[0]):
            planning_memories, _ = retrieve(
                self.repository, self.embedder,
                f"Needs {observation.get('needs', {})}; known resources, routes, outcomes")
            self.current_plan = plan(observation, planning_memories, previous_outcome)
            self.repository.save_plan(self.current_plan)
        diagnostics = {}
        decision, memories, latency = decide(observation, self.repository, self.embedder, self.model, self.current_plan, use_memory, diagnostics)
        latest = self.world.observe(AGENT_ID)
        if validate(decision, latest) != decision:
            decision = {"action": "wait"}
            diagnostics["stale_observation_fallback"] = True
        observation = latest
        decision = {**decision, "agent_id":AGENT_ID}
        self.ordinal += 1
        turn_id = uuid.uuid4()
        self.repository.prepare(self.run_id, turn_id, self.ordinal, observation, decision)
        self.blocked = True
        outcome = self.world.apply(decision)
        # The world owns resulting state; observe again rather than calculating it locally.
        resulting = self.world.observe(AGENT_ID)
        facts = factual_memories(observation, outcome, self.embedder)
        committed = self.repository.commit_turn(self.run_id, turn_id, self.ordinal, observation, decision, outcome, resulting, facts)
        if not committed:
            raise ReconciliationRequired("Duplicate turn commit refused")
        self.blocked = False
        self.completed_count += 1
        if outcome.get("success"):
            if self.current_plan and {k:v for k,v in decision.items() if k != "agent_id"} == self.current_plan[0]:
                self.current_plan = self.current_plan[1:]
                status = "completed"
            else:
                self.current_plan = None
                status = "failed"
            if self.current_plan:
                self.repository.save_plan(self.current_plan)
            else:
                self.repository.finish_plan(status)
        else:
            self.current_plan = plan(resulting, memories, outcome)
            self.repository.save_plan(self.current_plan)
        if self.completed_count % self.reflection_interval == 0 or not outcome.get("success"):
            recent = self.repository.recent_outcomes(self.reflection_interval)
            self.repository.save_reflection(reflect(recent), [t for t, _ in recent])
        return {"turn_id":turn_id, "decision":decision, "outcome":outcome,
                "retrieved_memories":memories, "retrieval_latency_ms":latency,
                "diagnostics": diagnostics, "observation": observation}

    def close(self):
        with self.repository._connect() as conn:
            conn.execute("UPDATE simulation_runs SET ended_at=now() WHERE run_id=%s", (self.run_id,))
