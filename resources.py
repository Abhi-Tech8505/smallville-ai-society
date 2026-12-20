"""Resource snapshots indexed by zero-based (column, row) coordinates."""
from dataclasses import dataclass, replace


# Terrain -> resource type, item, capacity, walkability.
SOURCES = {
    "Fruit tree": ("Food", "Apple", 5, False),
    "Berry bush": ("Food", "Berry", 3, True),
    "Woodland": ("Wood", "Log", 8, False),
    "River": ("Water", "Water", 20, False),
    "Rock": ("Stone", "Stone", 6, False),
}

# World ticks per unit. None disables renewal.
REGEN_SECONDS = {"Fruit tree": 120, "Berry bush": 60, "Woodland": 600,
                 "River": 10, "Rock": None}


@dataclass(frozen=True, slots=True)
class Resource:
    id: str
    resource_type: str
    item_name: str
    position: tuple[int, int]
    quantity: int
    max_quantity: int
    walkable: bool

    def __post_init__(self):
        if (type(self.quantity) is not int or type(self.max_quantity) is not int
                or self.max_quantity <= 0 or not 0 <= self.quantity <= self.max_quantity):
            raise ValueError("Invalid quantity or capacity")

    @property
    def depleted(self):
        return self.quantity == 0


class ResourceManager:
    def __init__(self, grid, intervals=None):
        self._resources = {}
        self.footprints = {}
        self._grass = set()
        self._intervals = {}
        self._remaining = {}
        rates = REGEN_SECONDS | (intervals or {})
        self.grid = grid
        self.rates = rates
        for y, row in enumerate(grid):
            for x, terrain in enumerate(row):
                if terrain == "Meadow":
                    self._grass.add((x, y))
                    continue
                category, item, capacity, walkable = SOURCES[terrain]
                interval = rates[terrain]
                if interval is not None:
                    if type(interval) is not int or interval < 1:
                        raise ValueError("Regeneration requires positive ticks or None")
                    self._intervals[x,y] = interval
                self._resources[x, y] = Resource(
                    f"R-{x+1:02}-{y+1:02}", category, item, (x, y),
                    capacity, capacity, walkable)

    @staticmethod
    def _valid(position):
        return (isinstance(position, tuple) and len(position) == 2
                and all(type(v) is int for v in position))

    def at(self, position):
        return self._resources.get(position) if self._valid(position) else None

    def valid_position(self, position):
        return self._valid(position) and (position in self._grass or position in self._resources)

    def structure_at(self, position):
        return self.footprints.get(position) if self._valid(position) else None

    def place(self, structure):
        if not structure.tiles or any(not self.valid_position(p) or p in self.footprints
                                      for p in structure.tiles):
            raise ValueError("Invalid or overlapping structure")
        self.footprints.update(dict.fromkeys(structure.tiles, structure))

    def is_walkable(self, position):
        structure = self.structure_at(position)
        if structure:
            return structure.walkable
        resource = self.at(position)
        if resource:
            return resource.walkable
        return self._valid(position) and position in self._grass

    def collect(self, position, amount=1):
        """Return the updated snapshot. Rejected requests leave stock unchanged."""
        resource = self.at(position)
        if resource is None:
            raise ValueError("No resource at this position")
        if type(amount) is not int or amount <= 0 or amount > resource.quantity:
            raise ValueError("Request must be a positive integer within available stock")
        updated = replace(resource, quantity=resource.quantity - amount)
        self._resources[position] = updated
        if position in self._intervals:
            self._remaining.setdefault(position, self._intervals[position])
        return updated

    def regenerate(self):
        """Advance only non-full renewable sources by one world tick."""
        restored = []
        for pos in tuple(self._remaining):
            self._remaining[pos] -= 1
            if self._remaining[pos]:
                continue
            source = self._resources[pos]
            updated = replace(source, quantity=min(source.quantity+1, source.max_quantity))
            self._resources[pos] = updated
            restored.append(updated)
            if updated.quantity == updated.max_quantity:
                del self._remaining[pos]
            else:
                self._remaining[pos] = self._intervals[pos]
        return restored

    def depleted_positions(self):
        return {p for p, resource in self._resources.items() if resource.depleted}
