"""Original Smallville sprite sources. Run once to rebuild the PNG library."""
from pathlib import Path
from random import Random

import pygame as pg

ROOT = Path(__file__).with_name("assets")
rng = Random(19)


def stamp(image, x, y, rows, palette):
    for j, row in enumerate(rows.split()):
        for i, char in enumerate(row):
            if char != ".":
                image.set_at((x+i, y+j), "#" + palette[int(char)])


def save(image, name):
    pg.image.save(image, str(ROOT / (name + ".png")))


LEAVES = """
....2222....
..22333222..
.2333433322.
223433232322
132323332221
.12133221211
011221122110
.0111211100.
...00000....
"""
PALETTES = [
    "174339 236044 38834a 65a640 a2ca51",
    "183f3b 215849 287958 459950 83bb55",
    "294932 46702e 689532 95b638 ccdc58",
]


def tree(index):
    image = pg.Surface((28, 32), pg.SRCALPHA)
    stamp(image, 8, 19, """
    ..00....00..
    ..021..120..
    ...021120...
    ....0320....
    ....0320....
    ....0320....
    ....03210...
    ...103210...
    ...0132210..
    ..013212100.
    .00110000...
    """, "362c2b 634032 965636 c78a4a".split())
    colors = PALETTES[index % 3].split()
    for x, y in [(8,15),(3,13),(13,13),(0,9),(16,9),(8,9),(3,5),(12,4),(7,1)]:
        stamp(image, x+rng.randrange(-1,2), y+rng.randrange(-1,2), LEAVES, colors)
    if index == 3:
        for x,y in [(6,9),(15,5),(19,13),(11,16),(3,14),(12,10)]:
            stamp(image, x, y, ".0. 121 313 .3.", "49322b ff5234 ffd68a b62731".split())
    save(image, "tree" + str(index))


def pine():
    image = pg.Surface((24,34),pg.SRCALPHA)
    stamp(image,8,24,"..0110.. ..0220.. ..0320.. ..0320.. ..0320.. .013210. 00100100",
          "392936 70402a 995537 d18b48".split())
    for level in (3,2,1,0):
        width = 5 + 2*level
        for j in range(12):
            span = min(width, int(j*width/9))
            for dx in range(-span,span+1):
                height = j + level*5 + int(3*abs(dx)/width) - abs(dx)%3
                shade = (2 if dx<0 else 1) + rng.choice([0,0,1])
                if j<6 or abs(dx)<2:
                    shade += 1
                if j>7:
                    shade = max(1,shade-1)
                if j>=11 or abs(dx)==span:
                    shade = 0
                image.set_at((12+dx,height),["#123a36","#175340","#23744c","#409552","#84bc53"][shade])
    save(image,"pine")


def build():
    ROOT.mkdir(exist_ok=True)
    pine()
    tuft = pg.Surface((16,14), pg.SRCALPHA)
    stamp(tuft,0,0,"""
    ........0.......
    .......02.......
    ...0...03...00..
    ...02..03..02...
    ....03.03.023...
    .0..03.13.03..0.
    .02.01313103.02.
    ..021131310302..
    ...02131311313..
    ...0112121121...
    ""","205536 43842b 81b734 cbe551".split())
    save(tuft,"tuft")
    flowers = pg.Surface((16,16),pg.SRCALPHA)
    for x,y in [(1,3),(10,1),(7,9)]:
        stamp(flowers,x,y,".11. 1221 1221 .11. ..0. .00.","538333 fffff2 fbb943".split())
    save(flowers,"flowers")
    for i in range(4):
        tree(i)
    bush = pg.Surface((18,14), pg.SRCALPHA)
    for x,y in [(0,5),(6,5),(3,1)]:
        stamp(bush,x,y,LEAVES,PALETTES[1].split())
    for x,y in [(3,8),(9,6),(13,8),(6,4),(7,10)]:
        stamp(bush,x,y,"12 20","882456 ffa8be ef3970".split())
    save(bush,"berry")
    rock = pg.Surface((16,12), pg.SRCALPHA)
    stamp(rock,0,0,"""
    .....00000......
    ....0444430.....
    ...043333320....
    ..0433322220....
    ..03332222210...
    .042221122210...
    .03221111210000.
    0322211111033320
    0222111000322210
    .0000000..01110.
    ...........000..
    ""","364350 526070 84919c b5c1bd e3e2cd".split())
    save(rock,"rock")
    for i in range(6):
        grass = pg.Surface((16,16),pg.SRCALPHA)
        for _ in range(5):
            stamp(grass,rng.randrange(12),rng.randrange(13),
                  rng.choice([".2.. 1.2. .00.", ".... .11. 00..", "..2. .21. 01.."]),
                  "79ae47 9ecd51 c1df67".split())
        if i == 5:
            for x,y in [(2,6),(8,2),(10,10)]:
                stamp(grass,x,y,".1. 121 .0.", "508e44 fff5bb ffba34".split())
        save(grass,"grass"+str(i))
    water = pg.Surface((16,16), pg.SRCALPHA)
    stamp(water,0,0,""" 
    ................
    ................
    ..0011110.......
    .......000......
    ................
    ...........22...
    ..........2222..
    ................
    ................
    .....00.........
    ......011110....
    ........00000...
    ................
    ................
    ................
    ................
    ""","59cbd4 adf4e7 278cbb".split())
    save(water,"water")


if __name__ == "__main__":
    build()
