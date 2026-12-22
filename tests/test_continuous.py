import json
import time
from simulation.continuous import ContinuousSimulation
from simulation.heartbeat import Heartbeat
from validation import validate

class ExternalWorldAdapter:
    """Uses only observe/apply; no MockWorld implementation details."""
    def __init__(self):
        self.applies = 0
        self.ticks = 0
    def observe(self, agent_id):
        assert agent_id == "agent_1"
        return {"tick": self.ticks, "agent_id": agent_id, "position": [0, 0],
                "needs": {"hunger": 0, "thirst": 0, "energy": 100, "health": 100},
                "inventory": {}, "nearby": [], "events": []}
    def apply(self, decision):
        assert validate(decision, self.observe("agent_1")) == decision
        self.applies += 1
        return {"action": decision["action"], "success": True}
    def tick(self):
        self.ticks += 1

class SlowRunner:
    def __init__(self):
        self.world = ExternalWorldAdapter()
        self.run_id = "scripted-test-run"
        self.active = 0
        self.max_active = 0
    def turn(self):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        time.sleep(1.25)
        decision = {"action": "wait", "duration_s": 1}
        outcome = self.world.apply(decision)
        self.active -= 1
        return {"decision": decision, "outcome": outcome, "retrieved_memories": [], "diagnostics": {}}

def test_external_adapter_and_heartbeat_during_inference(tmp_path):
    runner = SlowRunner()
    sim = ContinuousSimulation(runner, tmp_path / "heartbeat.jsonl", tick_s=.05)
    measured = sim.run(2.2)
    rows = [json.loads(line) for line in (tmp_path / "heartbeat.jsonl").read_text().splitlines()]
    assert measured["heartbeats"] == len(rows) == 2
    assert [row["tick"] for row in rows] == [1, 2]
    assert rows[0]["model_status"] == "generating"
    assert runner.max_active == 1
    assert runner.world.applies == 1
    assert runner.world.ticks >= 20

def test_package_import_has_no_side_effects():
    import importlib
    package = importlib.import_module("starsh_ai.agent")
    assert callable(package.create_agent)
