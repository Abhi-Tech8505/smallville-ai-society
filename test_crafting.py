import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg

import main
from crafting import Recipe, registry
from interactions import World
from recovery import restore, snapshot
from resources import ResourceManager
from terrain import make_map


def workshop(**kwargs):
    terrain = [["Woodland","Meadow","Rock"],["Meadow","Meadow","Meadow"]]
    return World(ResourceManager(terrain), [(1,0),(1,1)], **kwargs)


def legacy(world):
    data = json.loads(json.dumps(snapshot(world)))
    del data["recipes"]
    return data


class CraftTests(unittest.TestCase):
    def test_recipes_and_costs(self):
        for name,stone,wood in [("Stone Axe",2,2),("Stone Pickaxe",3,2),
                                ("Wooden Spear",1,3),("Campfire Kit",2,3)]:
            with self.subTest(name=name):
                w = workshop()
                e = w.entities["E1"]
                e.inventory.update(Stone=5,Log=4,Apple=1)
                self.assertIsNone(w.craft_reason("E1",name))
                result = w.interact("one","E1","craft",item=name)
                self.assertTrue(result.success)
                self.assertEqual(dict(e.inventory),{"Stone":5-stone,"Log":4-wood,"Apple":1,name:1})
                self.assertEqual(result.events[0].action,"craft")
                self.assertEqual(result.changes["inventory"]["E1"][name],1)
                self.assertEqual(w.observe("E1")["inventory"][name],1)

    def test_atomic_rejections_and_duplicate(self):
        w = workshop()
        e = w.entities["E1"]
        e.inventory.update(Stone=8,Log=1)
        before = dict(e.inventory)
        for name,amount in [("Stone Axe",1),("Unknown",1),([],1),("Stone Axe",True),
                            ("Stone Axe",2),("Stone Axe",-1)]:
            r = w.interact("id","E1","craft",item=name,amount=amount)
            self.assertFalse(r.success)
            self.assertEqual(r.changes,{})
            self.assertEqual(dict(e.inventory),before)
        e.inventory["Log"] = 6
        self.assertTrue(w.interact("id","E1","craft","Stone Axe").success)
        self.assertEqual(w.interact("id","E1","craft","Stone Axe").reason,"Duplicate request")
        self.assertEqual(dict(e.inventory),{"Stone":6,"Log":4,"Stone Axe":1})
        self.assertEqual(sum(v.action=="craft" for v in w.events),1)

    def test_eligibility_matches_preview(self):
        for condition in ("paused","incapacitated","moving","resting"):
            with self.subTest(condition=condition):
                w = workshop()
                e = w.entities["E1"]
                e.inventory.update(Stone=2,Log=2)
                if condition == "paused":
                    w.clock.pause()
                elif condition == "incapacitated":
                    e.health = 0
                elif condition == "moving":
                    self.assertTrue(w.entities["E2"].movement.step((1,0)))
                    w.update(.25)
                    self.assertTrue(e.movement.navigate((0,1)))
                else:
                    w.interact("r","E1","rest")
                reason = w.craft_reason("E1","Stone Axe")
                self.assertTrue(reason)
                result = w.interact("axe","E1","craft",item="Stone Axe")
                self.assertEqual(result.reason,reason)
                self.assertEqual(dict(e.inventory),{"Stone":2,"Log":2})

    def test_tool_yield_stock_and_regeneration(self):
        for name,tile,key in [("Stone Axe",(0,0),"Log"),("Stone Pickaxe",(2,0),"Stone")]:
            with self.subTest(name=name):
                w = workshop()
                e = w.entities["E1"]
                e.inventory[name] = 2
                initial = w.resources.at(tile).quantity
                result = w.interact("tool","E1","collect",tile)
                self.assertTrue(result.success)
                self.assertEqual(e.inventory[key],2)
                self.assertEqual(e.energy,99)
                self.assertEqual(w.resources.at(tile).quantity,initial-2)
                w.interact("exact","E1","collect",tile,amount=1)
                self.assertEqual(e.inventory[key],3)
                self.assertEqual(e.energy,98)
                w.resources.collect(tile,initial-4)
                w.interact("last","E1","collect",tile)
                self.assertEqual(e.inventory[key],4)
                self.assertTrue(w.resources.at(tile).depleted)
                self.assertFalse(w.interact("empty","E1","collect",tile).success)
                w.update(600)
                self.assertEqual(w.resources.at(tile).quantity,int(key=="Log"))

    def test_transfer_and_tool_ownership(self):
        w = workshop()
        a,b = w.entities.values()
        a.inventory.update(Stone=2,Log=2)
        w.interact("c","E1","craft",item="Stone Axe")
        self.assertTrue(w.interact("t","E1","transfer","E2",item="Stone Axe").success)
        self.assertEqual(b.inventory["Stone Axe"],1)
        w.interact("wood","E1","collect",(0,0))
        self.assertEqual(a.inventory["Log"],1)

    def test_custom_recipe_and_tool_recovery(self):
        recipe = Recipe("Test tool",(("Stone",1),),"Log",3)
        w = workshop(recipes=[recipe])
        w.interact("a","E1","collect",(2,0))
        w.interact("b","E1","craft",item="Test tool")
        loaded = restore(json.loads(json.dumps(snapshot(w))),w.events)
        self.assertEqual(loaded.recipes,w.recipes)
        loaded.interact("c","E1","collect",(0,0))
        self.assertEqual(loaded.entities["E1"].inventory["Log"],3)
        with self.assertRaises(ValueError):
            registry([recipe,recipe])
        for costs in [(),(("Log",0),),(("Stone",True),),(("Log",1),("Log",2))]:
            with self.assertRaises(ValueError):
                Recipe("Bad",costs)

    def test_phase22_inventory(self):
        w = workshop()
        w.entities["E1"].inventory.update(Log=2,Stone=2,Berry=1)
        old = legacy(w)
        loaded = restore(old,w.events)
        self.assertTrue(loaded.interact("c","E1","craft",item="Stone Axe").success)
        self.assertEqual(loaded.entities["E1"].inventory["Berry"],1)
        self.assertEqual(loaded.entities["E1"].inventory["Stone Axe"],1)

    def test_window_input_and_click_isolation(self):
        w = World.demo(ResourceManager(make_map()))
        w.entities["E1"].inventory.update(Log=5,Stone=3)
        def key(k):
            return pg.event.Event(pg.KEYDOWN,key=k)
        def click(pos):
            return pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=pos)
        frames = [[key(pg.K_k),key(pg.K_RIGHTBRACKET),key(pg.K_RETURN)],
                  [click((520,441)),click((620,568))],
                  [key(pg.K_k),click((1110,660)),key(pg.K_LEFTBRACKET)],
                  [pg.event.Event(pg.QUIT)]]
        with patch.object(main,"World",return_value=w),patch.object(pg.event,"get",side_effect=frames):
            main.main()
        self.assertEqual([e.action for e in w.events],["spawn","craft","rejected"])
        self.assertEqual(w.entities["E1"].inventory["Stone Pickaxe"],1)
        self.assertEqual(w.entities["E1"].inventory["Log"],3)

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
    def test_postgres_legacy_craft_and_duplicate(self):
        from database import Store
        from psycopg.types.json import Jsonb
        run = "craft-"+uuid4().hex
        with Store(run,test=True) as store:
            store.world.entities["E1"].inventory.update(Log=4,Stone=4)
            store.db.execute("UPDATE world_state SET state=%s WHERE run_id=%s",
                             (Jsonb(legacy(store.world)),run))
        with Store(run,test=True) as store:
            self.assertTrue(store.world.interact("axe","E1","craft",item="Stone Axe").success)
            store.save(True)
        with Store(run,test=True) as store:
            self.assertEqual(store.world.interact("axe","E1","craft",item="Stone Axe").reason,
                             "Duplicate request")
            store.save(True)
            self.assertEqual(dict(store.world.entities["E1"].inventory),
                             {"Log":2,"Stone":2,"Stone Axe":1})
            self.assertEqual(store.db.execute(
                "SELECT detail FROM world_events WHERE run_id=%s AND action='craft'",(run,)
            ).fetchall(),[("Crafted Stone Axe",)])
