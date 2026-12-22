"""Export observed trajectory records as JSONL, with separate dataset partitions."""
import json
from pathlib import Path

def export(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
    return len(rows)
