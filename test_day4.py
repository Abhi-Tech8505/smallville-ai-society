import os
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg

import main
from navigation import Movement, find_path, manhattan
from resources import ResourceManager
from terrain import make_map


def world(*rows):
    kinds = {".":"Meadow", "#":"Rock", "~":"River", "T":"Woodland", "b":"Berry bush"}
    return ResourceManager([[kinds[c] for c in row] for row in rows])


class NavigationTests(unittest.TestCase):
    def test_shortest_detour(self):
        grid = world(".....", ".###.", ".....")
        start = (0,1)
        path = find_path(grid,start,(4,1))
        self.assertEqual(len(path),6)
        self.assertEqual(path[-1],(4,1))
        for a,b in zip([start]+path,path):
            self.assertEqual(manhattan(a,b),1)
            self.assertTrue(grid.is_walkable(b))

    def test_edges_and_invalid_start(self):
        grid = world(".")
        move = Movement(grid,(0,0))
        for delta in [(0,-1),(-1,0),(0,1),(1,0),(1,1)]:
            self.assertFalse(move.step(delta))
            self.assertIsNone(find_path(grid,(0,0),delta))
        self.assertEqual(find_path(grid,(0,0),(0,0)),[])
        with self.assertRaises(ValueError):
            Movement(grid,(1,0))

    def test_collision_and_bush(self):
        grid = world(".T.", "~.#", ".b.")
        move = Movement(grid,(1,1))
        for delta in [(0,-1),(-1,0),(1,0)]:
            self.assertFalse(move.step(delta))
            move.update(1)
            self.assertEqual(move.position,(1,1))
        self.assertTrue(move.step((0,1)))
        move.update(1)
        self.assertEqual(move.position,(1,2))

    def test_unreachable_and_enclosed_resource(self):
        grid = world("..~~~..","..~~~..","..~~~..")
        move = Movement(grid,(0,1))
        for target in [(6,1),(3,1),(4,1)]:
            self.assertFalse(move.navigate(target))
            move.update(5)
            self.assertEqual(move.status,"Unreachable")
            self.assertEqual(move.position,(0,1))

    def test_resource_approach(self):
        grid = world("..~..","..T..","..~..")
        self.assertEqual(find_path(grid,(0,0),(2,1))[-1],(1,1))
        self.assertEqual(find_path(grid,(1,1),(2,1)),[])
        self.assertEqual(find_path(grid,(4,1),(2,1)),[(3,1)])

    def test_redirect_in_motion(self):
        move = Movement(world("....","...."),(0,0))
        move.navigate((3,0))
        move.update(.125)
        self.assertEqual(move.location,(.5,0))
        move.step((0,1))
        self.assertEqual(move.location,(.5,0))
        move.update(.375)
        self.assertEqual(move.position,(1,1))
        self.assertEqual(move.status,"Arrived")

    def test_real_map(self):
        grid = ResourceManager(make_map())
        move = Movement(grid,(3,15))
        self.assertFalse(move.navigate((27,17)))
        self.assertTrue(move.navigate((17,2)))
        self.assertEqual(len(move.path),26)
        move.update(10)
        self.assertEqual(move.position,(16,2))
        self.assertEqual(move.destination,move.position)

    def test_window_inputs(self):
        events = [
            [pg.event.Event(pg.KEYDOWN,key=pg.K_RIGHT),
             pg.event.Event(pg.KEYUP,key=pg.K_RIGHT)],
            [pg.event.Event(pg.KEYDOWN,key=pg.K_p),
             pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=(368,288)),
             pg.event.Event(pg.MOUSEBUTTONDOWN,button=3,pos=(560,128))],
            [pg.event.Event(pg.QUIT)]]
        with patch.object(pg.event,"get",side_effect=events), patch.object(
                main.Panel,"draw",autospec=True) as draw:
            main.main(population="demo")
        panel, _, _, _, _, movement, overlay = draw.call_args.args
        self.assertFalse(overlay)
        self.assertEqual(panel.resources.at((11,7)).quantity,4)
        self.assertEqual(movement.destination,(16,2))
        self.assertEqual(movement.path[0],(4,15))
