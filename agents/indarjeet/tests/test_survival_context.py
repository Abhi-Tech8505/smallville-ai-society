"""No model calls. Verify attention and memory separately from action selection."""
import json
import os
from unittest.mock import Mock

import pytest
from survival_context import FOOD, WATER, REST, EXPLORE, focus, options, decide
from database import Database, MemoryDraft


def goal(old, hunger, thirst, energy=100, success=True):
    return focus(dict(goal=old,previous=dict(success=success),low=20,severe=80),
                 dict(hunger=hunger,thirst=thirst,energy=energy))


def test_continuity_and_completion():
    assert goal(EXPLORE,61,45)==FOOD
    assert goal(FOOD,54,58)==FOOD
    assert goal(FOOD,44,56)==EXPLORE
    assert goal(FOOD,54,58,success=False)==EXPLORE
    assert goal(WATER,65,62)==WATER
    assert goal(REST,30,25,50)==REST
    assert goal(REST,30,25,80)==EXPLORE


def test_priorities():
    assert goal(EXPLORE,20,25,5)==REST
    assert goal(REST,90,25,40)==FOOD
    assert goal(FOOD,50,75)==WATER
    assert goal(WATER,92,81)==FOOD
    assert goal(FOOD,84,84)==FOOD


def test_failed_command_excluded_for_next_choice():
    a,b = dict(action="move",target=[1,1]),dict(action="move",target=[1,2])
    assert list(options(dict(inventory={},legal=[a,b],failed=a)).values())==[b]
    assert list(options(dict(inventory={},legal=[a],failed=a)).values())==[a]
    assert "Revisit" in next(iter(options(dict(inventory={},legal=[a],recent=[[1,1]]))))


def test_model_keeps_choice_when_need_is_not_severe():
    client = Mock()
    rest = dict(action="rest",target="start")
    obs = dict(legal=[rest,dict(action="drink",item="Water",target=[2,3])],
               inventory={},position=[2,2],messages=[],visible={},known=[],resting=False,
               previous=dict(success=False,reason="Destination blocked"))
    label = next(key for key,val in options(obs).items() if val==rest)
    client.chat.return_value = {"message":{"content":json.dumps(dict(choice=label))}}
    cmd,_ = decide(client,"model",obs,dict(thirst=79),WATER,[],"")
    assert cmd["action"]=="rest"
    assert "Destination blocked" in str(client.chat.call_args)
    assert "Thirst" in str(client.chat.call_args)
    client.chat.return_value = {"message":{"content":'{"choice":"invalid"}'}}
    with pytest.raises(KeyError):
        decide(client,"model",obs,{},WATER,[],"")


def test_severe_thirst_with_legal_river_drink_limits_choice_to_water_relief():
    drink = dict(action="drink",item="Water",target=[1,3])
    move = dict(action="move",target=[1,2])
    obs = dict(legal=[move,drink],inventory={},severe=80,previous={})
    assert list(options(obs,dict(hunger=30,thirst=90)).values()) == [drink]


@pytest.mark.skipif(os.getenv("P31_MEMORY_TEST")!="1",reason="Requires fresh test database")
def test_retention_and_duplicate_database_writes():
    db = Database()
    assert db.connection_settings["dbname"].startswith("p31_memory_")
    db.initialize()
    with db.connect() as c:
        assert not c.execute("select 1 from memories limit 1").fetchone()
    state = {"agent_id":"agent_2"}
    drafts = [MemoryDraft("world",f"episode {i}",0.9,[0.25]*384) for i in range(140)]
    ids = db.save_turn(state,drafts)
    assert db.memory_count==128
    assert db.save_turn(state,[drafts[-1]])==[ids[-1]]
    assert db.memory_count==128
    with Database().connect() as c:
        assert c.execute("select count(distinct text) from memories").fetchone()[0]==128


def test_truncated_response_retried_without_mandatory_message():
    client = Mock()
    obs = dict(legal=[dict(action="move",target=[1,2]),dict(action="talk",target="Q1")],
               inventory={},position=[2,2],messages=[],visible={},known=[],resting=False,previous={})
    key = next(iter(options(obs)))
    client.chat.side_effect = [{"message":{"content":'{"choice":'}},
                               {"message":{"content":json.dumps(dict(choice=key))}}]
    assert decide(client,"model",obs,{},EXPLORE,[],"")[0]["action"]=="move"
    assert client.chat.call_args.kwargs["format"]["required"]==["choice"]


def test_explore_does_not_reverse_when_unvisited_route_exists():
    reverse = dict(action="move",target=[2,3])
    onward = dict(action="move",target=[4,3])
    route = dict(action="move",target=[2,3],item="Water")
    choices = options(dict(legal=[reverse,onward,route],inventory={},recent=[[2,3]]))
    assert reverse not in choices.values()
    assert onward in choices.values() and route in choices.values()


def test_repeated_truncation_uses_compact_model_selection():
    client = Mock()
    obs = dict(legal=[dict(action="move",target=[1,2]),dict(action="drink",item="Water",target=[1,3])],
               inventory={},position=[2,2],messages=[],visible={},known=[],resting=False,previous={})
    cut = {"message":{"content":"{"}}
    client.chat.side_effect = [cut,cut,{"message":{"content":'{"choice":"B"}'}}]
    assert decide(client,"model",obs,{},WATER,[],"")[0]["action"]=="drink"
    assert client.chat.call_args.kwargs["format"]["properties"]["choice"]["enum"]==["A","B"]


