"""Scripted peer communication uses only the common action contract."""
try:
    from ..validation import validate
except ImportError:
    from validation import validate

def incoming(observation):
    return [event for event in observation.get("events", []) if event.get("type") == "message"]

def talk(peer_id, message, observation):
    return validate({"action": "talk", "target": peer_id, "message": message[:160]}, observation)

def share(peer_id, item, observation):
    return validate({"action": "share", "target": peer_id, "item": item}, observation)
