import pygame as pg

from settings import WIDTH, HEADER, TILE, WINDOW, COLS, ROWS
from rendering import COLORS, ICONS, sprite
from terrain import SEED
from walker import center
from navigation import manhattan

WHITE = "#eff2f5"
MUTED = "#9ba9bb"
MINT = "#92e3b2"
CARD = "#232933"


class Panel:
    def __init__(self, counts, world):
        self.notice = None
        self.world = world
        self.resources = world.resources
        self.fonts = {n: pg.font.Font(pg.font.match_font("arial",bold=n in (12,19,21)), n)
                      for n in (12,14,16,19,21)}
        self.static = pg.Surface(WINDOW)
        self.static.fill("#191c23")
        self.static.fill("#1c2028",(0,0,WINDOW[0],HEADER))
        self.static.blit(sprite("tuft",2),(15,11))
        self.static.fill("#404650",(0,47,1280,1))
        self.static.fill("#404650",(165,10,1,28))
        self.text("Smallville",53,8,21)
        self.text("Willow Creek",198,11,16,MUTED)
        self.text(f"SEED {SEED}",296,16,12,MINT)
        self.text("1-3   Select     Arrows   Move     Right click   Route     Esc   Exit",373,15,14)
        self.run_button = pg.Rect(1080,8,82,32)
        self.pause_button = pg.Rect(1172,8,94,32)
        self.text("Terrain",984,70,21)
        self.text(f"{sum(counts.values())} tiles",1256,76,14,MUTED,True)
        start = 984
        for kind,color in COLORS.items():
            end = start + 272*counts[kind]/(COLS*ROWS)
            self.static.fill(color,(round(start),116,round(end)-round(start),7))
            start = end
        for index,kind in enumerate(COLORS):
            y = 132 + (index//2)*28
            x = 982 + (index%2)*146
            icon = pg.transform.scale(sprite(ICONS[kind]),(24,24))
            self.static.blit(icon,(x,y))
            self.text(kind,x+29,y+3,14)
            self.text(str(counts[kind]),x+128,y+3,14,WHITE,True)
        self.text("WORLD EVENTS",984,311,12,MUTED)
        self.text("TILE INSPECTOR",984,410,12,MUTED)
        pg.draw.rect(self.static,CARD,(984,430,272,134),border_radius=10)
        self.text("C   Collect      D   Drink      I   Cycle item",984,574,14,MINT)
        self.text("T   Transfer       M   Send hello",984,597,14)
        self.text("Left click   Debug collection",984,620,14)

    def clock_click(self, point):
        if self.run_button.collidepoint(point):
            self.world.clock.run()
        elif self.pause_button.collidepoint(point):
            self.world.clock.pause()

    def draw_clock(self, screen):
        clock = self.world.clock
        self.text(f"Day {clock.day}    {clock.world_time}",768,3,19,WHITE,target=screen)
        self.text(f"Tick {clock.tick}    /    {int(clock.elapsed_seconds)} s",768,27,12,MUTED,target=screen)
        self.text(clock.weather,955,4,16,WHITE,target=screen)
        phase = "Daylight" if clock.is_day else "Night"
        self.text(phase if clock.running else "PAUSED",955,26,12,MINT,target=screen)
        for rect,label,lit,color in [(self.run_button,"Run",clock.running,"#198550"),
                                     (self.pause_button,"Pause",not clock.running,"#aa632d")]:
            pg.draw.rect(screen,color if lit else "#384352",rect,border_radius=6)
            x,y = rect.x+15,rect.centery
            if label == "Run":
                pg.draw.polygon(screen,WHITE,[(x,y-6),(x+9,y),(x,y+6)])
            else:
                for dx in (0,6):
                    screen.fill(WHITE,(x+dx,y-6,3,12))
            self.text(label,x+18,y-10,16,WHITE,target=screen)

    def feedback(self, actor, result):
        message = result.events[0].text if result.success else result.reason
        if message == "No resource":
            message = "Hover a resource first"
        label = "OK" if result.success else "Rejected"
        self.notice = (pg.time.get_ticks()+3500, f"{actor}  {label}   {message}", result.success)

    def badge(self,screen,entity):
        x,y = center(entity.movement.location)
        y = y-34 if y >= HEADER+34 else y+14
        active = entity.id == self.active
        pg.draw.rect(screen, MINT if active else CARD, (x-12,y,24,16), border_radius=4)
        self.text(entity.id,x-8,y,12,CARD if active else WHITE,target=screen)

    def text(self,value,x,y,size,color=WHITE,right=False,target=None):
        label = self.fonts[size].render(value,True,color)
        (target or self.static).blit(label,(x-label.get_width() if right else x,y))

    def draw(self,screen,grid,selected,lines,movement,overlay):
        for area in [(0,0,WINDOW[0],HEADER),(WIDTH,HEADER,WINDOW[0]-WIDTH,WINDOW[1]-HEADER)]:
            screen.blit(self.static,area[:2],area)
        self.draw_clock(screen)
        self.text("G   Grid " + ("on" if lines else "off"),984,650,14,MUTED,target=screen)
        self.text("P   Path " + ("on" if overlay else "off"),1256,650,14,MUTED,True,screen)
        color = "#ffba86" if movement.status in ("Blocked","Unreachable") else MINT
        self.text(f"{self.active}   /   Navigation",984,218,16,MINT,target=screen)
        self.text(movement.status,1256,219,14,color,True,screen)
        for y,pos,title in [(243,movement.position,"Position"),(263,movement.destination,"Destination")]:
            value = f"Col {pos[0]+1}   Row {pos[1]+1}" if pos else "-"
            self.text(title,984,y,14,MUTED,target=screen)
            self.text(value,1256,y,14,WHITE,True,screen)
        entity = self.world.entities[self.active]
        item = f"{self.item} x {entity.inventory[self.item]}" if self.item else "Empty"
        self.text(f"Bag   {item}",984,283,14,MINT,target=screen)
        self.text(f"Drank   {entity.drunk}",1256,283,14,MUTED,True,screen)
        for i,event in enumerate(list(self.world.events)[-4:]):
            y = 330 + i*19
            self.text(event.world_time,984,y,14,MUTED,target=screen)
            self.text(event.actor,1030,y,14,MINT,target=screen)
            color = "#ffba86" if event.action == "rejected" else WHITE
            self.text(event.text[:23],1076,y,14,color,target=screen)
        if self.notice and pg.time.get_ticks() < self.notice[0]:
            _,message,ok = self.notice
            self.text(message,998,539,14,MINT if ok else "#ffba86",target=screen)
        if selected is None:
            self.text("Hover over a tile to inspect it",1004,484,16,MUTED,target=screen)
            return
        x,y = selected
        kind = grid[y][x]
        resource = self.resources.at(selected)
        self.text(kind,998,438,19,target=screen)
        self.text(f"Col {x+1}   Row {y+1}",1242,442,14,MUTED,True,screen)
        walk = self.resources.is_walkable(selected)
        self.text("Walkable" if walk else "Movement blocked",998,463,14,
                  MINT if walk else "#ffba86",target=screen)
        outline = WHITE
        if resource:
            self.text(resource.id,1242,463,14,MUTED,True,screen)
            self.text(f"{resource.resource_type}  /  {resource.item_name}",998,486,16,target=screen)
            stock = f"{resource.quantity} / {resource.max_quantity}"
            self.text(stock,1242,484,19,"#ffba86" if resource.depleted else MINT,True,screen)
            reason = self.world.resource_reason(self.active,"collect",selected)
            distance = manhattan(entity.position,selected)
            if reason == "Out of reach":
                reason = f"{distance} steps away (need 0 or 1)"
            elif reason == "Insufficient stock":
                reason = "Depleted"
            ready = "Ready   C Collect"
            if resource.resource_type == "Water":
                ready += "   /   D Drink"
            outline = "#ffba86" if reason else MINT
            self.text(f"{self.active}   {reason or ready}",998,512,14,outline,target=screen)
        else:
            self.text("Hover a resource to collect or drink",998,496,14,MUTED,target=screen)
        rect = pg.Rect(x*TILE,HEADER+y*TILE,TILE,TILE)
        pg.draw.rect(screen,"#142331",rect,4)
        pg.draw.rect(screen,outline,rect.inflate(-2,-2),2)
