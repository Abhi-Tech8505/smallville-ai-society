"""Contract tests with scripted answers, separate from real Ollama checks."""
from unittest.mock import Mock

import pytest

from world_worker import choose, options
from starsh_ai.validation import validate


def view():
    return dict(legal=[dict(action="move",target=[1,0]),
                       dict(action="collect",item="Apple",target=[0,1]),
                       dict(action="talk",target="L1"),dict(action="wait")],
                position=[0,0],inventory={},needs={},resting=False,peers=[],events=[])


@pytest.mark.parametrize("bad", [
    {"action":[]}, {"action":"move","target":[True,0]},
    {"action":"eat","item":"Apple"}, {"action":"drink","target":"food"},
    {"action":"talk","target":"L1","message":" "},
    {"action":"wait","agent_id":"agent_2"},
])
def test_invalid_command(bad):
    assert validate(bad,view()) != bad


def test_select_exact_target():
    model = Mock()
    key = next(k for k,v in options(view()).items() if v["action"]=="collect")
    model.decide.return_value = {"choice":key}
    cmd,_ = choose(model,view(),["Hunger"],[],{})
    assert cmd==view()["legal"][1]


def test_no_invented_choice_or_fallback():
    model = Mock()
    model.decide.return_value = {"choice":"eat unlimited food"}
    with pytest.raises(KeyError):
        choose(model,view(),["Hunger"],[],{})


def test_history_prunes_backtrack_wait_and_failed_target():
    v = view()
    v["recent"] = [[1,0]]
    v["failed"] = v["legal"][1]
    v["legal"].append(dict(action="move",target=[2,0]))
    choices = list(options(v).values())
    assert v["legal"][0] not in choices
    assert v["legal"][1] not in choices
    assert dict(action="wait") not in choices
    assert v["legal"][-1] in choices
    v.update(resting=True,legal=[dict(action="wait"),dict(action="rest",target="wake")])
    assert dict(action="wait") in options(v).values()


def test_model_can_repair_invalid_response():
    model = Mock()
    key = next(k for k,v in options(view()).items() if v["action"]=="collect")
    model.decide.side_effect = [{"choice":"invented"},{"choice":key}]
    assert choose(model,view(),["Hunger"],[],{})[0]["action"]=="collect"
    assert model.decide.call_count==2


def test_critical_thirst_beats_energy():
    from starsh_ai.cognition.planner import plan
    v=view()
    v.update(needs=dict(thirst=89,hunger=64,energy=1))
    assert plan(v)[0]=="Thirst"


def test_repeated_talk_does_not_displace_progress():
    v=view()
    v["previous_outcome"]=dict(success=True,reason="To L1: Hello")
    assert all(c["action"]!="talk" for c in options(v).values())


def test_inventory_aware_collection():
    v = view()
    gather = dict(action="collect",item="Water",target=[2,3])
    drink = dict(action="drink",item="Water",target=[2,3])
    v["legal"].extend([gather,drink])
    assert gather in options(v).values()
    v["inventory"]["Water"]=1
    assert gather not in options(v).values()
    assert drink in options(v).values()


def test_redundant_drinks_and_food_reserves():
    v = view()
    v["needs"] = dict(thirst=8,hunger=70,energy=70)
    v["inventory"]["Apple"]=2
    drink = dict(action="drink",item="Water",target=[2,3])
    eat = dict(action="eat",item="Apple")
    v["legal"].extend([drink,eat])
    choices = options(v).values()
    assert drink not in choices and v["legal"][1] not in choices
    assert eat in choices
    v["needs"]["thirst"]=80
    assert drink in options(v).values()
