"""Real single-turn Ollama probes with synthetic histories and in-memory worlds."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
from contract import execute, observe
from registry import new_world


def world_case(provider, hunger, inventory):
    w = new_world(provider)
    a = next(iter(w.agents.values()))
    e = w.entities[a.entity]
    e.hunger, e.thirst = hunger, 35
    e.inventory.update(inventory)
    return w,a,e


def explore_case(provider, period):
    w,a,e = world_case(provider, 20,{})
    height = period // 2 - 2
    # A rectangular perimeter with a walkable off-circuit exit at its end.
    for x in range(1,27):
        for y in range(1,19-height):
            ring = ([(x,y), (x+1,y), (x+2,y)] +
                    [(x+2,y+k) for k in range(1,height+1)] +
                    [(x+1,y+height),(x,y+height)] +
                    [(x,y+k) for k in range(height-1,0,-1)])
            end = ring[-1]
            if (len(ring)==period and all(w.resources.is_walkable(p) for p in ring)
                    and w.resources.is_walkable((end[0]-1,end[1]))):
                e.movement.position=end
                return w,a,e,[list(p) for p in ring*2]
    raise RuntimeError("No suitable exploration fixture")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("provider",choices=("qwen","llama"))
    parser.add_argument("mode",choices=("explore","food"))
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    provider=args.provider
    folder=args.output.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(ROOT/"agents"/("indarjeet" if provider=="llama" else "shivmurti")))
    if provider=="llama":
        from probe_survival import RecordingClient, prepare_food_case
        from survival_context import decide, focus
    else:
        from starsh_ai.decision_trace import DecisionTrace
        from starsh_ai.inference import DecisionModel
        from starsh_ai.cognition.planner import plan
        from world_worker import adapt, choose
        model=DecisionModel("http://127.0.0.1:11434","qwen2.5:1.5b",15,trace=DecisionTrace(folder))

    scenarios=[]
    if args.mode=="explore":
        for period in (8,12):
            w,a,e,history=explore_case(provider,period)
            scenarios.append((f"{period}_move_cycle",w,a,e,history))
    elif provider=="llama":
        for name,hunger,berries,extra in [
            ("moderate_held",65,1,{"Apple":1}),("severe_berry",85,1,{}),
            ("severe_multiple",88,2,{"Apple":1,"Grain":1}),("severe_empty",85,0,{}),
            ("low_hunger_held",1,1,{"Apple":1})]:
            w,a,e=prepare_food_case(hunger,berries)
            e.inventory.update(extra)
            scenarios.append((name,w,a,e,[]))
    else:
        for name,hunger,inventory in [
            ("low_hunger_held",1,{"Apple":1}),("moderate_held",65,{"Apple":1,"Berry":1}),
            ("severe_held",85,{"Apple":1,"Berry":1})]:
            w,a,e=world_case(provider,hunger,inventory)
            scenarios.append((name,w,a,e,[]))

    with (folder/f"{provider}-{args.mode}.jsonl").open("x",encoding="utf8") as stream:
        for name,w,a,e,history in scenarios:
            obs=observe(w,a)
            obs["recent"]=history
            row=dict(probe=name, observation=obs, position=list(e.position))
            started=perf_counter()
            try:
                if provider=="llama":
                    needs={k:obs["survival"][k] for k in ("health","energy","hunger","thirst")}
                    client=RecordingClient()
                    row["calls"]=client.calls
                    goal=focus(obs,needs)
                    command,elapsed=decide(client,"llama3.2:1b",obs,needs,goal,[],"")
                else:
                    view=adapt(obs) | {"recent":history,"request_id":obs["request_id"]}
                    steps=plan(view)
                    goal=steps[0]
                    command,elapsed=choose(model,view,steps,[],{})
                command.update({k:obs[k] for k in ("agent_id","request_id","observation_id")})
                result=execute(w,a,obs,command,perf_counter()-started)
                if command["action"]=="move" and result["success"]:
                    w.update(3)
                row.update(goal=goal,command=command,feedback=result,inference_ms=elapsed,
                           arrived_at=list(e.position),food_after=dict(e.inventory),hunger_after=e.hunger)
                if args.mode=="explore":
                    row["left_loop"]=row["arrived_at"] not in history and tuple(e.position)!=tuple(row["position"])
            except Exception as exc:
                row.update(error=type(exc).__name__,detail=str(exc))
            print(json.dumps(row),file=stream,flush=True)
            print(provider,name,row.get("command",{}).get("action"),row.get("left_loop"),
                  row.get("feedback",row.get("error")),flush=True)


if __name__=="__main__":
    main()
