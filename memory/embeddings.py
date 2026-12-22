"""Ollama all-minilm embeddings; dimension verified against installed model."""
from ollama import Client

DIMENSION = 384

class Embedder:
    def __init__(self, host, model="all-minilm"):
        self.client = Client(host=host, timeout=30)
        self.model = model

    def embed(self, text):
        vector = list(self.client.embed(model=self.model, input=text).embeddings[0])
        if len(vector) != DIMENSION:
            raise ValueError(f"Expected {DIMENSION} dimensions, got {len(vector)}")
        return vector
