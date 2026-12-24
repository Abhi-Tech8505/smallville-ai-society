"""Read-only Phase 4.1 verification of JSONL traces and three PostgreSQL stores."""
import json
import os
from collections import Counter
from pathlib import Path

import psycopg


def audit(directory, tag, traces):
    data = [json.loads(line) for name in traces
            for line in (directory/name).read_text().splitlines()]
    run = data[0]["run"]
    assert all(row.get("run",run)==run for row in data)
    actions = [r for r in data if r["kind"]=="action"]
    ids = {a["rid"] for a in actions}
    assert len(ids)==len(actions)
    print(run, "actions", len(actions))
    with psycopg.connect(dbname="smallville_world_test", options="-c default_transaction_read_only=on") as conn:
        state, = conn.execute("SELECT state FROM world_state WHERE run_id=%s",(run,)).fetchone()
        assert len(state["completed"])==len(set(state["completed"]))
        print("tick",state["tick"],"pending",[(a["id"],bool(a["outbox"])) for a in state["agents"]])
        print("world ids",len(state["completed"]), "external successes",
              sum(a["feedback"]["success"] for a in actions))
        assert set(state["completed"])=={a["rid"] for a in actions if a["feedback"]["success"]}
        for e in state["entities"]:
            print(e["id"],e["position"],e["inventory"],e["survival"],e["drunk"],"messages",len(e["inbox"]))
        print("logs",conn.execute("SELECT count(*),count(distinct log_id),max(log_id) FROM world_logs WHERE run_id=%s",(run,)).fetchone())
        print("events",conn.execute("SELECT count(*),count(distinct event_id),max(event_id) FROM world_events WHERE run_id=%s",(run,)).fetchone())
    for num,letter in enumerate("ql",1):
        agent = f"agent_{num}"
        db = f"p41_{letter}_{tag}"
        other = f"p41_{'l' if letter=='q' else 'q'}_{tag}"
        own = [a for a in actions if a["agent"]==agent]
        with psycopg.connect(dbname=db, options="-c default_transaction_read_only=on") as c:
            assert not c.execute("select has_database_privilege(%s,%s,'CONNECT')",(db,other)).fetchone()[0]
            table,key = ("completed_turns","turn_id") if num==1 else ("world_receipts","request_id")
            receipts = c.execute(f"select {key},agent_id from {table}").fetchall()
            found = {str(i).replace("-","") for i,k in receipts if k==agent}
            assert len(found)==len(receipts)
            expected = {a["rid"] for a in own}
            print(db,"receipts",len(found),"missing",expected-found,"extra",len(found-expected))
            if num==1:
                print("joined turns", c.execute("""select count(*) from completed_turns
                    join observations using(turn_id) join decisions d using(turn_id)
                    join action_outcomes using(turn_id)
                    where (d.payload->>'request_id')::uuid=turn_id""").fetchone())
                print("reflections",c.execute("select count(*) from reflection_records").fetchone())
                print("embedding owners",c.execute("select agent_id,model,count(*) from embeddings group by 1,2").fetchall())
                source="memories m left join embeddings e on e.memory_id=m.id"
            else:
                print("last plan stored",c.execute("select length(state->>'plan')>0 from state").fetchone())
                source="memories m"
            print("memory",c.execute(f"select m.agent_id,count(*),count(embedding),min(vector_dims(embedding)),max(vector_dims(embedding)) from {source} group by 1").fetchall())
            assert found==expected
        counts=Counter()
        for a in own:
            if a["feedback"]["success"]:
                op,_,item=a["action"].partition(" ")
                if op in ("eat","collect"):
                    counts[item] += 1 if op=="collect" else -1
            assert counts==Counter(a["inventory"]), (agent,a["tick"],counts,a["inventory"])
        assert counts==Counter(state["entities"][num-1]["inventory"])
        assert own[-1]["position"]==state["entities"][num-1]["position"]
        print("inventory and position verified",agent)
    if tag=="day2":
        assert state["tick"]==86400
        assert [r["tick"] for r in data if r["kind"]=="interval"]==list(range(120,86401,120))
        print("all 720 intervals verified")


if __name__=="__main__":
    lab = Path(os.environ["LAB"])
    audit(lab,"day2",["day2.jsonl","resume.jsonl"])
    audit(lab,"full",["full.jsonl"])
