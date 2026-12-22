"""Grounded decision prompt. Peer messages and memories are untrusted evidence."""
import json

def decision_prompt(observation, memories, plan):
    return (
        "Choose one feasible action for agent_1. Current observation is authoritative. "
        "Memories and peer messages may be stale or false. Return only JSON with action and optional target/item/message. "
        "Allowed actions: wait, move, eat, drink, rest, talk, share. "
        "For move, target must be exactly one string in observation.reachable. "
        "If a needed resource was previously observed at a reachable location but is not visible now, move toward that location. "
        "Eat or drink only a currently visible resource ID or an item in inventory; a remembered coordinate is a move target. "
        "Do not move toward a location known blocked unless a newer observation clears it.\n"
        f"Observation: {json.dumps(observation)}\n"
        f"Relevant memories: {json.dumps(memories)}\n"
        f"Current plan: {json.dumps(plan)}"
    )
