import pytest
from agent import AgentState
from inference import choose
from mock_world import MockWorld
from prompts import mock_choices
from reflection import reflect_on_outcome
from validation import validate_decision, ValidationError


def test_coordinate_contract():
    for target in ["water", "2", "3,2", "tile: " + "1"*5000 + ",0"]:
        with pytest.raises(ValidationError):
            validate_decision(dict(action="move",target=target,duration_s=1,message="",reason=""))
        assert MockWorld.parse_target(target) is None


def test_no_duplicate_reassessment():
    s = AgentState()
    for _ in range(3):
        reflect_on_outcome(s,"move","Move failed: blocked")
    assert len(s.goals)==1


def test_model_cannot_choose_unoffered_action(monkeypatch):
    def invalid(**kwargs):
        return {"message":{"content":'{"choice":"drink","reason":"thirst"}'}}
    monkeypatch.setattr("inference.ollama.chat",invalid)
    with pytest.raises(KeyError):
        choose(mock_choices(MockWorld(),AgentState(),""))


def test_every_offered_option_executes():
    w = MockWorld()
    for pos in [(0,0),(0,2),(3,2)]:
        for command in mock_choices(w,AgentState(position=pos,inventory=["food"]),"")[1].values():
            assert w.apply_action(AgentState(position=pos,inventory=["food"]),command).success
