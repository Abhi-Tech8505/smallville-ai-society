import json
import os
import unittest
from uuid import uuid4
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg
import main
from construction import FIRE, SHELTER, CHEST, BRIDGE, Blueprint
from interactions import World
from navigation import find_path
from recovery import snapshot, restore
from resources import ResourceManager
from terrain import make_map


def site(*rows, spawns=((1,1),), **kwargs):
    kinds = {".":"Meadow","~":"River","#":"Rock","T":"Woodland","b":"Berry bush"}
    grid = [[kinds[k] for k in row] for row in rows]
    w = World(ResourceManager(grid),spawns,**kwargs)
    w.entities["E1"].inventory.update({"Log":20,"Stone":8,"Campfire Kit":2})
    return w


def save(world):
    return json.loads(json.dumps(snapshot(world)))


class ConstructionTests(unittest.TestCase):
    def test_default_and_legacy(self):
        w = World.demo(ResourceManager(make_map()))
        self.assertFalse(w.structures)
        self.assertFalse(w.resources.footprints)
        self.assertFalse(w.resources.is_walkable((12,10)))
        old = save(w)
        del old["blueprints"],old["structures"]
        loaded = restore(old,w.events)
        self.assertEqual(save(w),save(loaded))

    def test_all_costs_and_duplicates(self):
        for name,materials in [(FIRE,{"Campfire Kit":1}),(SHELTER,{"Log":6,"Stone":2}),
                               (CHEST,{"Log":3,"Stone":1}),(BRIDGE,{"Log":5})]:
            with self.subTest(name=name):
                w = site("....","..~." if name==BRIDGE else "....","....")
                e = w.entities["E1"]
                before = e.inventory.copy()
                plan = w.build_preview("E1",name,(2,1))
                self.assertIsNone(plan.reason)
                self.assertEqual(before,e.inventory)
                result = w.interact("id","E1","build",(2,1),item=name)
                self.assertTrue(result.success)
                self.assertEqual(before-e.inventory,materials)
                self.assertEqual(w.interact("id","E1","build",(0,1),item=name).reason,"Duplicate request")
                self.assertFalse(w.interact("other","E1","build",(2,1),item=name).success)
                self.assertEqual(before-e.inventory,materials)
                self.assertEqual(len(w.structures),1)
                self.assertEqual(w.resources.is_walkable((2,1)),name in (SHELTER,BRIDGE))

    def test_invalid_sites_and_materials(self):
        w = site(".b.","T.~",".#.")
        e = w.entities["E1"]
        before = e.inventory.copy()
        for pos in [None, [], (False,1), (1,1), (0,0), (-1,1), (1,0),(0,1),(1,2),(2,1)]:
            self.assertFalse(w.interact("bad","E1","build",pos,item=FIRE).success)
        self.assertFalse(w.interact("bank","E1","build",(2,1),item=BRIDGE).success)
        self.assertEqual(before,e.inventory)
        w = site("...","...","...")
        e = w.entities["E1"]
        e.inventory["Stone"] = 1
        before = e.inventory.copy()
        for name,amount in [(SHELTER,1),(BRIDGE,1),(FIRE,2),(CHEST,False),("House",1)]:
            self.assertFalse(w.interact("bad","E1","build",(1,0),item=name,amount=amount).success)
        self.assertEqual(before,e.inventory)
        self.assertFalse(w.resources.footprints)

    def test_occupants_and_reservations(self):
        w = site("....","....",spawns=((1,1),(2,1)))
        self.assertFalse(w.interact("a","E1","build",(2,1),item=CHEST).success)
        w.entities["E2"].movement.step((0,-1))
        w.update(.25)
        w.entities["E2"].movement.step((-1,0))
        w.update(.125)
        self.assertEqual(w.build_preview("E1",CHEST,(1,0)).reason,"Occupied or reserved")
        self.assertFalse(w.interact("b","E1","build",(1,0),item=CHEST).success)

    def test_eligibility_and_pause(self):
        for state in ("resting","moving","incapacitated","paused"):
            w = site("...","...","...")
            e = w.entities["E1"]
            w.interact("box","E1","build",(1,0),item=CHEST)
            before = e.inventory.copy()
            if state=="resting":
                w.interact("r","E1","rest")
            elif state=="moving":
                e.movement.step((0,1))
            elif state=="incapacitated":
                e.health=0
            else:
                w.clock.pause()
            reason = w.build_preview("E1",FIRE,(0,1)).reason
            self.assertTrue(reason)
            self.assertEqual(w.interact("b","E1","build",(0,1),item=FIRE).reason,reason)
            self.assertFalse(w.interact("d","E1","deposit",(1,0),item="Stone").success)
            self.assertEqual(before,e.inventory)

    def test_bridge_full_span_and_recovery(self):
        w = site("..~~.",spawns=((1,0),))
        m = w.entities["E1"].movement
        self.assertIsNone(find_path(w.resources,(1,0),(4,0)))
        self.assertFalse(m.step((1,0)))
        self.assertTrue(w.interact("b","E1","build",(2,0),item=BRIDGE).success)
        self.assertEqual(find_path(w.resources,(1,0),(4,0)),[(2,0),(3,0),(4,0)])
        self.assertTrue(m.navigate((4,0)))
        w.update(.375)
        loaded = restore(save(w),w.events)
        self.assertEqual(save(loaded),save(w))
        loaded.update(1)
        self.assertEqual(loaded.entities["E1"].position,(4,0))
        self.assertFalse(loaded.interact("overlap","E1","build",(3,0),item=BRIDGE).success)
        self.assertEqual(loaded.resources.at((2,0)).item_name,"Water")

    def test_vertical_bridge_and_blocked_bank(self):
        for bank in ("#", "."):
            w = site(".","~","~",bank,spawns=((0,0),))
            result = w.interact("b","E1","build",(0,1),item=BRIDGE)
            self.assertEqual(result.success,bank==".")
            if result.success:
                self.assertTrue(w.structures[(0,1)].vertical)
                self.assertTrue(w.resources.is_walkable((0,2)))
            else:
                self.assertFalse(w.resources.footprints)

    def test_warmth_and_shelter(self):
        w = site(".....",".....",".....")
        a = w.entities["E1"]
        a.energy = 10
        w.interact("f","E1","build",(0,1),item=FIRE)
        w.interact("s","E1","build",(2,1),item=SHELTER)
        self.assertTrue(w.effects("E1")["warm"])
        w.interact("start","E1","rest")
        w.update(1)
        self.assertEqual(a.energy,10.75)
        w.interact("stop","E1","rest")
        a.movement.step((1,0))
        w.update(.25)
        self.assertTrue(w.observe("E1")["effects"]["sheltered"])
        w.interact("inside","E1","rest")
        w.update(1)
        self.assertEqual(a.energy,11.9375)
        w.clock.pause()
        w.update(60)
        self.assertEqual(a.energy,11.9375)
        w.clock.run()
        w.interact("wake","E1","rest")
        a.movement.step((1,0))
        w.update(.25)
        self.assertEqual(w.effects("E1")["rest_multiplier"],1)
        self.assertEqual(sum(e.action=="structure" for e in w.events),4)

    def test_shared_storage_and_validation(self):
        w = site(".....",".....",".....",spawns=((1,1),(3,1),(4,2)))
        w.interact("build","E1","build",(2,1),item=CHEST)
        chest = w.structures[2,1]
        for item in ("Campfire Kit","Stone"):
            for _ in range(2):
                w.interact(item,"E1","deposit",(2,1),item=item)
            self.assertEqual(chest.inventory[item],1)
            for actor,amount in [("E3",1),("E2",0),("E2",True),("E2",-1),("E2",2)]:
                self.assertFalse(w.interact("x",actor,"withdraw",(2,1),item=item,amount=amount).success)
            self.assertEqual(chest.inventory[item],1)
            self.assertTrue(w.interact("get"+item,"E2","withdraw",(2,1),item=item).success)
            self.assertFalse(w.interact("get"+item,"E2","withdraw",(2,1),item=item).success)
            self.assertEqual(w.entities["E2"].inventory[item],1)
            self.assertEqual(chest.inventory[item],0)

    def test_custom_cost_and_disconnected_restore(self):
        w = site("...",spawns=((0,0),(2,0)),blueprints=[Blueprint(CHEST,(("Log",1),))])
        self.assertTrue(w.interact("b","E1","build",(1,0),item=CHEST).success)
        self.assertEqual(w.entities["E1"].inventory["Log"],19)
        loaded = restore(save(w),w.events)
        self.assertEqual(save(loaded),save(w))

    def test_window_placement_and_storage(self):
        w = World.demo(ResourceManager(make_map()))
        a = w.entities["E1"]
        a.inventory.update(Stone=3,Log=3)
        def key(k):
            return pg.event.Event(pg.KEYDOWN,key=k)
        def click(p):
            return pg.event.Event(pg.MOUSEBUTTONDOWN,pos=p,button=1)
        frames = [[key(pg.K_b),key(pg.K_LEFTBRACKET),click((80,544))],
                  [click((144,544)),key(pg.K_j)], [key(pg.K_l)], [pg.event.Event(pg.QUIT)]]
        with patch.object(main,"World",return_value=w),patch.object(pg.event,"get",side_effect=frames):
            main.main()
        self.assertEqual(w.resources.at((2,15)).quantity,3)
        self.assertEqual([e.action for e in w.events],["spawn","rejected","build","deposit","withdraw"])
        self.assertEqual(a.inventory["Stone"],2)

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
    def test_postgres_recovery(self):
        from database import Store
        name = "build-"+uuid4().hex
        with Store(name,test=True) as store:
            w = store.world
            w.entities["E3"].inventory.update(Log=10,Stone=5)
            self.assertTrue(w.interact("bridge","E3","build",(12,10),item=BRIDGE).success)
            self.assertTrue(w.interact("chest","E3","build",(10,10),item=CHEST).success)
            self.assertTrue(w.interact("d","E3","deposit",(10,10),item="Stone",amount=3).success)
            store.save(True)
            expected = save(w)
        with Store(name,test=True) as store:
            w = store.world
            self.assertEqual(save(w),expected)
            self.assertEqual(w.interact("d","E3","deposit",(10,10),item="Stone").reason,"Duplicate request")
            self.assertEqual(w.structures[10,10].inventory["Stone"],3)
            self.assertTrue(w.entities["E3"].movement.navigate((16,10)))
            self.assertEqual(store.db.execute("SELECT count(*) FROM world_events WHERE run_id=%s AND action IN ('build','deposit')",(name,)).fetchone()[0],3)
