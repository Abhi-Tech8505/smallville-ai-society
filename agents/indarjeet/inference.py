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


def choose(context, model="llama3.2:1b", *, client=None):
    """Constrain the complete action and arguments together. Never invent a fallback."""
    prompt, choices, condition, inventory = context
    schema = {"type": "object", "properties": {
        "choice": {"type": "string", "enum": list(choices)},
        "reason": {"type": "string"}},
        "required": ["choice","reason"], "additionalProperties": False}
    examples = [
        ("Available here: gather food to eat. Holding no food. Hunger 90% URGENT.", "gather food to eat","Hungry without food"),
        ("Available here: gather food to eat, eat food to reduce hunger. Holding food. Hunger 90% URGENT.", "eat food to reduce hunger","Hungry with food"),
        ("Available here: drink water to reduce thirst. Holding no food. Thirst 90% URGENT.", "drink water to reduce thirst","Thirsty"),
        ("Available here: rest to recover energy. Holding no food. Exhaustion 90% URGENT.", "rest to recover energy","Exhausted"),
    ]
    messages = [dict(role="system",content=(
        "Choose one legal action to solve your urgent need, otherwise explore. "
        "Give a brief reason. Available choices: " + ", ".join(choices) + "\n" + prompt))]
    for situation, choice, reason in examples:
        messages.extend([dict(role="user",content=situation),
                         dict(role="assistant",content=json.dumps(dict(choice=choice,reason=reason)))])
    # Repeat immediate affordances after historical context for small context models.
    here = sorted((name for name in choices if not name.startswith("move")),
                  key=lambda name: name.startswith(("rest","talk","share","store")))
    messages.append(dict(role="user",content="Available here: " + ", ".join(here)
                         + ". " + inventory + " " + condition))
    result = (client or ollama).chat(model=model, messages=messages, format=schema,
                                    options={"temperature": 0, "num_predict": 100})
    answer = json.loads(result["message"]["content"])
    command = choices[answer["choice"]].copy()
    reason = answer["reason"]
    if not isinstance(reason, str):
        raise ValueError("Expected reason text")
    if client is not None:
        if command["action"] == "talk":
            command["message"] = reason[:256]
        return dict(command, reason=reason[:256])
    from validation import validate_decision
    message = reason if command["action"] in ("talk", "share") else ""
    return validate_decision(dict(command, duration_s=1, message=message, reason=reason))
