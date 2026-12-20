"""Local, single-threaded world rules. No display or input dependencies."""
from collections import Counter, deque
from dataclasses import dataclass, field

from navigation import Movement, find_path, manhattan, neighbors
from simulation import Simulation

SPAWNS = ((3, 15), (5, 12), (11, 10))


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
class Entity:
    id: str
    movement: Movement
    inventory: Counter = field(default_factory=Counter)
    inbox: deque = field(default_factory=deque)
    drunk: int = 0

    @property
    def position(self):
        return self.movement.position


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
    def __init__(self, resources, spawns=SPAWNS, cycle=None):
        self.clock = Simulation() if cycle is None else Simulation(cycle)
        self.resources = resources
        self.entities = {}
        self.events = deque(maxlen=80)
        self.event_sink = None
        self._completed = set()
        self._number = 0
        for index, pos in enumerate(spawns, 1):
            key = f"E{index}"
            view = Occupancy(self, key)
            if not view.is_walkable(pos) or find_path(resources, spawns[0], pos) is None:
                raise ValueError("Spawn must be free, walkable and connected")
            self.entities[key] = Entity(key, Movement(view, pos))
        self._event("spawn", "World", f"{len(self.entities)} entities ready")

    def _event(self, action, actor, text):
        self._number += 1
        event = Event(self._number, action, actor, text, self.clock.tick,
                      self.clock.day, self.clock.world_time)
        self.events.append(event)
        if self.event_sink is not None:
            self.event_sink(event)
        return event

    def update(self, seconds):
        self.clock.advance(seconds, self._move, self.resources, self._event)

    def _move(self, seconds):
        for entity in self.entities.values():
            motion = entity.movement
            moving = bool(motion.path)
            motion.update(seconds)
            if moving and not motion.path:
                self._event("move", entity.id, motion.status)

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

    def observe(self, actor, radius=3):
        if type(radius) is not int or radius < 0:
            raise ValueError("Expected a nonnegative integer radius")
        return dict(position=self.entities[actor].position,
                    resources=self.nearby_resources(actor, radius),
                    entities=self.nearby_entities(actor, radius),
                    walkable=self.walkable_neighbors(actor))

    def resource_reason(self, actor, action, target, amount=1):
        """Read-only preview shared with collection and drinking."""
        if not self.clock.running:
            return "Paused"
        if not isinstance(actor, str) or actor not in self.entities:
            return "Unknown entity"
        if type(amount) is not int or amount <= 0:
            return "Invalid quantity"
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

    def interact(self, request_id, actor, action, target, *, amount=1, item=None, text=None):
        """One command per unique request ID. Targets are tiles or recipient IDs."""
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
        if action != "message" and (type(amount) is not int or amount <= 0):
            return reject("Invalid quantity")
        if action in ("collect", "drink"):
            reason = self.resource_reason(actor, action, target, amount)
            if reason:
                return reject(reason)
            source = self.resources.at(target)
            updated = self.resources.collect(target, amount)
            changes = {"stock": {source.id: updated.quantity}}
            if action == "drink":
                entity.drunk += amount
                changes["drunk"] = {actor: entity.drunk}
                summary = f"Drank {amount} water"
            else:
                item = source.item_name
                entity.inventory[item] += amount
                changes["inventory"] = {actor: {item: entity.inventory[item]}}
                summary = f"Collected {amount} {item}"
        elif action in ("transfer", "message"):
            if not isinstance(target, str) or target not in self.entities or target == actor:
                return reject("Invalid recipient")
            other = self.entities[target]
            if action == "message":
                if not isinstance(text, str) or not text.strip() or len(text) > 256:
                    return reject("Invalid message")
                other.inbox.append((actor, text))
                changes = {"delivered": (actor, target, text)}
                summary = f"To {target}: {text}"
            else:
                if entity.movement.path or other.movement.path:
                    return reject("Stop moving first")
                if manhattan(entity.position, other.position) != 1:
                    return reject("Recipient out of reach")
                if not isinstance(item, str) or entity.inventory[item] < amount:
                    return reject("Item unavailable")
                entity.inventory[item] -= amount
                other.inventory[item] += amount
                changes = {"inventory": {key: {item: self.entities[key].inventory[item]}
                                         for key in (actor, target)}}
                summary = f"Gave {amount} {item} to {target}"
        else:
            return reject("Unknown action")
        self._completed.add(request_id)
        return Result(True, None, changes, (self._event(action, actor, summary),))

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
