from functools import lru_cache
from math import sin, cos
from pathlib import Path
from random import Random

import pygame as pg

from settings import WIDTH, HEIGHT, TILE, HEADER
from terrain import river_distance, SEED

ROOT = Path(__file__).with_name("assets")
COLORS = {"Meadow":"#98ca52", "Woodland":"#50a060", "River":"#47bbdd",
          "Fruit tree":"#ff955a", "Berry bush":"#ef6690", "Rock":"#a6b4c6"}
ICONS = dict(zip(COLORS, ("tuft","pine","water","tree3","berry","rock")))
UNIT = TILE // 2


@lru_cache(maxsize=48)
def sprite(name, scale=2):
    image = pg.image.load(str(ROOT / f"{name}.png"))
    return pg.transform.scale_by(image, scale)


@lru_cache(maxsize=1)
def ground():
    """Paint a continuous shoreline on the same two-pixel lattice as the art."""
    layer = pg.Surface((WIDTH//2, HEIGHT//2))
    rng = Random(SEED)
    bands = [(-.73,"#348cc5"),(-.41,"#3085c2"),(-.2,"#2873ac"),
             (-.06,"#235c95"),(0,"#72b9d5"),(.08,"#83503e"),
             (.16,"#bc805c"),(.23,"#598832"),(.34,"#8cbd36")]
    for j in range(HEIGHT//2):
        y = (j+.5)/UNIT
        for i in range(WIDTH//2):
            x = (i+.5)/UNIT
            d = river_distance(x,y)
            if d < .5:
                d += min(abs(d),.13)*rng.uniform(-.39,.39)
                color = next((c for limit,c in bands if d < limit), "#90c34b")
            else:
                value = sin(x*1.3 + cos(y*2)) + sin(y*1.65+x*.4) + .35*cos(4*x-3*y)
                value += rng.uniform(-.23,.23)
                color = ("#92bd42","#99c344","#9fc845","#a4cb47","#a9ce49")[max(0,min(4,int(value+2.5)))]
            if d < -.13 and rng.random() < .065:
                color = rng.choice(["#53b9d6","#56add2","#3c99c4"])
                layer.set_at((i-1,j),color)
            elif d > .3 and rng.random() < .145:
                color = rng.choice(["#bad853","#8bbb43","#afcf3e","#d4e35c"])
            layer.set_at((i,j),color)
    return layer


class ResourcePicker:
    """Hit-test the same pixel masks, positions and paint order as the renderer."""
    def __init__(self, grid):
        self.grid = grid
        self.sprites = []

    def target(self, position, tile):
        if tile is None:
            return None
        col, row = tile
        # Keep every logical resource accessible, even under dense forest crowns.
        if self.grid[row][col] != "Meadow":
            return tile
        x, y = position
        px, py = x // 2, (y - HEADER) // 2
        for rect, mask, owner in reversed(self.sprites):
            if rect.collidepoint(px, py) and mask.get_at((px-rect.x, py-rect.y)):
                return owner
        # The continuous shoreline can cross a meadow tile. Sample the same
        # pixel center as ground(); its random shading never changes the sign.
        u, v = (px + .5) / UNIT, (py + .5) / UNIT
        if river_distance(u, v) < 0:
            water = ((i,j) for j in range(max(0,row-1), min(len(self.grid),row+2))
                     for i in range(max(0,col-1), min(len(self.grid[j]),col+2))
                     if self.grid[j][i] == "River")
            return min(water, key=lambda p: (p[0]+.5-u)**2 + (p[1]+.5-v)**2,
                       default=tile)
        return tile


def render_map(grid, lines=True, depleted=(), picker=None):
    layer = ground().copy()
    rng = Random(SEED)
    objects = []
    details = Random(31)
    for j,row in enumerate(grid):
        for i,kind in enumerate(row):
            x, y = i*UNIT+8, j*UNIT+8
            distance = river_distance(i+.5,j+.5)
            if distance > .7:
                layer.blit(sprite("grass"+str(rng.randrange(6 if rng.random()<.06 else 5)),1),(x-8,y-8))
                if kind == "Meadow" and details.random() < .15:
                    tuft = "flowers" if details.random()<.13 else "tuft"
                    layer.blit(sprite(tuft,1),(x-details.randrange(4,13),y-details.randrange(3,12)))
            elif .14 < distance < .7 and rng.random() < .43:
                layer.blit(sprite("tuft",1),(x-8,y-10))
            if kind in ("River","Meadow"):
                continue
            name = ICONS[kind]
            if kind == "Woodland":
                name = rng.choice(["pine","pine","tree0","tree2"])
            empty = (i,j) in depleted
            image = sprite("tree0" if empty and kind == "Fruit tree" else name,1)
            if empty:
                image = pg.transform.grayscale(image)
            if kind in ("Woodland","Fruit tree","Rock","Berry bush"):
                image = pg.transform.scale_by(image, {"Woodland":1.42,"Fruit tree":1.55,
                                                      "Rock":1.7,"Berry bush":1.26}[kind])
            offset = rng.randrange(-3,4) if distance > .5 else 0
            objects.append((y+offset,x+rng.randrange(-3,4),(i,j),image))
            if kind == "Rock" and not empty:
                objects.append((y+3,x-13,(i,j),sprite("rock",1)))
    shadow = pg.Surface(layer.get_size(),pg.SRCALPHA)
    objects.sort(key=lambda obj: obj[:2])
    for y,x,owner,image in objects:
        w = image.get_width()//2
        pg.draw.polygon(shadow,(23,68,47,90),[(x-w+2,y),(x-3,y-3),(x+w,y-2),
                        (x+w+2,y+2),(x+4,y+5),(x-4,y+4)])
    layer.blit(shadow,(0,0))
    if picker is not None:
        picker.sprites.clear()
    for y,x,owner,image in objects:
        rect = image.get_rect(midbottom=(x,y+5))
        layer.blit(image,rect)
        if picker is not None:
            picker.sprites.append((rect,pg.mask.from_surface(image),owner))
    # A pixel cross remains visible even under overlapping crowns or on water.
    for i,j in depleted:
        x, y = i*UNIT+8, j*UNIT+8
        for width, color in [(5,"#402d35"),(2,"#ffd28c")]:
            for sign in (-1,1):
                pg.draw.line(layer,color,(x-3,y-3*sign),(x+3,y+3*sign),width)
    surface = pg.transform.scale(layer,(WIDTH,HEIGHT))
    return with_grid(surface) if lines else surface


def with_grid(surface):
    result = surface.copy()
    overlay = pg.Surface(result.get_size(),pg.SRCALPHA)
    for x in range(0, WIDTH, TILE):
        pg.draw.line(overlay,(17,42,41,65),(x,0),(x,HEIGHT))
    for y in range(0, HEIGHT, TILE):
        pg.draw.line(overlay,(17,42,41,65),(0,y),(WIDTH,y))
    result.blit(overlay,(0,0))
    return result
