"""Ordered recipe registry and inventory arithmetic, independent of the display."""
from collections import Counter
from dataclasses import dataclass


def item_label(item):
    return "Wood" if item == "Log" else item


@dataclass(frozen=True)
class Recipe:
    name: str
    ingredients: tuple[tuple[str, int], ...]
    harvest: str | None = None
    units: int = 1

    def __post_init__(self):
        # Keep nested values immutable, even after a JSON round trip.
        pairs = tuple((name, count) for name, count in self.ingredients)
        object.__setattr__(self, "ingredients", pairs)
        if not isinstance(self.name, str) or not self.name.strip() or not pairs:
            raise ValueError("Recipes require a name and ingredients")
        names = set()
        for item, count in pairs:
            if not isinstance(item, str) or not item.strip() or item in names or item == self.name:
                raise ValueError("Invalid or repeated ingredient")
            if type(count) is not int or count <= 0:
                raise ValueError("Ingredient quantities must be positive integers")
            names.add(item)
        if type(self.units) is not int or self.units < 1:
            raise ValueError("Tool yield must be a positive integer")
        if self.harvest is not None and (not isinstance(self.harvest, str) or not self.harvest):
            raise ValueError("Invalid harvest item")

    def missing(self, inventory):
        return {item: count - inventory.get(item, 0) for item, count in self.ingredients
                if inventory.get(item, 0) < count}

    def produce(self, inventory):
        """Stage all changes together. Never mutate the input inventory."""
        if self.missing(inventory):
            raise ValueError("Insufficient ingredients")
        updated = Counter(inventory)
        updated.subtract(dict(self.ingredients))
        updated[self.name] += 1
        return updated


RECIPES = (
    Recipe("Stone Axe", (("Stone", 2), ("Log", 2)), "Log", 2),
    Recipe("Stone Pickaxe", (("Stone", 3), ("Log", 2)), "Stone", 2),
    Recipe("Wooden Spear", (("Log", 3), ("Stone", 1))),
    Recipe("Campfire Kit", (("Log", 3), ("Stone", 2))),
)


def registry(recipes):
    result = {}
    for recipe in recipes:
        if recipe.name in result:
            raise ValueError("Duplicate recipe name")
        result[recipe.name] = recipe
    return result


def harvest_units(recipes, inventory, item):
    """Only the strongest matching tool applies, regardless of copy count."""
    return max((r.units for r in recipes.values()
                if r.harvest == item and inventory[r.name] > 0), default=1)
