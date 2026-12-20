"""Versioned, JSON-safe snapshot. No executable serialization."""
from dataclasses import asdict, replace

from interactions import World
from farming import Farm
from resources import ResourceManager
from simulation import Cycle
from survival import SurvivalRules, Vitals
from crafting import Recipe, RECIPES
from construction import BLUEPRINTS, Blueprint, Structure


def snapshot(world):
    c, r = world.clock, world.resources
    entities = []
    for e in world.entities.values():
        m = e.movement
        entities.append(dict(id=e.id, inventory=dict(e.inventory), inbox=list(e.inbox),
                             survival=e.vitals(),
                             drunk=e.drunk, position=m.position, speed=m.speed,
                             path=list(m.path), progress=m.progress, facing=m.facing,
                             destination=m.destination, status=m.status))
    return dict(version=2, rules=asdict(world.rules), grid=r.grid, intervals=r.rates,
                farm=world.farm.snapshot(),
                recipes=[asdict(recipe) for recipe in world.recipes.values()],
                blueprints=[asdict(b) for b in world.blueprints.values()],
                structures=[s.record() for s in world.structures.values()],
                quantities=[v.quantity for v in r._resources.values()],
                timers=list(r._remaining.items()), entities=entities,
                completed=sorted(world._completed), number=world._number,
                cycle=asdict(c.cycle), tick=c.tick, phase=c._phase, pending=c._pending,
                running=c.running, weather=c.weather, rng=c._rng.getstate())


def restore(data, history):
    if data["version"] not in (1,2):
        raise ValueError("Unsupported snapshot version")
    r = ResourceManager(data["grid"], data["intervals"])
    for pos, qty in zip(r._resources, data["quantities"], strict=True):
        r._resources[pos] = replace(r.at(pos), quantity=qty)
    r._remaining = {tuple(pos): count for pos,count in data["timers"]}
    spawns = [tuple(e["position"]) for e in data["entities"]]
    rules = SurvivalRules(**data["rules"]) if data["version"] == 2 else SurvivalRules()
    recipes = [Recipe(**row) for row in data["recipes"]] if "recipes" in data else RECIPES
    blueprints = [Blueprint(**b) for b in data["blueprints"]] if "blueprints" in data else BLUEPRINTS
    structures = [Structure.load(row) for row in data.get("structures", [])]
    world = World(r, spawns, Cycle(**data["cycle"]), rules, recipes, blueprints, structures,
                  Farm.load(data.get("farm", {})))
    for saved in data["entities"]:
        e = world.entities[saved["id"]]
        e.inventory.update(saved["inventory"])
        e.inbox.extend(map(tuple, saved["inbox"]))
        e.drunk = saved["drunk"]
        if data["version"] == 2:
            for name,value in Vitals(**saved["survival"]).vitals().items():
                setattr(e,name,value)
        m = e.movement
        m.path.extend(map(tuple, saved["path"]))
        m.progress, m.speed = saved["progress"], saved["speed"]
        m.facing = tuple(saved["facing"])
        m.destination = tuple(saved["destination"]) if saved["destination"] else None
        m.status = saved["status"]
    c = world.clock
    c.tick, c._phase, c._pending = data["tick"], data["phase"], data["pending"]
    c.running, c.weather = data["running"], data["weather"]
    version, state, gaussian = data["rng"]
    c._rng.setstate((version, tuple(state), gaussian))
    world._completed = set(data["completed"])
    world._number = data["number"]
    world.events.clear()
    world.events.extend(history)
    if not world.events or world.events[-1].number != world._number:
        raise ValueError("Event history and recovery state disagree")
    return world
