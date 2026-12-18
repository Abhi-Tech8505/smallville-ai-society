"""Ollama chat inference with strict JSON validation and a safe fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

import ollama

from validation import ValidationError, parse_decision_json


logger = logging.getLogger(__name__)

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": ["move", "gather", "eat", "drink", "rest", "talk", "share"],
        },
        "target": {"type": "string"},
        "duration_s": {"type": "integer", "minimum": 1, "maximum": 60},
        "message": {"type": "string"},
        "reason": {"type": "string"},
    },
    "required": ["action", "target", "duration_s", "message", "reason"],
    "additionalProperties": False,
}

SAFE_DECISION: dict[str, str | int] = {
    "action": "rest",
    "target": "current position",
    "duration_s": 1,
    "message": "",
    "reason": "Safe fallback after invalid or unavailable model response.",
}


def decide(prompt: str, model: str = "llama3.2:1b") -> dict[str, str | int]:
    """Ask Ollama for a decision, retry invalid output once, then rest safely."""
    correction: str | None = None
    for attempt in range(2):
        try:
            messages = [{"role": "user", "content": prompt}]
            if correction is not None:
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous response was invalid: "
                            f"{correction} Return only a corrected JSON object."
                        ),
                    }
                )
            response: Any = ollama.chat(
                model=model,
                messages=messages,
                format=DECISION_SCHEMA,
                options={"temperature": 0},
            )
            content = response["message"]["content"]
            return parse_decision_json(content)
        except ValidationError as error:
            correction = str(error)
            logger.warning("Ollama returned invalid decision JSON (attempt %s): %s", attempt + 1, error)
        except (KeyError, TypeError, json.JSONDecodeError) as error:
            correction = f"Malformed Ollama response: {error}"
            logger.warning("Malformed Ollama response (attempt %s): %s", attempt + 1, error)
        except Exception:
            logger.exception("Ollama request failed (attempt %s).", attempt + 1)
            if attempt == 0:
                continue
            return dict(SAFE_DECISION)

    logger.error("Ollama decision invalid after one retry; using safe rest action.")
    return dict(SAFE_DECISION)
