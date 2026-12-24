"""Agent-scoped cosine retrieval, with recency as tie breaker."""
from time import perf_counter
from pgvector import Vector
import psycopg
from .repository import AGENT_ID

def retrieve(repository, embedder, query, limit=3, min_similarity=0.2):
    started = perf_counter()
    try:
        vector = Vector(embedder.embed(query))
        with repository._connect() as conn:
            rows = conn.execute("""SELECT m.id,m.memory_text,1-(e.embedding <=> %s) AS similarity
                FROM memories m JOIN embeddings e ON e.memory_id=m.id
                WHERE m.agent_id=%s AND e.agent_id=%s AND e.model=%s
                ORDER BY e.embedding <=> %s, m.created_at DESC LIMIT %s""",
                (vector, AGENT_ID, AGENT_ID, embedder.model, vector, min(limit, 3))).fetchall()
        return ([{"id": str(r[0]), "text": r[1], "similarity": float(r[2])} for r in rows if r[2] >= min_similarity],
                (perf_counter()-started)*1000)
    except Exception as exc:
        if isinstance(exc, psycopg.Error) and hasattr(repository, "database_failures"):
            repository.database_failures += 1
        return [], (perf_counter()-started)*1000
