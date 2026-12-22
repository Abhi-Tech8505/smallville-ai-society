"""Qwen inference through Ollama."""
import json
from ollama import Client

class DecisionModel:
    def __init__(self, host, model, timeout=180):
        self.client = Client(host=host, timeout=timeout)
        self.model = model

    def decide(self, prompt, seed=1):
        response = self.client.chat(model=self.model, messages=[{"role":"user","content":prompt}],
                                    format="json", options={"temperature":0, "seed":seed})
        return json.loads(response.message.content)
