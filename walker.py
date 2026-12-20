"""Original pixel sprite and navigation overlay for manual environment testing."""
from functools import lru_cache

import pygame as pg

from settings import HEADER, TILE, WIDTH, HEIGHT

PALETTE = {"#":"#242234", "h":"#673c35", "s":"#ffbf80", "a":"#e47b3c",
           "y":"#ffda60", "w":"#fff0b1", "b":"#346baa", "d":"#253e6e"}


@lru_cache(maxsize=16)
def frame(facing, stride):
    rows = [
        "....######....",
        "...#yyyyay#...",
        "..#ywyyyyaa#..",
        "..#aaaaaaa##..",
        ".#yyyyyyyyyy#.",
        "..#hhsssshh#..",
        "..#hs#ss#sh#..",
        "..#hssssssh#..",
        "...#assssa#...",
        "..##yyyyyy##..",
        ".#bb#ayyb#bb#.",
        ".#ss#bbbb#ss#.",
        "..##dddddd##..",
        "....#dd#dd#...",
        "....###.###...",
    ]
    if facing == (0,-1):
        rows[5:9] = ["..#hhhhhhhh#.."] * 3 + ["...#hhhhhh#..."]
    elif facing[0]:
        rows[5:9] = ["..#hhhhsssh#..","..#hhhsss#s#..",
                     "..#hhssssss#..","...#hasssa#..."]
    image = pg.Surface((14,16),pg.SRCALPHA)
    for y, row in enumerate(rows):
        for x, pixel in enumerate(row):
            if pixel in PALETTE:
                lift = y >= 13 and ((stride == 1 and x < 7) or (stride == 3 and x >= 7))
                image.set_at((x,y-int(lift)), PALETTE[pixel])
    if facing[0] < 0:
        image = pg.transform.flip(image,True,False)
    return pg.transform.scale_by(image,2)


def center(tile):
    x, y = tile
    return round((x+.5)*TILE), HEADER + round((y+.5)*TILE)


def draw_walker(screen, movement, overlay):
    screen.set_clip((0, HEADER, WIDTH, HEIGHT))
    point = center(movement.location)
    if overlay and movement.path:
        points = [point, *map(center, movement.path)]
        for color, width in [("#365444",5), ("#fff4ad",2)]:
            pg.draw.lines(screen,color,False,points,width)
        for x,y in points[1:]:
            screen.fill("#fff7d0",(x-3,y-3,6,6))
        x,y = points[-1]
        pg.draw.rect(screen,"#284c45",(x-11,y-11,22,22),4)
        pg.draw.rect(screen,"#ffeb80",(x-10,y-10,20,20),2)
    stride = int(movement.progress*4)
    image = frame(movement.facing,stride)
    x,y = point
    pg.draw.ellipse(screen,"#55743f",(x-11,y+9,22,6))
    screen.blit(image, image.get_rect(center=(x,y-stride%2)))
    screen.set_clip(None)
