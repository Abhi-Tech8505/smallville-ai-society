import os
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg

import main
from interactions import World
from resources import ResourceManager


def scenario():
    return World(ResourceManager([
        ["Rock", "Fruit tree", "Meadow"],
        ["River", "Berry bush", "River"],
        ["Meadow", "Meadow", "Meadow"],
    ]), spawns=[(1, 1)])


class NearbyTests(unittest.TestCase):
    def test_priority_and_reach(self):
        w = scenario()
        self.assertEqual([r.position for r in w.accessible_resources("E1")],
                         [(1,1), (1,0), (0,1), (2,1)])
        self.assertEqual(w.resource_target("E1","collect"), (1,1))
        self.assertEqual(w.resource_target("E1","collect",(1,0)), (1,0))
        self.assertEqual(w.resource_target("E1","collect",(0,0)), (1,1))
        self.assertEqual(w.resource_target("E1","drink",(1,0)), (0,1))
        self.assertEqual(w.resource_target("E1","drink",(2,1)), (2,1))
        self.assertEqual(len(w.events),1)

    def test_automatic_stock_and_regeneration(self):
        w = scenario()
        w.resources.collect((0,1),20)
        self.assertEqual(w.resource_target("E1","drink"),(2,1))
        w.interact("water","E1","drink",amount=20,nearby=True)
        self.assertFalse(w.accessible_resources("E1","drink"))
        self.assertEqual(w.interact("fail","E1","drink",nearby=True).reason,"Insufficient stock")
        w.update(10)
        self.assertEqual(len(w.accessible_resources("E1","drink")),2)
        self.assertEqual(w.entities["E1"].drunk,20)

    def test_validation_and_duplicates(self):
        w = scenario()
        self.assertTrue(w.interact("once","E1","collect",nearby=True).success)
        self.assertEqual(w.interact("once","E1","collect",nearby=True).reason,"Duplicate request")
        self.assertEqual(w.interact("q","E1","collect",amount=-1,nearby=True).reason,"Invalid quantity")
        self.assertEqual(w.interact("exact","E1","collect",(0,0)).reason,"Out of reach")
        w.clock.pause()
        self.assertFalse(w.accessible_resources("E1"))
        self.assertEqual(w.interact("pause","E1","drink",nearby=True).reason,"Paused")
        w.clock.run()
        w.entities["E1"].movement.step((0,1))
        self.assertEqual(w.interact("move","E1","drink",nearby=True).reason,"Stop moving first")
        self.assertEqual(w.entities["E1"].inventory,{"Berry":1})

    def test_no_source(self):
        w = World(ResourceManager([["Meadow","Meadow"],["Meadow","River"]]),[(0,0)])
        for action,reason in [("drink","No adjacent water"),("collect","No nearby resource")]:
            result = w.interact(action,"E1",action,nearby=True)
            self.assertFalse(result.success)
            self.assertEqual(result.reason,reason)
            self.assertEqual(w.events[-1].text,reason)
        self.assertEqual(w.resources.at((1,1)).quantity,20)

    def test_window_without_hover_and_with_stale_pointer(self):
        def key(code):
            return pg.event.Event(pg.KEYDOWN,key=code)

        frames = [
            [pg.event.Event(pg.WINDOWLEAVE),key(pg.K_c)],
            [key(pg.K_d)],
            [pg.event.Event(pg.MOUSEMOTION,pos=(80,544)),key(pg.K_2),key(pg.K_c)],
            [key(pg.K_3),key(pg.K_d)],
            [pg.event.Event(pg.QUIT)],
        ]
        notices = []
        original = main.Panel.floating_notice

        def capture(panel,screen):
            original(panel,screen)
            notices.append((panel.world,panel.item,panel.notice))

        with patch.object(pg.event,"get",side_effect=frames), patch.object(
                main.Panel,"floating_notice",capture):
            main.main(population="demo")
        w = notices[-1][0]
        self.assertEqual([n[2][2] for n in notices],[True,False,True,True])
        self.assertIn("No adjacent water",notices[1][2][1])
        self.assertEqual([n[1] for n in notices],["Berry","Berry","Apple",None])
        self.assertEqual(w.entities["E1"].inventory["Berry"],1)
        self.assertEqual(w.entities["E2"].inventory["Apple"],1)
        self.assertEqual(w.entities["E3"].drunk,1)
        self.assertEqual(w.resources.at((12,10)).quantity,19)
