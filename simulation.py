"""Deterministic world time. The caller supplies elapsed seconds, never frames."""
from dataclasses import dataclass
from math import isfinite
from random import Random


@dataclass(frozen=True)
class Cycle:
    day_seconds: int = 720
    start_hour: int = 8
    sunrise: int = 6
    sunset: int = 18
    twilight_hours: float = 2
    weather_seconds: int = 75
    seed: int = 41

    def __post_init__(self):
        if any(type(v) is not int or v <= 0 for v in (self.day_seconds, self.weather_seconds)):
            raise ValueError("Intervals must be positive whole seconds")
        if not (0 <= self.start_hour < 24 and 0 <= self.sunrise < self.sunset < 24):
            raise ValueError("Invalid cycle hours")
        daylight = self.sunset - self.sunrise
        if not 0 < self.twilight_hours <= min(daylight, 24-daylight):
            raise ValueError("Twilight periods must be positive and cannot overlap")


class Simulation:
    # Binary fractions keep the existing four-tiles/second movement exact.
    STEPS = 128
    CONDITIONS = ("Clear", "Cloudy", "Rainy")

    def __init__(self, cycle=Cycle()):
        self.cycle = cycle
        self.running = True
        self.tick = 0
        self._phase = 0
        self._pending = 0.0
        self._rng = Random(cycle.seed)
        self.weather = "Clear"

    def pause(self):
        self.running = False

    def run(self):
        self.running = True

    @property
    def elapsed_seconds(self):
        return self.tick + self._phase / self.STEPS

    @property
    def _minutes(self):
        return int(self.cycle.start_hour * 60 + self.tick * 1440 // self.cycle.day_seconds)

    @property
    def day(self):
        return 1 + self._minutes // 1440

    @property
    def world_time(self):
        return f"{self._minutes // 60 % 24:02}:{self._minutes % 60:02}"

    @property
    def is_day(self):
        return self.cycle.sunrise * 60 <= self._minutes % 1440 < self.cycle.sunset * 60

    @property
    def daylight(self):
        """Smooth dawn and dusk, centered on the configured transition hours."""
        c = self.cycle
        hour = (c.start_hour + self.elapsed_seconds * 24 / c.day_seconds) % 24
        middle = (c.sunrise + c.sunset) / 2
        distance = abs((hour - middle + 12) % 24 - 12)
        t = .5 + ((c.sunset - c.sunrise)/2 - distance) / c.twilight_hours
        t = min(1, max(0, t))
        return t*t*(3-2*t)

    def advance(self, seconds, move, resources, emit, on_tick=None):
        """Consume every elapsed interval, including ticks missed during slow frames."""
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("Expected finite, nonnegative elapsed time")
        if not self.running:
            return
        self._pending += seconds * self.STEPS
        steps = int(self._pending + 1e-9)
        self._pending -= steps
        for _ in range(steps):
            self._phase += 1
            if self._phase == self.STEPS:
                self._phase = 0
                self._tick(resources, emit)
                if on_tick:
                    on_tick()
            move(1 / self.STEPS)

    def _tick(self, resources, emit):
        was_day, old_day = self.is_day, self.day
        self.tick += 1
        if old_day != self.day:
            emit("day", "World", f"Day {self.day} begins")
        if was_day != self.is_day:
            emit("light", "World", "Sunrise" if self.is_day else "Sunset")
        if self.tick % self.cycle.weather_seconds == 0:
            choices = [w for w in self.CONDITIONS if w != self.weather]
            self.weather = self._rng.choice(choices)
            emit("weather", "World", self.weather)
        for source in resources.regenerate():
            emit("regeneration", "World", f"{source.id} +1 {source.item_name}")
