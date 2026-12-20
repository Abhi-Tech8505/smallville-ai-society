"""Original pixel sprites, construction controls and placement overlay."""
from functools import lru_cache

import pygame as pg

from construction import FIRE, SHELTER, BRIDGE, CHEST
from crafting import item_label
from interface import WHITE, MINT, MUTED, GOLD, CARD
from settings import HEADER, WIDTH, TILE

PALETTE = dict(zip("0123456789abcdef", (
    "#1d2530","#482f29","#74432c","#9f6037","#cb8540","#ecb75b",
    "#ffe694","#b44226","#f97528","#ffbd28","#fff5a5","#526071",
    "#94a1a8","#d5d6bb","#265045","#4b8960")))
PIXELS = {
    FIRE: """
    .......7........
    .......87.......
    .....7.887......
    .....878987.7...
    ...7.88899877...
    ...8789899887...
    ...88899a99887..
    ..07899aa99870..
    .0c0789aa9870c0.
    .0b2107887013b0.
    0c034421123440c0
    0b0d02344320d0b0
    .00b04422440b00.
    ..0030dcc00300..
    .....0bbb0......
    ......000.......
    """,
    SHELTER: """
    .......000..........
    ......0545000000....
    .....056544555550...
    ....05642544444450..
    ...0564123544534550.
    ..05643112344444440.
    .0564310012353453450
    05643100001233333330
    05431000000122222220
    00141100004144443410
    .0143210014133332310
    .0143210014122223210
    .0143210014143343310
    .0143210014122222310
    .0132100001133343210
    .0000055550000000000
    .....033330.........
    ......0000..........
    """,
    CHEST: """
    ...0000000000...
    ..0c45555554c0..
    .0d4533443354d0.
    .0c3443443443c0.
    .0b2332332332b0.
    .01111066011110.
    .0d5550660555d0.
    .0b3430550343b0.
    .0b2321001232b0.
    .0c3433443343c0.
    .0b2222222222b0.
    ..000000000000..
    """,
    BRIDGE: """
    1111111111111111
    5555665555556655
    3323333333233333
    1111111111111111
    5431543154315431
    5b3154315b315431
    5431543154315331
    5331543154315431
    5431544154315431
    5431543153315441
    5b3154315b315431
    5431543154315431
    1111111111111111
    5555665555556655
    3323333333233333
    1111111111111111
    """
}


@lru_cache(maxsize=12)
def structure_sprite(kind, vertical=False):
    rows = PIXELS[kind].split()
    image = pg.Surface((max(map(len,rows)),len(rows)),pg.SRCALPHA)
    for y,row in enumerate(rows):
        for x,key in enumerate(row):
            if key != ".":
                image.set_at((x,y),PALETTE[key])
    if vertical:
        image = pg.transform.rotate(image,90)
    return pg.transform.scale_by(image,2)


def cell(pos):
    return pg.Rect(pos[0]*TILE, HEADER+pos[1]*TILE,TILE,TILE)


def draw_structures(screen, world):
    screen.set_clip((0,HEADER,WIDTH,screen.get_height()-HEADER))
    for structure in world.structures.values():
        art = structure_sprite(structure.kind,structure.vertical)
        for pos in structure.tiles:
            screen.blit(art,art.get_rect(midbottom=cell(pos).midbottom))
    screen.set_clip(None)


BUILD_BUTTON = pg.Rect(1172,609,89,23)
GREEN, RED = "#69f69c", "#ff796a"


class BuildMenu:
    def __init__(self, world):
        self.world = world
        self.names = tuple(world.blueprints)
        self.index = 0
        self.open = False
        self.chest_index = 0

    @property
    def name(self):
        return self.names[self.index]

    def chest_item(self, chest):
        items = sorted(k for k,v in chest.inventory.items() if v)
        return items[self.chest_index % len(items)] if items else None

    def rows(self):
        for i,name in enumerate(self.names):
            yield name, pg.Rect(978,344+56*i,284,51)

    def select(self,event):
        if event.type == pg.KEYDOWN and event.key in (pg.K_LEFTBRACKET,pg.K_RIGHTBRACKET):
            self.index = (self.index + (1 if event.key == pg.K_RIGHTBRACKET else -1)) % len(self.names)
            return True
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            for i,(_,rect) in enumerate(self.rows()):
                if rect.collidepoint(event.pos):
                    self.index = i
                    return True
        return False

    def draw(self,screen,panel,target):
        def label(text,x,y,color=WHITE,size=14,right=False):
            panel.text(text,x,y,size,color,right,screen)
        if not self.open:
            pg.draw.rect(screen,"#384352",BUILD_BUTTON,border_radius=4)
            label("B   Build",1190,612,GOLD)
            return
        screen.fill("#191c23",(WIDTH,307,320,381))
        label("Construction",984,311,GOLD,19)
        label("B   Close",1256,315,MUTED,right=True)
        actor = panel.active
        e = self.world.entities[actor]
        x,y = e.position
        sites = [(x-1,y),(x+1,y),(x,y-1),(x,y+1)]
        for name,rect in self.rows():
            bp = self.world.blueprints[name]
            valid = any(not self.world.build_preview(actor,name,p).reason for p in sites)
            pg.draw.rect(screen,CARD,rect,border_radius=6)
            if name == self.name:
                pg.draw.rect(screen,GOLD,rect,2,border_radius=6)
            art = structure_sprite(name)
            screen.blit(art,art.get_rect(center=(1004,rect.centery)))
            label(name,1031,rect.y+5,WHITE,16)
            label("Ready" if valid else "Unavailable",1251,rect.y+6,MINT if valid else MUTED,12,True)
            costs = "    ".join(f"{item_label(k)}  {e.inventory[k]}/{n}" for k,n in bp.ingredients)
            label(costs,1031,rect.y+27,MUTED)
        descriptions = {FIRE:"Warmth within two steps",SHELTER:"Rest inside for double recovery",
                        BRIDGE:"Span the river from a bank",CHEST:"Share items with nearby characters"}
        label(descriptions[self.name],984,573,GOLD)
        for pos in sites:
            if self.world.resources.valid_position(pos):
                plan = self.world.build_preview(actor,self.name,pos)
                pg.draw.rect(screen,RED if plan.reason else GREEN,cell(pos).inflate(-4,-4),2)
        if target is not None:
            plan = self.world.build_preview(actor,self.name,target)
            color = RED if plan.reason else GREEN
            label(plan.reason or "Valid site",984,598,color,16)
            ghost = structure_sprite(self.name,plan.vertical).copy()
            ghost.set_alpha(164)
            for pos in plan.tiles:
                screen.blit(ghost,ghost.get_rect(midbottom=cell(pos).midbottom))
                pg.draw.rect(screen,color,cell(pos),3)
        else:
            label("Hover an adjacent tile",984,598,MUTED,16)
        label("[  ]   Choose      Left click   Build",984,630)
        label("Green   Valid        Red   Blocked",984,654,MUTED)
