"""Versioned, JSON-safe snapshot. No executable serialization."""
from dataclasses import asdict, replace

from interactions import World
from automation import AutoRules, Control, EXTERNAL_AGENT, UNASSIGNED
from farming import Farm
from environment import Calendar
from resources import ResourceManager
from simulation import Cycle
from survival import SurvivalRules, Vitals
from crafting import Recipe, RECIPES
from construction import BLUEPRINTS, Blueprint, Structure


# Only unmarked saves using the entire former factory preset should adopt
# the new pacing. Never merge individual defaults into a customized ruleset.
PREVIOUS_SURVIVAL = SurvivalRules(
    maximum=100, initial_hunger=20, initial_thirst=25, severe=80, low=20,
    hunger_rate=.125, thirst_rate=.25, walk_cost=1, collect_cost=2,
    transfer_cost=1, apple=25, berry=10, grain=15, water=30, rest_rate=2,
    grace_seconds=60, hunger_damage=.125, thirst_damage=.25,
)


def snapshot(world):
    c, r = world.clock, world.resources
    entities = []
    for e in world.entities.values():
        m = e.movement
        entities.append(dict(id=e.id, inventory=dict(e.inventory), inbox=list(e.inbox),
                             control=asdict(e.control),
                             survival=e.vitals(),
                             drunk=e.drunk, position=m.position, speed=m.speed,
                             path=list(m.path), progress=m.progress, facing=m.facing,
                             destination=m.destination, status=m.status))
    return dict(version=2, agents=[a.record() for a in world.agents.values()], rules=asdict(world.rules), grid=r.grid, intervals=r.rates,
                survival_balance=2,
                auto_rules=asdict(world.auto_rules),
                calendar=world.clock.record() if isinstance(world.clock,Calendar) else None,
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
    spawns = ()
    rules = SurvivalRules()
    if data["version"] == 2:
        saved_rules = data["rules"]
        if "survival_balance" in data or saved_rules != asdict(PREVIOUS_SURVIVAL):
            rules = SurvivalRules(**saved_rules)
    recipes = [Recipe(**row) for row in data["recipes"]] if "recipes" in data else RECIPES
    blueprints = [Blueprint(**b) for b in data["blueprints"]] if "blueprints" in data else BLUEPRINTS
    structures = [Structure.load(row) for row in data.get("structures", [])]
    clock = Calendar(**data["calendar"]) if data.get("calendar") else Cycle(**data["cycle"])
    world = World(r, spawns, clock, rules, recipes, blueprints, structures,
                  Farm.load(data.get("farm", {})), AutoRules(**data.get("auto_rules",{})))
    for saved in data["entities"]:
        e = world.spawn(saved["id"], tuple(saved["position"]))
        e.control = Control.load(saved.get("control",{}))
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
    from registry import Registration, bind
    for row in data.get("agents", []):
        bind(world, Registration(**row), restoring=True)
    for e in world.entities.values():
        if e.owner is None and e.control.mode==EXTERNAL_AGENT:
            e.control.mode = UNASSIGNED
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
