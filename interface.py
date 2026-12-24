import pygame as pg
from time import monotonic

from settings import WIDTH, HEIGHT, HEADER, TILE, WINDOW, COLS, ROWS
from rendering import COLORS, ICONS, sprite
from terrain import SEED
from walker import center
from navigation import manhattan
from resources import SOURCES
from crafting import item_label
from construction import CHEST, SHELTER, FIRE
from automation import MANUAL, MODES

WHITE = "#eff2f5"
MUTED = "#9ba9bb"
MINT = "#92e3b2"
CARD = "#232933"
GOLD = "#ffe283"
WATER = "#82e6ff"


class Panel:
    def __init__(self, counts, world):
        self.notice = None
        self.show_terrain = False
        self.show_controls = any(e.control.mode != MANUAL for e in world.entities.values())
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
        self.text("1-9   Select    N   Next    Tab   Terrain    F10   Settings",363,15,14)
        self.run_button = pg.Rect(1080,8,82,32)
        self.pause_button = pg.Rect(1172,8,94,32)
        self.text("Terrain",984,53,19)
        self.text(f"{sum(counts.values())} tiles",1256,57,14,MUTED,True)
        start = 984
        for kind,color in COLORS.items():
            end = start + 272*counts[kind]/(COLS*ROWS)
            self.static.fill(color,(round(start),80,round(end)-round(start),5))
            start = end
        for index,kind in enumerate(COLORS):
            y = 89 + (index//2)*25
            x = 982 + (index%2)*146
            icon = pg.transform.scale(sprite(ICONS[kind]),(24,24))
            self.static.blit(icon,(x,y))
            self.text(kind,x+29,y+3,14)
            self.text(str(counts[kind]),x+128,y+3,14,WHITE,True)
        self.text("EVENTS     V   Controls     A   Auto / Manual",984,311,12,MUTED)
        self.text("TILE INSPECTOR",984,410,12,MUTED)
        pg.draw.rect(self.static,CARD,(984,430,272,134),border_radius=10)
        self.text("C   Collect nearby",984,570,14,MINT)
        self.text("D   Drink by water",1256,570,14,WATER,True)
        self.text("E   Eat selected food",984,591,14,GOLD)
        self.text("R   Rest / wake",1256,591,14,GOLD,True)
        self.text("I   Cycle     T   Transfer     M   Hello",984,612,14)
        self.text("F   Farm     Click   Debug",984,632,14,MUTED)
        self.text("Tab   Stats / terrain",1256,632,14,MUTED,True)

    def clock_click(self, point):
        if self.run_button.collidepoint(point):
            self.world.clock.run()
        elif self.pause_button.collidepoint(point):
            self.world.clock.pause()

    def draw_clock(self, screen):
        clock = self.world.clock
        self.text(f"Day {clock.day}    {clock.world_time}",768,3,19,WHITE,target=screen)
        phase = getattr(clock,"phase_name","Daylight" if clock.is_day else "Night")
        speed = getattr(clock,"speed",1)
        self.text(f"Tick {clock.tick}    {speed:g}x    {phase if clock.running else 'Paused'}",768,27,12,MUTED,target=screen)
        mode = "Auto" if getattr(clock,"mode","automatic")=="automatic" else "Manual"
        self.text(f"{clock.weather}   {mode}",943,5,14,WHITE,target=screen)
        self.text(getattr(clock,"active_season","Legacy"),943,25,14,MINT,target=screen)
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
        self.notice = (monotonic()+3.5, f"{actor}  {label}   {message}", result.success)
        entity = self.world.entities.get(actor)
        self.anchor = center(entity.movement.location) if entity else (WIDTH//2, HEADER+100)

    def floating_notice(self, screen):
        if not self.notice:
            return
        end, message, ok = self.notice
        age = int((monotonic() - (end-3.5)) * 1000)
        if age >= 2200:
            return
        color = MINT if ok else "#ffba86"
        label = self.fonts[16].render(message,True,color)
        x,y = self.anchor
        offset = 60 + age//100
        bubble = label.get_rect(center=(x,y-offset if y >= HEADER+100 else y+offset))
        bubble.inflate_ip(22,12)
        bubble.clamp_ip(pg.Rect(4,HEADER+4,WIDTH-8,HEIGHT-8))
        pg.draw.rect(screen,"#142331",bubble,border_radius=7)
        pg.draw.rect(screen,color,bubble,1,border_radius=7)
        screen.blit(label,label.get_rect(center=bubble.center))

    def accessible(self, screen, sources):
        for source in sources:
            x,y = center(source.position)
            color = WATER if source.resource_type == "Water" else MINT
            for dx in (-1,1):
                for dy in (-1,1):
                    corner = [(x+dx*6,y+dy*13),(x+dx*13,y+dy*13),(x+dx*13,y+dy*6)]
                    pg.draw.lines(screen,"#142331",False,corner,5)
                    pg.draw.lines(screen,color,False,corner,3)

    def survival(self, screen, entity):
        rules = self.world.rules
        alert = "#ff877a"
        warnings = entity.warnings(rules)
        screen.fill("#191c23", (WIDTH,HEADER,WINDOW[0]-WIDTH,118))
        self.text(f"{entity.id}   VITALS",984,54,12,GOLD,target=screen)
        self.text(" / ".join(warnings) or "Stable",1256,54,12,
                  alert if warnings else MUTED,True,screen)
        for i,(label,value,color) in enumerate([
            ("Hunger",entity.hunger,"#fbb562"), ("Thirst",entity.thirst,WATER),
            ("Energy",entity.energy,GOLD), ("Health",entity.health,MINT)]):
            y = 75 + i*22
            critical = (value >= rules.points(rules.severe) if i < 2
                        else value <= rules.points(rules.low))
            if critical:
                color = alert
            self.text(label,984,y,14,color if critical else WHITE,target=screen)
            pg.draw.rect(screen,"#36404e",(1046,y+5,169,9),border_radius=4)
            length = round(169*value/rules.maximum)
            if length:
                pg.draw.rect(screen,color,(1046,y+5,length,9),border_radius=4)
            number = "<1" if 0 < value < 1 else str(round(value))
            self.text(number,1256,y,14,color,True,screen)

    def inventory(self,screen,entity):
        extra = self.item in self.world.recipes or self.item in ("Grain","Berry Seed","Grain Seed")
        title = f"{self.item}   x {entity.inventory[self.item]}" if extra else "INVENTORY"
        self.text(title,984,236,12,GOLD if extra else MUTED,target=screen)
        self.text(f"Drank   {entity.drunk}",1256,234,14,WATER,True,screen)
        for index,(_,item,_,_) in enumerate(SOURCES.values()):
            rect = pg.Rect(984+index*55,255,51,48)
            chosen = self.item == item
            pg.draw.rect(screen,"#39352a" if chosen else CARD,rect,border_radius=6)
            if chosen:
                pg.draw.rect(screen,GOLD,rect,1,border_radius=6)
            for value,size,y in [(item_label(item),12,267),(str(entity.inventory[item]),16,287)]:
                color = GOLD if chosen else WHITE if entity.inventory[item] else MUTED
                label = self.fonts[size].render(value,True,color)
                screen.blit(label,label.get_rect(center=(rect.centerx,y)))

    def badge(self,screen,entity):
        x,y = center(entity.movement.location)
        y = y-34 if y >= HEADER+34 else y+14
        active = entity.id == self.active
        if active:
            pg.draw.rect(screen,CARD,(x-17,y-2,34,20),border_radius=5)
            pg.draw.rect(screen,GOLD,(x-15,y,30,16),border_radius=4)
            dy = 1 if y < center(entity.movement.location)[1] else -1
            edge = y+16 if dy == 1 else y
            pg.draw.polygon(screen,GOLD,[(x-4,edge),(x+4,edge),(x,edge+dy*4)])
        else:
            pg.draw.rect(screen,CARD,(x-12,y,24,16),border_radius=4)
        self.text(entity.id,x-8,y,12,CARD if active else WHITE,target=screen)

    def text(self,value,x,y,size,color=WHITE,right=False,target=None):
        label = self.fonts[size].render(value,True,color)
        (target or self.static).blit(label,(x-label.get_width() if right else x,y))

    def controls(self,screen,entity):
        screen.fill("#191c23",(WIDTH,306,320,102))
        self.text("A   Auto / Manual",984,308,12,GOLD,target=screen)
        self.text("V   Events",1256,308,12,MUTED,True,screen)
        for i,e in enumerate(list(self.world.entities.values())[:3]):
            y = 325+20*i
            color = GOLD if e.id == self.active else WHITE
            if e.id == self.active:
                pg.draw.rect(screen,CARD,(977,y-1,286,20),border_radius=4)
            self.text(e.id,984,y,14,color,target=screen)
            self.text(MODES[e.control.mode],1018,y,14,MINT,target=screen)
            goal = e.control.goal
            if e.incapacitated:
                goal = "Incapacitated"
            elif e.control.mode==MANUAL:
                goal = "Resting" if e.resting else "Moving" if e.movement.path else "Idle"
            self.text(goal,1256,y,14,color,True,screen)
        self.text("Last   "+entity.control.last[:34],984,387,14,MUTED,target=screen)

    def character(self,screen,entity,movement):
        if not self.show_terrain:
            self.survival(screen,entity)
        status = "Resting" if entity.resting else movement.status
        color = "#ffba86" if status in ("Blocked","Unreachable","Incapacitated") else MINT
        effects = self.world.effects(self.active)
        tags = [title for key,title in (("warm","Warm"),("sheltered","Sheltered")) if effects[key]]
        label = entity.owner.name[:18] if entity.owner else f"{self.active}   /   {MODES[entity.control.mode]}"
        self.text(label,984,167,16,GOLD,target=screen)
        if tags:
            self.text(" + ".join(tags),1200,235,12,MINT,True,screen)
        self.text(status,1256,169,14,color,True,screen)
        dest = movement.destination if entity.control.mode==MANUAL or movement.path else None
        for y,pos,title in [(190,movement.position,"Position"),(210,dest,"Destination")]:
            value = f"Col {pos[0]+1}   Row {pos[1]+1}" if pos else "-"
            self.text(title,984,y,14,MUTED,target=screen)
            self.text(value,1256,y,14,WHITE,True,screen)
        self.inventory(screen,entity)
        if entity.control.mode != MANUAL:
            screen.fill("#191c23",(WIDTH,565,320,85))
            self.text("A   Return to manual",984,572,16,GOLD,target=screen)
            self.text("1-9   Select     N   Next",984,596,14,target=screen)
            self.text("V   Events / controls     Tab   Terrain",984,620,14,MUTED,target=screen)
        if entity.owner:
            a = entity.owner
            screen.fill("#191c23",(WIDTH,565,320,85))
            self.text(a.model[:22],984,568,16,GOLD,target=screen)
            self.text(a.status,1256,569,14,MINT if not a.error else "#ff877a",True,screen)
            messages = list(entity.inbox)[-2:]
            rows = [f"{sender}: {msg}" for sender,msg in messages]
            if a.error:
                rows = [a.error[:38],a.error[38:76]]
            elif not rows:
                rows = ["No recent messages"]
            if a.error:
                for i,row in enumerate(rows):
                    self.text(row[:38],984,589+i*18,14,MUTED,target=screen)
            else:
                self.text(f"Memory {a.memory_count}",984,590,12,WATER,target=screen)
                self.text(f"OK {a.successes}",1096,590,12,MINT,target=screen)
                self.text(f"Failed {a.failures}",1256,590,12,"#ffba86",True,screen)
                self.text(rows[-1][:38],984,608,14,MUTED,target=screen)
            self.text("N Next   V Events   I Items",984,630,12,WATER,target=screen)
            self.text(f"{a.inference_ms:.0f} ms",1256,630,12,MUTED,True,screen)

    def draw(self,screen,grid,selected,lines,movement,overlay):
        for area in [(0,0,WINDOW[0],HEADER),(WIDTH,HEADER,WINDOW[0]-WIDTH,WINDOW[1]-HEADER)]:
            screen.blit(self.static,area[:2],area)
        self.draw_clock(screen)
        self.text("G   Grid " + ("on" if lines else "off"),984,650,14,MUTED,target=screen)
        self.text("P   Path " + ("on" if overlay else "off"),1256,650,14,MUTED,True,screen)
        entity = self.world.entities.get(self.active)
        if entity:
            self.character(screen,entity,movement)
        else:
            screen.fill("#191c23",(WIDTH,166,320,144))
            screen.fill("#191c23",(WIDTH,565,320,85))
            self.text("No agents registered",984,184,19,GOLD,target=screen)
            self.text("World running without characters",984,217,14,MUTED,target=screen)
            self.text("Hover over the map to inspect terrain",984,587,14,MUTED,target=screen)
        sources = self.world.accessible_resources(self.active)
        self.accessible(screen,sources)
        self.text(f"{len(sources)} in reach",1256,408,14,MINT,True,screen)
        for i,event in enumerate(list(self.world.events)[-4:]):
            y = 330 + i*19
            self.text(event.world_time,984,y,14,MUTED,target=screen)
            self.text(event.actor,1030,y,14,MINT,target=screen)
            color = "#ffba86" if event.action in ("rejected","survival") else WHITE
            self.text(event.text[:23],1076,y,14,color,target=screen)
        if entity and entity.owner:
            screen.fill("#191c23",(WIDTH,306,320,22))
            a = entity.owner
            roster = list(self.world.agents.values())
            i = roster.index(a)
            for index,other in enumerate((roster[i:]+roster[:i])[:2]):
                x = 984 + index*140
                self.text(other.name[:10],x,311,12,GOLD if other is a else WHITE,target=screen)
                self.text(other.status,x+133,311,12,MINT if not other.error else "#ff877a",True,screen)
            if self.show_controls:
                screen.fill("#191c23",(WIDTH,328,320,78))
                for n,(title,value) in enumerate([("Goal",entity.control.goal),
                        ("Decision",a.decision or "Waiting"),("Result",entity.control.last)]):
                    self.text(title,984,331+n*24,14,MUTED,target=screen)
                    color = WHITE
                    if title=="Result" and a.feedback:
                        ok = a.feedback["success"]
                        color = MINT if ok else "#ffba86"
                        if not a.feedback.get("target"):
                            value = ("OK  " if ok else "Failed  ") + value
                    while self.fonts[14].size(value)[0]>206:
                        value = value[:-1]
                    self.text(value,1052,331+n*24,14,color,target=screen)
        elif self.show_controls and entity:
            self.controls(screen,entity)
        if self.notice and monotonic() < self.notice[0]:
            _,message,ok = self.notice
            self.text(message,998,539,14,MINT if ok else "#ffba86",target=screen)
        if selected is None and sources:
            selected = sources[0].position
        manual = entity and entity.control.mode == MANUAL
        hint = "Move next to a resource to use it"
        if not entity:
            hint = "Select a tile"
        elif entity.incapacitated:
            hint = "Incapacitated. Select another entity."
        elif entity.owner:
            hint = "Inspect a tile"
        elif not manual:
            target = entity.control.target
            hint = f"Target   Col {target[0]+1}   Row {target[1]+1}" if target else entity.control.goal
        elif entity.resting:
            hint = "Press R to stop resting"
        elif sources:
            hint = f"C   Collect {sources[0].item_name}"
        if selected is None:
            self.text(hint,998,484,16,MUTED,target=screen)
            return
        x,y = selected
        plot = self.world.farm.plots.get(selected)
        if plot:
            rules = self.world.farm.rules
            self.text(f"{plot.crop}   /   {plot.stage(rules)}",998,438,19,GOLD,target=screen)
            self.text(f"Growth {plot.progress}/{rules.duration(plot.crop)}    Soil {plot.moisture}/{rules.capacity}",
                      998,472,16,WATER,target=screen)
            self.text("Walkable     F   Farming" if manual else "Walkable",998,503,14,MINT,target=screen)
            pg.draw.rect(screen,GOLD,(x*TILE,HEADER+y*TILE,TILE,TILE),2)
            return
        building = self.resources.structure_at(selected)
        if building:
            self.text(building.kind,998,438,19,target=screen)
            self.text(f"Col {x+1}   Row {y+1}",1242,442,14,MUTED,True,screen)
            if building.kind == CHEST:
                item = self.build.chest_item(building)
                contents = f"{item_label(item)} x {building.inventory[item]}" if item else "Empty"
                self.text(contents+("     O   Cycle" if manual else ""),998,467,14,GOLD,target=screen)
                if manual:
                    self.text("J   Deposit selected     L   Withdraw",998,491,14,target=screen)
                nearby = entity and manhattan(entity.position,selected)==1
                self.text("Adjacent" if nearby else "Out of reach",998,514,14,MINT if nearby else MUTED,target=screen)
            else:
                info = {FIRE:"Warmth within two tiles",SHELTER:"Double recovery while resting inside"}
                self.text(info.get(building.kind,"Walkable river crossing"),998,473,14,MINT,target=screen)
                self.text(f"Built by {building.builder}",998,503,14,MUTED,target=screen)
            pg.draw.rect(screen,GOLD,(x*TILE,HEADER+y*TILE,TILE,TILE),2)
            return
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
            self.text(f"{resource.resource_type}  /  {item_label(resource.item_name)}",998,486,16,target=screen)
            stock = f"{resource.quantity} / {resource.max_quantity}"
            self.text(stock,1242,484,19,"#ffba86" if resource.depleted else MINT,True,screen)
            reason = self.world.resource_reason(self.active,"collect",selected)
            distance = manhattan(entity.position,selected) if entity else 0
            if reason == "Out of reach":
                reason = f"{distance} steps away (need 0 or 1)"
            elif reason == "Insufficient stock":
                reason = "Depleted"
            ready = "Ready   C Collect"
            if resource.resource_type == "Water":
                ready += "   /   D Drink"
            if not manual:
                ready = "In reach"
            outline = "#ffba86" if reason else WATER if resource.resource_type == "Water" else MINT
            self.text(f"{self.active}   {reason or ready}" if entity else "No character selected",998,512,14,outline,target=screen)
        else:
            self.text(hint,998,496,14,MUTED,target=screen)
        rect = pg.Rect(x*TILE,HEADER+y*TILE,TILE,TILE)
        pg.draw.rect(screen,"#142331",rect,4)
        pg.draw.rect(screen,outline,rect.inflate(-2,-2),2)
