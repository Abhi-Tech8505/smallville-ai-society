"""PostgreSQL persistence for agent_2 state and private memories."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Sequence

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector


AGENT_ID = "agent_2"


def _vector_to_list(value: Any) -> list[float] | None:
    if value is None:
        return None
    if isinstance(value, Vector):
        return value.to_list()
    return list(value)


@dataclass(frozen=True)
class MemoryRecord:
    id: int
    agent_id: str
    memory_type: str
    created_at: Any
    text: str
    importance: float
    embedding: list[float] | None = None


@dataclass(frozen=True)
class MemoryDraft:
    memory_type: str
    text: str
    importance: float
    embedding: list[float]
    agent_id: str = AGENT_ID


class Database:
    def __init__(self) -> None:
        self.connection_settings = {
            "host": os.getenv("DB_HOST", "localhost"),
            "port": int(os.getenv("DB_PORT", "5432")),
            "dbname": os.getenv("DB_NAME", "sv_agent_2"),
            "user": os.getenv("DB_USER", "postgres"),
            "password": os.getenv("DB_PASSWORD", ""),
        }

    def connect(self, *, register_vector_types: bool = True) -> psycopg.Connection[Any]:
        connection = psycopg.connect(**self.connection_settings)
        if register_vector_types:
            register_vector(connection)
        return connection

    def initialize(self) -> None:
        with self.connect(register_vector_types=False) as connection:
            with connection.transaction():
                connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
            register_vector(connection)
            with connection.transaction():
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS world_receipts (
                        request_id text PRIMARY KEY,
                        agent_id text NOT NULL CHECK(agent_id='agent_2'),
                        recorded_at timestamptz NOT NULL DEFAULT now()
                    )
                """)
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS state (
                        agent_id TEXT PRIMARY KEY,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        state JSONB NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS memories (
                        id BIGSERIAL PRIMARY KEY,
                        agent_id TEXT NOT NULL,
                        memory_type TEXT NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        "text" TEXT NOT NULL,
                        importance DOUBLE PRECISION NOT NULL
                            CHECK (importance >= 0 AND importance <= 1),
                        embedding VECTOR(384) NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS memories_agent_created_idx "
                    "ON memories (agent_id, created_at DESC)"
                )

    def save_turn(self, state: dict[str, Any], memories: Sequence[MemoryDraft]) -> list[int]:
        """Persist the state and all turn memories together or roll everything back."""
        for draft in memories:
            if draft.agent_id != AGENT_ID:
                raise ValueError("Memory drafts must be scoped to agent_2.")
            if len(draft.embedding) != 384:
                raise ValueError("Memory embeddings must have exactly 384 dimensions.")
        if state.get("agent_id") != AGENT_ID:
            raise ValueError("State must be scoped to agent_2.")

        inserted_ids: list[int] = []
        with self.connect() as connection:
            with connection.transaction():
                if state.get("request_id"):
                    inserted = connection.execute(
                        "INSERT INTO world_receipts(request_id,agent_id) VALUES(%s,%s) "
                        "ON CONFLICT DO NOTHING RETURNING request_id",
                        (state["request_id"],AGENT_ID)).fetchone()
                    if not inserted:
                        self.memory_count = connection.execute(
                            "SELECT count(*) FROM memories WHERE agent_id=%s",(AGENT_ID,)).fetchone()[0]
                        return []
                connection.execute(
                    """
                    INSERT INTO state (agent_id, updated_at, state)
                    VALUES (%s, NOW(), %s)
                    ON CONFLICT (agent_id)
                    DO UPDATE SET updated_at = EXCLUDED.updated_at, state = EXCLUDED.state
                    """,
                    (AGENT_ID, json.dumps(state)),
                )
                for draft in memories:
                    if draft.memory_type == "world":
                        # The state upsert above serializes private writes for this ID.
                        existing = connection.execute(
                            "UPDATE memories SET created_at=NOW() WHERE agent_id=%s "
                            "AND memory_type='world' AND text=%s RETURNING id",
                            (AGENT_ID,draft.text)).fetchone()
                        if existing:
                            inserted_ids.append(existing[0])
                            continue
                    row = connection.execute(
                        """
                        INSERT INTO memories
                            (agent_id, memory_type, "text", importance, embedding)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING id
                        """,
                        (
                            AGENT_ID,
                            draft.memory_type,
                            draft.text,
                            draft.importance,
                            Vector(draft.embedding),
                        ),
                    ).fetchone()
                    if row is None:
                        raise RuntimeError("Memory insert did not return an ID.")
                    inserted_ids.append(int(row[0]))
                if any(m.memory_type=="world" for m in memories):
                    connection.execute(
                        "DELETE FROM memories WHERE id IN (SELECT id FROM memories "
                        "WHERE agent_id=%s AND memory_type='world' ORDER BY created_at DESC,id DESC OFFSET 128)",
                        (AGENT_ID,))
                    self.memory_count = connection.execute(
                        "SELECT count(*) FROM memories WHERE agent_id=%s",(AGENT_ID,)).fetchone()[0]
        return inserted_ids

    def search_memories(
        self, query_embedding: list[float], limit: int = 3
    ) -> list[MemoryRecord]:
        if len(query_embedding) != 384:
            raise ValueError("Query embeddings must have exactly 384 dimensions.")
        if not 1 <= limit <= 3:
            raise ValueError("Memory search limit must be between 1 and 3.")

        with self.connect() as connection:
            rows = connection.execute(
                """
                WITH scored AS (
                    SELECT
                        id,
                        agent_id,
                        memory_type,
                        created_at,
                        "text",
                        importance,
                        embedding,
                        1 - (embedding <=> %s) AS similarity,
                        EXP(-GREATEST(
                            EXTRACT(EPOCH FROM (NOW() - created_at)) / 86400.0,
                            0
                        ) / 30.0) AS recency
                    FROM memories
                    WHERE agent_id = 'agent_2'
                )
                SELECT id, agent_id, memory_type, created_at, "text", importance, embedding
                FROM scored
                ORDER BY (0.60 * similarity + 0.25 * recency + 0.15 * importance) DESC,
                         created_at DESC, id DESC
                LIMIT %s
                """,
                (Vector(query_embedding), limit),
            ).fetchall()
        return [
            MemoryRecord(
                id=int(row[0]),
                agent_id=str(row[1]),
                memory_type=str(row[2]),
                created_at=row[3],
                text=str(row[4]),
                importance=float(row[5]),
                embedding=_vector_to_list(row[6]),
            )
            for row in rows
        ]
