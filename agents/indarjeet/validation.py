"""Strict validation for the agent decision and starting-state contracts."""

from __future__ import annotations

import json
from typing import Any


ALLOWED_ACTIONS = frozenset({"move", "gather", "eat", "drink", "rest", "talk", "share"})
DECISION_FIELDS = frozenset({"action", "target", "duration_s", "message", "reason"})


class ValidationError(ValueError):
    """Raised when an LLM response does not satisfy the handover contract."""


def validate_decision(value: Any) -> dict[str, str | int]:
    if not isinstance(value, dict):
        raise ValidationError("Decision must be a JSON object.")

    actual_fields = set(value)
    missing = DECISION_FIELDS - actual_fields
    extra = actual_fields - DECISION_FIELDS
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing fields: {', '.join(sorted(missing))}")
        if extra:
            details.append(f"unexpected fields: {', '.join(sorted(extra))}")
        raise ValidationError("; ".join(details))

    for field in ("action", "target", "message", "reason"):
        if type(value[field]) is not str:
            raise ValidationError(f"{field} must be a string.")

    if value["action"] not in ALLOWED_ACTIONS:
        raise ValidationError(f"Unknown action: {value['action']!r}.")

    duration = value["duration_s"]
    if type(duration) is not int:
        raise ValidationError("duration_s must be an integer (booleans are not allowed).")
    if not 1 <= duration <= 60:
        raise ValidationError("duration_s must be between 1 and 60 inclusive.")

    if value["action"] not in {"talk", "share"} and value["message"] != "":
        raise ValidationError("message must be empty unless action is talk or share.")

    if value["action"] in {"move", "gather", "drink"}:
        from mock_world import MockWorld
        if MockWorld.parse_target(value["target"]) is None:
            raise ValidationError("Expected tile: x,y")
    return dict(value)


def parse_decision_json(response: str) -> dict[str, str | int]:
    try:
        parsed = json.loads(response)
    except json.JSONDecodeError as error:
        raise ValidationError(f"Invalid JSON: {error.msg}.") from error
    return validate_decision(parsed)


def validate_starting_state(state: Any) -> None:
    expected = {
        "agent_id": "agent_2",
        "hunger": 50,
        "thirst": 50,
        "energy": 80,
        "health": 100,
        "position": (0, 0),
        "inventory": [],
        "history": [],
    }
    for field, expected_value in expected.items():
        if getattr(state, field, None) != expected_value:
            raise ValidationError(f"Starting state field {field!r} must be {expected_value!r}.")
    if hasattr(state, "job") or hasattr(state, "role"):
        raise ValidationError("Agent starting state must not define a job or role.")
