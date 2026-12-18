"""Ollama embedding generation with dimensionality checks."""

from __future__ import annotations

from collections.abc import Sequence
import math
from typing import Any

import ollama


EMBEDDING_MODEL = "all-minilm"
EMBEDDING_DIMENSIONS = 384


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    response: Any = ollama.embed(model=EMBEDDING_MODEL, input=list(texts))
    vectors = response.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise RuntimeError("Ollama returned an unexpected embedding batch.")

    validated: list[list[float]] = []
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                f"Expected an embedding with {EMBEDDING_DIMENSIONS} dimensions."
            )
        converted = [float(value) for value in vector]
        if not all(math.isfinite(value) for value in converted):
            raise RuntimeError("Ollama returned a non-finite embedding value.")
        validated.append(converted)
    return validated


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]
