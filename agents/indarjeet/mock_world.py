"""A small deterministic grid used for local experiments and tests."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from agent import AgentState


@dataclass(frozen=True)
class ActionResult:
    success: bool
    outcome: str


class MockWorld:
    width = 6
    height = 5
    obstacles = {(1, 0), (1, 1)}
    food_tiles = {(0, 2), (4, 0)}
    water_tiles = {(3, 2), (4, 2)}
    rocks_tiles = {(2, 2)}
    _target_pattern = re.compile(r"^tile:\s*(-?\d{1,4})\s*,\s*(-?\d{1,4})$")

    def visible_tiles(self, position: tuple[int, int], radius: int = 3) -> list[dict[str, Any]]:
        x, y = position
        visible = []
        for tile_y in range(max(0, y - radius), min(self.height, y + radius + 1)):
            for tile_x in range(max(0, x - radius), min(self.width, x + radius + 1)):
                if abs(tile_x - x) + abs(tile_y - y) > radius:
                    continue
                point = (tile_x, tile_y)
                kinds = []
                if point in self.obstacles:
                    kinds.append("obstacle")
                if point in self.food_tiles:
                    kinds.append("food")
                if point in self.water_tiles:
                    kinds.append("water")
                if point in self.rocks_tiles:
                    kinds.append("rocks")
                visible.append({"position": point, "features": kinds or ["open ground"]})
        return visible

    @classmethod
    def parse_target(cls, target: str) -> tuple[int, int] | None:
        match = cls._target_pattern.fullmatch(target)
        if match is None:
            return None
        return int(match.group(1)), int(match.group(2))

    def apply_action(self, state: AgentState, decision: dict[str, Any]) -> ActionResult:
        action = decision["action"]
        target = self.parse_target(decision["target"])

        if action == "move":
            if target is None or not self._in_bounds(target):
                return ActionResult(False, "Move failed: target is not a valid grid tile.")
            if target in self.obstacles:
                return ActionResult(False, "Move failed: target is blocked by an obstacle.")
            if abs(target[0] - state.position[0]) + abs(target[1] - state.position[1]) != 1:
                return ActionResult(False, "Move failed: destination must be an adjacent tile.")
            state.position = target
            state.energy = max(0, state.energy - 2)
            return ActionResult(True, f"Moved to tile: {target[0]},{target[1]}.")

        if action == "gather":
            if target not in self.food_tiles or target != state.position:
                return ActionResult(False, "Gather failed: food must be on the current tile.")
            state.inventory.append("food")
            return ActionResult(True, "Gathered food.")

        if action == "eat":
            if "food" not in state.inventory:
                return ActionResult(False, "Eat failed: no food in inventory.")
            state.inventory.remove("food")
            state.hunger = max(0, state.hunger - 30)
            return ActionResult(True, "Ate food; hunger decreased.")

        if action == "drink":
            if target not in self.water_tiles or target != state.position:
                return ActionResult(False, "Drink failed: agent must be on a water tile.")
            state.thirst = max(0, state.thirst - 40)
            return ActionResult(True, "Drank water; thirst decreased.")

        if action == "rest":
            state.energy = min(100, state.energy + 10)
            return ActionResult(True, "Rested; energy increased.")

        if action in {"talk", "share"}:
            return ActionResult(True, f"{action.title()} action recorded.")

        return ActionResult(False, f"Unsupported action: {action}.")

    def _in_bounds(self, point: tuple[int, int]) -> bool:
        return 0 <= point[0] < self.width and 0 <= point[1] < self.height
