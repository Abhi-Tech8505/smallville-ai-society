"""Small standalone contract world for local testing, never shared environment state."""
from threading import Lock

class MockWorld:
    def __init__(self):
        self.lock = Lock()
        self.tick_count = 0
        self.needs = {"hunger": 20, "thirst": 20, "energy": 80, "health": 100}
        self.inventory = {"food": 1}

    def observe(self, agent_id):
        if agent_id != "agent_1":
            raise ValueError("Only agent_1 exists in this test world")
        with self.lock:
            return {"tick": self.tick_count, "agent_id": agent_id, "position": [0, 0],
                    "needs": self.needs.copy(), "inventory": self.inventory.copy(),
                    "nearby": [], "events": [], "visible": [
                        {"id":"water_1","type":"water","available":True},
                        {"id":"food_1","type":"food","available":True}],
                    "reachable": ["1,0"], "peers": []}

    def tick(self):
        with self.lock:
            self.tick_count += 1
            if self.tick_count % 10 == 0:
                self.needs["hunger"] = min(100, self.needs["hunger"] + 1)
                self.needs["thirst"] = min(100, self.needs["thirst"] + 1)

    def apply(self, decision):
        with self.lock:
            action = decision["action"]
            if action == "drink" and decision.get("target") == "water_1":
                self.needs["thirst"] = max(0, self.needs["thirst"] - 20)
            elif action == "eat" and decision.get("target") == "food_1":
                self.needs["hunger"] = max(0, self.needs["hunger"] - 20)
            elif action == "rest":
                self.needs["energy"] = min(100, self.needs["energy"] + 20)
            elif action not in {"wait", "move"}:
                return {"action":action,"success":False,"reason":"unsupported in local mock"}
            return {"action":action,"target":decision.get("target"),"success":True,
                    "reason":"applied by local mock"}

def create_world():
    return MockWorld()

class FailingOnceWorld(MockWorld):
    def __init__(self):
        super().__init__()
        self.failed_once = False

    def apply(self, decision):
        if not self.failed_once:
            self.failed_once = True
            return {"action": decision["action"], "target": decision.get("target"),
                    "success": False, "reason": "scripted one-time world rejection"}
        return super().apply(decision)

def create_failing_world():
    return FailingOnceWorld()
