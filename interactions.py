"""Local, single-threaded world rules. No display or input dependencies."""
from collections import Counter, deque
from automation import AutoRules, Control, MANUAL, BASIC_AUTO, EXTERNAL_AGENT, UNASSIGNED, MODES, decide
from dataclasses import dataclass, field

from navigation import Movement, find_path, manhattan, neighbors
from simulation import Simulation
from farming import Farm, ACTIONS as FARM_ACTIONS
from survival import SurvivalRules, Vitals
from crafting import RECIPES, harvest_units, item_label, registry
from construction import BLUEPRINTS, FIRE, SHELTER, Structure, preview, storage_reason

SPAWNS = ((3, 15), (5, 12), (11, 10))
DEFAULT_AMOUNT = object()


@dataclass(frozen=True)
class Event:
    number: int
    action: str
    actor: str
    text: str
    tick: int
    day: int
    world_time: str


@dataclass(frozen=True)
class Result:
    success: bool
    reason: str | None
    changes: dict
    events: tuple[Event, ...]


@dataclass
class Entity(Vitals):
    id: str
    movement: Movement
    inventory: Counter = field(default_factory=Counter)
    inbox: deque = field(default_factory=deque)
    drunk: int = 0
    control: Control = field(default_factory=Control)

    owner: object = field(default=None, repr=False)

    def accepts(self, controller):
        if self.owner is not None:
            return controller is self.owner and self.owner.active and self.control.mode == EXTERNAL_AGENT
        return self.control.mode == controller and controller in (MANUAL,BASIC_AUTO)

    @property
    def position(self):
        return self.movement.position

    def mobile(self):
        return not (self.resting or self.incapacitated)


class Occupancy:
    """Navigation view excluding other bodies and their in-flight landing tiles."""
    def __init__(self, world, owner):
        self.world = world
        self.owner = owner

    def is_walkable(self, tile):
        if not self.world.resources.is_walkable(tile):
            return False
        for entity in self.world.entities.values():
            if entity.id == self.owner:
                continue
            motion = entity.movement
            if tile == motion.position or (motion.progress and tile == motion.path[0]):
                return False
        return True

    def at(self, tile):
        # Only terrain obstacles qualify for the adjacent-resource fallback.
        if not self.world.resources.is_walkable(tile):
            return self.world.resources.at(tile)
        return None


