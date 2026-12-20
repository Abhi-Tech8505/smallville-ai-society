"""World coordinates are in tiles. Integer coordinates mark tile edges."""
from math import sin, cos
from random import Random

from settings import COLS, ROWS

SEED = 41


def river_distance(x, y):
    """Signed distance across the bank in tile units, negative inside."""
    along = (28 - x + y) * .5
    bend = .76*sin(1.18*along) + .22*cos(2.35*along)
    radius = 1.15 + .19*cos(1.65*along) + .09*sin(3*along)
    return abs((x + 1.32*y - 28)/1.656 + bend) - radius + .06*sin(8*along)


def make_map(seed=SEED):
    rng = Random(seed)
    grid = []
    features = {"Fruit tree": [(11,7),(5,13)],
                "Berry bush": [(22,1),(7,9),(13,8),(28,11),(2,15),(15,18)],
                "Rock": [(17,2),(28,7),(1,13),(27,17)]}
    sites = {p: kind for kind, points in features.items() for p in points}
    for row in range(ROWS):
        cells = []
        for col in range(COLS):
            x, y = col + .5, row + .5
            bank = river_distance(x, y)
            edge = 12.8 - y*1.15 + 1.4*sin(y*1.6) + rng.uniform(-1,1)
            if bank < 0:
                kind = "River"
            elif (col,row) in sites:
                kind = sites[col,row]
            elif x < edge and (row % 2 == 0 or col % 3 == 0):
                kind = "Woodland"
            else:
                kind = "Meadow"
            cells.append(kind)
        grid.append(cells)
    return grid
