"""Validated presets and calendar for the existing fixed-step Simulation."""
from copy import deepcopy
from datetime import datetime
import json
from math import isfinite
from pathlib import Path
import re

from simulation import Cycle, Simulation

FILE = Path(__file__).with_name("environment.json")
SEASONS = ("Summer", "Monsoon", "Winter", "Spring")
SKIES = ("Sunny", "Cloudy", "Rainy")
MARKS = ("dawn", "sunrise", "daytime", "afternoon", "evening", "night")
LABELS = ("Dawn", "Morning", "Daytime", "Afternoon", "Evening", "Night")


def minutes(value):
    if not isinstance(value,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):
        raise ValueError("Expected HH:MM")
    return int(value[:2])*60 + int(value[3:])


def validate(data):
    def require(condition, name):
        if not condition:
            raise ValueError("Invalid " + name)
    def integer(n, low, high):
        return type(n) is int and low <= n <= high
    def number(n, low, high):
        return type(n) in (int,float) and low <= n <= high and isfinite(n)
    def group(key, names):
        section = data[key]
        require(isinstance(section,dict) and set(section)==set(names.split()),key+" fields")
        return section
    require(isinstance(data,dict) and set(data)=={"time","weather","seasons","operations"},"sections")
    t = group("time","world_day_real_seconds start_hour simulation_speed sync_with_real_clock " + " ".join(MARKS))
    s = group("seasons","enabled current season_duration_world_days automatic_rotation")
    w = group("weather","mode manual_condition minimum_duration_world_minutes maximum_duration_world_minutes weights seed")
    op = group("operations","retries backoff_seconds status_seconds retention_days")
    require(integer(t["world_day_real_seconds"],60,31536000),"day length")
    require(integer(t["start_hour"],0,23),"start hour")
    require(number(t["simulation_speed"],0.01,120),"speed")
    require(all(type(v) is bool for v in (s["enabled"],s["automatic_rotation"],t["sync_with_real_clock"])),"switch")
    require(not t["sync_with_real_clock"] or
            (t["world_day_real_seconds"]==86400 and t["simulation_speed"]==1),"sync (requires 86400s at 1x)")
    points = [minutes(t[k]) for k in MARKS]
    require(0 < points[0] and points==sorted(set(points)),"schedule order")
    require(s["current"] in SEASONS and integer(s["season_duration_world_days"],1,10000),"season")
    require(w["manual_condition"] in SKIES and w["mode"] in ("automatic","manual"),"weather")
    require(integer(w["seed"],0,2**32-1),"seed")
    low, high = w["minimum_duration_world_minutes"], w["maximum_duration_world_minutes"]
    require(integer(low,1,525600) and integer(high,low,525600),"weather interval")
    require(isinstance(w["weights"],dict) and set(w["weights"])==set(SEASONS),"season weights")
    for weights in w["weights"].values():
        require(isinstance(weights,list) and len(weights)==3 and
                all(number(v,0,1000000) for v in weights) and sum(weights)>0,"weather weights")
    require(integer(op["retries"],0,10) and number(op["backoff_seconds"],0.01,30),"retry policy")
    require(integer(op["status_seconds"],1,86400),"status interval")
    require(op["retention_days"] is None or integer(op["retention_days"],1,36500),"retention")
    return deepcopy(data)


def config(path=FILE):
    return validate(json.loads(path.read_text(encoding="utf8")))


def local_seconds():
    now = datetime.now()
    return now.hour*3600 + now.minute*60 + now.second


