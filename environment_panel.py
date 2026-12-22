"""Draft-only environment editor. Applying is the only world mutation."""
import pygame as pg
from environment import Calendar, MARKS, SEASONS, SKIES, configure, config, edit_settings, minutes
from interface import GOLD, MINT, MUTED, WHITE, CARD

FIELDS = [
    ("Day length (seconds)", "world_day_real_seconds",(60,300,720,1800,3600,14400,43200,86400)),
    ("Simulation speed","simulation_speed",(1,2,5,10,30,60,120)),
    *[(k.title(),k,None) for k in MARKS],
    ("Local sync on start","sync_with_real_clock",(False,True)),
    ("Weather","mode",("Automatic",*SKIES)),
    ("Season","current",(*SEASONS,"Off")),
    ("Automatic rotation","automatic_rotation",(False,True)),
    ("Days per season","season_duration_world_days",None),
    ("Preview hour","preview",None)]
APPLY = pg.Rect(764,589,154,40)
RESET = pg.Rect(612,589,140,40)
CANCEL = pg.Rect(468,589,132,40)
DISPLAY = pg.Rect(976,540,288,42)


class EnvironmentPanel:
    def __init__(self,world,display=None):
        self.world = world
        self.display = display
        self.fullscreen = bool(display and display.fullscreen)
        self.draft = edit_settings(world.clock)
        self.original = edit_settings(world.clock)
        self.index = 0
        self.hour = int(world.clock.world_time[:2])
        self.refresh()

    def refresh(self):
        self.error = ""
        try:
            self.preview = Calendar(self.draft)
            self.preview.offset = self.hour*60
            if self.preview.mode=="automatic":
                self.preview.weather = self.world.clock.weather
        except ValueError as exc:
            self.error = str(exc)
            self.preview = Calendar(config())

    def value(self,key):
        w,s = self.draft["weather"],self.draft["seasons"]
        if key=="mode":
            return "Automatic" if w["mode"]=="automatic" else w["manual_condition"]
        if key=="current" and not s["enabled"]:
            return "Off"
        if key=="preview":
            return f"{self.hour:02}:00"
        return s.get(key,self.draft["time"].get(key))

    def change(self,d):
        if self.index == len(FIELDS):
            self.fullscreen = not self.fullscreen
            return
        _,key,choices = FIELDS[self.index]
        v = self.value(key)
        w,s,t = (self.draft[k] for k in ("weather","seasons","time"))
        if choices:
            v = choices[(choices.index(v)+d)%len(choices)] if v in choices else choices[0]
        if key=="mode":
            w["mode"] = "automatic" if v=="Automatic" else "manual"
            if v!="Automatic":
                w["manual_condition"] = v
        elif key=="current":
            s["enabled"] = v!="Off"
            if s["enabled"]:
                s["current"] = v
        elif key=="preview":
            self.hour = (self.hour+d)%24
        elif key in MARKS:
            m = (minutes(v)+15*d)%1440
            t[key] = f"{m//60:02}:{m%60:02}"
            self.hour = m//60
        elif key=="season_duration_world_days":
            s[key] = max(1,min(10000,v+d))
        elif key in s:
            s[key] = v
        else:
            t[key] = v
        self.refresh()

    def handle(self,event):
        key = event.key if event.type==pg.KEYDOWN else None
        click = event.pos if event.type==pg.MOUSEBUTTONDOWN and event.button==1 else None
        if key in (pg.K_ESCAPE,pg.K_F10) or (click and CANCEL.collidepoint(click)):
            return True
        if key==pg.K_RETURN or (click and APPLY.collidepoint(click)):
            if not self.error:
                if self.original != self.draft:
                    configure(self.world,self.draft)
                if self.display:
                    self.display.switch(self.fullscreen)
                return True
        elif key==pg.K_r or (click and RESET.collidepoint(click)):
            self.draft = config()
            self.fullscreen = False
            self.refresh()
        elif key in (pg.K_UP,pg.K_DOWN,pg.K_TAB):
            self.index = (self.index+(-1 if key==pg.K_UP else 1))%(len(FIELDS)+1)
        elif key in (pg.K_LEFT,pg.K_RIGHT):
            self.change(1 if key==pg.K_RIGHT else -1)
        elif click and DISPLAY.collidepoint(click):
            self.index = len(FIELDS)
            self.change(1)
        elif click and 80<=click[0]<920 and 154<=click[1]<490:
            self.index = (click[1]-154)//48 + 7*int(click[0]>=500)
            x = (click[0]-80)%420
            if x>=214:
                self.change(-1 if x<308 else 1)
        return False

    def draw(self,screen,panel):
        def label(s,x,y,size=16,color=WHITE,right=False):
            panel.text(s,x,y,size,color,right,screen)
        thumbnail = pg.transform.scale(screen.subsurface((0,48,960,640)),(288,192))
        screen.fill("#191c23",(960,306,320,382))
        screen.blit(thumbnail,(976,338))
        label("ATMOSPHERE PREVIEW",976,310,14,GOLD)
        pg.draw.rect(screen,CARD,DISPLAY,border_radius=6)
        if self.index == len(FIELDS):
            pg.draw.rect(screen,GOLD,DISPLAY,2,border_radius=6)
        label("Display",989,550,16)
        label("<   "+("Fullscreen" if self.fullscreen else "Windowed")+"   >",1250,550,16,GOLD,True)
        label("F11   Toggle immediately",980,590,14,MINT)
        live = self.world.clock
        label(f"Day {live.day}    {live.world_time}    {live.weather}",980,613,16)
        label(f"{live.cycle.day_seconds}s day     {getattr(live,'speed',1):g}x speed",980,638,14,MUTED)
        label("Local sync aligns on next running start",980,661,14,MUTED)
        pg.draw.rect(screen,"#171e28",(56,74,888,580),border_radius=16)
        pg.draw.rect(screen,"#435566",(56,74,888,580),2,border_radius=16)
        label("Environment Settings",82,93,21)
        label("F10    /    ESC   Close",914,98,14,MUTED,True)
        label("LIVE MAP PREVIEW    /    " + self.preview.world_time + "    " +
              self.preview.phase_name + "    " + self.preview.weather + "    " +
              self.preview.active_season,82,127,14,MINT)
        for i,(title,key,_) in enumerate(FIELDS):
            x,y = 80+420*(i//7),154+48*(i%7)
            rect = pg.Rect(x,y,412,42)
            pg.draw.rect(screen,CARD,rect,border_radius=6)
            if i==self.index:
                pg.draw.rect(screen,GOLD,rect,2,border_radius=6)
            label(title,x+14,y+11)
            v = self.value(key)
            value = ("On" if v else "Off") if type(v) is bool else str(v)
            if key=="simulation_speed":
                value += "x"
            label("<",x+227,y+9,19,MINT)
            label(value,x+262,y+11,16,GOLD if i==self.index else WHITE)
            label(">",x+383,y+9,19,MINT)
        label(self.error or "Preview only   /   The world keeps its current time when you apply changes.",
              84,506,16,"#ff9777" if self.error else MINT)
        label("Up / Down   Select      Left / Right   Adjust      R   Reset      Enter   Apply",84,540,14,MUTED)
        label("Preview hour is never saved.",84,600,14,MUTED)
        for rect,name,color in ((CANCEL,"Cancel",CARD),(RESET,"Reset","#384352"),(APPLY,"Apply","#18774e")):
            pg.draw.rect(screen,color,rect,border_radius=6)
            label(name,rect.centerx-23,rect.y+10)
