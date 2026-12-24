"""Run synthetic survival scenarios through real Llama and the authoritative world."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "agents/indarjeet"), str(ROOT)]

from probe_survival import RecordingClient, prepare_food_case
from contract import execute, observe
from survival_context import decide, focus, options

MODEL = "llama3.2:1b"


def turn(name, world, agent, entity, expected, record):
    obs = observe(world, agent)
    needs = {k: round(obs["survival"][k] * 100 / obs["maximum"], 1)
             for k in ("health", "energy", "thirst", "hunger")}
    goal = focus(obs, needs)
    client = RecordingClient()
    row = dict(probe=name, model=MODEL, at=datetime.now(timezone.utc).isoformat(),
               observation=obs, needs=needs, goal=goal, expected_action=expected,
               offered_actions=list(options(obs,needs).values()), calls=client.calls)
    started = perf_counter()
    try:
        command, ms = decide(client, MODEL, obs, needs, goal, [], "")
        command.update({field: obs[field] for field in ("agent_id", "request_id", "observation_id")})
        row.update(command=command, inference_ms=ms)
        outcome = execute(world, agent, obs, command, perf_counter() - started)
        row.update(feedback=outcome, after_inventory=dict(entity.inventory), after_vitals=entity.vitals())
        agent.feedback, entity.control.goal = outcome, goal
        row["pass"] = outcome["success"] and command["action"] == expected
    except Exception as exc:
        row.update(error=type(exc).__name__, error_detail=str(exc), inference_ms=(perf_counter()-started)*1000)
        row["pass"] = False
    record.write(json.dumps(row) + "\n")
    record.flush()
    print(name, row["pass"], row.get("command", {}).get("action"), row.get("feedback"),
          round(row["inference_ms"], 1), flush=True)
    return row["pass"]


def main():
    folder = ROOT / ".pg-test" / ("phase42-stage3c-" + uuid4().hex[:12])
    folder.mkdir()
    print(folder, flush=True)
    with (folder / "llama-probes.jsonl").open("x", encoding="utf8") as log:
        results = []
        for name, hunger, berries, extra, expected in (
            ("severe_one_berry", 85, 1, {}, "eat"),
            ("severe_multiple_foods", 88, 2, {"Apple": 1, "Grain": 1}, "eat"),
            ("moderate_held_food", 65, 1, {"Apple": 1}, "eat"),
            ("severe_empty_inventory", 85, 0, {}, "collect"),
        ):
            w, a, e = prepare_food_case(hunger, berries)
            e.inventory.update(extra)
            results.append(turn(name, w, a, e, expected, log))
        w, a, e = prepare_food_case(89, 1)
        first = turn("sequence_eat", w, a, e, "eat", log)
        results.append(first)
        if first:
            w.update(1)
            results.append(turn("sequence_replenish", w, a, e, "collect", log))
        else:
            print("sequence_replenish blocked by failed meal", flush=True)
    return 0 if len(results) == 6 and all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
