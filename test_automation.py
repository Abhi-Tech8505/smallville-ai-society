import json
import os
import unittest
from uuid import uuid4
from unittest.mock import patch

from automation import AutoRules, BASIC_AUTO, EXTERNAL_AGENT, MANUAL, FOOD, WATER
from interactions import World
from recovery import restore, snapshot
from resources import ResourceManager
from terrain import make_map
from construction import SHELTER


def field(*rows, spawns=((0,0),), rules=None):
    terrain = {".":"Meadow","~":"River","b":"Berry bush","t":"Fruit tree","#":"Rock"}
    grid = [[terrain[c] for c in row] for row in rows]
    return World(ResourceManager(grid),spawns,auto_rules=rules or AutoRules(radius=0))


def enable(w):
    for key in w.entities:
        w.set_mode(key,BASIC_AUTO)
    return w.entities["E1"]


def reload(w):
    return restore(json.loads(json.dumps(snapshot(w))),w.events)


class AutomationTests(unittest.TestCase):
    def test_handoff_and_reserved_mode(self):
        w = World.demo(ResourceManager(make_map()))
        a = w.entities["E1"]
        self.assertTrue(a.movement.navigate((3,13)))
        w.update(.125)
        before = a.movement.location
        w.set_mode("E1",BASIC_AUTO)
        self.assertEqual(before,a.movement.location)
        self.assertEqual(w.observe("E2")["mode"],MANUAL)
        self.assertFalse(a.movement.step((0,1)))
        self.assertFalse(a.movement.navigate((3,18)))
        self.assertFalse(w.interact("manual","E1","rest").success)
        w.set_mode("E1",EXTERNAL_AGENT)
        w.update(160)
        self.assertEqual(a.position,(3,14))
        self.assertFalse(w.interact("remote","E1","rest",controller=EXTERNAL_AGENT).success)
        self.assertEqual(a.drunk,0)
        w.set_mode("E1",MANUAL)
        self.assertTrue(w.interact("manual","E1","rest").success)
        with self.assertRaises(ValueError):
            w.set_mode("E1","OTHER")

    def test_food_from_bush(self):
        w = field("....b")
        a = enable(w)
        a.hunger = 60
        w.update(1)
        self.assertEqual((a.control.goal,a.control.target,a.movement.destination),(FOOD,(4,0),(3,0)))
        w.update(1)
        self.assertEqual(a.inventory["Berry"],1)
        w.update(4)
        self.assertLess(a.hunger,45)
        self.assertEqual(w.resources.at((4,0)).quantity,1)
        self.assertEqual(a.inventory["Berry"],0)
        self.assertEqual(a.position,(3,0))

    def test_inventory_first(self):
        w = field(".t")
        a = enable(w)
        a.inventory["Apple"] = 1
        a.hunger = 62
        w.update(1)
        self.assertAlmostEqual(a.hunger,42 + 1/60)
        self.assertEqual(a.inventory["Apple"],0)
        self.assertEqual(w.resources.at((1,0)).quantity,5)

    def test_drink_exactly_satisfied_across_restart(self):
        w = field(".~")
        a = enable(w)
        a.thirst = 65 - w.rules.thirst_rate
        w.update(1)
        self.assertEqual(a.thirst,45)
        self.assertNotIn(WATER,a.control.needs)
        restored = reload(w)
        restored.update(1)
        self.assertEqual(restored.entities["E1"].drunk,1)
        self.assertEqual(restored.resources.at((1,0)).quantity,19)

    def test_meal_exactly_satisfied_preserves_food(self):
        w = field(".t")
        a = enable(w)
        a.hunger = 65 - w.rules.hunger_rate
        a.inventory["Apple"] = 2
        w.update(1)
        self.assertEqual(a.hunger,45)
        self.assertNotIn(FOOD,a.control.needs)
        w.update(1)
        self.assertEqual(a.inventory["Apple"],1)
        self.assertEqual(w.resources.at((1,0)).quantity,5)

    def test_drink_and_rest_priority(self):
        w = field(".~")
        a = enable(w)
        a.thirst = a.hunger = 60
        a.inventory["Apple"] = 1
        a.energy = 25
        w.update(1)
        self.assertEqual((a.control.goal,a.drunk),(WATER,1))
        self.assertEqual(w.resources.at((1,0)).quantity,19)
        w.update(1)
        self.assertEqual(a.control.goal,FOOD)
        w.update(1)
        self.assertTrue(a.resting)
        w.update(25)
        self.assertTrue(a.resting)
        self.assertGreater(a.thirst,40)
        w.update(84)
        self.assertEqual(a.energy,79.5)
        self.assertTrue(a.resting)
        w.update(1)
        self.assertFalse(a.resting)
        self.assertGreaterEqual(a.energy,80)

    def test_rest_critical_interrupt_and_resume(self):
        w = field(".~")
        a = enable(w)
        a.energy = 1
        w.update(1)
        a.thirst = 74.945  # Cross 75 on the fourth resting tick.
        w.update(3)
        self.assertTrue(a.resting)
        w.update(1)
        self.assertFalse(a.resting)
        w.update(3)
        self.assertTrue(a.resting)
        self.assertGreater(a.drunk,0)
        self.assertLess(a.thirst,45)

    def test_shelter_and_incapacitation(self):
        w = field("...",rules=AutoRules(radius=2))
        a = w.entities["E1"]
        a.inventory.update(Log=6,Stone=2)
        self.assertTrue(w.interact("s","E1","build",(1,0),item=SHELTER).success)
        enable(w)
        a.energy = 20
        w.update(2)
        self.assertEqual(a.position,(1,0))
        self.assertTrue(a.resting)
        w.update(1)
        self.assertEqual(a.energy,20.9375)
        a.health = 0
        count = len(w._completed)
        w.update(100)
        self.assertEqual(len(w._completed),count)
        self.assertFalse(a.movement.path)

    def test_obstacles_and_reachable_source(self):
        w = field(".#t#","..##","...#","...t")
        a = enable(w)
        a.hunger = 61
        w.update(1)
        self.assertEqual(a.control.target,(3,3))
        w.update(6)
        self.assertLess(a.hunger,45)
        self.assertEqual(w.resources.at((2,0)).quantity,5)
        self.assertEqual(w.resources.at((3,3)).quantity,4)

    def test_empty_water_backoff_and_regeneration(self):
        w = field(".~")
        w.resources.collect((1,0),20)
        a = enable(w)
        a.thirst = 70
        w.update(9)
        self.assertEqual(a.drunk,0)
        self.assertGreater(a.control.retry[WATER],9)
        self.assertFalse(any(ev.action=="rejected" for ev in w.events))
        w.update(9)
        self.assertEqual(a.drunk,1)

    def test_no_route_does_not_starve_other_needs(self):
        w = field(".#~")
        a = enable(w)
        a.hunger = a.thirst = 90
        a.inventory["Apple"] = 3
        w.update(25)
        self.assertEqual(a.drunk,0)
        self.assertLess(a.hunger,45)
        self.assertEqual(a.inventory["Apple"],0)
        self.assertAlmostEqual(a.hunger,30 + 25/60)
        self.assertFalse(any(ev.action=="rejected" for ev in w.events))

    def test_shared_river(self):
        w = field("...","...","~~.",spawns=((0,0),(1,0),(2,0)))
        enable(w)
        for a in w.entities.values():
            a.thirst = 65
        for _ in range(5):
            w.update(1)
            self.assertEqual(len({e.position for e in w.entities.values()}),3)
            self.assertTrue(all(w.resources.is_walkable(e.position) for e in w.entities.values()))
        # At 65 plus natural thirst, one drink leaves each just above 45.
        self.assertEqual([a.drunk for a in w.entities.values()],[2,2,2])
        self.assertEqual(sum(w.resources.at((i,2)).quantity for i in (0,1)),34)

    def test_single_access_tile_shared_after_restart(self):
        for symbol,need in (("~","thirst"),("t","hunger")):
            with self.subTest(need=need):
                w = field(".....",".....","##"+symbol+"##",spawns=((2,1),(1,1),(3,1)))
                enable(w)
                for e in w.entities.values():
                    setattr(e,need,60)
                w.update(1)
                self.assertTrue(w.entities["E2"].control.retry)
                recovered = reload(w)
                for game in (w,recovered):
                    game.update(30)
                    for e in game.entities.values():
                        self.assertLess(getattr(e,need),45)
                        self.assertEqual(e.control.outings,0)
                    self.assertFalse(any(ev.action=="rejected" for ev in game.events))
                self.assertEqual(snapshot(w),snapshot(recovered))
                self.assertEqual(w.events,recovered.events)

    def test_no_forced_move_for_manual_or_trapped_character(self):
        for mode,rows in [(MANUAL,("...","...","#~#")),(BASIC_AUTO,("..#","#~#"))]:
            with self.subTest(mode=mode):
                w = field(*rows,spawns=((1,len(rows)-2),(0,len(rows)-2)))
                w.set_mode("E1",mode)
                w.set_mode("E2",BASIC_AUTO)
                w.entities["E2"].thirst = 70
                w.update(20)
                self.assertEqual(w.entities["E1"].position,(1,len(rows)-2))
                self.assertFalse(any(ev.action in ("move","rejected") for ev in w.events))

    def test_last_berry_competition(self):
        w = field(".b.",spawns=((0,0),(2,0)))
        w.resources.collect((1,0),2)
        enable(w)
        for e in w.entities.values():
            e.hunger = 60
        w.update(2)
        self.assertEqual(w.resources.at((1,0)).quantity,0)
        self.assertEqual([ev.action for ev in w.events][-2:],["collect","eat"])
        self.assertEqual(w.entities["E1"].inventory["Berry"],0)
        self.assertGreater(w.entities["E2"].control.retry[FOOD],2)

    def test_failed_command_backoff(self):
        w = field(".~")
        a = enable(w)
        a.thirst = 61
        # Simulate a request whose ID has already been committed.
        w._completed.add("basic:E1:1")
        w.update(8)
        self.assertEqual(a.drunk,0)
        self.assertEqual(w.resources.at((1,0)).quantity,20)
        self.assertEqual(sum(ev.action=="rejected" for ev in w.events),1)
        w.update(1)
        self.assertEqual(a.drunk,1)

    def test_window_mode_shortcut_and_input_ownership(self):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        import pygame as pg
        import main
        w = World.demo(ResourceManager(make_map()))
        def key(k):
            return pg.event.Event(pg.KEYDOWN,key=k)
        def frames():
            yield [key(pg.K_a), key(pg.K_c), key(pg.K_RIGHT),
                   pg.event.Event(pg.MOUSEBUTTONDOWN,button=3,pos=(112,480))]
            self.assertEqual(w.entities["E1"].control.mode,BASIC_AUTO)
            self.assertFalse(w.entities["E1"].inventory)
            self.assertFalse(w.entities["E1"].movement.path)
            yield [key(pg.K_2),key(pg.K_a),key(pg.K_1),key(pg.K_a),key(pg.K_c)]
            self.assertEqual(w.entities["E1"].inventory["Berry"],1)
            self.assertEqual([e.control.mode for e in w.entities.values()],[MANUAL,BASIC_AUTO,MANUAL])
            yield [pg.event.Event(pg.QUIT)]
        with patch.object(main,"World",return_value=w), patch.object(pg.event,"get",side_effect=frames()):
            main.main(display_path=None)

    def test_cooldown_and_exploration(self):
        w = field(".....",rules=AutoRules(radius=2,explore_interval=12))
        a = enable(w)
        w.update(2)
        self.assertIn(a.position,((1,0),(2,0)))
        w.update(10)
        self.assertEqual(a.control.outings,1)
        w.update(1)
        self.assertEqual(a.control.outings,2)
        with self.assertRaises(ValueError):
            AutoRules(recovered=20)

    def test_pause_recovery_and_legacy(self):
        w = field(".....~")
        a = enable(w)
        a.thirst = 63
        w.update(1.3)
        self.assertGreater(a.movement.progress,0)
        w.clock.pause()
        before = snapshot(w)
        w.update(120)
        self.assertEqual(snapshot(w),before)
        other = reload(w)
        for game in (w,other):
            game.clock.run()
            game.update(6)
        self.assertEqual(snapshot(w),snapshot(other))
        self.assertEqual(a.drunk,1)
        old = snapshot(w)
        del old["auto_rules"],old["entities"][0]["control"]
        self.assertEqual(restore(old,w.events).entities["E1"].control.mode,MANUAL)

    def test_frame_partition_and_restart(self):
        w = World.demo(ResourceManager(make_map()))
        enable(w)
        for entity in w.entities.values():
            entity.thirst = 58
            entity.hunger = 55
        slow = reload(w)
        fast = reload(w)
        w.update(440)
        self.assertTrue(all(e.drunk for e in w.entities.values()))
        self.assertTrue(any(e.action=="eat" for e in w.events))
        for fps,other in ((30,slow),(120,fast)):
            for _ in range(440*fps):
                other.update(1/fps)
            self.assertEqual(w.events,other.events)
            self.assertEqual(w._completed,other._completed)
            for a,b in zip(w.entities.values(),other.entities.values()):
                self.assertEqual((a.vitals(),a.control,a.position,a.inventory),
                                 (b.vitals(),b.control,b.position,b.inventory))

    @unittest.skipUnless(os.getenv("SMALLVILLE_DB_TESTS")=="1","PostgreSQL integration")
    def test_postgres_headless_recovery(self):
        from database import Store
        from headless import serve
        name = "auto-"+uuid4().hex
        serve(name,test=True,seconds=0,auto=["E1","E2","E3"])
        with Store(name,test=True,configured=True) as s:
            w = s.world
            self.assertTrue(all(e.control.mode==BASIC_AUTO for e in w.entities.values()))
            w.entities["E1"].thirst = 57.87
            w.update(140.1)
            self.assertEqual(w.entities["E1"].control.goal,WATER)
            s.save(True)
            expected = snapshot(w)
            control = reload(w)
            control.update(400)
            final = snapshot(control)
        with Store(name,test=True,configured=True) as s:
            self.assertEqual(expected,snapshot(s.world))
            s.world.update(400)
            self.assertEqual(final,snapshot(s.world))
            s.save(True)
            self.assertEqual(s.db.execute("SELECT count(*) FROM world_events WHERE run_id=%s",
                                           (name,)).fetchone()[0],s.world._number)
