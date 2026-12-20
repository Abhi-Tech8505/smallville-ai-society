"""Blueprints, footprints and storage. No renderer or input dependencies."""
from collections import Counter
from dataclasses import dataclass, field

from crafting import Recipe
from navigation import manhattan

FIRE = "Campfire"
SHELTER = "Basic Shelter"
BRIDGE = "Wooden Bridge"
CHEST = "Storage Chest"


@dataclass(frozen=True)
class Blueprint:
    name: str
    ingredients: tuple[tuple[str, int], ...]

    def __post_init__(self):
        if self.name not in (FIRE, SHELTER, BRIDGE, CHEST):
            raise ValueError("Unsupported building type")
        validated = Recipe(self.name, self.ingredients)
        object.__setattr__(self, "ingredients", validated.ingredients)


BLUEPRINTS = (
    Blueprint(FIRE, (("Campfire Kit", 1),)),
    Blueprint(SHELTER, (("Log", 6), ("Stone", 2))),
    Blueprint(BRIDGE, (("Log", 5),)),
    Blueprint(CHEST, (("Log", 3), ("Stone", 1))),
)


@dataclass
class Structure:
    kind: str
    tiles: tuple[tuple[int, int], ...]
    builder: str
    vertical: bool = False
    inventory: Counter = field(default_factory=Counter)

    @property
    def walkable(self):
        return self.kind in (BRIDGE, SHELTER)

    def record(self):
        return dict(kind=self.kind, tiles=self.tiles, builder=self.builder,
                    vertical=self.vertical, inventory=dict(self.inventory))

    @classmethod
    def load(cls, row):
        return cls(row["kind"], tuple(map(tuple, row["tiles"])), row["builder"],
                   row["vertical"], Counter(row["inventory"]))


@dataclass(frozen=True)
class Placement:
    tiles: tuple = ()
    reason: str | None = None
    vertical: bool = False


def terrain(resources, pos):
    if not resources.valid_position(pos):
        return None
    x,y = pos
    return resources.grid[y][x]


def preview(world, actor, kind, target):
    """Return the entire footprint, including invalid spans, without side effects."""
    r = world.resources
    if not isinstance(actor,str) or actor not in world.entities:
        return Placement(reason="Unknown entity")
    if not isinstance(kind,str) or kind not in world.blueprints:
        return Placement(reason="Unknown blueprint")
    e = world.entities[actor]
    ground = terrain(r,target)
    if ground is None:
        return Placement(reason="Outside map")
    if manhattan(e.position,target) != 1:
        return Placement((target,), "Choose an adjacent tile")
    dx,dy = target[0]-e.position[0], target[1]-e.position[1]
    cells = [target]
    reason = None
    if kind == BRIDGE:
        if ground != "River" or terrain(r,e.position) == "River":
            return Placement((target,), "Start at a riverbank")
        x,y = target
        while terrain(r,(x+dx,y+dy)) == "River":
            x,y = x+dx,y+dy
            cells.append((x,y))
        if not r.is_walkable((x+dx,y+dy)):
            reason = "No clear far bank"
    elif ground != "Meadow":
        reason = "Requires clear meadow"
    if any(pos in r.footprints for pos in cells):
        reason = "Already built here"
    if any(p in world.farm.plots and not world.farm.plots[p].harvested for p in cells):
        reason = "Crop growing here"
    for other in world.entities.values():
        m = other.movement
        if other.position in cells or (m.path and m.path[0] in cells):
            reason = "Occupied or reserved"
    if not world.clock.running:
        reason = "Paused"
    elif e.incapacitated:
        reason = "Incapacitated"
    elif e.resting:
        reason = "Stop resting first"
    elif e.movement.path:
        reason = "Stop moving first"
    elif not reason and any(e.inventory[k] < n for k,n in world.blueprints[kind].ingredients):
        reason = "Missing materials"
    return Placement(tuple(cells),reason,kind == BRIDGE and dy != 0)


def storage_reason(world, entity, target, item, amount, action):
    if entity.movement.path:
        return "Stop moving first"
    chest = world.resources.structure_at(target)
    if not chest or chest.kind != CHEST:
        return "Choose a storage chest"
    if manhattan(entity.position,target) != 1:
        return "Chest out of reach"
    source = entity.inventory if action == "deposit" else chest.inventory
    if not isinstance(item,str) or source[item] < amount:
        return "Item unavailable"
    return None
