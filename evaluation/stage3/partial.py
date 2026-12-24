"""Export the last committed partial checkpoint without changing the interrupted run."""
import json
from pathlib import Path
import sys
import os
from dotenv import load_dotenv
import psycopg

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from recovery import restore
from interactions import Event

out=Path(sys.argv[1])
load_dotenv(ROOT/".pg-test/.env",override=True,interpolate=False)
meta=json.loads((out/"manifest.json").read_text())
run=meta["run"]
db=meta["dbs"][0]
if db!="p42s3_world_"+run.removeprefix("phase42-s3-"):
    raise ValueError("Unexpected database")
with psycopg.connect(dbname=db,host="127.0.0.1",port=55437,
                     options="-c default_transaction_read_only=on") as conn:
    state=conn.execute("select state from world_state where run_id=%s",(run,)).fetchone()[0]
    events=conn.execute("""select event_id,action,actor,detail,tick,day,to_char(world_time,'HH24:MI')
                        from world_events where run_id=%s order by event_id""",(run,)).fetchall()
    logs=conn.execute("select log_id,tick from world_logs where run_id=%s order by log_id",(run,)).fetchall()
world=restore(state,[Event(*r) for r in events[-80:]])
info={"restored_tick":world.clock.tick,"heartbeats_exact_to_interruption":logs==[(n,n) for n in range(1,world.clock.tick+1)],"agents":{}}
for a in world.agents.values():
    e=world.entities[a.entity]
    info["agents"][a.id]=dict(**e.vitals(),position=e.position,inventory=dict(e.inventory),drunk=e.drunk,
        decision=a.decision,goal=e.control.goal,feedback=a.feedback,incapacitated=e.incapacitated,
        outbox_request=a.outbox.get("observe",{}).get("request_id"),memory_count_last_ack=a.memory_count,
        accessible_water=[dict(position=r.position,stock=r.quantity) for r in world.accessible_resources(e.id,"drink")])
(out/"interrupted-restore.json").write_text(json.dumps(info,indent=2),encoding="utf8")
print(json.dumps(info,indent=2))
