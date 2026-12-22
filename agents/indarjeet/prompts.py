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
