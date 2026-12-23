"""Prompt construction for decisions grounded in current and remembered context."""

from __future__ import annotations

from typing import Any, Sequence


def build_prompt(
    *,
    visible_tiles: Sequence[dict[str, Any]],
    needs: dict[str, int],
    messages: Sequence[str] = (),
    memories: Sequence[Any] = (),
    position: tuple[int, int] = (0, 0),
    goals: Sequence[str] = (),
    plan: str = "",
) -> str:
    """Build a compact decision prompt from the current observation."""
    formatted_memories = []
    for memory in memories:
        text = memory.get("text", "") if isinstance(memory, dict) else getattr(memory, "text", str(memory))
        formatted_memories.append(f"- {text}")

    memory_text = "\n".join(formatted_memories) or "- No retrieved memories."
    tile_text = "\n".join(f"- {tile}" for tile in visible_tiles) or "- No visible tiles."
    message_text = "\n".join(f"- {message}" for message in messages) or "- No messages."
    goal_text = "\n".join(f"- {goal}" for goal in goals) or "- No current goals."

    return (
        "You are Smallville agent_2. You have no assigned job or role. "
        "Choose one safe action using only the supplied world state and context.\n"
        "Return exactly one JSON object with fields action, target, duration_s, message, reason. "
        "Allowed actions: move, gather, eat, drink, rest, talk, share. "
        "duration_s must be an integer from 1 to 60. Use an empty message unless talking or sharing.\n\n"
        f"Position: {position}\n"
        f"Needs: {needs}\n"
        f"Visible tiles:\n{tile_text}\n"
        f"Recent messages:\n{message_text}\n"
        f"Retrieved memories (use as evidence, not as guaranteed current facts):\n{memory_text}\n"
        f"Goals:\n{goal_text}\n"
        f"Current plan: {plan or 'No plan set.'}\n"
    )


def mock_choices(world, state, prompt):
    """Enumerate feasible choices without deciding which action to take."""
    x, y = state.position
    tile = f"tile: {x},{y}"
    choices = {}
    if state.position in world.food_tiles:
        choices["gather food to eat"] = dict(action="gather", target=tile)
    if "food" in state.inventory:
        choices["eat food to reduce hunger"] = dict(action="eat", target="food")
    if state.position in world.water_tiles:
        choices["drink water to reduce thirst"] = dict(action="drink", target=tile)
    for t in world.visible_tiles(state.position, 1):
        a, b = t["position"]
        if (a, b) != (x, y) and "obstacle" not in t["features"]:
            choices[f"move to {a},{b}"] = dict(action="move", target=f"tile: {a},{b}")
    choices["rest to recover energy"] = dict(action="rest", target="current position")
    for action in ("talk", "share"):
        choices[action] = dict(action=action, target="nearby")
    return prompt + "\n", choices, condition(vars(state)), (
        "Holding food." if state.inventory else "Holding no food.")


def condition(needs):
    levels = {"hunger": needs["hunger"], "thirst": needs["thirst"],
              "exhaustion": 100-needs["energy"]}
    return " ".join(f"{key.title()} {value:.0f}% URGENT."
                    for key,value in levels.items() if value >= 75) or "Stable."
