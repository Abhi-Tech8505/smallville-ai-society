"""Derive counts from action, transport, database and Ollama evidence."""
from collections import Counter
from itertools import groupby
from pathlib import Path
import csv
import json
import math
import statistics
import sys


def summary(values):
    s=sorted(values)
    return dict(n=len(s),mean=round(statistics.mean(s),2),median=round(statistics.median(s),2),
                p95=s[math.ceil(.95*len(s))-1],maximum=s[-1]) if s else {"n":0}


def analyze(out):
    def rows(name):
        with (out/name).open(encoding="utf8") as f:
            return [json.loads(line) for line in f]
    def read(name):
        return json.loads((out/name).read_text(encoding="utf8"))
    def encode(x):
        return json.dumps(x) if isinstance(x,(dict,list)) else x
    checks=rows("checkpoints.jsonl")
    with (out/"checkpoints.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=checks[0])
        writer.writeheader()
        writer.writerows({k:encode(v) for k,v in row.items()} for row in checks)
    actions=rows("actions.jsonl")
    transport=rows("transport.jsonl")
    statuses=rows("status.jsonl")
    beats=rows("heartbeats.jsonl")
    audit=read("independent-audit.json")
    shutdown=read("shutdown.json") if (out/"shutdown.json").exists() else {"elapsed":beats[-1]["wall"]}
    events=rows("world-events.jsonl")
    rules=read("initial.json")["rules"]
    result=dict(
        heartbeat_lateness_ms=summary([round((r["wall"]-r["tick"])*1000,2) for r in beats]),
        pg_save_ms=summary([r["save_ms"] for r in beats]),
        decisions_issued_during_drain=sum(r["kind"]=="decision" and r["phase"]=="drain" for r in transport),
        checkpoints=[r["tick"] for r in checks if r["agent"]=="agent_1"],agents={})
    accounting=[]
    for agent,provider,eid,dbkey in [("agent_1","shivmurti","Q1","qwen"),("agent_2","indarjeet","L1","llama")]:
        entries=[r for r in actions if r["agent_id"]==agent]
        good=[r for r in entries if r["feedback"]["success"]]
        arrivals=[r for r in events if r["actor"]==eid and r["kind"]=="move"]
        tx=[r for r in transport if r["provider"]==provider]
        stats=[r for r in statuses if r["agent"]==agent]
        offline=[r for r in stats if r["status"]=="Offline"]
        ms=rows(provider+"-ollama.jsonl")
        cps=[r for r in checks if r["agent"]==agent]
        seq=[(r["action"],r["item"],str(r["target"])) for r in entries]
        streaks=[(len(list(group)),key) for key,group in groupby(seq)]
        goals=[(k,len(list(g))) for k,g in groupby(r["after"]["goal"] for r in entries)]
        food=("Apple","Berry","Grain")
        for r in good:
            item=r["item"]
            kind=r["action"]
            before,after=r["before"],r["after"]
            diff=after["inventory"].get(item,0)-before["inventory"].get(item,0)
            if kind=="eat" and (diff!=-1 or abs(after["hunger"]-max(0,before["hunger"]-rules[item.lower()]))>1e-7):
                accounting.append((agent,r["request_id"],"food"))
            if kind in ("collect","drink"):
                stock_delta=r["stock_before"]-r["feedback"]["stock"]
                if stock_delta!=(diff if kind=="collect" else 1) or stock_delta<1:
                    accounting.append((agent,r["request_id"],"stock"))
            if kind=="drink" and (after["drunk"]!=before["drunk"]+1 or abs(after["thirst"]-max(0,before["thirst"]-rules["water"]))>1e-7):
                accounting.append((agent,r["request_id"],"water"))
        durations=[((stats[i+1]["wall"] if i+1<len(stats) else shutdown["elapsed"])-r["wall"])
                   for i,r in enumerate(stats) if r["status"]=="Offline"]
        decisions=[r for r in tx if r["kind"]=="decision"]
        keys={r["request_id"] for r in entries}
        rests=[r for r in good if r["action"]=="rest"]
        waits=[r for r in good if r["action"]=="wait"]
        critical=[r for r in entries if max(r["before"]["hunger"],r["before"]["thirst"])>=rules["severe"]]
        xy=[tuple(r["before"]["position"]) for r in entries]+[tuple(cps[-1]["position"])]
        result["agents"][agent]=dict(provider=provider,initial=cps[0],last_scheduled_checkpoint=cps[-1],
            accepted=len(good),rejected=len(entries)-len(good),
            rejection_reasons=dict(Counter(r["feedback"]["reason"] for r in entries if not r["feedback"]["success"])),
            success_by_action=dict(Counter(r["action"] for r in good)),
            collected=dict(Counter(r["item"] for r in good if r["action"]=="collect")),
            eaten=dict(Counter(r["item"] for r in good if r["action"]=="eat")),
            collected_food_with_two_held=sum(r["action"]=="collect" and r["item"] in food and
                    sum(r["before"]["inventory"].get(i,0) for i in food)>=2 for r in good),
            rest_commands=dict(Counter(r["target"] for r in rests)),waiting_while_resting=sum(r["before"]["resting"] for r in waits),
            waiting_while_awake=sum(not r["before"]["resting"] for r in waits),
            distinct_observed_positions=len(set(xy)),direction_reversals=sum(
                xy[i]==xy[i-2] and xy[i]!=xy[i-1] for i in range(2,len(xy))),
            route_outcomes=dict(Counter(r["detail"] for r in arrivals)),
            longest_identical_command=max(streaks,default=(0,None),key=lambda x:x[0]),
            goals=dict(Counter(r["after"]["goal"] for r in entries)),longest_goal_streak=max(goals,key=lambda x:x[1],default=None),
            severe_decisions=len(critical),severe_actions=dict(Counter(r["action"] for r in critical)),
            energy_range_at_actions=[min(r["before"]["energy"] for r in entries),max(r["before"]["energy"] for r in entries)] if entries else [],
            requests=len(decisions),completed_decisions=len(entries),missing_decisions=[
                r["request_id"] for r in decisions if r["request_id"] not in keys],
            ollama_chat=summary([r["ms"] for r in ms]),decision_latency_ms=summary([r["inference_ms"] for r in entries]),
            invalid_choice_responses=sum(r.get("valid_choice")==False for r in ms),chat_retries=sum(r["retry"] for r in ms),
            chat_errors=dict(Counter(r["error_type"] for r in ms if "error_type" in r)),
            offline_seconds=round(sum(durations),3),offline_errors=dict(Counter(r["error"] for r in offline)),
            worker_timeouts=sum("timeout" in r["error"].lower() for r in offline),
            memory=audit[dbkey]["memory"],last_worker_status=stats[-1]["status"] if stats else None)
    result["accounting_mismatches"]=accounting
    (out/"analysis.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    return result


if __name__=="__main__":
    analyze(Path(sys.argv[1]))
