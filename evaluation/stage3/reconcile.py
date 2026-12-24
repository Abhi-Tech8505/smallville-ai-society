"""Offline reconciliation of the tick-461 world on a new private recovery copy.

Private receipts are read-only. Only a receipt already committed by the correct
worker can acknowledge a terminal outbox. No controller or inference path is used.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[2]
TAG = "e97f11a102b9"
RUN = "phase42-s3-" + TAG
SOURCE = "p42s3_world_" + TAG
HISTORY = ROOT / ".pg-test" / ("phase42-stage3-" + TAG)
TABLES = ("simulation_runs", "world_logs", "world_events", "world_state")


def match_receipts(expected, rows, agent):
    wanted = Counter(expected)
    actual = Counter(str(rid).replace("-", "") for rid, owner in rows)
    if (wanted != actual or any(n != 1 for n in wanted.values())
            or any(owner != agent for rid, owner in rows)):
        raise ValueError(f"Receipt evidence mismatch for {agent}")
    return set(actual)


def acknowledge(state, receipts, counts):
    updated = deepcopy(state)
    for agent in updated["agents"]:
        packet = agent["outbox"]
        if not packet:
            continue
        owner = agent["id"]
        obs, cmd = packet["observe"], packet["command"]
        rid = obs["request_id"]
        if (obs["agent_id"] != owner or cmd["agent_id"] != owner or rid != cmd["request_id"]
                or rid not in receipts[owner] or rid not in state["completed"]
                or packet.get("feedback") != agent["feedback"] or not packet.get("result")
                or packet["result"]["agent_id"] != owner or packet["feedback"].get("target")
                or not packet["feedback"].get("success")):
            raise ValueError("Unverified or nonterminal feedback")
        agent.update(outbox={}, memory_count=counts[owner])
    return updated


def connect(name, readonly=True):
    return psycopg.connect(dbname=name,host="127.0.0.1",port=55437,connect_timeout=5,
        autocommit=True,options="-c statement_timeout=10000 -c default_transaction_read_only="
        + ("on" if readonly else "off"))


def digest(value):
    return sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def main():
    load_dotenv(ROOT/".pg-test/.env",override=True,interpolate=False)
    trace=[json.loads(s) for s in (HISTORY/"actions.jsonl").read_text().splitlines()]
    with connect("postgres") as db:
        if Path(db.execute("show data_directory").fetchone()[0]) != Path(os.environ["LOCALAPPDATA"])/"SmallvilleWorld/pg17":
            raise RuntimeError("Unexpected cluster")
    receipts,counts={},{}
    for who,kind,query in [
            ("agent_1","qwen","select turn_id,agent_id from completed_turns"),
            ("agent_2","llama","select request_id,agent_id from world_receipts")]:
        with connect("p42s3_"+kind+"_"+TAG) as db:
            receipts[who]=match_receipts([r["request_id"] for r in trace if r["agent_id"]==who],
                                         db.execute(query).fetchall(),who)
            counts[who]=db.execute("select count(*) from memories where agent_id=%s",(who,)).fetchone()[0]
    copy_name="p42s3a_recovery_"+uuid4().hex[:12]
    with connect("postgres",False) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(copy_name)))
        admin.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(sql.Identifier(copy_name)))
    with connect(SOURCE) as source, connect(copy_name,False) as dest:
        with source.transaction(), dest.transaction():
            source.execute("set transaction isolation level repeatable read")
            for path in sorted((ROOT/"migrations").glob("*.sql")):
                dest.execute(path.read_text())
            for table in TABLES:
                with source.cursor().copy(f"COPY (SELECT * FROM {table} WHERE run_id=%s) TO STDOUT", (RUN,)) as inp:
                    with dest.cursor().copy(f"COPY {table} FROM STDIN") as out:
                        for block in inp:
                            out.write(block)
        def read(db):
            return db.execute("select state from world_state where run_id=%s",(RUN,)).fetchone()[0]
        initial=read(source)
        assert initial==read(dest) and initial["tick"]==461
        assert Counter(initial["completed"])==Counter(r["request_id"] for r in trace if r["feedback"]["success"])
        pending=[(a["id"],a["outbox"]["command"]["request_id"]) for a in initial["agents"] if a["outbox"]]
        assert pending==[("agent_1","7baed7eb98624e40ac70cefaf2e39762")]
        for agent in initial["agents"]:
            packet=agent["outbox"]
            if packet:
                matches=[r for r in trace if r["agent_id"]==agent["id"] and r["command"]==packet["command"]]
                if len(matches)!=1 or not matches[0]["feedback"]["success"]:
                    raise ValueError("Queued command does not match its authoritative execution trace")
        writes=[]
        for _ in range(2):
            with dest.transaction():
                state=dest.execute("select state from world_state where run_id=%s for update",(RUN,)).fetchone()[0]
                updated=acknowledge(state,receipts,counts)
                writes.append(updated!=state)
                if updated!=state:
                    updated["_commit"]=uuid4().hex
                    dest.execute("update world_state set state=%s,saved_at=clock_timestamp() where run_id=%s",
                                 (Jsonb(updated),RUN))
        final=read(dest)
        assert writes==[True,False] and initial==read(source)
        assert not any(a["outbox"] for a in final["agents"])
        assert initial["completed"]==final["completed"] and final["tick"]==461
        totals={}
        for table,key in [("world_logs","log_id"),("world_events","event_id")]:
            query=f"select * from {table} where run_id=%s order by {key}"
            rows=source.execute(query,(RUN,)).fetchall()
            assert rows==dest.execute(query,(RUN,)).fetchall()
            totals[table]=len(rows)
    result=dict(copy=copy_name,source=SOURCE,tick=461,pending_before=pending,pending_after=[],
                receipts={k:len(v) for k,v in receipts.items()},memory=counts,recovery_writes=writes,
                completed=len(final["completed"]),source_hash_before_and_after=digest(initial),**totals)
    path=ROOT/".pg-test"/(copy_name+".json")
    path.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
