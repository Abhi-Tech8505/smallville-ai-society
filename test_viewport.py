import os
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame as pg
import main
from environment_panel import EnvironmentPanel, DISPLAY, APPLY, CANCEL
from interactions import World
from resources import ResourceManager
from settings import WINDOW
from terrain import make_map
from viewport import Display, fit, logical_point, read_mode

SIZES = ((1366,768),(1920,1080),(2560,1440),(1000,630),(1600,600))


def physical(rect,x,y):
    return (rect.x + round(x*rect.width/WINDOW[0]),
            rect.y + round(y*rect.height/WINDOW[1]))


class ViewportTests(unittest.TestCase):
    def tearDown(self):
        pg.quit()

    def test_tile_centers_and_borders(self):
        for size in SIZES:
            rect = fit(size)
            self.assertLessEqual(abs(rect.w/WINDOW[0]-rect.h/WINDOW[1]),.001)
            self.assertTrue(pg.Rect((0,0),size).contains(rect))
            for p in [(rect.x-1,rect.y),(rect.right,rect.y),(rect.x,rect.y-1),(rect.x,rect.bottom)]:
                self.assertIsNone(logical_point(rect,p))
            for y in range(20):
                for x in range(30):
                    point = physical(rect,x*32+16,y*32+64)
                    self.assertEqual(main.tile_at(logical_point(rect,point)),(x,y))
            for p in [(100,46),(962,55),(1210,24)]:
                self.assertIsNone(main.tile_at(logical_point(rect,physical(rect,*p))))

    def test_exact_rendered_pixels(self):
        # Compare the inverse transform with Pygame's actual nearest-neighbor samples.
        for size in SIZES:
            r = fit(size)
            for axis in (0,1):
                source = [1,1]
                source[axis] = WINDOW[axis]
                dest = [1,1]
                dest[axis] = r.size[axis]
                strip = pg.Surface(source,depth=32)
                for i in range(source[axis]):
                    strip.set_at((0,i) if axis else (i,0),i)
                scaled = pg.transform.scale(strip,dest)
                for i in range(dest[axis]):
                    x,y = (0,i) if axis else (i,0)
                    pos = logical_point(r,(x+r.x,y+r.y))
                    self.assertEqual(pos[axis],scaled.get_at_mapped((x,y)))

    def test_switch_and_relaunch(self):
        pg.display.init()
        path = Path.cwd()/f"test-{uuid4().hex}.json"
        with self.subTest("local preference"):
            self.addCleanup(path.unlink,missing_ok=True)
            path.write_text("{",encoding="utf8")
            d = Display(path)
            self.assertFalse(d.fullscreen)
            d.switch(True)
            self.assertTrue(read_mode(path))
            self.assertEqual(d.size,pg.display.get_desktop_sizes()[0])
            self.assertTrue(d.surface.get_flags() & pg.FULLSCREEN)
            pg.display.quit()
            pg.display.init()
            other = Display(path)
            self.assertTrue(other.fullscreen)
            other.switch(False)
            self.assertTrue(other.surface.get_flags() & pg.RESIZABLE)
            self.assertFalse(read_mode(path))

    def test_resize_and_bars(self):
        pg.display.init()
        d = Display(None)
        d.canvas.fill("#aaff76")
        for size in SIZES:
            pg.display.set_mode(size,pg.RESIZABLE)
            d.refresh()
            d.present()
            self.assertEqual(d.rect,fit(d.surface.get_size()))
            self.assertEqual(d.surface.get_at(d.rect.center),pg.Color("#aaff76"))
            self.assertEqual(d.surface.get_at((0,0)),pg.Color("#10141a"))

    def test_settings_cancel_apply(self):
        pg.display.init()
        display = Display(None)
        world = World.demo(ResourceManager(make_map()))
        original = world.clock
        def click(rect):
            return pg.event.Event(pg.MOUSEBUTTONDOWN,button=1,pos=rect.center)
        for button in (CANCEL,APPLY):
            panel = EnvironmentPanel(world,display)
            panel.handle(click(DISPLAY))
            self.assertFalse(display.fullscreen)
            self.assertTrue(panel.handle(click(button)))
            self.assertEqual(display.fullscreen,button==APPLY)
            self.assertIs(original,world.clock)

    def test_resized_actions_and_f11(self):
        w = World.demo(ResourceManager(make_map()))
        e = w.entities["E1"]
        e.inventory.update({"Log":8,"Stone":6,"Grain Seed":1})
        size = (1000,630)
        r = fit(size)
        def click(x,y,button=1):
            return pg.event.Event(pg.MOUSEBUTTONDOWN,pos=physical(r,x,y),button=button)
        def key(k):
            return pg.event.Event(pg.KEYDOWN,key=k)
        def frames():
            pg.display.set_mode(size,pg.RESIZABLE)
            yield [pg.event.Event(pg.WINDOWSIZECHANGED),click(1210,24)]
            self.assertFalse(w.clock.running)
            yield [click(1100,24),key(pg.K_f),click(1170,360),click(144,544)]
            self.assertEqual(w.farm.plots[4,15].crop,"Grain")
            yield [key(pg.K_f),click(1110,665),click(600,300),click(610,562),key(pg.K_k)]
            self.assertEqual(e.inventory["Stone Pickaxe"],1)
            yield [click(1200,619),click(1040,531),click(112,512)]
            self.assertEqual(w.structures[3,14].kind,"Storage Chest")
            yield [click(112,640,3),key(pg.K_F11)]
            self.assertEqual(e.movement.destination,(3,18))
            self.assertTrue(pg.display.get_surface().get_flags() & pg.FULLSCREEN)
            yield [key(pg.K_F11)]
            self.assertEqual(pg.display.get_window_size(),size)
            yield [pg.event.Event(pg.QUIT)]
        with patch.object(main,"World",return_value=w),patch.object(pg.event,"get",side_effect=frames()):
            main.main(display_path=None)
