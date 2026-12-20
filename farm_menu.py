"""Farm controls and original 16-pixel crop tiles."""
from functools import lru_cache

import pygame as pg

from build_menu import cell, GREEN, RED
from farming import CROPS
from interface import CARD, GOLD, MINT, MUTED, WATER, WHITE
from settings import WIDTH

COLORS = dict(zip("0123456789abcdef", (
    "#462c27","#78412b","#aa6236","#e3974d","#ffd371","#fff4ae",
    "#173e30","#306032","#559535","#92ce39","#d5f257","#981d31",
    "#fa3945","#ffe8c6","#ad7b1e","#ffe243")))
SOIL = """
...0000000000...
..012223211220..
.01211112211120.
.02123211123210.
.01211223111220.
..011111111110..
...0000000000...
"""
LEAVES = """
......6666......
...6668a98666...
..69a989779a96..
.69878898987886.
.67898987899876.
..676778987676..
....66677666....
"""
STALKS = """
.......f........
...f..4fe...f...
..4fe.e4...4fe..
..e4..4fe..e4...
..4fe..e..4fe...
...e.4.e...e....
...e..4e.4.e....
..4.e..e4.e.4...
...4e..e..e4....
....e..e..e.....
"""


@lru_cache(maxsize=32)
def sprite(crop, stage, wet=False):
    s = pg.Surface((16,16), pg.SRCALPHA)
    def paint(pattern, y, remap=""):
        for j,row in enumerate(pattern.strip().splitlines()):
            for i,c in enumerate(row):
                if c != ".":
                    s.set_at((i,y+j), COLORS[remap.get(c,c) if remap else c])
    paint(SOIL,9,{"3":"2","2":"1","1":"0"} if wet else {})
    if stage == "Seeded":
        paint("....45....45\n....e.....e\n.......45",10)
    elif stage == "Harvested":
        paint("....e..3..e\n....1..e..1",10)
    elif stage == "Sprouting":
        paint("........69a\n.....a96786\n.....6786\n.......76\n.......76",7)
    elif crop == "Grain":
        paint(STALKS,2,{"f":"a","4":"9","e":"7"} if stage == "Growing" else {})
    else:
        paint(LEAVES,5)
        if stage == "Mature":
            paint("....dc...dc\n....cb...cb\n.......dc...dc\n.......cb...cb",7)
    return pg.transform.scale_by(s,2)


def draw_plots(screen, farm):
    for pos,plot in farm.plots.items():
        screen.blit(sprite(plot.crop,plot.stage(farm.rules),plot.moisture > 0),cell(pos))


KEYS = {pg.K_s:"forage", pg.K_w:"water", pg.K_h:"harvest"}


class FarmMenu:
    def __init__(self):
        self.open = False
        self.index = 0

    @property
    def crop(self):
        return CROPS[self.index]

    def draw(self, screen, panel, target):
        world, actor = panel.world, panel.active
        farm = world.farm
        rules = farm.rules
        e = world.entities[actor]
        bag = e.inventory
        def label(text, x, y, color=WHITE, size=14, right=False):
            panel.text(text,x,y,size,color,right,screen)
        screen.fill("#191c23",(WIDTH,307,320,381))
        label("Farming",984,311,GOLD,19)
        label("F   Close",1256,315,MUTED,right=True)
        for i,name in enumerate(CROPS):
            box = pg.Rect(984+i*141,345,131,60)
            pg.draw.rect(screen,CARD,box,border_radius=6)
            if name == self.crop:
                pg.draw.rect(screen,GOLD,box,2,border_radius=6)
            screen.blit(sprite(name,"Mature"),(box.x+7,357))
            label(name,box.x+46,352,WHITE,16)
            label(f"{bag[name+' Seed']} seeds",box.x+46,377,MINT)
        label(f"Water  {bag['Water']}",984,415,WATER)
        label(f"Berry  {bag['Berry']}     Grain  {bag['Grain']}",1256,415,GOLD,right=True)
        pg.draw.rect(screen,CARD,(984,442,272,99),border_radius=7)
        x,y = e.position
        plot = farm.plots.get(target)
        for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
            if world.resources.valid_position(p):
                reason = world.farm_reason(actor,"plant",p,self.crop)
                if p not in farm.plots or farm.plots[p].harvested:
                    pg.draw.rect(screen,RED if reason else GREEN,cell(p).inflate(-4,-4),2)
        nearby = world.observe(actor,1)["plots"] if target is None else []
        if nearby:
            label("Nearby plots",997,450,GOLD,16)
            for i,row in enumerate(nearby[:2]):
                label(f"{row['crop']}   /   {row['stage']}",997,476+i*27)
                label(f"Soil   {row['moisture']} / {rules.capacity}",1242,476+i*27,WATER,right=True)
        elif plot:
            stage = plot.stage(rules)
            label(f"{plot.crop}   /   {stage}",997,450,GOLD,16)
            label(f"Growth   {plot.progress} / {rules.duration(plot.crop)}",997,476)
            label(f"Soil   {plot.moisture} / {rules.capacity}",1242,476,WATER,right=True)
        else:
            label("Plant " + self.crop,997,450,GOLD,16)
            reason = world.farm_reason(actor,"forage",target) if target else None
            hint = "Hover a tile beside your character"
            if target and not reason:
                hint = "S   Gather " + ("Berry Seed" if world.resources.at(target) else "Grain Seed")
            label(hint,997,476,MUTED)
        action = "plant"
        if plot and not plot.harvested:
            action = "harvest" if plot.stage(rules) == "Mature" else "water"
        if target is not None:
            reason = world.farm_reason(actor,action,target,self.crop)
            if not plot or plot.harvested:
                ghost = sprite(self.crop,"Sprouting").copy()
                ghost.set_alpha(180)
                screen.blit(ghost,cell(target))
            pg.draw.rect(screen,RED if reason else GREEN,cell(target),3)
            hint = reason or {"plant":"Click to plant","water":"W   Water soil","harvest":"H   Harvest"}[action]
            label(hint,997,505,"#ffac90" if reason else MINT)
        label("[  ]   Change crop      Click   Plant",984,553)
        label("S   Gather seed from hovered tile",984,576,MINT)
        label("Berry bush or unused wild meadow",984,598,MUTED)
        label("C   Collect water beside a river",984,622,WATER)
        label("W   Water plot          H   Harvest",984,647,GOLD,16)
