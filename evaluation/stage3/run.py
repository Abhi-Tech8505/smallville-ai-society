"""Bounded, real-time Phase 4.2 evaluation. Creates only uniquely named local databases."""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import monotonic, perf_counter, sleep, time
import json
import os
import statistics
import subprocess
import sys
import argparse
import psycopg
from unittest.mock import patch
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / ".pg-test/phase42-duo")]
import run_stage2 as setup
from dotenv import load_dotenv
import controllers
import database
from evaluation.stage3.audit import audit as independent_audit
from evaluation.stage3.timing import TimedConnection, OPTIONS
from runtime import Runtime
from recovery import snapshot, restore
from terrain import SEED

actions = []
pipes = []
phase = "active"
cap = 120


def write(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2), encoding="utf8")


def append(name, obj):
    with (OUT / name).open("a", encoding="utf8") as stream:
        print(json.dumps(obj), file=stream)


def capture(e):
    return dict(position=list(e.position), inventory=dict(e.inventory), **e.vitals(),
                drunk=e.drunk, incapacitated=e.incapacitated, goal=e.control.goal)


def action(w,a,obs,cmd,age):
    if phase != "active" or w.clock.tick >= cap:
        raise RuntimeError("World execution past decision boundary")
    e = w.entities[a.entity]
    target = cmd.get("target")
    src = w.resources.at(tuple(target)) if isinstance(target,list) else None
    row = dict(tick=w.clock.tick, agent_id=a.id, request_id=obs["request_id"], action=cmd["action"],
               command=cmd, item=cmd.get("item"), target=target, before=capture(e),
               stock_before=src.quantity if src else None, inference_ms=a.inference_ms)
    row["feedback"] = original_execute(w,a,obs,cmd,age)
    row["after"] = capture(e)
    append("actions.jsonl", row)
    actions.append(row)
    return row["feedback"]


original_execute = controllers.execute
original_popen = subprocess.Popen


def worker_popen(args, **kwargs):
    path = Path(kwargs["cwd"])
    if args[-1] != "world_worker.py" or path not in controllers.PROVIDERS.values():
        raise ValueError("Unexpected evaluation subprocess")
    args = [*args[:-1], str(HERE/"worker_metrics.py"), str(OUT/(path.name+"-ollama.jsonl"))]
    return original_popen(args, **kwargs)


class LoggedPipe(controllers.Pipe):
    def __init__(self, provider):
        super().__init__(provider)
        pipes.append(self)
        send = self.outgoing.put
        def record(packet):
            if packet is not None:
                kind = "feedback" if "feedback" in packet else "decision"
                if phase == "drain" and kind == "decision":
                    raise RuntimeError("Decision dispatched during drain")
                append("transport.jsonl", dict(time=time(), phase=phase, provider=provider,
                       kind=kind, request_id=packet.get("observe",{}).get("request_id"),
                       feedback=packet.get("feedback")))
            send(packet)
        from types import SimpleNamespace
        self.outgoing = SimpleNamespace(put=record, get=self.outgoing.get)


def checkpoint(w):
    rows = []
    for a in w.agents.values():
        e = w.entities[a.entity]
        entries = [r for r in actions if r["agent_id"]==a.id]
        success = [r for r in entries if r["feedback"]["success"]]
        times = [r["inference_ms"] for r in entries]
        rows.append(dict(tick=w.clock.tick,agent=a.id,**capture(e),decision=a.decision,
            feedback=a.feedback, worker=a.status, error=a.error, acknowledged_memory_count=a.memory_count,
            accessible_water=[dict(tile=list(r.position),stock=r.quantity) for r in w.accessible_resources(e.id,"drink")],
            accepted=len(success), rejected=len(entries)-len(success),
            counts=dict(Counter(r["action"] for r in success)),
            collections=dict(Counter(r["item"] for r in success if r["action"]=="collect")),
            arrived=a.successes-sum(r["action"]!="move" for r in success),
            mean_ms=statistics.mean(times) if times else None))
    for row in rows:
        append("checkpoints.jsonl",row)
    print("checkpoint",w.clock.tick,[(r["agent"],r["health"],r["accepted"],r["worker"]) for r in rows],flush=True)


