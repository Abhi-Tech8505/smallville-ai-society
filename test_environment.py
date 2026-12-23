import os
import unittest
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg
import main


class EnvironmentTests(unittest.TestCase):
    def test_map(self):
        grid = main.make_map()
        self.assertEqual(len(grid), 20)
        self.assertTrue(all(len(row) == 30 for row in grid))
        self.assertEqual({tile for row in grid for tile in row}, set(main.COLORS))
        self.assertEqual(main.render_map(grid).get_size(), (960, 640))

    def test_edges(self):
        self.assertEqual(main.tile_at((0, 48)), (0, 0))
        self.assertEqual(main.tile_at((959, 687)), (29, 19))
        for pos in [(0, 47), (960, 48), (0, 688), (-1, 48)]:
            self.assertIsNone(main.tile_at(pos))

    def test_loop(self):
        flip = pg.display.flip
        for stop in (pg.event.Event(pg.QUIT), pg.event.Event(pg.KEYDOWN, key=pg.K_ESCAPE)):
            frames = []

            def inspect_frame():
                flip()
                screen = pg.display.get_surface()
                self.assertEqual(screen.get_size(), (1280, 688))
                frames.append(screen.get_at((32, 55)))
                self.assertLessEqual(len(frames), 2)
                pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_g) if len(frames) == 1 else stop)

            with patch.object(pg.display, "flip", inspect_frame):
                main.main(population="demo")
            self.assertEqual(len(frames), 2)
            self.assertNotEqual(*frames)
            self.assertFalse(pg.display.get_init())
