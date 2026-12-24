"""Bounded, shared context for model-selected movement and food use."""
HISTORY_LIMIT = 32
FOOD_RELIEF = {"Apple": 20, "Berry": 8, "Grain": 12}


def visited(history, current):
    """Old saves can contain shorter histories. Only accept tile coordinates."""
    tiles = [tuple(tile) for tile in history[-HISTORY_LIMIT:]
             if isinstance(tile, (tuple, list)) and len(tile) == 2
             and all(type(axis) is int for axis in tile)]
    here = tuple(current)
    if not tiles or tiles[-1] != here:
        tiles.append(here)
    return tiles[-HISTORY_LIMIT:]


def route_context(history, current):
    tiles = visited(history, current)
    for length in range(2, len(tiles) // 2 + 1):
        if tiles[-length:] == tiles[-2 * length:-length]:
            return tiles, length
    return tiles, None


def destination_visits(command, tiles):
    """Resource approaches can legitimately revisit a tile."""
    if command["action"] == "move" and not command.get("item"):
        return tiles.count(tuple(command["target"]))
    return 0


def exploration_note(tiles, cycle):
    return (f"Recent route endpoints (oldest first): {tiles}. "
            + (f"Detected a repeated {cycle}-move circuit. " if cycle else "")
            + "For exploration prefer less-visited tiles; returning for food or water is useful.")


def relief(item, hunger, effects):
    return min(hunger, effects.get(item, 0))