class World:
    def __init__(self, resources, spawns=(), cycle=None, rules=None, recipes=RECIPES,
                 blueprints=BLUEPRINTS, structures=(), farm=None, auto_rules=AutoRules()):
        self.auto_rules = auto_rules
        self.farm = farm if farm is not None else Farm()
        self.recipes = registry(recipes)
        self.blueprints = registry(blueprints)
        self.structures = {}
        for structure in structures:
            resources.place(structure)
            self.structures[structure.tiles[0]] = structure
        self.rules = rules or SurvivalRules()
        self.clock = cycle if isinstance(cycle,Simulation) else Simulation() if cycle is None else Simulation(cycle)
        self.resources = resources
        self.entities = {}
        self.agents = {}
        self.events = deque(maxlen=80)
        self.event_sink = None
        self._completed = set()
        self._number = 0
        for index, pos in enumerate(spawns, 1):
            key = f"E{index}"
            view = Occupancy(self, key)
            # Existing buildings can legitimately separate previously connected characters.
            if not view.is_walkable(pos) or (not self.structures and find_path(resources, spawns[0], pos) is None):
                raise ValueError("Spawn must be free, walkable and connected")
            self.spawn(key, pos)
        self._event("spawn", "World", f"{len(self.entities)} entities ready")

    @classmethod
    def demo(cls, resources, **kwargs):
        return cls(resources, SPAWNS, **kwargs)

    def spawn(self, key, pos):
        if not key or key in self.entities:
            raise ValueError("Invalid or duplicate entity ID")
        view = Occupancy(self, key)
        entity = Entity(key, Movement(view, pos),
                        hunger=self.rules.points(self.rules.initial_hunger),
                        thirst=self.rules.points(self.rules.initial_thirst),
                        energy=self.rules.maximum, health=self.rules.maximum)
        entity.movement.can_move = entity.mobile
        entity.movement.accepts = entity.accepts
        self.entities[key] = entity
        return entity

    def _event(self, action, actor, text):
        self._number += 1
        event = Event(self._number, action, actor, text, self.clock.tick,
                      self.clock.day, self.clock.world_time)
        self.events.append(event)
        if self.event_sink is not None:
            self.event_sink(event)
        return event

    def update(self, seconds):
        self.clock.advance(seconds, self._move, self.resources, self._event, self._tick)

    def set_mode(self, actor, mode):
        if mode not in MODES:
            raise ValueError("Unknown control mode")
        e = self.entities[actor]
        if e.owner is not None and mode != EXTERNAL_AGENT:
            raise ValueError("Registered entity has exclusive external ownership")
        # Legacy callers could reserve an unowned character, disabling input.
        if mode == EXTERNAL_AGENT and e.owner is None:
            mode = UNASSIGNED
        if mode == e.control.mode:
            return
        if e.movement.path:
            e.movement.finish_step()
        e.control = Control(mode=mode,explore_at=self.clock.tick+1)
        self._event("control",actor,MODES[mode])

    def _tick(self):
        self.farm.tick(self.clock.weather == "Rainy", self._event)
        for entity in self.entities.values():
            bonus = self.effects(entity.id)["rest_multiplier"] if entity.resting else 1
            for notice in entity.tick_survival(self.rules, bonus):
                self._event("survival", entity.id, notice)
            if entity.incapacitated and entity.movement.status != "Incapacitated":
                entity.movement.stop("Incapacitated")
                self._finish_route(entity)
        for entity in self.entities.values():
            if entity.control.mode == BASIC_AUTO:
                decide(self,entity)

    def _move(self, seconds):
        for entity in self.entities.values():
            motion = entity.movement
            if not motion.path:
                continue
            previous = entity.position
            steps = motion.update(seconds)
            if steps and self.structures:
                self._effect_events(entity, self._effects_at(previous))
            if steps and entity.spend(self.rules, steps*self.rules.walk_cost):
                self._event("survival",entity.id,"Low energy")
            if not motion.path:
                self._event("move", entity.id, motion.status)
                self._finish_route(entity)

    @staticmethod
    def _finish_route(entity):
        owner = entity.owner
        if owner and owner.feedback.get("target"):
            status = entity.movement.status
            owner.feedback = dict(success=status=="Arrived",reason=status)
            entity.control.last = status
            if status=="Arrived":
                owner.successes += 1
            else:
                owner.failures += 1

    def nearby_resources(self, actor, radius=3):
        x, y = self.entities[actor].position
        return tuple(r for row in range(y-radius, y+radius+1)
                     for col in range(x-radius, x+radius+1)
                     if manhattan((x,y), (col,row)) <= radius
                     if (r := self.resources.at((col,row))) is not None)

    def nearby_entities(self, actor, radius=3):
        origin = self.entities[actor].position
        return {key: e.position for key,e in self.entities.items()
                if key != actor and manhattan(origin, e.position) <= radius}

    def walkable_neighbors(self, actor):
        entity = self.entities[actor]
        return tuple(neighbors(entity.movement.world, entity.position))

    def build_preview(self, actor, item, target):
        return preview(self, actor, item, target)

    def farm_reason(self, actor, action, target, item=None):
        return self.farm.reason(self, actor, action, target, item)

    def _effects_at(self, pos):
        warm = any(s.kind == FIRE and manhattan(pos,p) <= 2 for p,s in self.structures.items())
        sheltered = pos in self.structures and self.structures[pos].kind == SHELTER
        return dict(warm=warm, sheltered=sheltered,
                    rest_multiplier=1 + 0.5*warm + sheltered)

    def effects(self, actor):
        return self._effects_at(self.entities[actor].position)

    def _effect_events(self, entity, before):
        after = self.effects(entity.id)
        result = []
        for key,on,off in (("warm","Near campfire","Left warmth"),
                           ("sheltered","Entered shelter","Left shelter")):
            if before[key] != after[key]:
                result.append(self._event("structure", entity.id, on if after[key] else off))
        return result

    def observe(self, actor, radius=3):
        if type(radius) is not int or radius < 0:
            raise ValueError("Expected a nonnegative integer radius")
        return dict(position=self.entities[actor].position,
                    mode=self.entities[actor].control.mode, goal=self.entities[actor].control.goal,
                    plots=[plot.observe(pos, self.farm.rules)
                           for pos, plot in self.farm.plots.items()
                           if manhattan(self.entities[actor].position, pos) <= radius],
                    effects=self.effects(actor),
                    structures=[s.record() for s in self.structures.values()
                                if any(manhattan(self.entities[actor].position,p) <= radius for p in s.tiles)],
                    inventory=dict(self.entities[actor].inventory),
                    survival=self.entities[actor].vitals(),
                    resources=self.nearby_resources(actor, radius),
                    entities=self.nearby_entities(actor, radius),
                    walkable=self.walkable_neighbors(actor))

    def accessible_resources(self, actor, action="collect", amount=1):
        """Eligible sources in distance order, then row and column. No side effects."""
        if action not in ("collect", "drink"):
            raise ValueError("Expected collect or drink")
        if not isinstance(actor, str) or actor not in self.entities:
            return ()
        origin = self.entities[actor].position
        candidates = (r for r in self.nearby_resources(actor, 1)
                      if self.resource_reason(actor, action, r.position, amount) is None)
        return tuple(sorted(candidates, key=lambda r: manhattan(origin, r.position)))

    def resource_target(self, actor, action, preferred=None, amount=1):
        """Prefer an eligible explicit tile, otherwise use the nearest valid source."""
        eligible = self.accessible_resources(actor, action, amount)
        if not eligible:
            return None
        return next((r.position for r in eligible if r.position == preferred),
                    eligible[0].position)

    def resource_reason(self, actor, action, target, amount=1):
        """Read-only preview shared with collection and drinking."""
        if not self.clock.running:
            return "Paused"
        if not isinstance(actor, str) or actor not in self.entities:
            return "Unknown entity"
        if type(amount) is not int or amount <= 0:
            return "Invalid quantity"
        if self.entities[actor].incapacitated:
            return "Incapacitated"
        if self.entities[actor].resting:
            return "Stop resting first"
        source = self.resources.at(target)
        if source is None:
            return "No resource"
        entity = self.entities[actor]
        if entity.movement.path:
            return "Stop moving first"
        if manhattan(entity.position, target) > 1:
            return "Out of reach"
        if action == "drink" and source.resource_type != "Water":
            return "Water required"
        if amount > source.quantity:
            return "Insufficient stock"
        return None

    def craft_reason(self, actor, item):
        """Return the first blocking condition for the menu and the command API."""
        if not self.clock.running:
            return "Paused"
        if not isinstance(actor, str) or actor not in self.entities:
            return "Unknown entity"
        entity = self.entities[actor]
        if entity.incapacitated:
            return "Incapacitated"
        if entity.resting:
            return "Stop resting first"
        if entity.movement.path:
            return "Stop moving first"
        if not isinstance(item, str) or item not in self.recipes:
            return "Unknown recipe"
        if self.recipes[item].missing(entity.inventory):
            return "Missing ingredients"
        return None

    def interact(self, request_id, actor, action, target=None, *, amount=DEFAULT_AMOUNT, item=None,
                 text=None, nearby=False, controller=MANUAL):
        """Omit amount to use a tool. Explicit quantities are exact. Craft one per command."""
        automatic_yield = amount is DEFAULT_AMOUNT
        if automatic_yield:
            amount = 1
        if not self.clock.running:
            return Result(False, "Paused", {}, ())
        def reject(reason):
            event = self._event("rejected", str(actor), reason)
            return Result(False, reason, {}, (event,))

        if not isinstance(request_id, str) or not request_id.strip():
            return reject("Invalid request ID")
        if request_id in self._completed:
            return reject("Duplicate request")
        if not isinstance(actor, str) or actor not in self.entities:
            return reject("Unknown entity")
        entity = self.entities[actor]
        if not entity.accepts(controller):
            return reject("Control mode mismatch")
        if entity.incapacitated:
            return reject("Incapacitated")
        if entity.resting and action != "rest":
            return reject("Stop resting first")
        if action != "message" and (type(amount) is not int or amount <= 0):
            return reject("Invalid quantity")
        cost = 0
        previous_effects = {}
        if action in FARM_ACTIONS:
            if amount != 1:
                return reject("One farm action at a time")
            reason = self.farm_reason(actor, action, target, item)
            if reason:
                return reject(reason)
            changes, summary = self.farm.apply(self, actor, action, target, item)
            cost = self.farm.rules.energy
        elif action == "build":
            if amount != 1:
                return reject("Build one at a time")
            plan = self.build_preview(actor,item,target)
            if plan.reason:
                return reject(plan.reason)
            costs = dict(self.blueprints[item].ingredients)
            bag = entity.inventory.copy()
            bag.subtract(costs)
            building = Structure(item,plan.tiles,actor,plan.vertical)
            previous_effects = {key:self.effects(key) for key in self.entities}
            self.resources.place(building)
            self.farm.plots.pop(target, None)  # Reclaim harvested ground.
            self.structures[target] = building
            entity.inventory = bag
            changes = {"structure":building.record(),
                       "inventory":{actor:{k:bag[k] for k in costs}}}
            summary = f"Built {item} at {target}"
        elif action in ("deposit","withdraw"):
            reason = storage_reason(self,entity,target,item,amount,action)
            if reason:
                return reject(reason)
            chest = self.structures[target]
            delta = amount if action == "deposit" else -amount
            entity.inventory[item] -= delta
            chest.inventory[item] += delta
            changes = {"inventory":{actor:{item:entity.inventory[item]}},
                       "structure":chest.record()}
            verb = "Deposited" if delta > 0 else "Withdrew"
            summary = f"{verb} {amount} {item_label(item)} at {target}"
        elif action == "craft":
            if amount != 1:
                return reject("Craft one at a time")
            name = item if item is not None else target
            reason = self.craft_reason(actor, name)
            if reason:
                return reject(reason)
            recipe = self.recipes[name]
            updated = recipe.produce(entity.inventory)
            balances = {key: updated[key] for key, _ in recipe.ingredients}
            balances[name] = updated[name]
            changes = {"inventory": {actor: balances}}
            entity.inventory = updated
            summary = f"Crafted {name}"
        elif action == "rest":
            if entity.movement.path:
                return reject("Stop moving first")
            entity.resting = not entity.resting
            summary = "Rest started" if entity.resting else "Rest ended"
            changes = {}
        elif action == "eat":
            if entity.movement.path:
                return reject("Stop moving first")
            if item not in ("Apple","Berry","Grain"):
                return reject("Select fruit or grain")
            if entity.inventory[item] < amount:
                return reject("Item unavailable")
            if entity.hunger <= 0:
                return reject("Already full")
            entity.inventory[item] -= amount
            relief = {"Apple":self.rules.apple, "Berry":self.rules.berry,
                      "Grain":self.rules.grain}[item]
            entity.relieve(self.rules, food=relief*amount)
            changes = {"inventory": {actor: {item: entity.inventory[item]}}}
            summary = f"Ate {amount} {item}"
        elif action in ("collect", "drink"):
            if nearby:
                target = self.resource_target(actor, action, target, amount)
                if target is None:
                    if entity.movement.path:
                        return reject("Stop moving first")
                    if any(action == "collect" or r.resource_type == "Water"
                           for r in self.nearby_resources(actor, 1)):
                        return reject("Insufficient stock")
                    return reject("No adjacent water" if action == "drink" else "No nearby resource")
            reason = self.resource_reason(actor, action, target, amount)
            if reason:
                return reject(reason)
            source = self.resources.at(target)
            quantity = amount
            if action == "collect" and automatic_yield:
                units = harvest_units(self.recipes, entity.inventory, source.item_name)
                quantity = min(units, source.quantity)
            updated = self.resources.collect(target, quantity)
            changes = {"stock": {source.id: updated.quantity}}
            if action == "drink":
                entity.drunk += amount
                entity.relieve(self.rules, water=self.rules.water*amount)
                changes["drunk"] = {actor: entity.drunk}
                summary = f"Drank {amount} water"
            else:
                item = source.item_name
                cost = self.rules.collect_cost * amount
                entity.inventory[item] += quantity
                changes["inventory"] = {actor: {item: entity.inventory[item]}}
                summary = f"Collected {quantity} {item_label(item)}"
        elif action in ("transfer", "message"):
            if not isinstance(target, str) or target not in self.entities or target == actor:
                return reject("Invalid recipient")
            other = self.entities[target]
            if other.incapacitated:
                return reject("Recipient incapacitated")
            if action == "message":
                if not isinstance(text, str) or not text.strip() or len(text) > 256:
                    return reject("Invalid message")
                other.inbox.append((actor, text))
                changes = {"delivered": (actor, target, text)}
                summary = f"To {target}: {text}"
            else:
                if other.resting:
                    return reject("Recipient resting")
                if entity.movement.path or other.movement.path:
                    return reject("Stop moving first")
                if manhattan(entity.position, other.position) != 1:
                    return reject("Recipient out of reach")
                if not isinstance(item, str) or entity.inventory[item] < amount:
                    return reject("Item unavailable")
                entity.inventory[item] -= amount
                cost = self.rules.transfer_cost * amount
                other.inventory[item] += amount
                changes = {"inventory": {key: {item: self.entities[key].inventory[item]}
                                         for key in (actor, target)}}
                summary = f"Gave {amount} {item} to {target}"
        else:
            return reject("Unknown action")
        self._completed.add(request_id)
        low_energy = entity.spend(self.rules, cost)
        if action != "message":
            changes["survival"] = {actor: entity.vitals()}
        events = [self._event(action, actor, summary)]
        for key,before in previous_effects.items():
            events.extend(self._effect_events(self.entities[key],before))
        if low_energy:
            events.append(self._event("survival", actor, "Low energy"))
        return Result(True, None, changes, tuple(events))

    def debug_collect(self, tile):
        """Manual stock edit only. Never credits an entity."""
        if not self.clock.running:
            return Result(False, "Paused", {}, ())
        source = self.resources.at(tile)
        if not source or source.depleted:
            event = self._event("rejected", "Debug", "No stock")
            return Result(False, event.text, {}, (event,))
        updated = self.resources.collect(tile)
        event = self._event("debug", "Debug", f"Removed 1 {source.item_name}")
        return Result(True, None, {"stock": {source.id: updated.quantity}}, (event,))
