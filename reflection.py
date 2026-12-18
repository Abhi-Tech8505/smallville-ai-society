"""Outcome-based goal and plan updates, including private talk/share handling."""

from __future__ import annotations

from collections.abc import Sequence

from agent import AgentState
from database import AGENT_ID, MemoryDraft
from embeddings import embed_texts


def summarize_outcomes(outcomes: Sequence[str], max_items: int = 5) -> str:
    recent = list(outcomes[-max_items:])
    if not recent:
        return "No outcomes recorded yet."
    return "Recent outcomes: " + " | ".join(recent)


def reflect_on_outcome(state: AgentState, action: str, outcome: str) -> None:
    if "failed" in outcome.lower():
        state.plan = f"Previous {action} action failed; choose a different valid target or action."
        if "reassess the world before acting" not in state.goals:
            state.goals.append("Reassess the world before acting")
    elif action == "drink" and "thirst decreased" in outcome:
        state.goals = [goal for goal in state.goals if "water" not in goal.lower()]
        state.plan = "Continue monitoring thirst and nearby resources."
    else:
        state.plan = f"Continue monitoring needs after: {outcome}"


def make_private_conversation_memory(
    action: str, message: str, embedding: list[float] | None = None
) -> MemoryDraft | None:
    if action not in {"talk", "share"} or not message:
        return None
    vector = embedding
    if vector is None:
        vector = embed_texts([f"{action}: {message}"])[0]
    return MemoryDraft(
        memory_type=action,
        text=f"{action}: {message}",
        importance=0.5,
        embedding=vector,
        agent_id=AGENT_ID,
    )
