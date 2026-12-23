"""Accelerated 86,400-second recovery test, isolated from wall-time logging."""
from time import perf_counter
from uuid import uuid4
import json
import argparse
from automation import BASIC_AUTO

from database import Store
from environment import Calendar, config
from interactions import World
from resources import ResourceManager
from recovery import snapshot
from terrain import make_map


def canonical(world):
    return json.dumps(snapshot(world), sort_keys=True)


def exercise(world, auto=False):
    if auto:
        for key in world.entities:
            world.set_mode(key,BASIC_AUTO)
        return
    assert world.interact("seed","E3","forage",(10,10)).success
    assert world.interact("plant","E3","plant",(10,10),item="Grain").success
    assert world.interact("fill","E3","collect",(12,10),amount=2).success
    for i in range(2):
        assert world.interact(f"water{i}","E3","water",(10,10)).success
    world.interact("berry", "E1", "collect", (2,15), amount=3)
    world.interact("apple", "E2", "collect", (5,13))
    world.interact("water", "E3", "drink", (12,10))
    world.entities["E1"].movement.navigate((4,12))


def main(auto=False):
    name = "accelerated-" + uuid4().hex[:10]
    start = perf_counter()
    for half in range(2):
        with Store(name, test=True, configured=True) as store:
            if not half:
                exercise(store.world,auto)
            for _ in range(12):
                store.world.update(3600)
                store.save()
    elapsed = perf_counter()-start
    control = World.demo(ResourceManager(make_map()),cycle=Calendar(config()))
    exercise(control,auto)
    control.update(86400)
    with Store(name, test=True) as store:
        row = store.db.execute("""SELECT count(*),min(event_id),max(event_id)
                                  FROM world_events WHERE run_id=%s""",(name,)).fetchone()
        assert row == (control._number,1,control._number), row
        assert canonical(control) == canonical(store.world)
        assert store.world.clock.tick == 86400
        assert store.world.clock.day == 2 and not store.last_log
        if auto:
            for e in store.world.entities.values():
                assert e.control.mode==BASIC_AUTO and not e.incapacitated and e.drunk
                print(e.id,"health",e.health,"drinks",e.drunk,"goal",e.control.goal)
        else:
            assert store.world.farm.plots[10,10].stage(store.world.farm.rules)=="Mature"
            assert all(e.incapacitated for e in store.world.entities.values())
        print(name, "ticks",store.world.clock.tick,"day",store.world.clock.day,
              "seconds",round(elapsed,3),"events",row,"real heartbeats",store.last_log,
              "recovery matches uninterrupted control")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--auto",action="store_true",help="Run all three characters on basic survival rules")
    main(parser.parse_args().auto)
