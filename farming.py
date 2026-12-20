"""Finite wild seeds, walkable plots and tick-based growth. No display dependencies."""
from dataclasses import dataclass, asdict, fields

from navigation import manhattan

CROPS = ("Berry", "Grain")
ACTIONS = ("forage", "plant", "water", "harvest")


@dataclass(frozen=True)
class FarmRules:
    berry_ticks: int = 18
    grain_ticks: int = 24
    berry_yield: int = 3
    grain_yield: int = 4
    capacity: int = 24
    watering: int = 12
    rain: int = 2
    energy: int = 2
    seeds_returned: int = 2

    def __post_init__(self):
        for f in fields(self):
            n = getattr(self, f.name)
            if type(n) is not int or n < (3 if f.name.endswith("_ticks") else 1):
                raise ValueError(f"Invalid farming setting {f.name}")

    def duration(self, crop):
        return self.berry_ticks if crop == "Berry" else self.grain_ticks


@dataclass
class Plot:
    crop: str
    progress: int = 0
    moisture: int = 0
    harvested: bool = False

    def stage(self, rules):
        if self.harvested:
            return "Harvested"
        return ("Seeded", "Sprouting", "Growing", "Mature")[
            3 * self.progress // rules.duration(self.crop)]

    def observe(self, pos, rules):
        return dict(position=pos, stage=self.stage(rules), duration=rules.duration(self.crop),
                    **asdict(self))


class Farm:
    def __init__(self, rules=FarmRules()):
        self.rules = rules
        self.plots = {}
        self.gathered = set()

    def snapshot(self):
        return dict(rules=asdict(self.rules), gathered=sorted(self.gathered),
                    plots=[(p, asdict(plot)) for p, plot in self.plots.items()])

    @classmethod
    def load(cls, data):
        farm = cls(FarmRules(**data.get("rules", {})))
        farm.gathered = set(map(tuple, data.get("gathered", ())))
        farm.plots = {tuple(p): Plot(**row) for p, row in data.get("plots", ())}
        return farm

    def tick(self, rainy, emit):
        rules = self.rules
        for pos, plot in self.plots.items():
            duration = rules.duration(plot.crop)
            if plot.harvested or plot.progress == duration:
                continue
            if rainy:
                plot.moisture = min(rules.capacity, plot.moisture + rules.rain)
            if plot.moisture:
                plot.moisture -= 1
                plot.progress += 1
                if plot.progress == duration:
                    emit("maturity", "World", f"{plot.crop} mature at {pos}")

    def reason(self, world, actor, action, pos, crop=None):
        if not world.clock.running:
            return "Paused"
        if not isinstance(actor, str) or actor not in world.entities:
            return "Unknown entity"
        e = world.entities[actor]
        if e.incapacitated:
            return "Incapacitated"
        if e.resting:
            return "Stop resting first"
        if e.movement.path:
            return "Stop moving first"
        if e.energy < world.rules.points(self.rules.energy):
            return "Rest to restore energy"
        r = world.resources
        if not r.valid_position(pos):
            return "Outside map"
        if manhattan(e.position, pos) != 1:
            return "Choose an adjacent tile"
        if r.structure_at(pos):
            return "Structure here"
        if any(o.position == pos or (o.movement.path and o.movement.path[0] == pos)
               for o in world.entities.values()):
            return "Occupied or reserved"
        plot = self.plots.get(pos)
        source = r.at(pos)
        if action == "forage":
            if source and source.item_name == "Berry":
                return world.resource_reason(actor, "collect", pos)
            if source or plot or pos in self.gathered:
                return "Find wild grass or a berry bush"
        elif action == "plant":
            if crop not in CROPS:
                return "Unknown crop"
            if source or not r.is_walkable(pos):
                return "Requires clear meadow"
            if plot and not plot.harvested:
                return "Already planted"
            if e.inventory[crop + " Seed"] < 1:
                return f"Need {crop} Seed"
        elif action in ("water", "harvest"):
            if not plot or plot.harvested:
                return "No active crop"
            mature = plot.stage(self.rules) == "Mature"
            if action == "harvest":
                return None if mature else "Crop is not mature"
            if mature:
                return "Ready for harvest"
            if plot.moisture >= self.rules.capacity:
                return "Soil already saturated"
            if not e.inventory["Water"]:
                return "Collect river water with C"
        else:
            return "Unknown farm action"
        return None

    def apply(self, world, actor, action, pos, crop):
        """Commit one validated action inside World.interact."""
        bag = world.entities[actor].inventory
        rules = self.rules
        changes = {}
        plot = self.plots.get(pos)
        if action == "forage":
            source = world.resources.at(pos)
            if source:
                updated = world.resources.collect(pos, 1)
                changes["stock"] = {source.id: updated.quantity}
                seed = "Berry Seed"
            else:
                self.gathered.add(pos)
                seed = "Grain Seed"
            delta = {seed: 1}
            text = f"Gathered {seed}"
        elif action == "plant":
            self.plots[pos] = plot = Plot(crop)
            delta = {crop + " Seed": -1}
            text = f"Planted {crop}"
        elif action == "water":
            plot.moisture = min(rules.capacity, plot.moisture + rules.watering)
            delta = {"Water": -1}
            text = f"Watered {plot.crop}"
        else:
            plot.harvested = True
            count = rules.berry_yield if plot.crop == "Berry" else rules.grain_yield
            delta = {plot.crop: count, plot.crop + " Seed": rules.seeds_returned}
            text = f"Harvested {count} {plot.crop}"
        bag.update(delta)
        changes["inventory"] = {actor: {k: bag[k] for k in delta}}
        if plot:
            changes["plot"] = plot.observe(pos, rules)
        return changes, f"{text} at {pos}"
