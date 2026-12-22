"""Native display and pointer mapping for the fixed logical game canvas."""
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import pygame as pg
from pygame._sdl2 import Window

from settings import WINDOW

PREFERENCES = Path(__file__).with_name("display.local.json")
POINTER_EVENTS = (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP)


def fit(size):
    """Largest centered rectangle at the original aspect ratio, rounded to pixels."""
    w,h = size
    x,y = WINDOW
    width = max(1,min(w,round(h*x/y)))
    height = max(1,min(h,round(w*y/x)))
    return pg.Rect((w-width)//2,(h-height)//2,width,height)


def logical_point(rect, pos):
    if rect.collidepoint(pos):
        return ((pos[0]-rect.x)*WINDOW[0]//rect.width,
                (pos[1]-rect.y)*WINDOW[1]//rect.height)
    return None


def read_mode(path):
    if path is None:
        return False
    try:
        return json.loads(path.read_text(encoding="utf8")) == {"fullscreen":True}
    except FileNotFoundError:
        return False
    except (OSError,ValueError) as error:
        print("Using windowed mode:",error,file=sys.stderr)
        return False


class Display:
    def __init__(self, path=PREFERENCES):
        # Automated dummy-driver sessions must never change a player's preference.
        dummy = pg.display.get_driver()=="dummy"
        self.path = None if dummy and path==PREFERENCES else path
        desktop = pg.display.get_desktop_sizes()[0]
        available = (max(1,desktop[0]-24),max(1,desktop[1]-80))
        self.window_size = WINDOW if dummy or all(a>=b for a,b in zip(available,WINDOW)) else fit(available).size
        self.fullscreen = False
        self.monitor = 0
        # Create the resizable native window first. SDL keeps the original
        # resize flag when returning from a fullscreen session.
        self.window = None
        self.open(False)
        if read_mode(self.path):
            self.open(True)
        self.canvas = pg.Surface(WINDOW).convert()

    def open(self, fullscreen):
        sizes = pg.display.get_desktop_sizes()
        if self.monitor >= len(sizes):
            self.monitor = 0
        try:
            size = sizes[self.monitor] if fullscreen else self.window_size
            pg.display.set_mode(size, pg.FULLSCREEN if fullscreen else pg.RESIZABLE,
                                display=self.monitor)
        except pg.error as exc:
            print("Restoring resizable window:",exc,file=sys.stderr)
            pg.display.set_mode(self.window_size,pg.RESIZABLE)
            fullscreen = False
        self.fullscreen = fullscreen
        if self.window is None:
            self.window = Window.from_display_module()
        # Some SDL drivers keep the desktop dimensions on leaving fullscreen.
        if not fullscreen and pg.display.get_window_size() != self.window_size:
            self.window.size = self.window_size
            pg.event.pump()
        self.refresh()

    def switch(self, fullscreen):
        if fullscreen == self.fullscreen:
            return
        self.monitor = self.window.display_index
        if not self.fullscreen:
            self.window_size = pg.display.get_window_size()
        self.open(fullscreen)
        if self.path is not None:
            try:
                with NamedTemporaryFile("w",dir=self.path.parent,delete=False,encoding="utf8") as f:
                    json.dump({"fullscreen":self.fullscreen},f)
                Path(f.name).replace(self.path)
            except OSError as exc:
                print("Display preference not saved:",exc,file=sys.stderr)

    def refresh(self):
        self.surface = pg.display.get_surface()
        self.size = self.surface.get_size()
        self.rect = fit(self.size)
        self.surface.fill("#10141a")
        # A resize can replace SDL's pixel buffer even when the dimensions match.
        # Never keep a subsurface pointing into that buffer across events.
        if self.rect.size == WINDOW:
            self.scaled = None
        elif not getattr(self,"scaled",None) or self.scaled.get_size() != self.rect.size:
            self.scaled = pg.Surface(self.rect.size).convert()

    def pointer(self):
        return logical_point(self.rect,pg.mouse.get_pos()) if pg.mouse.get_focused() else None

    def present(self):
        if self.size != self.surface.get_size():
            self.refresh()
        if self.scaled is not None:
            pg.transform.scale(self.canvas,self.rect.size,self.scaled)
        self.surface.blit(self.scaled if self.scaled is not None else self.canvas,self.rect)
        pg.display.flip()
