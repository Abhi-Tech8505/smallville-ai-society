"""Accelerated 86,400-second recovery test, isolated from wall-time logging."""
from time import perf_counter
from uuid import uuid4
import json

from database import Store
from interactions import World
from resources import ResourceManager
from recovery import snapshot
from terrain import make_map


def canonical(world):
    return json.dumps(snapshot(world), sort_keys=True)


def exercise(world):
    world.interact("berry", "E1", "collect", (2,15), amount=3)
    world.interact("apple", "E2", "collect", (5,13))
    world.interact("water", "E3", "drink", (12,10))
    world.entities["E1"].movement.navigate((4,12))


def main():
    name = "accelerated-" + uuid4().hex[:10]
    start = perf_counter()
    for half in range(2):
        with Store(name, test=True) as store:
            if not half:
                exercise(store.world)
            for _ in range(12):
                store.world.update(3600)
                store.save()
    elapsed = perf_counter()-start
    control = World(ResourceManager(make_map()))
    exercise(control)
    control.update(86400)
    with Store(name, test=True) as store:
        row = store.db.execute("""SELECT count(*),min(event_id),max(event_id)
                                  FROM world_events WHERE run_id=%s""",(name,)).fetchone()
        assert row == (control._number,1,control._number), row
        assert canonical(control) == canonical(store.world)
        assert store.world.clock.tick == 86400
        print(name, "ticks",store.world.clock.tick,"day",store.world.clock.day,
              "seconds",round(elapsed,3),"events",row,"real heartbeats",store.last_log,
              "recovery matches uninterrupted control")


if __name__ == "__main__":
    main()