def evaluate():
    global phase
    load_dotenv(ROOT/".pg-test/.env",override=True,interpolate=False)
    with setup.admin_connect() as conn:
        directory = Path(conn.execute("show data_directory").fetchone()[0])
        if directory != Path(os.environ["LOCALAPPDATA"])/"SmallvilleWorld/pg17" or conn.info.port != 55437:
            raise RuntimeError("Unexpected PostgreSQL cluster")
    git = {k:subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip() for k,args in
           [("head",["rev-parse","HEAD"]),("status",["status","--short","--branch"])]}
    write("manifest.json",dict(run=RUN,seed=SEED,git=git,cap=cap,speed=1,dbs=[setup.WORLD_DB,setup.LLAMA_DB,setup.QWEN_DB]))
    print(OUT,flush=True)
    setup.ensure_cluster_objects()
    os.environ['SMALLVILLE_QWEN_TRACE_DIR'] = str(OUT / 'qwen-diagnostics')
    def connect(name):
        if name != setup.WORLD_DB:
            raise ValueError("Refusing unexpected world database")
        return TimedConnection.connect(dbname=name,host=setup.HOST,port=os.environ["PGPORT"],
            user=os.environ["PGUSER"],password=os.environ["PGPASSWORD"],autocommit=True,connect_timeout=5,
            options=OPTIONS)
    store=database.Store(RUN,True,configured=True,population="duo")
    store.database=setup.WORLD_DB
    with patch.object(database,"connect",connect),store:
        w=store.world
        assert w.clock.tick==0
        w.clock.speed=1
        w.clock.settings["time"]["simulation_speed"]=1
        write("initial.json",snapshot(w))
        store.save(recover=True)
        last={}
        runtime=Runtime(store,heartbeat_limit=cap,drain_window=30)
        save=store.save
        def measured_save(*args, **kwargs):
            began=perf_counter()
            save(*args, **kwargs)
            if kwargs.get("heartbeat"):
                append("heartbeats.jsonl",dict(tick=w.clock.tick,wall=monotonic()-start,
                       save_ms=store.write_ms, transaction_ms=round(store.db.transaction_ms,3),
                       commit_ack_ms=round(store.db.commit_ms,3),dispatch_lag_ms=runtime.deadline_lag_ms,
                       heartbeat_ms=round((perf_counter()-began)*1000,3),db_recoveries=store.recoveries))
                if w.clock.tick%300==0 or w.clock.tick==cap:
                    checkpoint(w)
        with patch.object(store,"save",measured_save),patch.object(controllers,"execute",action),patch.object(controllers,"Pipe",LoggedPipe),patch.object(subprocess,"Popen",worker_popen):
            try:
                checkpoint(w)
                start=monotonic()
                with runtime:
                    while not runtime.stop.is_set():
                        with runtime.frame():
                            for a in w.agents.values():
                                status=(a.status,a.error)
                                if last.get(a.id)!=status:
                                    append("status.jsonl",dict(wall=monotonic()-start,tick=w.clock.tick,
                                           agent=a.id,status=a.status,error=a.error))
                                    last[a.id]=status
                        runtime.stop.wait(.04)
                    phase="drain"
                    elapsed=monotonic()-start
                    at_cap=set(w._completed)
                    count=len(actions)
                    pending=[a.id for a in w.agents.values() if a.outbox]
                assert w.clock.tick==cap and set(w._completed)==at_cap and len(actions)==count
                final=json.loads(json.dumps(snapshot(w)))
                write("final.json",final)
            except BaseException as exc:
                # An interrupted commit can be ambiguous. Never advance or flush
                # the live in-memory world just to clear feedback on this path.
                write("interrupted-boundary.json",dict(error=type(exc).__name__,
                      in_memory_tick=w.clock.tick,last_confirmed_log=store.last_log,
                      last_confirmed_commit=store.commit,pending_events=len(store.pending),
                      outboxes={a.id:a.outbox.get("observe",{}).get("request_id")
                                for a in w.agents.values() if a.outbox}))
                raise
        exits=[p.process.poll() if p.process else None for p in pipes]
        write("shutdown.json",dict(tick=w.clock.tick,elapsed=elapsed,total_wall=monotonic()-start,
                pending_before=pending,pending_after=[a.id for a in w.agents.values() if a.outbox],
                actions_before=count,actions_after=len(actions),exit_codes=exits,db_errors=store.errors,
                recoveries=store.recoveries))
    audit=setup.audit_databases(w,actions)
    with setup.admin_connect(setup.WORLD_DB) as db:
        state=db.execute("select state from world_state where run_id=%s",(RUN,)).fetchone()[0]
        ticks=[r[0] for r in db.execute("select tick from world_logs where run_id=%s order by log_id",(RUN,))]
        rebuilt=json.loads(json.dumps(snapshot(restore(state,w.events))))
        audit["restored_fields_differ"]=[k for k,v in final.items() if rebuilt[k]!=v and
            not (k=="completed" and set(v)==set(rebuilt[k]))]
        audit["exact_heartbeat_sequence"]=ticks==list(range(1,cap+1))
        audit["completed_match"]=set(state["completed"])=={r["request_id"] for r in actions if r["feedback"]["success"]}
        audit["unique_requests"]=len(actions)==len({r["request_id"] for r in actions})
    write("audit.json",audit)
    verified=independent_audit(OUT)
    if (not verified["heartbeat_ids_and_ticks_exact"] or not verified["unique_requests"]
            or not verified["completed_world_ids_exact"] or verified["restored_differences"]
            or verified["restored_outboxes"] or verified["forbidden_connect_granted"]
            or len(exits)!=2 or any(code!=0 for code in exits)):
        raise RuntimeError("World, isolation or shutdown audit failed; see evidence")
    for provider, owner in (("qwen","agent_1"),("llama","agent_2")):
        result=verified[provider]
        if (not result["receipts"] or result["foreign_receipts"] or result["extra"]
                or result["missing"] or result["duplicate_ids"] or set(result["memory"])!={owner}):
            raise RuntimeError(f"{provider} private receipt or memory audit failed")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ticks",type=int,choices=(120,600,3600,86400),default=120)
    parser.add_argument("--approve-simulated-day",action="store_true",
                        help="Explicitly authorize the isolated 86,400-tick run")
    args=parser.parse_args()
    if args.ticks==86400 and not args.approve_simulated_day:
        parser.error("86,400 ticks require --approve-simulated-day")
    cap=args.ticks
    TAG = uuid4().hex[:12]
    OUT = ROOT / ".pg-test" / ("phase42-stage3-" + TAG)
    OUT.mkdir()
    RUN = "phase42-s3-" + TAG
    setup.RUN_ID = RUN
    setup.WORLD_DB, setup.LLAMA_DB, setup.QWEN_DB, setup.LLAMA_ROLE, setup.QWEN_ROLE = (
        "p42s3_" + kind + "_" + TAG for kind in ("world","llama","qwen","l","q"))
    try:
        evaluate()
    except BaseException as exc:
        write("interruption.json",dict(type=type(exc).__name__,phase=phase,time=time()))
        raise
