"""Four-way movement in zero-based tile coordinates, independent of rendering."""
from collections import deque
from heapq import heappop, heappush

DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def neighbors(world, position):
    x, y = position
    for dx, dy in DIRECTIONS:
        tile = x + dx, y + dy
        if world.is_walkable(tile):
            yield tile


def find_path(world, start, target):
    """A* returns steps excluding start, [] if there already, None on failure."""
    if not world.is_walkable(start):
        return None
    if world.is_walkable(target):
        goals = {target}
    elif world.at(target) is not None:
        goals = set(neighbors(world, target))
    else:
        return None
    if not goals:
        return None

    def estimate(tile):
        return min(manhattan(tile, goal) for goal in goals)

    frontier = [(estimate(start), 0, start)]
    costs = {start: 0}
    parent = {}
    while frontier:
        _, cost, current = heappop(frontier)
        if cost != costs[current]:
            continue
        if current in goals:
            path = []
            while current != start:
                path.append(current)
                current = parent[current]
            return path[::-1]
        for tile in neighbors(world, current):
            new_cost = cost + 1
            if new_cost < costs.get(tile, float("inf")):
                costs[tile] = new_cost
                parent[tile] = current
                heappush(frontier, (new_cost + estimate(tile), new_cost, tile))
    return None


class Movement:
    def __init__(self, world, start, speed=4, can_move=None):
        if not world.is_walkable(start) or speed <= 0:
            raise ValueError("Movement requires a walkable start and positive speed")
        self.world = world
        self.can_move = can_move
        self.accepts = None
        self.position = start
        self.speed = speed
        self.path = deque()
        self.progress = 0.0
        self.destination = None
        self.status = "Ready"
        self.facing = (0, 1)

    def _redirect(self):
        # Finish an already started step so changing commands never snaps the sprite.
        first = self.path[0] if self.progress else None
        self.path.clear()
        if first is not None:
            self.path.append(first)
            return first
        return self.position

    def finish_step(self):
        """Cancel queued steps without snapping back during a control handoff."""
        if self.progress:
            self.destination = self._redirect()
        else:
            self.stop("Ready")

    def navigate(self, target, *, controller="MANUAL"):
        if self.accepts and not self.accepts(controller):
            return False
        if self.can_move and not self.can_move():
            return False
        start = self._redirect()
        steps = find_path(self.world, start, target)
        if steps is None:
            self.destination = target
            self.status = "Unreachable"
            return False
        self.path.extend(steps)
        self.destination = self.path[-1] if self.path else start
        self.status = "Moving" if self.path else "Arrived"
        return True

    def step(self, direction):
        if self.accepts and not self.accepts("MANUAL"):
            return False
        if self.can_move and not self.can_move():
            return False
        if direction not in DIRECTIONS:
            return False
        x, y = self._redirect()
        dx, dy = direction
        self.destination = x + dx, y + dy
        if not self.world.is_walkable(self.destination):
            self.destination = None
            self.status = "Blocked"
            return False
        self.path.append(self.destination)
        self.status = "Moving"
        return True

    @property
    def location(self):
        x, y = self.position
        if not self.path:
            return x, y
        a, b = self.path[0]
        return x + (a-x)*self.progress, y + (b-y)*self.progress

    def stop(self, status):
        self.path.clear()
        self.destination = None
        self.progress = 0.0
        self.status = status

    def update(self, seconds):
        if self.can_move and not self.can_move():
            return 0
        steps = 0
        distance = self.speed * max(0, seconds)
        while self.path and distance > 0:
            tile = self.path[0]
            if not self.world.is_walkable(tile):
                self.path.clear()
                self.progress = 0.0
                self.status = "Blocked"
                return steps
            self.facing = tile[0]-self.position[0], tile[1]-self.position[1]
            remaining = 1 - self.progress
            if distance < remaining:
                self.progress += distance
                return steps
            distance -= remaining
            self.position = self.path.popleft()
            steps += 1
            self.progress = 0.0
        if not self.path and self.status == "Moving":
            self.status = "Arrived"
        return steps
