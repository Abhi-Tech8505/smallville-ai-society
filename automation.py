"""Deterministic survival rules. No display, wall clock or external controllers."""
from collections import deque
from dataclasses import dataclass, field

from navigation import DIRECTIONS, manhattan, neighbors

MANUAL = "MANUAL"
BASIC_AUTO = "BASIC_AUTO"
EXTERNAL_AGENT = "EXTERNAL_AGENT"
UNASSIGNED = "UNASSIGNED"
MODES = {MANUAL:"Manual", BASIC_AUTO:"Basic Auto", EXTERNAL_AGENT:"External",
         UNASSIGNED:"Unassigned"}
IDLE, FOOD, WATER, REST, EXPLORE = "Idle", "Seeking Food", "Seeking Water", "Resting", "Exploring"
EDIBLE = ("Apple", "Grain", "Berry")


@dataclass(frozen=True)
class AutoRules:
    thirst: int = 60
    hunger: int = 60
    satisfied: int = 45
    critical: int = 75
    tired: int = 30
    recovered: int = 80
    radius: int = 4
    explore_interval: int = 45
    retry_ticks: int = 8
    action_interval: int = 1

    def __post_init__(self):
        if (any(type(n) is not int for n in vars(self).values())
                or not 0 <= self.tired < self.recovered <= 100
                or not 0 <= self.satisfied < min(self.thirst,self.hunger)
                or not max(self.thirst,self.hunger) <= self.critical <= 100
                or self.radius < 0 or min(self.explore_interval,self.retry_ticks,self.action_interval)<1):
            raise ValueError("Invalid automation thresholds or intervals")


@dataclass
class Control:
    mode: str = MANUAL
    goal: str = IDLE
    target: tuple | None = None
    last: str = "No action yet"
    next_tick: int = 0
    explore_at: int = 0
    outings: int = 0
    retry: dict = field(default_factory=dict)
    needs: list = field(default_factory=list)

    @classmethod
    def load(cls, row):
        state = cls(**row)
        if state.target is not None:
            state.target = tuple(state.target)
        if state.mode not in MODES:
            raise ValueError("Unknown control mode")
        return state


def sites(world, entity, limit=None):
    """Breadth-first ordering by actual walking distance. A* executes the chosen route."""
    view = entity.movement.world
    reserved = {other.movement.destination for other in world.entities.values()
                if other is not entity and other.movement.path}
    seen = {entity.position}
    queue = deque([(entity.position,0)])
    while queue:
        pos, distance = queue.popleft()
        if pos not in reserved or not distance:
            yield pos
        if limit is None or distance < limit:
            for p in neighbors(view,pos):
                if p not in seen:
                    seen.add(p)
                    queue.append((p,distance+1))


def source(world, entity, need):
    for x,y in sites(world,entity):
        for dx,dy in DIRECTIONS:
            pos = (x+dx,y+dy)
            r = world.resources.at(pos)
            if r and r.quantity and r.resource_type == need:
                return (x,y),pos
    return None


def step_aside(world, entity):
    """Free a shared interaction tile for an adjacent character waiting on a retry."""
    for other in world.entities.values():
        state = other.control
        if (state.mode != BASIC_AUTO or not state.retry or other.incapacitated
                or other.resting or other.movement.path
                or manhattan(entity.position,other.position) != 1):
            continue
        for goal,kind in ((WATER,"Water"),(FOOD,"Food")):
            if goal not in state.needs or state.retry.get(goal,-1) < world.clock.tick:
                continue
            if not any(r.resource_type == kind and r.quantity and r.position != entity.position
                       for r in world.nearby_resources(entity.id,1)):
                continue
            # A different bank or tree may have become available since the last search.
            if source(world,other,kind) is None:
                return next((p for p in sites(world,entity,1) if p != entity.position),None)
    return None


