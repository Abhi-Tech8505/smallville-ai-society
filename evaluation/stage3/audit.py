"""Read-only independent audit. Rebuild from PostgreSQL rows and compare with local evidence."""
import json
from collections import Counter
from pathlib import Path
import os
import re
import sys
from dotenv import load_dotenv
import psycopg

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from interactions import Event
from recovery import restore, snapshot


def audit(out):
    manifest = json.loads((out/"manifest.json").read_text())
    tag = manifest["run"].removeprefix("phase42-s3-")
    if not re.fullmatch("[0-9a-f]{12}",tag):
        raise ValueError("Expected unique Stage 3 identifier")
    load_dotenv(ROOT/".pg-test/.env",override=True,interpolate=False)
    def connect(db):
        if db != "postgres" and db not in [f"p42s3_{n}_{tag}" for n in ("world","qwen","llama")]:
            raise ValueError("Unexpected evaluation database")
        return psycopg.connect(dbname=db,host="127.0.0.1",port=55437,
                               options="-c default_transaction_read_only=on",connect_timeout=5)
    run=manifest["run"]
    actions=[json.loads(row) for row in (out/"actions.jsonl").read_text().splitlines()]
    expected={who:Counter(r["request_id"] for r in actions if r["agent_id"]==who)
              for who in ("agent_1","agent_2")}
    result={}
    with connect(f"p42s3_world_{tag}") as db:
        state=db.execute("select state from world_state where run_id=%s",(run,)).fetchone()[0]
        logs=db.execute("select log_id,tick from world_logs where run_id=%s order by log_id",(run,)).fetchall()
        events=db.execute("""select event_id,action,actor,detail,tick,day,to_char(world_time,'HH24:MI')
                           from world_events where run_id=%s order by event_id""",(run,)).fetchall()
        result["events"]=len(events)
        result["event_ids_contiguous"]=all(r[0]==i for i,r in enumerate(events,1))
        result["event_counts"]=dict(Counter(r[1] for r in events))
        (out/"world-events.jsonl").write_text("".join(json.dumps(dict(zip(
            ("id","kind","actor","detail","tick","day","clock"),r)))+"\n" for r in events),encoding="utf8")
    expected_logs=[(i,i) for i in range(1,manifest["cap"]+1)]
    result["heartbeat_count"]=len(logs)
    result["heartbeat_ids_and_ticks_exact"]=logs==expected_logs
    result["tick"]=state["tick"]
    result["restored_outboxes"]=[a["id"] for a in state["agents"] if a["outbox"]]
    restored=json.loads(json.dumps(snapshot(restore(state,[Event(*r) for r in events[-80:]]))))
    final=json.loads((out/"final.json").read_text()) if (out/"final.json").exists() else None
    # PostgreSQL jsonb reorders dictionary keys, including timer entries reconstructed in restore().
    result["restored_differences"]=[k for k,v in final.items() if v!=restored.get(k)] if final else None
    result["completed_world_ids_exact"]=Counter(state["completed"])==Counter(
        r["request_id"] for r in actions if r["feedback"]["success"])
    result["unique_requests"]=len(actions)==len({r["request_id"] for r in actions})
    for kind,agent,table,col in [("qwen","agent_1","completed_turns","turn_id"),
                                  ("llama","agent_2","world_receipts","request_id")]:
        with connect(f"p42s3_{kind}_{tag}") as db:
            rows=db.execute(f"select {col}::text, agent_id from {table}").fetchall()
            actual=Counter(r[0].replace("-","") for r in rows)
            memory=db.execute("select agent_id,count(*) from memories group by agent_id").fetchall()
            result[kind]=dict(receipts=len(rows),memory=dict(memory),
                foreign_receipts=sum(owner!=agent for _,owner in rows),
                extra=list((actual-expected[agent]).elements()),missing=list((expected[agent]-actual).elements()),
                duplicate_ids=[key for key,num in actual.items() if num>1])
    with connect("postgres") as db:
        result["forbidden_connect_granted"]=[
            [role,other] for role,other in [("l","qwen"),("l","world"),("q","llama"),("q","world")]
            if db.execute("select has_database_privilege(%s,%s,'connect')",
                          (f"p42s3_{role}_{tag}",f"p42s3_{other}_{tag}")).fetchone()[0]]
    (out/"independent-audit.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    return result


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
