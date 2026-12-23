"""Regression coverage for rendered resources extending outside their source tile."""
import os
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg

import main
from interactions import World
from rendering import ResourcePicker, render_map
from resources import ResourceManager
from settings import HEADER, TILE
from terrain import make_map


class TargetingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid = make_map()
        cls.picker = ResourcePicker(cls.grid)
        render_map(cls.grid, False, picker=cls.picker)

    def pick(self, point):
        return self.picker.target(point, main.tile_at(point))

    def test_canopy_and_header(self):
        self.assertEqual(main.tile_at((166,418)), (5,11))
        self.assertEqual(self.pick((166,418)), (5,13))
        self.assertEqual(self.pick((368,232)), (11,7))
        self.assertIsNone(self.pick((12,HEADER-1)))
        self.assertIsNone(self.pick((960,128)))

    def test_river_edge_and_dry_land(self):
        self.assertEqual(main.tile_at((382,392)), (11,10))
        self.assertEqual(self.pick((382,392)), (12,10))
        self.assertEqual(self.pick((368,384)), (11,10))
        self.assertEqual(self.pick((112,544)), (3,15))

    def test_all_logical_resource_centers_remain_selectable(self):
        for j,row in enumerate(self.grid):
            for i,kind in enumerate(row):
                if kind != "Meadow":
                    point = (i*TILE+TILE//2, HEADER+j*TILE+TILE//2)
                    self.assertEqual(self.pick(point), (i,j))

    def test_preview_matches_validation(self):
        world = World.demo(ResourceManager(self.grid))
        tree = self.pick((166,418))
        self.assertIsNone(world.resource_reason("E2","collect",tree))
        self.assertEqual(world.resource_reason("E1","collect",tree),"Out of reach")
        self.assertEqual(world.resource_reason("E2","drink",tree),"Water required")
        world.entities["E2"].movement.step((-1,0))
        self.assertEqual(world.resource_reason("E2","collect",tree),"Stop moving first")
        world.clock.pause()
        self.assertEqual(world.resource_reason("E3","drink",(12,10)),"Paused")
        world.clock.run()
        world.resources.collect((12,10),20)
        self.assertEqual(world.resource_reason("E3","drink",(12,10)),"Insufficient stock")
        self.assertEqual(world._number,1)

    def test_window_resource_inputs(self):
        def key(code):
            return pg.event.Event(pg.KEYDOWN,key=code)

        def hover(point):
            return pg.event.Event(pg.MOUSEMOTION,pos=point)

        frames = [
            [key(pg.K_2),hover((166,418)),key(pg.K_c)],
            # Shift requests the exact hovered apple instead of the nearby berry.
            [key(pg.K_1),pg.event.Event(pg.KEYDOWN,key=pg.K_c,mod=pg.KMOD_SHIFT)],
            [key(pg.K_3),hover((382,392)),key(pg.K_d)],
            [hover((176,448)),key(pg.K_m),key(pg.K_2)],
            [pg.event.Event(pg.MOUSEBUTTONDOWN,button=3,pos=(144,448))],
            [pg.event.Event(pg.QUIT)],
        ]
        draw = main.Panel.draw
        observed = []

        def inspect(panel,screen,grid,selected,lines,movement,overlay):
            draw(panel,screen,grid,selected,lines,movement,overlay)
            observed.append((selected,panel.notice[1],panel.notice[2],panel.world))

        with patch.object(pg.event,"get",side_effect=frames), patch.object(main.Panel,"draw",inspect):
            main.main(population="demo")
        world = observed[-1][3]
        self.assertEqual(observed[0][0],(5,13))
        self.assertTrue(observed[0][2])
        self.assertIn("Out of reach",observed[1][1])
        self.assertFalse(observed[1][2])
        self.assertEqual(observed[2][0],(12,10))
        self.assertIn("Drank 1 water",observed[2][1])
        self.assertEqual(world.entities["E2"].inventory["Apple"],1)
        self.assertFalse(world.entities["E1"].inventory)
        self.assertEqual(world.resources.at((5,13)).quantity,4)
        self.assertEqual(world.entities["E3"].drunk,1)
        self.assertEqual(list(world.entities["E2"].inbox),[("E3","Hello!")])
        self.assertEqual(world.resources.at((12,10)).quantity,19)
        self.assertEqual(world.entities["E2"].movement.destination,(4,12))
