"""Deterministic physiology. Rates and thresholds are percentages of the scale."""
from dataclasses import dataclass, fields
from math import isfinite


@dataclass(frozen=True)
class SurvivalRules:
    maximum: int = 100
    initial_hunger: float = 20
    initial_thirst: float = 25
    hunger_rate: float = 0.125
    thirst_rate: float = 0.25
    walk_cost: float = 1
    collect_cost: float = 2
    transfer_cost: float = 1
    apple: float = 25
    berry: float = 10
    water: float = 30
    rest_rate: float = 2
    severe: float = 80
    low: float = 20
    grace_seconds: int = 60
    hunger_damage: float = 0.125
    thirst_damage: float = 0.25
    grain: float = 15

    def __post_init__(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if type(value) not in (int, float) or not isfinite(value) or value < 0:
                raise ValueError(f"Invalid survival setting: {f.name}")
        if type(self.maximum) is not int or self.maximum < 1:
            raise ValueError("Scale must be a positive integer")
        if type(self.grace_seconds) is not int:
            raise ValueError("Grace period requires whole seconds")
        if not 0 < self.severe <= 100 or self.low > 100 or max(self.initial_hunger, self.initial_thirst) > 100:
            raise ValueError("Invalid percentage")

    def points(self, percent):
        return percent * self.maximum / 100


@dataclass(kw_only=True)
class Vitals:
    hunger: float = 20
    thirst: float = 25
    energy: float = 100
    health: float = 100
    hungry_seconds: int = 0
    thirsty_seconds: int = 0
    resting: bool = False

    @property
    def incapacitated(self):
        return self.health <= 0

    def vitals(self):
        return {f.name: getattr(self, f.name) for f in fields(Vitals)}

    def warnings(self, rules):
        if self.incapacitated:
            return ("Incapacitated",)
        severe, low = rules.points(rules.severe), rules.points(rules.low)
        flags = (("Hungry", self.hunger >= severe), ("Thirsty", self.thirst >= severe),
                 ("Tired", self.energy <= low), ("Low health", self.health <= low))
        return tuple(name for name, active in flags if active)

    def relieve(self, rules, *, food=0, water=0):
        self.hunger = max(0, self.hunger - rules.points(food))
        self.thirst = max(0, self.thirst - rules.points(water))
        if self.hunger < rules.points(rules.severe):
            self.hungry_seconds = 0
        if self.thirst < rules.points(rules.severe):
            self.thirsty_seconds = 0

    def spend(self, rules, cost):
        threshold = rules.points(rules.low)
        before = self.energy
        self.energy = max(0, self.energy - rules.points(cost))
        return before > threshold >= self.energy

    def tick_survival(self, rules, rest_multiplier=1):
        """Apply one active second. Only threshold crossings generate notices."""
        if self.incapacitated:
            return []
        notices = []
        self.hunger = min(rules.maximum, self.hunger + rules.points(rules.hunger_rate))
        self.thirst = min(rules.maximum, self.thirst + rules.points(rules.thirst_rate))
        if self.resting and self.energy < rules.maximum:
            self.energy = min(rules.maximum, self.energy + rules.points(rules.rest_rate)*rest_multiplier)
            if self.energy == rules.maximum:
                notices.append("Energy restored")
        severe = rules.points(rules.severe)
        self.hungry_seconds = self.hungry_seconds + 1 if self.hunger >= severe else 0
        self.thirsty_seconds = self.thirsty_seconds + 1 if self.thirst >= severe else 0
        previous = self.health
        for duration, damage, name in ((self.hungry_seconds, rules.hunger_damage, "Hunger"),
                                       (self.thirsty_seconds, rules.thirst_damage, "Thirst")):
            if duration == 1:
                notices.append(f"{name} critical")
            if duration > rules.grace_seconds and damage:
                if duration == rules.grace_seconds + 1:
                    notices.append(f"{name} damage started")
                self.health = max(0, self.health - rules.points(damage))
        if self.incapacitated:
            self.resting = False
            notices.append("Incapacitated")
        elif previous > rules.points(rules.low) >= self.health:
            notices.append("Low health")
        return notices
