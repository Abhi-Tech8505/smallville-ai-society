from agent import AgentState
from mock_world import MockWorld


def test_world_has_resources_and_obstacles():
    world = MockWorld()
    visible = world.visible_tiles((0, 0), radius=5)
    features = {feature for tile in visible for feature in tile["features"]}
    assert {"food", "water", "obstacle", "rocks"} <= features


def test_rejects_move_into_obstacle_and_allows_valid_adjacent_move():
    world = MockWorld()
    state = AgentState()

    blocked = world.apply_action(
        state, {"action": "move", "target": "tile: 1,0"}
    )
    assert not blocked.success
    assert state.position == (0, 0)

    moved = world.apply_action(
        state, {"action": "move", "target": "tile: 0,1"}
    )
    assert moved.success
    assert state.position == (0, 1)


def test_drinking_requires_current_water_tile():
    world = MockWorld()
    state = AgentState(thirst=90)

    result = world.apply_action(state, {"action": "drink", "target": "tile: 3,2"})
    assert not result.success
    assert state.thirst == 90

    state.position = (3, 2)
    result = world.apply_action(state, {"action": "drink", "target": "tile: 3,2"})
    assert result.success
    assert state.thirst == 50
