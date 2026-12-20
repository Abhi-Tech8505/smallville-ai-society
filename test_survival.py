import json
import os
import unittest
from uuid import uuid4

from interactions import World
from resources import ResourceManager
from survival import SurvivalRules
from terrain import make_map
from recovery import snapshot, restore


def make_world(**settings):
    return World(ResourceManager(make_map()), rules=SurvivalRules(**settings))


def data(world):
    return json.loads(json.dumps(snapshot(world)))


def legacy(world):
    saved = data(world)
    saved["version"] = 1
    del saved["rules"]
    for e in saved["entities"]:
        del e["survival"]
    return saved


class SurvivalTests(unittest.TestCase):
    def setUp(self):
        self.world = make_world()
        self.a = self.world.entities["E1"]

    def test_progression_and_limits(self):
        self.world.update(8)
        self.assertEqual((self.a.hunger,self.a.thirst,self.a.energy,self.a.health),(21,27,100,100))
        self.assertEqual(self.world.observe("E1")["survival"],self.a.vitals())
        scaled = make_world(maximum=200)
        scaled.update(8)
        self.assertEqual(scaled.entities["E1"].hunger,42)
        scaled.update(900)
        self.assertEqual(scaled.entities["E1"].thirst,200)
        for kwargs in [dict(maximum=0),dict(grace_seconds=-1),dict(rest_rate=float("nan"))]:
            with self.assertRaises(ValueError):
                SurvivalRules(**kwargs)

    def test_fruit_and_inventory(self):
        w = self.world
        for actor,food,expected in [("E1","Berry",10),("E2","Apple",0)]:
            e = w.entities[actor]
            self.assertTrue(w.interact(actor,actor,"collect",nearby=True).success)
            self.assertEqual(e.inventory[food],1)
            result = w.interact(food,actor,"eat",item=food)
            self.assertEqual(result.changes["survival"][actor]["hunger"],expected)
            self.assertEqual(e.inventory[food],0)
            self.assertFalse(w.interact(food,actor,"eat",item=food).success)
        self.a.inventory.update({"Log":1,"Apple":1})
        for item,count in [("Log",1),("Apple",2),("Apple",True),("Berry",1)]:
            self.assertFalse(w.interact("bad","E1","eat",item=item,amount=count).success)
        self.assertEqual(self.a.hunger,10)
        self.assertEqual(self.a.inventory["Apple"],1)

    def test_drink_and_relief_resets_only_its_timer(self):
        w = make_world(initial_hunger=90,initial_thirst=90)
        w.update(5)
        e = w.entities["E3"]
        self.assertTrue(w.interact("drink","E3","drink",nearby=True).success)
        self.assertEqual((e.thirst,e.drunk,e.thirsty_seconds,e.hungry_seconds),(61.25,1,0,5))
        self.assertEqual(w.resources.at((12,10)).quantity,19)
        e.inventory["Apple"] = 1
        w.interact("food","E3","eat",item="Apple")
        self.assertEqual(e.hungry_seconds,0)

    def test_activity_rest_and_stationary_guard(self):
        a,w = self.a,self.world
        w.interact("berry","E1","collect",nearby=True)
        self.assertEqual(a.energy,98)
        a.movement.navigate((4,12))
        self.assertFalse(w.interact("start","E1","rest").success)
        w.update(1)
        self.assertEqual(a.energy,94)
        w.interact("give","E1","transfer","E2",item="Berry")
        self.assertEqual(a.energy,93)
        self.assertTrue(w.interact("start","E1","rest").success)
        self.assertFalse(a.movement.navigate((4,11)))
        self.assertFalse(a.movement.step((0,-1)))
        self.assertFalse(w.interact("take","E1","collect",nearby=True).success)
        w.update(2)
        self.assertEqual((a.energy,a.position),(97,(4,12)))
        w.update(10)
        self.assertEqual(a.energy,100)
        self.assertTrue(a.resting)
        self.assertTrue(w.interact("wake","E1","rest").success)
        self.assertTrue(a.movement.step((0,-1)))

    def test_damage_grace_and_incapacitation(self):
        w = make_world(initial_hunger=90,initial_thirst=90,grace_seconds=2,
                       hunger_damage=20,thirst_damage=30)
        a = w.entities["E1"]
        a.movement.navigate((17,2))
        w.update(2)
        self.assertEqual(a.health,100)
        w.update(1)
        self.assertEqual(a.health,50)
        w.update(1)
        self.assertTrue(a.incapacitated)
        self.assertFalse(a.movement.path)
        self.assertEqual(a.movement.progress,0)
        self.assertFalse(a.movement.step((1,0)))
        self.assertFalse(a.movement.navigate((3,15)))
        for action in ("collect","drink","eat","rest","transfer","message"):
            self.assertEqual(w.interact(action,"E1",action).reason,"Incapacitated")
        w.update(120)
        self.assertEqual(a.health,0)
        for message in ("Hunger critical","Thirst critical","Incapacitated"):
            self.assertEqual(sum(e.actor=="E1" and e.action=="survival" and e.text==message
                                 for e in w.events),1)
        self.assertEqual(sum(e.actor=="E1" and e.action=="rejected" for e in w.events),6)

    def test_pause_and_resume(self):
        w = self.world
        w.interact("take","E1","collect",nearby=True)
        w.interact("rest","E1","rest")
        w.update(.5)
        w.clock.pause()
        before = data(w)
        w.update(1000)
        self.assertFalse(w.interact("wake","E1","rest").success)
        self.assertEqual(before,data(w))
        w.clock.run()
        w.update(.5)
        self.assertEqual(self.a.energy,100)

    def test_independent_of_frame_rate(self):
        def replay(deltas):
            w = make_world(initial_thirst=79,grace_seconds=1)
            w.entities["E1"].movement.navigate((17,2))
            for dt in deltas:
                w.update(dt)
            return [(e.vitals(),e.position) for e in w.entities.values()],list(w.events)
        for fps in (30,60,144):
            self.assertEqual(replay([12]),replay([1/fps]*(fps*12)))

    def test_legacy_snapshot(self):
        w = self.world
        w.interact("collect","E1","collect",nearby=True)
        self.a.movement.step((1,0))
        w.update(.125)
        recovered = restore(legacy(w),w.events)
        a = recovered.entities["E1"]
        self.assertEqual(a.vitals(),make_world().entities["E1"].vitals())
        self.assertEqual(a.inventory,self.a.inventory)
        self.assertEqual(a.movement.location,self.a.movement.location)
        self.assertEqual(data(recovered)["version"],2)

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
    def test_postgres_upgrade_and_recovery(self):
        from database import Store
        from psycopg.types.json import Jsonb
        name = "survival-"+uuid4().hex
        with Store(name,test=True) as store:
            store.db.execute("UPDATE world_state SET state=%s WHERE run_id=%s",
                             (Jsonb(legacy(store.world)),name))
        with Store(name,test=True) as store:
            w = store.world
            self.assertEqual(w.entities["E1"].health,100)
            w.rules = SurvivalRules(grace_seconds=7,rest_rate=.25)
            w.entities["E1"].thirst = 85
            w.interact("b","E1","collect",nearby=True)
            w.interact("r","E1","rest")
            w.update(4.125)
            store.save(True)
            saved = data(w)
        with Store(name,test=True) as store:
            self.assertEqual(saved,data(store.world))
            self.assertFalse(store.world.entities["E1"].movement.step((1,0)))
            w.update(5)
            store.world.update(5)
            self.assertEqual(data(w),data(store.world))
            self.assertEqual(store.world.entities["E1"].health,99.5)
