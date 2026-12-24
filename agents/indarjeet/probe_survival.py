"""Run real Ollama decision probes against isolated in-memory Smallville worlds.

The JSONL output contains synthetic probe observations, exact prompts, raw model
responses, selected commands and authoritative world feedback. It never reads a
database or imports credentials. Output defaults to the ignored .pg-test tree.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import ollama

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from contract import execute, observe  # noqa: E402
from registry import new_world  # noqa: E402
from survival_context import decide  # noqa: E402

MODEL = "llama3.2:1b"
OUTPUT = ROOT / ".pg-test" / "phase42-indarjeet" / "probes.jsonl"


def serializable(value):
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {str(k): serializable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serializable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


class RecordingClient:
    def __init__(self):
        self.client = ollama.Client(host="http://127.0.0.1:11434", timeout=30)
        self.calls = []

    def chat(self, **kwargs):
        result = self.client.chat(**kwargs)
        self.calls.append({"request":serializable(kwargs),"response":serializable(result)})
        return result


def isolated_agent(resource_kind):
    world = new_world("llama")
    agent = world.agents["agent_2"]
    entity = world.entities[agent.entity]
    # Use resource snapshots directly so duplicate terrain names and depleted
    # tiles do not affect the selected source.
    sources = [world.resources.at((x,y)) for y,row in enumerate(world.resources.grid)
               for x,_ in enumerate(row) if world.resources.at((x,y)) is not None]
    source = next(r for r in sources if r.resource_type == resource_kind and r.quantity > 0)
    x,y = source.position
    adjacent = ((x-1,y),(x+1,y),(x,y-1),(x,y+1))
    tile = next(p for p in adjacent if world.resources.is_walkable(p))
    entity.movement.position = tile
    return world, agent, entity


def run_decision(name, world, agent, entity, output):
    observation = observe(world, agent)
    client = RecordingClient()
    needs = {key:100*observation["survival"][key]/observation["maximum"]
             for key in ("health","energy","thirst","hunger")}
    command, inference_ms = decide(client, MODEL, observation, needs,
                                   "Find food" if needs["hunger"] >= needs["thirst"] else "Reach water",
                                   [], "")
    request = dict(command, agent_id=observation["agent_id"],
                   request_id=observation["request_id"],
                   observation_id=observation["observation_id"])
    feedback = execute(world, agent, observation, request, age=0)
    record = {
        "at_utc":datetime.now(timezone.utc).isoformat(),"probe":name,"model":MODEL,
        "position":observation["position"],"needs_percent":needs,
        "inventory":observation["inventory"],"legal_actions":observation["legal"],
        "model_calls":client.calls,"selected_action":command,"inference_ms":inference_ms,
        "execution_feedback":feedback,
        "resulting_inventory":dict(entity.inventory),
        "resulting_needs_percent":{key:round(100*getattr(entity,key)/world.rules.maximum,3)
                                    for key in ("hunger","thirst","energy","health")},
    }
    output.write(json.dumps(record,ensure_ascii=False,default=str)+"\n")
    output.flush()
    return record


def prepare_food_case(hunger, count):
    world,agent,entity = isolated_agent("Food")
    entity.hunger = hunger
    entity.thirst = world.rules.points(35)
    entity.inventory.clear()
    if count:
        entity.inventory["Berry"] = count
    return world,agent,entity


def prepare_water_case():
    world,agent,entity = isolated_agent("Water")
    entity.hunger = world.rules.points(35)
    entity.thirst = world.rules.points(88)
    entity.inventory.clear()
    return world,agent,entity


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    results = []
    with OUTPUT.open("a",encoding="utf-8") as output:
        world,agent,entity = prepare_food_case(85,1)
        results.append(run_decision("severe_hunger_held_berry",world,agent,entity,output))

        world,agent,entity = prepare_water_case()
        results.append(run_decision("severe_thirst_adjacent_river",world,agent,entity,output))

        world,agent,entity = prepare_food_case(65,0)
        results.append(run_decision("low_food_reserve_collection",world,agent,entity,output))

        # Collect while food is absent, let world time reach severe hunger,
        # then verify a fresh model choice sees the held meal and consumes it.
        world,agent,entity = prepare_food_case(70,0)
        first = run_decision("recovery_collect_with_empty_inventory",world,agent,entity,output)
        results.append(first)
        if first["selected_action"].get("action") == "collect":
            world.update(600)
            results.append(run_decision("recovery_eat_at_severe_hunger",world,agent,entity,output))
            results.append(run_decision("recovery_recollect_after_meal",world,agent,entity,output))

    expectations = {
        "severe_hunger_held_berry":lambda r:r["selected_action"].get("action")=="eat",
        "severe_thirst_adjacent_river":lambda r:r["selected_action"].get("action")=="drink",
        "low_food_reserve_collection":lambda r:r["selected_action"].get("action")=="collect",
        "recovery_collect_with_empty_inventory":lambda r:r["selected_action"].get("action")=="collect",
        "recovery_eat_at_severe_hunger":lambda r:r["selected_action"].get("action")=="eat",
        "recovery_recollect_after_meal":lambda r:r["selected_action"].get("action")=="collect",
    }
    for row in results:
        name=row["probe"]
        passed=expectations.get(name,lambda r:r["selected_action"].get("action")=="eat")(row)
        if not row["execution_feedback"].get("success"):
            passed=False
        print(f"{'PASS' if passed else 'FAIL'} {name}: {row['selected_action']} -> "
              f"{row['execution_feedback']} ({row['inference_ms']} ms)")
    print(f"diagnostics={OUTPUT}")
    return 0 if all(expectations.get(r["probe"],lambda x:x["selected_action"].get("action")=="eat")(r)
                    and r["execution_feedback"].get("success") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
