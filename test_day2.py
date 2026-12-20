import unittest
from collections import Counter

import pygame as pg

from terrain import make_map, river_distance
from rendering import render_map, sprite, with_grid, ROOT


class DayTwoTests(unittest.TestCase):
    def test_untouched_landscape(self):
        world = make_map()
        counts = Counter(cell for row in world for cell in row)
        self.assertEqual(set(counts), {"Woodland","Meadow","River","Berry bush","Fruit tree","Rock"})
        self.assertEqual((counts["Fruit tree"], counts["Berry bush"], counts["Rock"]), (2,6,4))
        self.assertEqual(world, make_map())

    def test_river_matches_inspection(self):
        previous = None
        for j,row in enumerate(make_map()):
            water = {i for i,kind in enumerate(row) if kind == "River"}
            self.assertTrue(water)
            self.assertEqual(water,{i for i in range(len(row)) if river_distance(i+.5,j+.5)<0})
            if previous:
                self.assertTrue(previous & water)
            previous = water

    def test_sprite_cache(self):
        for path in ROOT.glob("*.png"):
            self.assertIs(sprite(path.stem),sprite(path.stem))
        self.assertEqual(sprite("grass0").get_size(),(32,32))
        self.assertEqual(sprite("pine").get_at((0,0)).a,0)

    def test_reproducible_layers(self):
        base = render_map(make_map(),False)
        original = pg.image.tobytes(base,"RGB")
        overlay = with_grid(base)
        self.assertNotEqual(original,pg.image.tobytes(overlay,"RGB"))
        self.assertEqual(original,pg.image.tobytes(base,"RGB"))
        self.assertEqual(original,pg.image.tobytes(render_map(make_map(),False),"RGB"))
