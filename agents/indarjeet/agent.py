"""Neutral state model for the standalone Smallville agent_2."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AgentState:
    agent_id: str = "agent_2"
    hunger: int = 50
    thirst: int = 50
    energy: int = 80
    health: int = 100
    position: tuple[int, int] = (0, 0)
    inventory: list[str] | dict[str, int] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    goals: list[str] = field(default_factory=list)
    plan: str = ""

    def to_dict(self) -> dict[str, Any]:
        state = asdict(self)
        state["position"] = list(self.position)
        return state
