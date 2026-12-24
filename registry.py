"""Saved identities. Executable providers are selected locally, never from a save path."""
from dataclasses import dataclass, field, asdict

from automation import EXTERNAL_AGENT
from interactions import World
from resources import ResourceManager
from terrain import make_map


@dataclass
class Registration:
    id: str
    name: str
    entity: str
    provider: str
    model: str
    active: bool = True
    interval: float = 2
    feedback: dict = field(default_factory=dict)
    decision: str = ""
    memory_ids: list = field(default_factory=list)
    memory_count: int = 0
    successes: int = 0
    failures: int = 0
    sites: dict = field(default_factory=dict)
    inference_ms: float = 0
    outbox: dict = field(default_factory=dict)

    def __post_init__(self):
        if not all(isinstance(v,str) and v.strip() for v in
                   (self.id,self.name,self.entity,self.provider,self.model)):
            raise ValueError("Missing registration field")
        if type(self.active) is not bool or not 0.25 <= self.interval <= 3600:
            raise ValueError("Invalid controller configuration")
        self.status = "Connecting" if self.active else "Inactive"
        self.error = ""
        self.confirmed = bool(self.outbox and "feedback" in self.outbox)

    def record(self):
        return asdict(self)


def bind(world, agent, position=None, *, restoring=False):
    if agent.id in world.agents or any(a.entity == agent.entity for a in world.agents.values()):
        raise ValueError("Duplicate agent or entity")
    if restoring:
        entity = world.entities[agent.entity]
        if entity.control.mode != EXTERNAL_AGENT:
            raise ValueError("Saved agent ownership mismatch")
    else:
        entity = world.spawn(agent.entity, position)
        entity.owner = agent
        world.set_mode(entity.id, EXTERNAL_AGENT)
        world._event("register", entity.id, agent.name)
    world.agents[agent.id] = entity.owner = agent
    return agent


def unregister(world, agent_id):
    agent = world.agents.pop(agent_id)
    agent.active = False
    agent.status = "Removed"
    world.entities.pop(agent.entity)
    world._event("unregister", agent.entity, agent.name)


def new_world(population="llama", cycle=None, factory=World):
    resources = ResourceManager(make_map())
    if population == "demo":
        return factory.demo(resources, cycle=cycle)
    world = factory(resources, cycle=cycle)
    if population not in ("empty","qwen","llama","duo"):
        raise ValueError("Unknown population")
    if world.entities:
        return world
    if population in ("qwen","duo"):
        bind(world, Registration("agent_1", "Shivmurti", "Q1", "shivmurti", "qwen2.5:1.5b"), (5,12))
    if population in ("llama","duo"):
        bind(world, Registration("agent_2", "Indrajeet", "L1", "indarjeet", "llama3.2:1b"), (3,15))
    return world
