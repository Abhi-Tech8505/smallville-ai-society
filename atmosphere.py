"""Map-only lighting and rain. Animation uses simulation time, including pause."""
from random import Random

import pygame as pg

from settings import HEADER, WIDTH, HEIGHT


class Atmosphere:
    def __init__(self, seed):
        rng = Random(seed)
        self.drops = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.randrange(3))
                      for _ in range(200)]

    def draw(self, screen, clock):
        area = pg.Rect(0, HEADER, WIDTH, HEIGHT)
        dark = 1 - clock.daylight
        cloud = {"Clear": 0, "Cloudy": .12, "Rainy": .23}[clock.weather]
        twilight = 4 * dark * (1-dark)
        shade = (1-.68*dark, 1-.55*dark-.10*twilight, 1-.22*dark-.19*twilight)
        if dark or cloud:
            tint = tuple(round(255*c*(1-cloud)) for c in shade)
            screen.fill(tint, area, special_flags=pg.BLEND_RGB_MULT)
            screen.fill((round(18*twilight), round(7*dark), round(30*dark+16*cloud)),
                        area, special_flags=pg.BLEND_RGB_ADD)
        if clock.weather == "Rainy":
            screen.set_clip(area)
            for x,y,size in self.drops:
                travel = int(clock.elapsed_seconds * (270+size*45))
                x = (x-travel//4) % WIDTH
                y = HEADER + (y+travel) % HEIGHT
                pg.draw.line(screen, ("#799bb8","#90bad3","#badced")[size],
                             (x,y), (x-1,y+4+size))
            screen.set_clip(None)
