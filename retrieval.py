"""Agent-scoped memory retrieval with explicit retrieval-ID logging."""

from __future__ import annotations

import logging

from database import Database, MemoryRecord
from embeddings import embed_text


logger = logging.getLogger(__name__)


class MemoryRetriever:
    def __init__(self, database: Database) -> None:
        self.database = database

    def retrieve(self, query: str, limit: int = 3) -> list[MemoryRecord]:
        memories = self.database.search_memories(embed_text(query), limit=limit)
        # Defense in depth: the SQL query is already filtered to agent_2.
        scoped = [memory for memory in memories if memory.agent_id == "agent_2"]
        logger.info("Retrieved memory IDs for agent_2: %s", [memory.id for memory in scoped])
        return scoped
