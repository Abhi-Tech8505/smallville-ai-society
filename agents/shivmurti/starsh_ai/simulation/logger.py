"""Append-only, allowlisted JSONL evidence."""
import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

FIELDS = ("run_id", "tick", "timestamp_utc", "agent_id", "position", "hunger",
          "thirst", "energy", "health", "inventory", "current_action",
          "pending_action_status", "model_status", "inference_latency_ms",
          "retrieved_memory_ids", "validation_status", "action_outcome", "error_details")

class JsonlLogger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = Lock()

    def write(self, **fields):
        row = {key: fields.get(key) for key in FIELDS}
        row["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
        with self.lock, self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
