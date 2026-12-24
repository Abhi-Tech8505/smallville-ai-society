"""Opt-in local inference trace. Keep syntax and known choices, redact free text."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

# Retain JSON punctuation and structural whitespace outside quoted strings.
TOKENS = re.compile(r'"(?:[^"\\]|\\.)*(?:"|$)|[{}\[\]:,\s]+|[^"{}\[\]:,\s]+', re.DOTALL)


def sanitized_output(raw, choices):
    allowed = {"choice", "message"}
    allowed.update(choices)
    pieces = []
    for match in TOKENS.finditer(raw[:4096]):
        token = match.group()
        if token.startswith('"'):
            try:
                literal = json.loads(token)
            except ValueError:
                literal = token[1:]
            allowed_prefix = not token.endswith('"') and literal and any(s.startswith(literal) for s in allowed)
            pieces.append(token if literal in allowed or allowed_prefix else '"[redacted]"')
        elif all(c in "{}[]:, \r\n\t" for c in token):
            pieces.append(token)
        else:
            pieces.append("[redacted]")
    return "".join(pieces)


class DecisionTrace:
    def __init__(self, folder):
        directory = Path(folder)
        self.path = directory / f"qwen-{uuid4().hex}.jsonl"
        self.enabled = True

    def write(self, **row):
        if not self.enabled:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                row["utc"] = datetime.now(timezone.utc).isoformat()
                print(json.dumps(row), file=stream)
        except OSError:
            self.enabled = False
            print("Qwen diagnostic capture disabled after a write failure", file=sys.stderr)
