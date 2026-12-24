"""Phase 4.1 measurements. Run with fresh private p41_ databases and test Store."""
import json
import os
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

import psycopg
from controllers import Controllers
from database import Store


class Trace(Controllers):
    def __init__(self, store, output):
        super().__init__(store.world)
        self.store = store
        self.output = output
        self.start = monotonic()
        self.last = {}
        self.actions = set()
        self.log = 0
        self.pipes = {}

    def write(self, kind, **data):
        print(json.dumps(dict(kind=kind,elapsed=round(monotonic()-self.start,3),
                              tick=self.world.clock.tick, **data)),file=self.output,flush=True)

    def sample(self):
        for key,a in self.world.agents.items():
            c = self.controllers[key]
            e = self.world.entities[a.entity]
            if c.pipe and self.pipes.get(key) is not c.pipe:
                self.write("start",agent=key)
                self.pipes[key] = c.pipe
            if a.error and self.last.get(key)!=a.error:
                self.write("disconnect",agent=key,error=a.error.split(":")[0])
            self.last[key] = a.error
            if a.outbox and "feedback" in a.outbox:
                rid = a.outbox["observe"]["request_id"]
                if rid not in self.actions:
                    self.actions.add(rid)
                    self.write("action",agent=key,rid=rid,action=a.decision,
                               feedback=a.feedback,position=e.position,inventory=dict(e.inventory),
                               vitals=e.vitals(),drunk=e.drunk,ms=a.inference_ms,
                               memories=a.memory_count,retrieved=len(a.memory_ids))
        if self.store.last_log != self.log:
            self.log = self.store.last_log
            self.write("heartbeat",number=self.log,db_ms=self.store.write_ms,
                       vitals={k:e.vitals() for k,e in self.world.entities.items()})

    def pump(self):
        super().pump()
        self.sample()


def graphical(store, trace, seconds):
    import main
    from runtime import Runtime
    import pygame
    original = main.Display.present
    frames = 0
    start = None

    def present(display):
        nonlocal frames,start
        original(display)
        now = monotonic()
        if start is None:
            start = now
        frames += 1
        if now-start >= seconds:
            pygame.event.post(pygame.event.Event(pygame.QUIT))

    main.Display.present = present
    try:
        rt = Runtime(store)
        rt.controllers = trace
        with rt:
            main.main(runtime=rt)
        trace.write("end",frames=frames,duration=monotonic()-start,missed=rt.monitor.missed,
                    errors=store.errors,logs=store.last_log)
    finally:
        main.Display.present = original


def advance_to(world, tick):
    clock = world.clock
    world.update((tick-clock.elapsed_seconds)/clock.speed)
    assert clock.tick == tick


def accelerated(store, trace):
    """One real inference per living agent per two simulated minutes."""
    from controllers import Controller
    from collections import Counter
    w = store.world
    limit = w.clock.cycle.day_seconds
    trace.controllers = {k:Controller(a) for k,a in w.agents.items()}
    try:
        while w.clock.tick < limit:
            end = min(w.clock.tick+120,limit)
            active = []
            for c in trace.controllers.values():
                if not w.entities[c.agent.entity].incapacitated:
                    c.next = 0
                    c.pump(w,monotonic())
                    active.append(c)
            # Both workers see the same initial tick. Keep normal wall time
            # timeouts. Finish all navigation before accelerating the clock.
            while any(c.pending and not c.agent.outbox for c in active):
                for c in active:
                    if c.pending and not c.agent.outbox:
                        c.pump(w,monotonic())
                sleep(.015)
            while any(e.movement.path for e in w.entities.values()):
                advance_to(w,w.clock.tick+1)
            for c in active:
                if c.routing:
                    c.pump(w,monotonic())
            trace.sample()
            store.save(recover=True)
            while any(c.pending for c in active):
                for c in active:
                    if c.pending:
                        c.pump(w,monotonic())
                sleep(.015)
            if any(c.agent.error for c in active):
                raise RuntimeError("Worker unavailable during evaluation")
            advance_to(w,end)
            stock = Counter()
            for r in w.resources._resources.values():
                stock[r.item_name] += r.quantity
            trace.write("interval",stock=stock,db_ms=store.write_ms,
                        vitals={k:e.vitals() for k,e in w.entities.items()})
        store.save(recover=True)
        trace.write("end",errors=store.errors)
    finally:
        trace.close()


def check_private():
    qname = psycopg.conninfo.conninfo_to_dict(os.environ["QWEN_DATABASE_URL"])["dbname"]
    lname = os.environ["DB_NAME"]
    if not (qname.startswith("p41_q_") and lname.startswith("p41_l_")):
        raise ValueError("Use separate fresh p41_q_ and p41_l_ test databases")


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--seconds",type=int,default=3600)
    parser.add_argument("--day",action="store_true")
    args = parser.parse_args()
    check_private()
    name = "phase41-"+uuid4().hex
    with args.output.open("x",encoding="utf8") as output, Store(name,True,configured=True,population="duo") as store:
        trace = Trace(store,output)
        trace.write("begin",run=name,speed=store.world.clock.speed,day=store.world.clock.cycle.day_seconds)
        if args.day:
            accelerated(store,trace)
        else:
            graphical(store,trace,args.seconds)
