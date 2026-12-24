"""World time advances only on real deadlines. Shutdown only services executed turns."""
from controllers import drain_feedback as drain
from runtime import MAX_LAG_SECONDS


def heartbeat(store, start, now, cap):
    tick = store.world.clock.tick
    if tick >= cap or now < start + tick + 1:
        return False
    if now - (start + tick + 1) >= MAX_LAG_SECONDS:
        raise RuntimeError(f"Heartbeat backlog exceeded 8 seconds after tick {tick}")
    store.world.update(1)
    if store.world.clock.tick != tick + 1:
        raise RuntimeError("Expected one authoritative tick at 1x")
    store.save(heartbeat=True, recover=True)
    return True
