"""Map-only lighting and rain. Animation uses simulation time, including pause."""
from random import Random
from functools import lru_cache

import pygame as pg

from settings import HEADER, WIDTH, HEIGHT


@lru_cache(maxsize=512)
def colors(dark, warmth, weather, season):
    cloud = {"Clear":0,"Sunny":0,"Cloudy":.13,"Rainy":.24}[weather]
    heat = {"Summer":1,"Winter":-1,"Monsoon":-.4}.get(season,0)*(1-dark)
    shade = (1-.75*dark+.03*heat, 1-.62*dark-.18*warmth,
             1-.38*dark-.43*warmth-.05*heat)
    mult = tuple(min(255,round(255*c*(1-cloud))) for c in shade)
    add = (round(44*warmth+7*max(0,heat)),round(6*dark+5*warmth),
           round(25*dark+20*cloud+9*max(0,-heat)))
    return mult,add


class Atmosphere:
    def __init__(self, seed):
        rng = Random(seed)
        self.filters = [pg.Surface((WIDTH,HEIGHT)) for _ in range(2)]
        self.last = None
        self.drops = [(rng.randrange(WIDTH), rng.randrange(HEIGHT), rng.randrange(3))
                      for _ in range(200)]

    def draw(self, screen, clock):
        area = pg.Rect(0, HEADER, WIDTH, HEIGHT)
        dark = 1-clock.daylight
        warmth = (clock.interpolate((0,.08,.63,.08,0,1,.02,0))
                  if hasattr(clock,"interpolate") else 4*dark*(1-dark))
        tint,glow = colors(round(dark,3),round(warmth,3),clock.weather,
                           getattr(clock,"active_season","Off"))
        if self.last != (tint,glow):
            self.last = tint,glow
            for surface,color in zip(self.filters,self.last):
                surface.fill(color)
        screen.blit(self.filters[0],area,special_flags=pg.BLEND_RGB_MULT)
        screen.blit(self.filters[1],area,special_flags=pg.BLEND_RGB_ADD)
        if clock.weather == "Rainy":
            screen.set_clip(area)
            travel_by_size = [int(clock.elapsed_seconds*v) for v in (270,315,360)]
            for x,y,size in self.drops:
                travel = travel_by_size[size]
                x = (x-travel//4) % WIDTH
                y = HEADER + (y+travel) % HEIGHT
                pg.draw.line(screen, ("#799bb8","#90bad3","#badced")[size],
                             (x,y), (x-1,y+4+size))
            screen.set_clip(None)
