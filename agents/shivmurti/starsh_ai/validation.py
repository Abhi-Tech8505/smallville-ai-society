"""Validate model and plan actions against the latest world observation."""
try:
    from .actions import ACTIONS
except ImportError:  # direct script execution
    from actions import ACTIONS

def validate(decision, observation):
    if not isinstance(decision, dict) or not isinstance(decision.get("action"), str) or decision["action"] not in ACTIONS:
        return {"action": "wait"}
    if "legal" in observation:
        cmd = dict(decision)
        if cmd["action"] == "talk":
            message = cmd.pop("message", None)
            if not isinstance(message,str) or not message.strip() or len(message)>160 or "\x00" in message:
                return None
        if isinstance(cmd.get("target"),list) and any(type(x) is not int for x in cmd["target"]):
            return None
        return decision if cmd in observation["legal"] else None
    if decision["action"] == "collect":
        return {"action": "wait"}
    if set(decision) - {"action", "target", "duration_s", "message", "reason", "item", "agent_id"}:
        return {"action": "wait"}
    if "reason" in decision and (not isinstance(decision["reason"], str) or len(decision["reason"]) > 500):
        return {"action": "wait"}
    action = decision["action"]
    target = decision.get("target")
    if target is not None and not isinstance(target, str):
        return {"action": "wait"}
    if action in {"move", "eat", "drink", "talk", "share"} and not target:
        return {"action": "wait"}
    if action == "talk" and (not isinstance(decision.get("message"), str) or len(decision["message"]) > 160):
        return {"action": "wait"}
    if action == "share" and not isinstance(decision.get("item"), str):
        return {"action": "wait"}
    duration = decision.get("duration_s", 1)
    if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 1 <= duration <= 60:
        return {"action": "wait"}
    if action in {"eat", "drink"} and target in {x.get("id") for x in observation.get("visible", []) if isinstance(x, dict)}:
        item = next(x for x in observation["visible"] if x.get("id") == target)
        if not item.get("available", True) or item.get("type") != ("food" if action == "eat" else "water"):
            return {"action": "wait"}
    visible = {x.get("id"): x for x in observation.get("visible", []) if isinstance(x, dict)}
    peers = {x.get("id"): x for x in observation.get("peers", []) if isinstance(x, dict)}
    inventory = observation.get("inventory", {})
    if action in {"eat","drink"} and target not in visible and (
            inventory.get(target, 0) <= 0 or target.lower() not in
            ({"water"} if action == "drink" else {"food","apple","berry","grain"})):
        return {"action": "wait"}
    if action == "move" and target not in observation.get("reachable", []):
        return {"action": "wait"}
    previous = observation.get("previous_outcome", {})
    if (action == "move" and previous.get("action") == "move" and not previous.get("success")
            and previous.get("target") == target and "block" in previous.get("reason", "").lower()
            and target not in observation.get("cleared", [])):
        return {"action": "wait"}
    if action in {"talk", "share"} and (target not in peers or peers[target].get("distance", 999) > 1):
        return {"action": "wait"}
    if action == "share" and inventory.get(decision.get("item"), 0) <= 0:
        return {"action": "wait"}
    return decision
