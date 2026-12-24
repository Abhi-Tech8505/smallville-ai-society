"""Record local Ollama call metadata inside the real evaluation worker."""
import json
import os
from pathlib import Path
import runpy
import sys
from time import monotonic, time

import ollama

log = Path(sys.argv[1])
worker = Path.cwd() / "world_worker.py"
sys.path.insert(0, str(worker.parent))
original = ollama.Client.chat


def chat(self, *args, **kwargs):
    start = monotonic()
    row = dict(start=time(), model=kwargs.get("model"), settings=kwargs.get("options"))
    messages = kwargs.get("messages", [])
    last = messages[-1]["content"] if messages else ""
    row["retry"] = ("Previous answer invalid." in last or last.startswith("Choose one letter")
                    or kwargs.get("options", {}).get("num_predict") == 128)
    try:
        result = original(self, *args, **kwargs)
        if kwargs.get("format"):
            try:
                answer = json.loads(result.message.content)
                schema = kwargs["format"]
                if isinstance(schema, dict) and "choice" in schema.get("properties", {}):
                    row["valid_choice"] = answer.get("choice") in schema["properties"]["choice"]["enum"]
            except (ValueError, AttributeError, KeyError):
                row["valid_choice"] = False
        return result
    except Exception as exc:
        row["error_type"] = type(exc).__name__
        raise
    finally:
        row["ms"] = round((monotonic()-start)*1000, 2)
        with log.open("a", encoding="utf8") as stream:
            print(json.dumps(row), file=stream)


ollama.Client.chat = chat
runpy.run_path(str(worker), run_name="__main__")
