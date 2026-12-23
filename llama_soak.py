"""Accelerated real-agent benchmark. Fresh test run only, no synthetic heartbeats."""
from collections import Counter, deque
from time import monotonic, sleep
from uuid import uuid4
import json
import os

from controllers import Controller
from database import Store
from recovery import snapshot


def advance_turn(world, controller, seconds):
    """Advance normally during inference, then consume every remaining tick."""
    start = previous = monotonic()
    controller.next = 0
    while True:
        now = monotonic()
        world.update(now-previous)
        previous = now
        controller.pump(world,now)
        if not controller.pending:
            break
        sleep(.012)
    if controller.agent.error:
        raise RuntimeError(controller.agent.error)
    elapsed = previous-start
    if elapsed>seconds:
        raise RuntimeError("Turn exceeded benchmark interval")
    world.update(seconds-elapsed)


def run():
    if not os.environ.get("DB_NAME","").startswith("p31_"):
        raise ValueError("Use a fresh p31_ private benchmark database")
    name = "llama31-"+uuid4().hex
    print(name,flush=True)
    start = monotonic()
    counts = Counter()
    recent = deque(maxlen=12)
    last = None
    inference = 0
    totals = Counter()
    death = None
    for limit in (900,3600,21600,86400):
        with Store(name,test=True,configured=True,population="llama") as store:
            w = store.world
            if last:
                assert json.loads(json.dumps(snapshot(w)))==last
                print("Recovered",w.clock.tick)
            a, = w.agents.values()
            e = w.entities[a.entity]
            c = Controller(a)
            try:
                while w.clock.tick < limit:
                    if e.incapacitated:
                        w.update(limit-w.clock.tick)
                        break
                    # Sparse decisions during calm periods. Never skip a survival tick.
                    pressure = max(e.hunger,e.thirst,w.rules.maximum-e.energy)
                    interval = 450 if pressure<w.rules.points(55) else 90
                    advance_turn(w,c,min(interval,limit-w.clock.tick))
                    inference += a.inference_ms
                    counts[a.decision.split()[0] if a.feedback["success"] else "failed"] += 1
                    totals[a.feedback["reason"]] += 1
                    recent.append([w.clock.tick,e.position,e.control.goal,a.decision,a.feedback["reason"],
                                   *[round(v,2) for v in (e.hunger,e.thirst,e.energy,e.health)]])
                    print(*recent[-1],flush=True)
                    if e.incapacitated:
                        death = next(v.tick for v in reversed(w.events) if v.text=="Incapacitated")
                        print("Incapacitated",death,"last turns",list(recent))
                    if w.clock.tick%3600==0:
                        store.save(recover=True)
                assert w.clock.tick==limit
                store.save(recover=True)
                last = json.loads(json.dumps(snapshot(w)))
                print("CHECK",limit,e.vitals(),dict(counts),a.successes,a.failures,
                      "memory",a.memory_count,"inference_ms",round(inference),
                      "wall",round(monotonic()-start,2),"death",death,dict(totals),flush=True)
            finally:
                c.close()
    with Store(name,test=True) as restored:
        assert json.loads(json.dumps(snapshot(restored.world)))==last
        print("Verified final recovery",name,round(monotonic()-start,2))


if __name__=="__main__":
    run()
