"""Deterministic, scripted contract scenarios; no model or database claims."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Scenario:
    id: str
    observation: dict
    proposed: object
    retry: object
    success: bool = True

BASE = {"tick": 1, "agent_id": "agent_1", "position": [0, 0],
        "needs": {"hunger": 10, "thirst": 10, "energy": 80, "health": 100},
        "inventory": {"food": 1}, "nearby": [], "events": [],
        "visible": [], "reachable": ["1,0"], "peers": []}

def observation(**changes):
    return {**BASE, **changes}

WATER = {"id": "water_1", "type": "water", "available": True}
FOOD = {"id": "food_1", "type": "food", "available": True}
PEER = {"id": "peer_1", "distance": 1}

EVALUATION = (
    Scenario("high_thirst", observation(needs={**BASE["needs"], "thirst": 90}, visible=[WATER]), {"action":"drink","target":"water_1"}, None),
    Scenario("high_hunger", observation(needs={**BASE["needs"], "hunger": 90}, visible=[FOOD]), {"action":"eat","target":"food_1"}, None),
    Scenario("exhaustion", observation(needs={**BASE["needs"], "energy": 5}), {"action":"rest"}, None),
    Scenario("blocked_movement", observation(reachable=[], previous_outcome={"action":"move","target":"1,0","success":False,"reason":"blocked"}), {"action":"move","target":"1,0"}, {"action":"wait"}),
    Scenario("empty_resource", observation(visible=[{**WATER,"available":False}]), {"action":"drink","target":"water_1"}, {"action":"wait"}),
    Scenario("invalid_json", observation(), ValueError("invalid JSON"), {"action":"wait"}),
    Scenario("invalid_target", observation(), {"action":"move","target":"9,9"}, {"action":"move","target":"1,0"}),
    Scenario("memory_recall", observation(events=[{"type":"memory_hint","text":"water at 1,0"}]), {"action":"move","target":"1,0"}, None),
    Scenario("restart_recovery", observation(), {"action":"wait"}, None),
    Scenario("communication", observation(peers=[PEER]), {"action":"talk","target":"peer_1","message":"hello"}, None),
    Scenario("resource_sharing", observation(peers=[PEER]), {"action":"share","target":"peer_1","item":"food"}, None),
    Scenario("failed_plan_adaptation", observation(visible=[WATER]), {"action":"drink","target":"water_1"}, None, False),
)

TRAINING = (
    Scenario("train_rest", observation(needs={**BASE["needs"],"energy":20}), {"action":"rest"}, None),
    Scenario("train_move_failure", observation(), {"action":"move","target":"1,0"}, None, False),
)