class Calendar(Simulation):
    def __init__(self, settings, saved=None):
        self.settings = validate(settings)
        t,s,w = (self.settings[k] for k in ("time","seasons","weather"))
        super().__init__(Cycle(day_seconds=t["world_day_real_seconds"],start_hour=t["start_hour"],
                               seed=w["seed"]))
        self.speed = t["simulation_speed"]
        self.marks = tuple(minutes(t[k]) for k in MARKS)
        self.season = s["current"]
        self.season_start = 1
        self.offset = t["start_hour"]*60
        self.next_weather = None
        if saved is None:
            if t["sync_with_real_clock"]:
                self.offset = local_seconds()/60
            self.choose()
        else:
            self.offset, self.season, self.season_start, self.next_weather = saved

    def record(self):
        return dict(settings=deepcopy(self.settings),
                    saved=[self.offset,self.season,self.season_start,self.next_weather])

    @property
    def absolute(self):
        return round(self.offset + self.elapsed_seconds*1440/self.cycle.day_seconds,9)

    @property
    def _minutes(self):
        return int(self.absolute)

    @property
    def phase_name(self):
        return LABELS[sum(self._minutes%1440 >= x for x in self.marks)-1]

    @property
    def period(self):
        return {"Daytime":"Morning","Dawn":"Night"}.get(self.phase_name,self.phase_name)

    @property
    def is_day(self):
        return self.period != "Night"

    def interpolate(self, values):
        x = self.absolute % 1440
        knots = (0,*self.marks,1440)
        for i,end in enumerate(knots[1:]):
            if x < end:
                f = (x-knots[i])/(end-knots[i])
                return values[i]+(values[i+1]-values[i])*f*f*(3-2*f)

    @property
    def daylight(self):
        return self.interpolate((0,.13,.58,.96,1,.62,.16,0))

    @property
    def mode(self):
        return self.settings["weather"]["mode"]

    @property
    def active_season(self):
        return self.season if self.settings["seasons"]["enabled"] else "Off"

    def choose(self):
        w = self.settings["weather"]
        if self.mode=="manual":
            self.weather = w["manual_condition"]
            self.next_weather = None
        else:
            weights = w["weights"].get(self.active_season,[1,1,1])
            self.weather = self._rng.choices(SKIES,weights)[0]
            self.next_weather = self.absolute + self._rng.randint(
                w["minimum_duration_world_minutes"],w["maximum_duration_world_minutes"])

    def advance(self, seconds, *args, **kwargs):
        super().advance(seconds*self.speed,*args,**kwargs)

    def _tick(self, resources, emit):
        # Compare the last completed tick with this one, including fast calendars.
        old_day, old_phase = self.day, self.phase_name
        self.tick += 1
        if self.day != old_day:
            emit("day","World",f"Day {self.day} begins")
        if self.phase_name != old_phase:
            emit("light","World",self.phase_name)
        s = self.settings["seasons"]
        rotate = (s["enabled"] and s["automatic_rotation"] and
                  self.day-self.season_start >= s["season_duration_world_days"])
        if rotate:
            self.season = SEASONS[(SEASONS.index(self.season)+1)%len(SEASONS)]
            self.season_start = self.day
            emit("season","World",self.season)
        if self.mode=="automatic" and (rotate or self.absolute >= self.next_weather):
            old = self.weather
            self.choose()
            if old != self.weather:
                emit("weather","World",self.weather)
        for source in resources.regenerate():
            emit("regeneration","World",f"{source.id} +1 {source.item_name}")


def edit_settings(clock):
    if isinstance(clock,Calendar):
        result = deepcopy(clock.settings)
        result["seasons"]["current"] = clock.season
        return result
    result = config()
    c = clock.cycle
    result["time"].update(world_day_real_seconds=c.day_seconds,start_hour=c.start_hour,
                          sync_with_real_clock=False,simulation_speed=1)
    result["weather"]["seed"] = c.seed
    return result


def configure(world, data):
    """Re-anchor at the same instant, without simulating any elapsed interval."""
    validate(data)
    old = world.clock
    new = Calendar(data, [0,data["seasons"]["current"],old.day,None])
    new.tick, new._phase, new._pending = old.tick, old._phase, old._pending
    new.running = old.running
    absolute = (old.absolute if isinstance(old,Calendar) else
                old.cycle.start_hour*60 + old.elapsed_seconds*1440/old.cycle.day_seconds)
    new.offset = absolute - new.elapsed_seconds*1440/new.cycle.day_seconds
    if new.cycle.seed == old.cycle.seed:
        new._rng.setstate(old._rng.getstate())
    previous = edit_settings(old)
    if isinstance(old,Calendar) and previous["seasons"] == data["seasons"]:
        new.season_start = old.season_start
        if previous["weather"] == data["weather"]:
            new.weather, new.next_weather = old.weather, old.next_weather
        else:
            new.choose()
    else:
        new.choose()
    world.clock = new
    if new.active_season != getattr(old,"active_season",None):
        world._event("season","World",new.active_season)
    if new.weather != old.weather or new.mode != getattr(old,"mode",None):
        world._event("weather","World",new.weather+" "+new.mode)
    world._event("settings","World",f"{new.cycle.day_seconds}s day at {new.speed}x")
