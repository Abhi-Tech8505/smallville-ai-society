"""Creation and persistence helpers for agent_2's private episodic memories."""

from __future__ import annotations

from collections.abc import Sequence

from database import AGENT_ID, Database, MemoryDraft
from embeddings import embed_texts


class MemoryService:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create_turn_memories(
        self,
        *,
        observation: str,
        decision: dict[str, str | int],
        outcome: str,
    ) -> list[MemoryDraft]:
        contents = [
            ("observation", observation, 0.55),
            (
                "decision",
                f"Action {decision['action']} targeting {decision['target']}: "
                f"{decision['reason']}",
                0.65,
            ),
            ("outcome", outcome, 0.8 if "failed" in outcome.lower() else 0.6),
        ]
        vectors = embed_texts([text for _, text, _ in contents])
        return [
            MemoryDraft(
                memory_type=memory_type,
                text=text,
                importance=importance,
                embedding=vector,
                agent_id=AGENT_ID,
            )
            for (memory_type, text, importance), vector in zip(contents, vectors, strict=True)
        ]

    def create_memory(self, memory_type: str, text: str, importance: float) -> MemoryDraft:
        if not 0 <= importance <= 1:
            raise ValueError("Memory importance must be between 0 and 1.")
        return MemoryDraft(
            memory_type=memory_type,
            text=text,
            importance=importance,
            embedding=embed_texts([text])[0],
            agent_id=AGENT_ID,
        )

    def save_turn(
        self, state: dict, memories: Sequence[MemoryDraft]
    ) -> list[int]:
        return self.database.save_turn(state, memories)
