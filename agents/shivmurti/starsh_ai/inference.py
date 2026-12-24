"""Qwen inference through Ollama."""
import json
from ollama import Client

from .decision_trace import sanitized_output


class DecisionModel:
    def __init__(self, host, model, timeout=180, trace=None):
        self.client = Client(host=host, timeout=timeout)
        self.model = model
        self.trace = trace

    def decide(self, prompt, seed=1, schema="json", diagnostic=None):
        if diagnostic:
            diagnostic = diagnostic.copy()
            safe_choices = diagnostic.pop("safe_choices")
        try:
            response = self.client.chat(model=self.model, messages=[{"role":"user","content":prompt}],
                                        format=schema, options={"temperature":0, "seed":seed})
        except Exception as exc:
            if self.trace and diagnostic:
                self.trace.write(kind="transport_error", model=self.model, error=type(exc).__name__, **diagnostic)
            raise
        raw = response.message.content
        record = {}
        if self.trace and diagnostic:
            stop = getattr(response, "done_reason", None)
            record = dict(kind="response", model=self.model, response=sanitized_output(raw, safe_choices),
                          original_chars=len(raw), stop_reason=stop if stop in ("stop","length","load") else None,
                          **diagnostic)
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            if record:
                record.update(parse_error=type(exc).__name__, error_offset=exc.pos, error_line=exc.lineno)
            raise
        finally:
            if record:
                self.trace.write(**record)
