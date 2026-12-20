"""Pygame recipe browser. All stock checks and changes belong to World."""
from functools import lru_cache

import pygame as pg

from crafting import item_label
from interface import GOLD, MINT, MUTED, WHITE

BUTTON = pg.Rect(1071, 651, 98, 26)
PANEL = pg.Rect(451, 121, 482, 486)
CLOSE = pg.Rect(884, 138, 30, 28)
MAKE = pg.Rect(475, 548, 434, 41)
ROWS = [pg.Rect(475, 204 + i*72, 434, 65) for i in range(4)]


@lru_cache(maxsize=32)
def icon(name):
    """Original low-resolution tool silhouettes, scaled without smoothing."""
    s = pg.Surface((20,20),pg.SRCALPHA)
    dark, wood, steel = "#161e28", "#da9552", "#b8cbd9"
    def stick(a,b):
        pg.draw.line(s,dark,a,b,5)
        pg.draw.line(s,wood,a,b,3)
        pg.draw.line(s,"#ffe19b",a,b,1)
    def blade(points):
        pg.draw.polygon(s,steel,points)
        pg.draw.polygon(s,dark,points,1)
    if name == "Campfire Kit":
        stick((3,14),(16,6))
        stick((3,7),(16,15))
        pg.draw.rect(s,"#9d5340",(8,6,4,9))
        pg.draw.line(s,GOLD,(9,6),(9,14))
    elif name == "Wooden Spear":
        stick((2,17),(14,5))
        blade([(10,6),(18,1),(15,9),(12,9)])
    elif name in ("Stone Axe","Stone Pickaxe"):
        stick((3,17),(14,4))
        if name == "Stone Axe":
            blade([(6,3),(10,1),(17,8),(15,13),(10,11),(9,7)])
            pg.draw.line(s,WHITE,(15,11),(16,8))
        else:
            blade([(3,2),(10,1),(14,4),(18,9),(18,16),(14,10),(9,5)])
            pg.draw.line(s,WHITE,(8,2),(12,4))
    else:
        blade([(2,6),(10,2),(18,6),(18,14),(10,18),(2,14)])
    return pg.transform.scale_by(s,2)


class CraftMenu:
    def __init__(self, world):
        self.world = world
        self.names = tuple(world.recipes)
        self.open = False
        self.index = 0

    def covers(self, pos):
        return BUTTON.collidepoint(pos) or (self.open and PANEL.collidepoint(pos))

    def visible(self):
        first = self.index // len(ROWS) * len(ROWS)
        return zip(ROWS, range(first,min(first+len(ROWS),len(self.names))))

    def handle(self, event):
        """Return a recipe name only on deliberate confirmation."""
        if event.type == pg.KEYDOWN and not getattr(event, "repeat", False):
            if event.key == pg.K_k:
                self.open = not self.open
            elif self.open and self.names:
                if event.key in (pg.K_LEFTBRACKET, pg.K_RIGHTBRACKET):
                    step = 1 if event.key == pg.K_RIGHTBRACKET else -1
                    self.index = (self.index + step) % len(self.names)
                elif event.key in (pg.K_RETURN,pg.K_KP_ENTER):
                    return self.names[self.index]
        if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
            if BUTTON.collidepoint(event.pos):
                self.open = not self.open
            elif self.open:
                if CLOSE.collidepoint(event.pos):
                    self.open = False
                elif MAKE.collidepoint(event.pos) and self.names:
                    return self.names[self.index]
                else:
                    for rect,index in self.visible():
                        if rect.collidepoint(event.pos):
                            self.index = index

    def draw(self, screen, panel):
        def label(value,x,y,size=14,color=WHITE,right=False):
            panel.text(value,x,y,size,color,right,screen)

        pg.draw.rect(screen,"#354635",BUTTON,border_radius=5)
        label("K   Crafting",1087,654,14,MINT)
        if not self.open:
            return
        pg.draw.rect(screen,"#11171e",PANEL.move(3,4),border_radius=14)
        pg.draw.rect(screen,"#191f2a",PANEL,border_radius=14)
        pg.draw.rect(screen,"#445265",PANEL,1,border_radius=14)
        actor = panel.active
        bag = self.world.entities[actor].inventory
        label("Crafting",475,137,21)
        label(actor,582,142,16,GOLD)
        label("X",894,141,16,MUTED)
        label("[   ]   Choose recipe     /     Enter   Craft     /     K   Close",475,172,14,MUTED)
        for rect,index in self.visible():
            name = self.names[index]
            recipe = self.world.recipes[name]
            reason = self.world.craft_reason(actor,name)
            selected = index == self.index
            pg.draw.rect(screen,"#34332c" if selected else "#252e3b",rect,border_radius=8)
            if selected:
                pg.draw.rect(screen,GOLD,rect,2,border_radius=8)
            screen.blit(icon(name),(485,rect.y+12))
            label(name,536,rect.y+8,16,GOLD if selected else WHITE)
            label(f"Owned  {bag[name]}",895,rect.y+10,14,MUTED,True)
            costs = "    ".join(f"{item_label(k)}  {bag[k]}/{n}" for k,n in recipe.ingredients)
            label(costs,536,rect.y+35)
            label(reason or "Ready",895,rect.y+35,14,"#ffba86" if reason else MINT,True)
        if not self.names:
            label("No recipes configured",475,220)
            return
        recipe = self.world.recipes[self.names[self.index]]
        reason = self.world.craft_reason(actor,recipe.name)
        info = (f"Gather up to {recipe.units} {item_label(recipe.harvest)} per collection"
                if recipe.harvest else "Stored in inventory for future use")
        if recipe.name == "Campfire Kit":
            info = "Use B to build a campfire on an adjacent meadow"
        label(info,475,504,16,MUTED)
        label(f"{self.index+1} / {len(self.names)}",909,505,14,MUTED,True)
        pg.draw.rect(screen,"#364252" if reason else "#198550",MAKE,border_radius=7)
        label("Craft " + recipe.name,493,558,16)
        label("ENTER",891,561,12,WHITE,True)