def priorities(world, entity):
    s, rules = entity.control, world.auto_rules
    points = world.rules.points
    for goal,value,start in ((WATER,entity.thirst,rules.thirst),(FOOD,entity.hunger,rules.hunger)):
        if value >= points(start) and goal not in s.needs:
            s.needs.append(goal)
        elif value <= points(rules.satisfied) and goal in s.needs:
            s.needs.remove(goal)
    if (entity.energy <= points(rules.tired) or entity.resting) and REST not in s.needs:
        s.needs.append(REST)
    if entity.energy >= points(rules.recovered) and REST in s.needs:
        s.needs.remove(REST)
    critical = points(rules.critical)
    order = []
    if entity.thirst >= critical:
        order.append(WATER)
    if entity.hunger >= critical:
        order.append(FOOD)
    if entity.resting:
        order.append(REST)
    order.extend((WATER,FOOD,REST))
    return [g for g in dict.fromkeys(order) if g in s.needs and
            world.clock.tick >= s.retry.get(g,0)]


def decide(world, entity):
    s, rules, now = entity.control, world.auto_rules, world.clock.tick
    if s.mode != BASIC_AUTO:
        return
    if entity.incapacitated:
        s.goal, s.target = IDLE, None
        return
    if now < s.next_tick:
        return
    motion = entity.movement
    goals = priorities(world,entity)
    if motion.path:
        # Finish a step already in flight, but drop a lower priority route.
        if not goals or goals[0] == s.goal:
            return
        motion.finish_step()
        if motion.path:
            return
    s.next_tick = now + rules.action_interval
    s.target = None

    def wait(goal):
        s.retry[goal] = now + rules.retry_ticks
        s.last = "Waiting for a route or stock"
        s.goal = IDLE

    def act(action, pos=None, item=None):
        # One command per character per tick, including after a snapshot reload.
        result = world.interact(f"basic:{entity.id}:{now}", entity.id, action,
                                pos, item=item, controller=BASIC_AUTO)
        if not result.success:
            wait(s.goal)
            s.last = result.reason
        else:
            s.last = result.events[0].text
            s.target = pos
            # Release the need before the next survival tick raises it again.
            if action in ("eat", "drink"):
                level = entity.hunger if action == "eat" else entity.thirst
                if level <= world.rules.points(rules.satisfied):
                    s.needs.remove(s.goal)

    def walk(dest, target):
        if motion.navigate(dest,controller=BASIC_AUTO):
            s.target = target
            s.last = f"Route to {dest[0]+1}, {dest[1]+1}"
        else:
            wait(s.goal)

    if entity.resting and REST not in s.needs:
        s.goal = IDLE
        act("rest")
        return

    for goal in goals:
        s.goal = goal
        if goal == REST:
            if entity.resting:
                return
            if world.structures:
                # Prefer shelter or fire within a short walk, including the present tile.
                best, score = entity.position, 1
                for p in sites(world,entity,rules.radius):
                    benefit = world._effects_at(p)["rest_multiplier"]
                    if benefit > score:
                        best, score = p, benefit
                if best != entity.position:
                    walk(best,best)
                    return
            act("rest")
            return
        food = next((k for k in EDIBLE if entity.inventory[k]),None) if goal==FOOD else None
        choice = None if food else source(world,entity,"Food" if goal==FOOD else "Water")
        if not food and not choice:
            wait(goal)
            continue
        if entity.resting:
            act("rest")
        elif food:
            act("eat",item=food)
        else:
            dest, target = choice
            if dest != entity.position:
                walk(dest,target)
            else:
                act("collect" if goal==FOOD else "drink",target)
        return

    s.goal = IDLE
    if s.needs:
        return
    dest = step_aside(world,entity)
    if dest is not None:
        s.goal = EXPLORE
        walk(dest,dest)
        return
    if now < s.explore_at or not rules.radius:
        return
    s.explore_at = now + rules.explore_interval
    s.outings += 1
    s.goal = EXPLORE
    if s.outings % 3 == 0:
        for r in world.accessible_resources(entity.id):
            if r.item_name in ("Log","Stone","Apple","Berry") and entity.inventory[r.item_name]<2:
                act("collect",r.position)
                return
    options = [p for p in sites(world,entity,rules.radius) if p!=entity.position]
    if options:
        # Stable variation per outing without consuming the weather RNG.
        index = (s.outings*17 + int(entity.id[1:])*7 + world.clock.cycle.seed) % len(options)
        walk(options[index],options[index])
    else:
        wait(EXPLORE)
