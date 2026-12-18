import pytest

from agent import AgentState
from validation import ValidationError, parse_decision_json, validate_decision, validate_starting_state


def valid_decision():
    return {
        "action": "rest",
        "target": "current position",
        "duration_s": 10,
        "message": "",
        "reason": "Recover energy.",
    }


def test_agent_starts_with_exact_neutral_contract():
    state = AgentState()
    validate_starting_state(state)
    assert state.to_dict()["agent_id"] == "agent_2"
    assert state.position == (0, 0)
    assert state.inventory == []
    assert state.history == []


@pytest.mark.parametrize(
    "change",
    [
        {"duration_s": True},
        {"duration_s": 0},
        {"duration_s": 61},
        {"action": "work"},
        {"target": 42},
        {"message": "unexpected"},
    ],
)
def test_rejects_invalid_decisions(change):
    decision = valid_decision()
    decision.update(change)
    with pytest.raises(ValidationError):
        validate_decision(decision)


def test_rejects_missing_or_extra_fields():
    decision = valid_decision()
    decision.pop("reason")
    with pytest.raises(ValidationError):
        validate_decision(decision)

    decision = valid_decision()
    decision["extra"] = "not allowed"
    with pytest.raises(ValidationError):
        validate_decision(decision)


def test_parses_valid_json():
    assert parse_decision_json(
        '{"action":"rest","target":"current position","duration_s":10,'
        '"message":"","reason":"Recover energy."}'
    )["action"] == "rest"