def test_movement_schema_stays_bounded_across_locations():
    schemas=[]
    for x in range(4):
        client=Mock()
        obs=dict(legal=[dict(action="move",target=[x,0]),dict(action="move",target=[x,2])],
                 inventory={},position=[x,1],messages=[],visible={},known=[],resting=False,previous={})
        client.chat.return_value={"message":{"content":json.dumps(dict(choice=next(iter(options(obs))))) }}
        decide(client,"model",obs,{},EXPLORE,[],"")
        schemas.append(client.chat.call_args.kwargs["format"])
    assert all(s==schemas[0] for s in schemas)


def test_held_meal_should_not_be_buried_by_stockpiling():
    obs = dict(inventory={"Berry":3},recent=[],legal=[
        dict(action="collect",item="Berry",target=[2,15]),
        dict(action="eat",item="Berry"),
        dict(action="move",target=[3,16],item="Water")])
    assert {c["action"] for c in options(obs).values()}=={"eat","move"}


def test_critical_choices_express_meaning_without_coordinates():
    client = Mock()
    obs = dict(legal=[dict(action="eat",item="Berry"),dict(action="move",target=[1,3],item="Water")],
               inventory={"Berry":12},position=[2,2],messages=[],visible={},known=[],resting=False,previous={})
    client.chat.return_value={"message":{"content":json.dumps(dict(choice=next(iter(
        options(obs,dict(hunger=99,thirst=20,energy=100,health=100))))))}}
    decide(client,"model",obs,dict(hunger=99),FOOD,[],"")
    labels=client.chat.call_args.kwargs["format"]["properties"]["choice"]["enum"]
    assert any("eat" in x for x in labels)
    assert any("Water" in x for x in labels)


def test_severe_hunger_with_held_food_removes_food_stockpiling_choices():
    berry = {"action":"collect","item":"Berry","target":[2,15]}
    eat = {"action":"eat","item":"Berry"}
    water = {"action":"move","target":[3,16],"item":"Water"}
    obs = dict(inventory={"Berry":1},severe=80,survival_effects={"food":{"Berry":8},"water":20},
               legal=[berry,eat,water],position=[2,2],messages=[],visible={},known=[],resting=False,previous={})
    choices = options(obs,dict(hunger=85,thirst=60))
    assert eat in choices.values()
    assert berry not in choices.values()
    assert water in choices.values()
    assert any("85->77" in label and "8 points" in label for label in choices)


def test_food_collection_remains_available_when_no_food_is_held():
    berry = {"action":"collect","item":"Berry","target":[2,15]}
    obs = dict(inventory={},severe=80,legal=[berry],previous={})
    assert berry in options(obs,dict(hunger=91,thirst=20)).values()


def test_food_collection_remains_meaningful_below_severe_with_low_reserves():
    berry = {"action":"collect","item":"Berry","target":[2,15]}
    eat = {"action":"eat","item":"Berry"}
    obs = dict(inventory={"Berry":1},severe=80,legal=[berry,eat],previous={})
    assert list(options(obs,dict(hunger=65,thirst=20)).values()) == [berry,eat]


def test_collection_returns_after_severe_hunger_meal_is_consumed():
    berry = {"action":"collect","item":"Berry","target":[2,15]}
    eat = {"action":"eat","item":"Berry"}
    before = dict(inventory={"Berry":1},severe=80,legal=[berry,eat],previous={})
    assert berry not in options(before,dict(hunger=85,thirst=20)).values()
    after = dict(inventory={},severe=80,legal=[berry],previous={})
    assert berry in options(after,dict(hunger=77,thirst=20)).values()


def test_realistic_prompt_explains_current_food_and_water_benefits():
    client = Mock()
    eat = dict(action="eat",item="Apple")
    drink = dict(action="drink",item="Water",target=[1,3])
    collect = dict(action="collect",item="Apple",target=[1,2])
    obs = dict(legal=[eat,drink,collect], inventory={"Apple":1}, severe=80,
               survival_effects={"food":{"Apple":20},"water":20},
               position=[2,2],messages=[],visible={},known=[],resting=False,previous={})
    client.chat.return_value={"message":{"content":json.dumps(dict(choice=next(
        label for label,command in options(obs,dict(hunger=84,thirst=91)).items() if command==eat)))}}
    command,_ = decide(client,"model",obs,dict(hunger=84,thirst=91),FOOD,[] ,"")
    assert command["action"]=="eat"
    prompt = str(client.chat.call_args.kwargs["messages"])
    assert "Hunger is SEVERE at 84%" in prompt
    assert "Legal eating actions: ['eat Apple']" in prompt
    assert "Apple 20" in prompt and "river drink 20" in prompt
    assert "gathering food does not" in prompt


def test_selected_food_action_consumes_inventory_and_reduces_hunger():
    from pathlib import Path
    import sys

    root = Path(__file__).resolve().parents[3]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from contract import execute, observe
    from registry import new_world

    world = new_world("llama")
    agent = world.agents["agent_2"]
    entity = world.entities[agent.entity]
    entity.hunger = 85
    entity.inventory["Berry"] = 1
    obs = observe(world,agent)
    eat = next(command for command in obs["legal"] if command["action"]=="eat")
    request = dict(eat,agent_id=obs["agent_id"],request_id=obs["request_id"],
                   observation_id=obs["observation_id"])
    feedback = execute(world,agent,obs,request,age=0)
    assert feedback["success"]
    assert entity.inventory["Berry"]==0
    assert entity.hunger==77
