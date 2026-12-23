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


def test_model_keeps_control_even_when_it_ignores_the_goal():
    client = Mock()
    rest = dict(action="rest",target="start")
    obs = dict(legal=[rest,dict(action="drink",item="Water",target=[2,3])],
               inventory={},position=[2,2],messages=[],visible={},known=[],resting=False,
               previous=dict(success=False,reason="Destination blocked"))
    label = next(key for key,val in options(obs).items() if val==rest)
    client.chat.return_value = {"message":{"content":json.dumps(dict(choice=label))}}
    cmd,_ = decide(client,"model",obs,dict(thirst=99),WATER,[],"")
    assert cmd["action"]=="rest"
    assert "Destination blocked" in str(client.chat.call_args)
    assert "Thirst" in str(client.chat.call_args)
    client.chat.return_value = {"message":{"content":'{"choice":"invalid"}'}}
    with pytest.raises(KeyError):
        decide(client,"model",obs,{},WATER,[],"")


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
