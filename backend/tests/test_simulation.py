"""Comprehensive tests for the EvacSim simulation engine (Person A's work)."""

import json
import math

import numpy as np
import pytest

from simulation.grid import (
    BARRICADE, EMPTY, EXIT, FIRE, OBSTACLE, SEAT, WALL, WALKABLE_TYPES, Grid,
)
from simulation.pathfinding import (
    FIRE_PENALTY, INF, generate_all_flow_fields, generate_all_flow_fields_with_costs,
    generate_flow_field,
)
from simulation.agent import (
    SEPARATION_RADIUS, Agent, check_exit_reached, check_if_trapped, spawn_agents,
    update_agent,
)
from simulation.engine import (
    SCENARIOS, DT, SpatialHash, SimulationState, build_spatial_hash, compute_metrics,
    detect_bottlenecks, emit_event, handle_inject_obstacle, handle_pause,
    handle_remove_obstacle, handle_reset, handle_resume, handle_speed,
    load_scenario, load_scenario_from_dict, run_to_document, scenario_to_document,
    simulation_tick, state_to_json, to_summary_json, validate_scenario,
)
from simulation.events import EventManager


# =====================================================================
#  TestGrid — Grid construction and queries
# =====================================================================

class TestGrid:
    def test_default_dimensions(self, default_grid: Grid):
        assert default_grid.width == 100
        assert default_grid.height == 80

    def test_cells_shape(self, default_grid: Grid):
        assert default_grid.cells.shape == (80, 100)

    def test_corners_are_walls(self, default_grid: Grid):
        assert int(default_grid.cells[0, 0]) == WALL
        assert int(default_grid.cells[0, 99]) == WALL
        assert int(default_grid.cells[79, 0]) == WALL
        assert int(default_grid.cells[79, 99]) == WALL

    def test_top_edge_is_wall(self, default_grid: Grid):
        for x in range(default_grid.width):
            cell = int(default_grid.cells[0, x])
            assert cell in (WALL, EXIT), f"Top edge at x={x} is {cell}"

    def test_bottom_edge_is_wall(self, default_grid: Grid):
        for x in range(default_grid.width):
            cell = int(default_grid.cells[default_grid.height - 1, x])
            assert cell in (WALL, EXIT), f"Bottom edge at x={x} is {cell}"

    def test_left_edge_is_wall(self, default_grid: Grid):
        for y in range(default_grid.height):
            cell = int(default_grid.cells[y, 0])
            assert cell in (WALL, EXIT), f"Left edge at y={y} is {cell}"

    def test_right_edge_is_wall(self, default_grid: Grid):
        for y in range(default_grid.height):
            cell = int(default_grid.cells[y, default_grid.width - 1])
            assert cell in (WALL, EXIT), f"Right edge at y={y} is {cell}"

    def test_eight_exits_defined(self, default_grid: Grid):
        assert len(default_grid.exits) == 8

    def test_six_main_exits(self, default_grid: Grid):
        main = [e for e in default_grid.exits if e["type"] == "main"]
        assert len(main) == 6
        ids = {e["id"] for e in main}
        assert ids == {"A", "B", "C", "D", "G", "H"}

    def test_two_emergency_exits(self, default_grid: Grid):
        emergency = [e for e in default_grid.exits if e["type"] == "emergency"]
        assert len(emergency) == 2
        ids = {e["id"] for e in emergency}
        assert ids == {"E", "F"}

    def test_main_exits_are_open(self, default_grid: Grid):
        for e in default_grid.exits:
            if e["type"] == "main":
                assert e["status"] == "open"

    def test_emergency_exits_are_emergency_only(self, default_grid: Grid):
        for e in default_grid.exits:
            if e["type"] == "emergency":
                assert e["status"] == "emergency_only"

    def test_exit_a_position(self, default_grid: Grid):
        ea = default_grid.get_exit("A")
        assert ea is not None
        assert ea["x"] == 50
        assert ea["y"] == 0

    def test_exit_b_position(self, default_grid: Grid):
        eb = default_grid.get_exit("B")
        assert eb is not None
        assert eb["x"] == 50
        assert eb["y"] == 79

    def test_exit_c_position(self, default_grid: Grid):
        ec = default_grid.get_exit("C")
        assert ec is not None
        assert ec["x"] == 0
        assert ec["y"] == 40

    def test_exit_d_position(self, default_grid: Grid):
        ed = default_grid.get_exit("D")
        assert ed is not None
        assert ed["x"] == 99
        assert ed["y"] == 40

    def test_exit_cells_at_top_center(self, default_grid: Grid):
        cells = default_grid.get_exit_cells("A")
        assert len(cells) == 5
        for cx, cy in cells:
            assert cy == 0
            assert int(default_grid.cells[cy, cx]) == EXIT

    def test_exit_cells_at_left_center(self, default_grid: Grid):
        cells = default_grid.get_exit_cells("C")
        assert len(cells) == 5
        for cx, cy in cells:
            assert cx == 0
            assert int(default_grid.cells[cy, cx]) == EXIT

    def test_get_exit_cells_unknown_exit(self, default_grid: Grid):
        assert default_grid.get_exit_cells("ZZZ") == []

    def test_seat_blocks_present(self, default_grid: Grid):
        assert int(default_grid.cells[15, 45]) == SEAT
        assert int(default_grid.cells[55, 45]) == SEAT

    def test_empty_corridor_between_seats(self, default_grid: Grid):
        assert int(default_grid.cells[20, 45]) == EMPTY

    def test_get_exits_returns_open_and_emergency(self, default_grid: Grid):
        exits = default_grid.get_exits()
        assert len(exits) == 8
        statuses = {e["status"] for e in exits}
        assert statuses == {"open", "emergency_only"}

    def test_get_exits_excludes_closed(self, default_grid: Grid):
        default_grid.close_exit("A")
        exits = default_grid.get_exits()
        ids = {e["id"] for e in exits}
        assert "A" not in ids

    def test_get_exit_returns_none_for_unknown(self, default_grid: Grid):
        assert default_grid.get_exit("NOPE") is None

    def test_is_walkable_empty(self, default_grid: Grid):
        assert default_grid.is_walkable(45, 20) is True

    def test_is_walkable_seat(self, default_grid: Grid):
        assert default_grid.is_walkable(45, 15) is True

    def test_is_walkable_exit(self, default_grid: Grid):
        assert default_grid.is_walkable(50, 0) is True

    def test_not_walkable_wall(self, default_grid: Grid):
        assert default_grid.is_walkable(0, 0) is False

    def test_not_walkable_out_of_bounds_negative(self, default_grid: Grid):
        assert default_grid.is_walkable(-1, 0) is False

    def test_not_walkable_out_of_bounds_large(self, default_grid: Grid):
        assert default_grid.is_walkable(100, 80) is False

    def test_not_walkable_fire(self, default_grid: Grid):
        default_grid.cells[4, 50] = FIRE
        assert default_grid.is_walkable(50, 4) is False

    def test_not_walkable_barricade(self, default_grid: Grid):
        default_grid.cells[4, 50] = BARRICADE
        assert default_grid.is_walkable(50, 4) is False

    def test_dirty_after_build(self, default_grid: Grid):
        assert default_grid.dirty is True

    def test_build_clears_hazards(self):
        g = Grid()
        g.build_default_stadium()
        g.inject_obstacle(50, 40, "fire")
        g.build_default_stadium()
        assert len(g.hazards) == 0


class TestGridMutations:
    def test_inject_fire(self, default_grid: Grid):
        default_grid.dirty = False
        default_grid.inject_obstacle(50, 4, "fire")
        assert int(default_grid.cells[4, 50]) == FIRE
        assert default_grid.dirty is True

    def test_inject_barricade(self, default_grid: Grid):
        default_grid.dirty = False
        default_grid.inject_obstacle(50, 4, "blockage")
        assert int(default_grid.cells[4, 50]) == BARRICADE
        assert default_grid.dirty is True

    def test_inject_adds_to_hazards(self, default_grid: Grid):
        default_grid.inject_obstacle(50, 4, "fire")
        assert any(h["x"] == 50 and h["y"] == 4 for h in default_grid.hazards)

    def test_inject_on_exit_ignored(self, default_grid: Grid):
        exit_a = default_grid.get_exit("A")
        x, y = exit_a["x"], exit_a["y"]
        prev = int(default_grid.cells[y, x])
        default_grid.inject_obstacle(x, y, "fire")
        assert int(default_grid.cells[y, x]) == prev

    def test_inject_out_of_bounds(self, default_grid: Grid):
        hazard_count = len(default_grid.hazards)
        default_grid.inject_obstacle(-5, -5, "fire")
        assert len(default_grid.hazards) == hazard_count

    def test_inject_out_of_bounds_large(self, default_grid: Grid):
        hazard_count = len(default_grid.hazards)
        default_grid.inject_obstacle(200, 200, "fire")
        assert len(default_grid.hazards) == hazard_count

    def test_remove_obstacle(self, default_grid: Grid):
        default_grid.inject_obstacle(50, 4, "fire")
        default_grid.dirty = False
        default_grid.remove_obstacle(50, 4)
        assert int(default_grid.cells[4, 50]) == EMPTY
        assert default_grid.dirty is True
        assert not any(h["x"] == 50 and h["y"] == 4 for h in default_grid.hazards)

    def test_remove_out_of_bounds(self, default_grid: Grid):
        default_grid.remove_obstacle(-1, -1)

    def test_adjust_exit_weight_penalty(self, default_grid: Grid):
        default_grid.dirty = False
        default_grid.adjust_exit_weight("A", penalty=5.0)
        assert default_grid.exit_weights["A"] == 5.0
        assert default_grid.dirty is True

    def test_adjust_exit_weight_bonus(self, default_grid: Grid):
        default_grid.adjust_exit_weight("A", bonus=3.0)
        assert default_grid.exit_weights["A"] == -3.0

    def test_adjust_exit_weight_clamp_high(self, default_grid: Grid):
        default_grid.adjust_exit_weight("A", penalty=100.0)
        assert default_grid.exit_weights["A"] <= 20.0

    def test_adjust_exit_weight_clamp_low(self, default_grid: Grid):
        default_grid.adjust_exit_weight("A", bonus=100.0)
        assert default_grid.exit_weights["A"] >= -5.0

    def test_open_emergency_exit(self, default_grid: Grid):
        default_grid.dirty = False
        result = default_grid.open_exit("E")
        assert result is True
        e = default_grid.get_exit("E")
        assert e["status"] == "open"
        cells = default_grid.get_exit_cells("E")
        for cx, cy in cells:
            assert int(default_grid.cells[cy, cx]) == EXIT
        assert default_grid.dirty is True

    def test_open_already_open_exit(self, default_grid: Grid):
        result = default_grid.open_exit("A")
        assert result is False

    def test_open_unknown_exit(self, default_grid: Grid):
        assert default_grid.open_exit("NOPE") is False

    def test_close_exit(self, default_grid: Grid):
        default_grid.dirty = False
        result = default_grid.close_exit("A")
        assert result is True
        e = default_grid.get_exit("A")
        assert e["status"] == "closed"
        cells = default_grid.get_exit_cells("A")
        for cx, cy in cells:
            assert int(default_grid.cells[cy, cx]) == WALL
        assert default_grid.dirty is True

    def test_close_already_closed_exit(self, default_grid: Grid):
        default_grid.close_exit("A")
        result = default_grid.close_exit("A")
        assert result is False

    def test_close_unknown_exit(self, default_grid: Grid):
        assert default_grid.close_exit("NOPE") is False


# =====================================================================
#  TestPathfinding — Dijkstra flow fields
# =====================================================================

class TestPathfinding:
    def test_exit_cell_has_zero_cost(self, small_grid: Grid):
        _flow, cost = generate_flow_field(small_grid, "X")
        assert cost[0, 5] == pytest.approx(0.0, abs=0.01)

    def test_cost_increases_with_distance(self, small_grid: Grid):
        _flow, cost = generate_flow_field(small_grid, "X")
        assert cost[1, 5] < cost[3, 5]
        assert cost[3, 5] < cost[7, 5]

    def test_walls_have_inf_cost(self, small_grid: Grid):
        _flow, cost = generate_flow_field(small_grid, "X")
        assert cost[0, 0] == INF
        assert cost[9, 9] == INF

    def test_diagonal_costs_more_than_cardinal(self, small_grid: Grid):
        _flow, cost = generate_flow_field(small_grid, "X")
        cardinal = cost[1, 5]
        diagonal = cost[1, 6]
        assert diagonal > cardinal

    def test_fire_penalty(self, small_grid: Grid):
        _flow, cost_clean = generate_flow_field(small_grid, "X")
        cost_at_cell = float(cost_clean[4, 5])

        small_grid.cells[3, 5] = FIRE
        _flow, cost_fire = generate_flow_field(small_grid, "X")
        cost_at_cell_fire = float(cost_fire[4, 5])

        assert cost_at_cell_fire > cost_at_cell

    def test_barricade_impassable(self, small_grid: Grid):
        small_grid.cells[1, 5] = BARRICADE
        _flow, cost = generate_flow_field(small_grid, "X")
        assert cost[2, 5] > cost[1, 4] or cost[2, 5] < INF

    def test_flow_vectors_normalized(self, small_grid: Grid):
        flow, cost = generate_flow_field(small_grid, "X")
        for y in range(small_grid.height):
            for x in range(small_grid.width):
                if cost[y, x] < INF and cost[y, x] > 0:
                    dx, dy = float(flow[y, x, 0]), float(flow[y, x, 1])
                    mag = math.sqrt(dx * dx + dy * dy)
                    if mag > 0:
                        assert mag == pytest.approx(1.0, abs=0.01)

    def test_flow_points_toward_exit(self, small_grid: Grid):
        flow, _cost = generate_flow_field(small_grid, "X")
        fy = float(flow[2, 5, 1])
        assert fy < 0, "Cell below exit should have upward flow (negative dy)"

    def test_flow_shape(self, small_grid: Grid):
        flow, cost = generate_flow_field(small_grid, "X")
        assert flow.shape == (10, 10, 2)
        assert cost.shape == (10, 10)

    def test_empty_exit_returns_zero_fields(self, small_grid: Grid):
        small_grid.exits = []
        flow, cost = generate_flow_field(small_grid, "X")
        assert np.all(flow == 0)

    def test_exit_weight_increases_cost(self, default_grid: Grid):
        _f, cost_base = generate_flow_field(default_grid, "A")
        base_cost = float(cost_base[5, 50])

        default_grid.exit_weights["A"] = 10.0
        _f, cost_weighted = generate_flow_field(default_grid, "A")
        weighted_cost = float(cost_weighted[5, 50])

        assert weighted_cost > base_cost

    def test_generate_all_only_open_exits(self, default_grid: Grid):
        fields = generate_all_flow_fields(default_grid)
        assert "A" in fields
        assert "B" in fields
        assert "C" in fields
        assert "D" in fields
        assert "E" not in fields
        assert "F" not in fields

    def test_generate_all_with_costs(self, default_grid: Grid):
        flows, costs = generate_all_flow_fields_with_costs(default_grid)
        assert set(flows.keys()) == set(costs.keys())
        assert "A" in flows
        assert "E" not in flows

    def test_emergency_exit_included_after_open(self, default_grid: Grid):
        default_grid.open_exit("E")
        flows, costs = generate_all_flow_fields_with_costs(default_grid)
        assert "E" in flows

    def test_closed_exit_excluded(self, default_grid: Grid):
        default_grid.close_exit("B")
        flows, costs = generate_all_flow_fields_with_costs(default_grid)
        assert "B" not in flows


# =====================================================================
#  TestAgentSpawning
# =====================================================================

class TestAgentSpawning:
    def test_spawn_correct_count(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 200)
        assert len(agents) == 200

    def test_agents_on_seat_cells(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 100)
        for a in agents:
            gx, gy = int(a.x), int(a.y)
            assert int(default_grid.cells[gy, gx]) == SEAT, \
                f"Agent {a.id} at ({gx},{gy}) not on SEAT"

    def test_cap_at_available_seats(self, default_grid: Grid):
        seat_count = int(np.sum(default_grid.cells == SEAT))
        agents = spawn_agents(default_grid, seat_count + 1000)
        assert len(agents) == seat_count

    def test_zero_seats_returns_empty(self):
        g = Grid(width=10, height=10)
        g.cells = np.full((10, 10), WALL, dtype=np.int8)
        agents = spawn_agents(g, 50)
        assert len(agents) == 0

    def test_initial_state_idle(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 10)
        for a in agents:
            assert a.state == "idle"

    def test_initial_velocity_zero(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 10)
        for a in agents:
            assert a.vx == 0.0
            assert a.vy == 0.0

    def test_speed_in_range(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 100)
        for a in agents:
            assert 0.6 <= a.speed <= 2.0

    def test_mobility_types_assigned(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 200)
        types = {a.mobility_type for a in agents}
        assert len(types) >= 2, f"Expected at least 2 mobility types, got {types}"

    def test_mobility_type_speed_ranges(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 500)
        for a in agents:
            if a.mobility_type == "elderly":
                assert 0.6 <= a.speed <= 0.9, f"Elderly speed {a.speed} out of range"
            elif a.mobility_type == "child":
                assert 0.8 <= a.speed <= 1.2, f"Child speed {a.speed} out of range"
            elif a.mobility_type == "normal":
                assert 1.3 <= a.speed <= 2.0, f"Normal speed {a.speed} out of range"

    def test_unique_ids(self, default_grid: Grid):
        agents = spawn_agents(default_grid, 200)
        ids = [a.id for a in agents]
        assert len(ids) == len(set(ids))


# =====================================================================
#  TestAgentMovement — steering and state transitions
# =====================================================================

class TestAgentMovement:
    def _make_flow_and_cost(self, grid: Grid):
        return generate_all_flow_fields_with_costs(grid)

    def test_agent_moves_toward_exit(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        agent = Agent(id=0, x=5.5, y=5.5, speed=1.5)
        old_y = agent.y
        for _ in range(5):
            update_agent(agent, flows, costs, small_grid, [], DT)
        assert agent.y < old_y, "Agent should move upward toward exit at y=0"

    def test_agent_state_becomes_evacuating(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        agent = Agent(id=0, x=5.5, y=5.5, speed=1.5)
        assert agent.state == "idle"
        update_agent(agent, flows, costs, small_grid, [], DT)
        assert agent.state == "evacuating"

    def test_evacuated_agent_skipped(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        agent = Agent(id=0, x=5.5, y=5.5, state="evacuated", speed=1.5)
        old_x, old_y = agent.x, agent.y
        update_agent(agent, flows, costs, small_grid, [], DT)
        assert agent.x == old_x and agent.y == old_y

    def test_trapped_agent_skipped(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        agent = Agent(id=0, x=5.5, y=5.5, state="trapped", speed=1.5)
        old_x, old_y = agent.x, agent.y
        update_agent(agent, flows, costs, small_grid, [], DT)
        assert agent.x == old_x and agent.y == old_y

    def test_separation_pushes_agents_apart(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        a1 = Agent(id=0, x=5.0, y=5.0, speed=1.5)
        a2 = Agent(id=1, x=5.1, y=5.0, speed=1.5)
        np.random.seed(42)
        update_agent(a1, flows, costs, small_grid, [a2], DT)
        np.random.seed(42)
        update_agent(a2, flows, costs, small_grid, [a1], DT)
        dist_after = math.sqrt((a1.x - a2.x) ** 2 + (a1.y - a2.y) ** 2)
        assert dist_after > 0.1, "Close agents should push apart"

    def test_wall_collision_increments_stuck(self, default_grid: Grid):
        agent = Agent(id=0, x=1.5, y=1.5, speed=1.5, vx=-5.0, vy=-5.0)
        flows = {}
        costs = {}
        update_agent(agent, flows, costs, default_grid, [], DT)
        assert agent.stuck_ticks >= 1

    def test_check_exit_reached_on_exit(self, default_grid: Grid):
        exit_a = default_grid.get_exit("A")
        agent = Agent(id=0, x=float(exit_a["x"]) + 0.5, y=float(exit_a["y"]) + 0.5, state="evacuating")
        check_exit_reached(agent, default_grid)
        assert agent.state == "evacuated"

    def test_check_exit_reached_not_on_exit(self, default_grid: Grid):
        agent = Agent(id=0, x=50.5, y=40.5, state="evacuating")
        check_exit_reached(agent, default_grid)
        assert agent.state == "evacuating"

    def test_check_if_trapped_over_threshold(self):
        agent = Agent(id=0, x=5.0, y=5.0, state="evacuating", stuck_ticks=401)
        check_if_trapped(agent)
        assert agent.state == "trapped"

    def test_check_if_trapped_under_threshold(self):
        agent = Agent(id=0, x=5.0, y=5.0, state="evacuating", stuck_ticks=50)
        check_if_trapped(agent)
        assert agent.state == "evacuating"

    def test_evacuated_never_becomes_trapped(self):
        agent = Agent(id=0, x=5.0, y=5.0, state="evacuated", stuck_ticks=999)
        check_if_trapped(agent)
        assert agent.state == "evacuated"

    def test_speed_normalization(self, small_grid: Grid):
        flows, costs = self._make_flow_and_cost(small_grid)
        agent = Agent(id=0, x=5.5, y=5.5, speed=1.8)
        np.random.seed(0)
        update_agent(agent, flows, costs, small_grid, [], DT)
        mag = math.sqrt(agent.vx ** 2 + agent.vy ** 2)
        assert mag == pytest.approx(agent.speed, abs=0.01)


# =====================================================================
#  TestSpatialHash
# =====================================================================

class TestSpatialHash:
    def test_insert_and_query(self):
        sh = SpatialHash(cell_size=3.0)
        a = Agent(id=0, x=5.0, y=5.0)
        sh.insert(a)
        result = sh.query(5.0, 5.0, 1.0)
        assert a in result

    def test_query_outside_radius(self):
        sh = SpatialHash(cell_size=3.0)
        a = Agent(id=0, x=50.0, y=50.0)
        sh.insert(a)
        result = sh.query(5.0, 5.0, 1.0)
        assert a not in result

    def test_adjacent_bucket_boundary(self):
        sh = SpatialHash(cell_size=3.0)
        a = Agent(id=0, x=2.9, y=2.9)
        sh.insert(a)
        result = sh.query(3.1, 3.1, 2.0)
        assert a in result

    def test_build_excludes_evacuated(self, default_grid: Grid):
        agents = [
            Agent(id=0, x=10.0, y=10.0, state="evacuating"),
            Agent(id=1, x=10.0, y=10.0, state="evacuated"),
        ]
        sh = build_spatial_hash(agents)
        result = sh.query(10.0, 10.0, 5.0)
        ids = [a.id for a in result]
        assert 0 in ids
        assert 1 not in ids

    def test_empty_hash_returns_empty(self):
        sh = SpatialHash(cell_size=3.0)
        assert sh.query(5.0, 5.0, 10.0) == []

    def test_multiple_agents_same_bucket(self):
        sh = SpatialHash(cell_size=3.0)
        agents = [Agent(id=i, x=1.0 + i * 0.1, y=1.0) for i in range(5)]
        for a in agents:
            sh.insert(a)
        result = sh.query(1.0, 1.0, 2.0)
        assert len(result) == 5


# =====================================================================
#  TestEventManager — fire spread and timed events
# =====================================================================

class TestEventManager:
    def test_add_fire(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        assert int(default_grid.cells[4, 50]) == FIRE
        assert len(em.fire_positions) == 1

    def test_fire_spreads_at_interval(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        for tick in range(1, 50):
            em.update(default_grid, tick)
        fire_count_before = int(np.sum(default_grid.cells == FIRE))
        em.update(default_grid, 50)
        fire_count_after = int(np.sum(default_grid.cells == FIRE))
        assert fire_count_after > fire_count_before

    def test_fire_does_not_spread_before_interval(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        fire_count_base = int(np.sum(default_grid.cells == FIRE))
        for tick in range(1, 49):
            em.update(default_grid, tick)
        fire_count = int(np.sum(default_grid.cells == FIRE))
        assert fire_count == fire_count_base

    def test_fire_does_not_spread_to_wall(self):
        g = Grid(width=5, height=5)
        g.cells = np.zeros((5, 5), dtype=np.int8)
        g.cells[0, :] = WALL
        g.cells[4, :] = WALL
        g.cells[:, 0] = WALL
        g.cells[:, 4] = WALL
        g.exits = []

        em = EventManager()
        em.add_fire(g, 1, 1, tick=0)
        em.update(g, 50)

        assert int(g.cells[0, 1]) == WALL
        assert int(g.cells[1, 0]) == WALL

    def test_fire_spreads_to_empty_and_seat(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        em.update(default_grid, 50)
        spread_cells = [(51, 4), (49, 4), (50, 3), (50, 5)]
        any_spread = any(int(default_grid.cells[y, x]) == FIRE for x, y in spread_cells)
        assert any_spread

    def test_timed_fire_event(self, default_grid: Grid):
        em = EventManager()
        em.schedule_event({"tick": 100, "type": "fire", "x": 50, "y": 4})
        for tick in range(100):
            em.update(default_grid, tick)
        assert int(default_grid.cells[4, 50]) != FIRE
        em.update(default_grid, 100)
        assert int(default_grid.cells[4, 50]) == FIRE

    def test_timed_close_exit_event(self, default_grid: Grid):
        em = EventManager()
        em.schedule_event({"tick": 60, "type": "close_exit", "exit_id": "B"})
        for tick in range(60):
            em.update(default_grid, tick)
        assert default_grid.get_exit("B")["status"] == "open"
        em.update(default_grid, 60)
        assert default_grid.get_exit("B")["status"] == "closed"

    def test_update_returns_fired_events(self, default_grid: Grid):
        em = EventManager()
        em.schedule_event({"tick": 0, "type": "fire", "x": 50, "y": 4})
        events = em.update(default_grid, 0)
        assert len(events) > 0
        assert any(e["type"] == "fire_started" for e in events)

    def test_multiple_spread_cycles(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        for tick in range(1, 101):
            em.update(default_grid, tick)
        fire_count = int(np.sum(default_grid.cells == FIRE))
        assert fire_count > 1, "Fire should have spread across multiple cycles"

    def test_no_fire_spread_on_first_tick(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        fire_before = int(np.sum(default_grid.cells == FIRE))
        em.update(default_grid, 0)
        fire_after = int(np.sum(default_grid.cells == FIRE))
        assert fire_after == fire_before


# =====================================================================
#  TestSimulationTick — core tick loop
# =====================================================================

class TestSimulationTick:
    def test_tick_increments(self, fresh_state: SimulationState):
        assert fresh_state.tick == 0
        simulation_tick(fresh_state)
        assert fresh_state.tick == 1

    def test_multiple_ticks_increment(self, fresh_state: SimulationState):
        for _ in range(10):
            simulation_tick(fresh_state)
        assert fresh_state.tick == 10

    def test_dirty_flag_triggers_flow_field_regen(self, fresh_state: SimulationState):
        assert fresh_state.grid.dirty is True
        assert len(fresh_state.flow_fields) == 0
        simulation_tick(fresh_state)
        assert len(fresh_state.flow_fields) > 0
        assert fresh_state.grid.dirty is False

    def test_clean_grid_skips_regen(self, default_state: SimulationState):
        old_fields = default_state.flow_fields
        default_state.grid.dirty = False
        simulation_tick(default_state)
        assert default_state.flow_fields is old_fields

    def test_agents_move_after_tick(self, fresh_state: SimulationState):
        np.random.seed(42)
        fresh_state.evacuation_triggered = True
        initial_positions = [(a.x, a.y) for a in fresh_state.agents[:5]]
        for _ in range(10):
            simulation_tick(fresh_state)
        final_positions = [(a.x, a.y) for a in fresh_state.agents[:5]]
        moved = sum(
            1 for (ix, iy), (fx, fy) in zip(initial_positions, final_positions)
            if abs(ix - fx) > 0.01 or abs(iy - fy) > 0.01
        )
        assert moved > 0, "At least some agents should have moved"

    def test_metrics_computed(self, fresh_state: SimulationState):
        simulation_tick(fresh_state)
        m = fresh_state.metrics
        assert "evacuated" in m
        assert "trapped" in m
        assert "active" in m
        assert "total" in m

    def test_metrics_total_matches_agent_count(self, fresh_state: SimulationState):
        simulation_tick(fresh_state)
        m = fresh_state.metrics
        assert m["total"] == len(fresh_state.agents)

    def test_metrics_sum_conservation(self, fresh_state: SimulationState):
        np.random.seed(42)
        for _ in range(100):
            simulation_tick(fresh_state)
        m = fresh_state.metrics
        assert m["evacuated"] + m["trapped"] + m["active"] == m["total"]

    def test_obstacle_triggers_regen(self, default_state: SimulationState):
        default_state.grid.inject_obstacle(50, 4, "fire")
        assert default_state.grid.dirty is True
        simulation_tick(default_state)
        assert default_state.grid.dirty is False

    def test_simulation_complete_event(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [
            Agent(id=0, x=50.5, y=0.5, state="evacuated", target_exit="A"),
            Agent(id=1, x=50.5, y=0.5, state="evacuated", target_exit="A"),
        ]
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        simulation_tick(state)
        complete_events = [e for e in state.event_queue if e["type"] == "simulation_complete"]
        assert len(complete_events) > 0


class TestMetrics:
    def test_compute_metrics_counts(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [
            Agent(id=0, x=10.0, y=10.0, state="evacuated", target_exit="A"),
            Agent(id=1, x=20.0, y=20.0, state="evacuated", target_exit="B"),
            Agent(id=2, x=30.0, y=30.0, state="trapped"),
            Agent(id=3, x=40.0, y=40.0, state="evacuating"),
            Agent(id=4, x=50.0, y=50.0, state="evacuating"),
        ]
        state = SimulationState(grid=grid, agents=agents)
        m = compute_metrics(state)
        assert m["evacuated"] == 2
        assert m["trapped"] == 1
        assert m["active"] == 2
        assert m["total"] == 5

    def test_exit_throughput(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [
            Agent(id=0, x=10.0, y=10.0, state="evacuated", target_exit="A"),
            Agent(id=1, x=10.0, y=10.0, state="evacuated", target_exit="A"),
            Agent(id=2, x=10.0, y=10.0, state="evacuated", target_exit="C"),
        ]
        state = SimulationState(grid=grid, agents=agents)
        m = compute_metrics(state)
        assert m["exitThroughput"]["A"] == 2
        assert m["exitThroughput"]["C"] == 1

    def test_bottleneck_detected(self):
        grid = Grid()
        grid.build_default_stadium()
        exit_a = grid.get_exit("A")
        ex, ey = exit_a["x"], exit_a["y"]
        agents = [
            Agent(id=i, x=float(ex) + (i % 5) * 0.5, y=float(ey) + 3.0 + (i // 5) * 0.5, state="evacuating")
            for i in range(60)
        ]
        state = SimulationState(grid=grid, agents=agents)
        bottlenecks = detect_bottlenecks(state)
        a_bns = [b for b in bottlenecks if b["exitId"] == "A"]
        assert len(a_bns) > 0
        assert a_bns[0]["severity"] > 0.3

    def test_no_bottleneck_few_agents(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [Agent(id=0, x=50.0, y=50.0, state="evacuating")]
        state = SimulationState(grid=grid, agents=agents)
        bottlenecks = detect_bottlenecks(state)
        high_severity = [b for b in bottlenecks if b["severity"] > 0.3]
        assert len(high_severity) == 0

    def test_bottleneck_severity_capped(self):
        grid = Grid()
        grid.build_default_stadium()
        exit_a = grid.get_exit("A")
        ex, ey = exit_a["x"], exit_a["y"]
        agents = [
            Agent(id=i, x=float(ex), y=float(ey) + 2.0, state="evacuating")
            for i in range(200)
        ]
        state = SimulationState(grid=grid, agents=agents)
        bottlenecks = detect_bottlenecks(state)
        for b in bottlenecks:
            assert b["severity"] <= 1.0

    def test_milestone_events(self):
        grid = Grid()
        grid.build_default_stadium()
        total = 100
        agents = []
        for i in range(total):
            agents.append(Agent(id=i, x=50.0, y=40.0, state="evacuating", target_exit="A"))
        state = SimulationState(grid=grid, agents=agents)
        state.metrics = compute_metrics(state)

        for i in range(26):
            agents[i].state = "evacuated"
        state.metrics = compute_metrics(state)
        from simulation.engine import _check_milestone_events
        _check_milestone_events(state)
        pct_events = [e for e in state.event_queue if e["type"] == "evacuation_progress"]
        assert any(e["percent"] == 25 for e in pct_events)


# =====================================================================
#  TestSerialization — WebSocket contract
# =====================================================================

class TestSerialization:
    def test_state_to_json_type(self, default_state: SimulationState):
        result = state_to_json(default_state)
        assert result["type"] == "state_update"

    def test_state_to_json_has_required_keys(self, default_state: SimulationState):
        result = state_to_json(default_state)
        data = result["data"]
        assert "tick" in data
        assert "agents" in data
        assert "responders" in data
        assert "metrics" in data

    def test_agent_data_fields(self, default_state: SimulationState):
        result = state_to_json(default_state)
        agents = result["data"]["agents"]
        assert len(agents) > 0
        a = agents[0]
        assert "id" in a
        assert "x" in a
        assert "y" in a
        assert "state" in a
        assert "mobilityType" in a

    def test_coordinates_rounded(self, default_state: SimulationState):
        result = state_to_json(default_state)
        for a in result["data"]["agents"]:
            x_str = str(a["x"])
            y_str = str(a["y"])
            if "." in x_str:
                assert len(x_str.split(".")[1]) <= 2
            if "." in y_str:
                assert len(y_str.split(".")[1]) <= 2

    def test_evacuated_agents_excluded(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [
            Agent(id=0, x=10.0, y=10.0, state="evacuated"),
            Agent(id=1, x=20.0, y=20.0, state="evacuating"),
        ]
        state = SimulationState(grid=grid, agents=agents, metrics={})
        result = state_to_json(state)
        agent_ids = [a["id"] for a in result["data"]["agents"]]
        assert 0 not in agent_ids
        assert 1 in agent_ids

    def test_responder_log_capped(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid, metrics={})
        state.responder_log = [{"action": f"a{i}"} for i in range(50)]
        result = state_to_json(state)
        assert len(result["data"]["responderLog"]) == 20

    def test_to_summary_json_valid(self, default_state: SimulationState):
        raw = to_summary_json(default_state)
        parsed = json.loads(raw)
        assert "tick" in parsed
        assert "agents" in parsed
        assert "exits" in parsed
        assert "hazards" in parsed

    def test_to_summary_json_structure(self, default_state: SimulationState):
        parsed = json.loads(to_summary_json(default_state))
        assert isinstance(parsed["agents"]["total"], int)
        assert isinstance(parsed["exits"], list)
        assert isinstance(parsed["elapsed_seconds"], float)


# =====================================================================
#  TestControlHandlers
# =====================================================================

class TestControlHandlers:
    def test_pause(self, default_state: SimulationState):
        default_state.running = True
        handle_pause(default_state)
        assert default_state.running is False

    def test_resume(self, default_state: SimulationState):
        default_state.running = False
        handle_resume(default_state)
        assert default_state.running is True

    def test_reset_clears_tick(self, default_state: SimulationState):
        default_state.tick = 500
        handle_reset(default_state, 100)
        assert default_state.tick == 0

    def test_reset_rebuilds_agents(self, default_state: SimulationState):
        handle_reset(default_state, 150)
        assert len(default_state.agents) == 150

    def test_reset_clears_logs(self, default_state: SimulationState):
        default_state.responder_log = [{"test": True}]
        handle_reset(default_state, 100)
        assert default_state.responder_log == []

    def test_speed_normal(self, default_state: SimulationState):
        handle_speed(default_state, 2.0)
        assert default_state.speed_multiplier == 2.0

    def test_speed_clamp_high(self, default_state: SimulationState):
        handle_speed(default_state, 10.0)
        assert default_state.speed_multiplier == 4.0

    def test_speed_clamp_low(self, default_state: SimulationState):
        handle_speed(default_state, 0.1)
        assert default_state.speed_multiplier == 0.5

    def test_inject_obstacle_handler(self, default_state: SimulationState):
        handle_inject_obstacle(default_state, {
            "position": {"x": 50, "y": 4}, "obstacleType": "fire"
        })
        assert int(default_state.grid.cells[4, 50]) == FIRE
        fire_events = [e for e in default_state.event_queue if e["type"] == "fire_started"]
        assert len(fire_events) > 0

    def test_remove_obstacle_handler(self, default_state: SimulationState):
        default_state.grid.inject_obstacle(50, 4, "fire")
        handle_remove_obstacle(default_state, {"position": {"x": 50, "y": 4}})
        assert int(default_state.grid.cells[4, 50]) == EMPTY


# =====================================================================
#  TestScenarioLoading
# =====================================================================

class TestScenarioLoading:
    def test_load_default_scenario(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        assert load_scenario(state, "default") is True
        assert len(state.agents) == 300

    def test_load_north_fire(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        assert load_scenario(state, "north_fire") is True
        assert len(state.agents) == 400
        assert len(state.events.timed_events) == 2

    def test_load_exit_collapse(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        assert load_scenario(state, "exit_collapse") is True
        assert len(state.agents) == 500
        assert len(state.events.timed_events) == 2

    def test_load_unknown_scenario(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        assert load_scenario(state, "doesnt_exist") is False

    def test_validate_valid_scenario(self):
        ok, msg = validate_scenario({
            "agentCount": 200,
            "events": [
                {"type": "fire", "position": {"x": 50, "y": 40}},
            ],
        })
        assert ok is True
        assert msg == "OK"

    def test_validate_agent_count_too_low(self):
        ok, msg = validate_scenario({"agentCount": 10, "events": []})
        assert ok is False

    def test_validate_agent_count_too_high(self):
        ok, msg = validate_scenario({"agentCount": 1000, "events": []})
        assert ok is False

    def test_validate_invalid_event_type(self):
        ok, msg = validate_scenario({
            "agentCount": 200,
            "events": [{"type": "earthquake"}],
        })
        assert ok is False

    def test_validate_out_of_bounds_position(self):
        ok, msg = validate_scenario({
            "agentCount": 200,
            "events": [{"type": "fire", "position": {"x": 200, "y": 200}}],
        })
        assert ok is False

    def test_validate_events_not_list(self):
        ok, msg = validate_scenario({"agentCount": 200, "events": "nope"})
        assert ok is False

    def test_load_from_dict(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        scenario = {
            "name": "Custom Test",
            "agentCount": 100,
            "events": [
                {"type": "fire", "time": 5, "position": {"x": 50, "y": 40}},
            ],
        }
        assert load_scenario_from_dict(state, scenario) is True
        assert len(state.agents) == 100
        assert state.scenario_id == "Custom Test"

    def test_load_from_dict_invalid(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        assert load_scenario_from_dict(state, {"agentCount": 5}) is False

    def test_scenario_to_document(self):
        doc = scenario_to_document("default")
        assert doc is not None
        assert doc["name"] == "Standard Evacuation"
        assert "stadium" in doc
        assert doc["stadium"]["width"] == 100
        assert doc["stadium"]["height"] == 80
        assert len(doc["stadium"]["exits"]) == 8

    def test_scenario_to_document_unknown(self):
        assert scenario_to_document("nope") is None

    def test_run_to_document(self, default_state: SimulationState):
        np.random.seed(42)
        for _ in range(50):
            simulation_tick(default_state)
        doc = run_to_document(default_state)
        assert "scenarioId" in doc
        assert "metrics" in doc
        assert doc["metrics"]["totalAgents"] == len(default_state.agents)

    def test_all_builtin_scenarios_valid(self):
        for sid, sc in SCENARIOS.items():
            assert isinstance(sc["name"], str)
            assert isinstance(sc["agent_count"], int)
            assert 50 <= sc["agent_count"] <= 800


# =====================================================================
#  TestFullEvacuation — integration / correctness
# =====================================================================

class TestFullEvacuation:
    def test_default_scenario_evacuates(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 100)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True

        for _ in range(2000):
            simulation_tick(state)
            if state.metrics.get("active", 1) == 0:
                break

        evacuated = sum(1 for a in agents if a.state == "evacuated")
        assert evacuated >= 85, f"Only {evacuated}/100 agents evacuated"

    def test_multiple_exits_used(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 100)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True

        for _ in range(2000):
            simulation_tick(state)
            if state.metrics.get("active", 1) == 0:
                break

        exits_used = set()
        for a in agents:
            if a.state == "evacuated" and a.target_exit:
                exits_used.add(a.target_exit)
        assert len(exits_used) >= 2, f"Only exits used: {exits_used}"

    def test_obstacle_rerouting(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 80)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True

        for _ in range(50):
            simulation_tick(state)

        mid_x = grid.width // 2
        for dx in range(-4, 5):
            for dy in range(-2, 3):
                x, y = mid_x + dx, 2 + dy
                if 0 <= x < grid.width and 0 <= y < grid.height:
                    grid.inject_obstacle(x, y, "fire")

        for _ in range(2500):
            simulation_tick(state)
            if state.metrics.get("active", 1) == 0:
                break

        evacuated = sum(1 for a in agents if a.state == "evacuated")
        assert evacuated >= 50, f"Only {evacuated}/80 evacuated after fire near exit A"

    def test_exit_closure_rerouting(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 100)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True

        grid.close_exit("B")

        for _ in range(2000):
            simulation_tick(state)
            if state.metrics.get("active", 1) == 0:
                break

        evacuated = sum(1 for a in agents if a.state == "evacuated")
        assert evacuated >= 85, f"Only {evacuated}/100 evacuated with exit B closed"

    def test_fire_spread_triggers_flow_regen(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 30)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True

        simulation_tick(state)
        assert state.grid.dirty is False

        state.events.add_fire(grid, 50, 4, state.tick)
        assert state.grid.dirty is True
        simulation_tick(state)
        assert state.grid.dirty is False

    def test_north_fire_scenario_progresses(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        load_scenario(state, "north_fire")
        state.grid.dirty = True

        for _ in range(1500):
            simulation_tick(state)
            if state.metrics.get("active", 1) == 0:
                break

        evacuated = sum(1 for a in state.agents if a.state == "evacuated")
        total = len(state.agents)
        assert evacuated >= total * 0.5, \
            f"Only {evacuated}/{total} evacuated in north_fire scenario"


# =====================================================================
#  TestBugfixRegressions — regression tests for identified bugs
# =====================================================================

class TestBugfixRegressions:
    """Regression tests for the 5 bugs found during code review."""

    # -- Bug 1: mass_congestion event spam (should have cooldown) -----

    def test_congestion_event_not_spammed_every_tick(self):
        grid = Grid()
        grid.build_default_stadium()
        exit_a = grid.get_exit("A")
        ex, ey = exit_a["x"], exit_a["y"]
        agents = [
            Agent(id=i, x=float(ex), y=float(ey) + 2.0, state="evacuating")
            for i in range(60)
        ]
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True

        for _ in range(200):
            simulation_tick(state)

        congestion_events = [e for e in state.event_queue if e["type"] == "mass_congestion"]
        assert len(congestion_events) <= 5, \
            f"Expected <= 5 congestion events with cooldown, got {len(congestion_events)}"

    def test_congestion_cooldown_allows_repeat_after_interval(self):
        grid = Grid()
        grid.build_default_stadium()
        exit_a = grid.get_exit("A")
        ex, ey = exit_a["x"], exit_a["y"]
        agents = [
            Agent(id=i, x=float(ex), y=float(ey) + 2.0, state="evacuating")
            for i in range(60)
        ]
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state._last_congestion_tick = {}

        from simulation.engine import _check_milestone_events
        state.metrics = compute_metrics(state)
        _check_milestone_events(state)
        first_count = len([e for e in state.event_queue if e["type"] == "mass_congestion"])
        assert first_count >= 1

        state.tick = 50
        state.event_queue.clear()
        _check_milestone_events(state)
        mid_count = len([e for e in state.event_queue if e["type"] == "mass_congestion"])
        assert mid_count == 0, "Should not emit within cooldown window"

        state.tick = 200
        state.event_queue.clear()
        _check_milestone_events(state)
        after_count = len([e for e in state.event_queue if e["type"] == "mass_congestion"])
        assert after_count >= 1, "Should emit again after cooldown expires"

    # -- Bug 2: fire removal should stop spread ----------------------

    def test_remove_fire_stops_spread(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        assert len(em.fire_positions) == 1

        em.remove_fire(50, 4)
        assert len(em.fire_positions) == 0

        em.update(default_grid, 50)
        fire_cells = int(np.sum(default_grid.cells == FIRE))
        assert fire_cells <= 1, "Removed fire should not spread"

    def test_handle_remove_obstacle_purges_fire_positions(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        handle_inject_obstacle(state, {
            "position": {"x": 50, "y": 4}, "obstacleType": "fire"
        })
        assert len(state.events.fire_positions) == 1

        handle_remove_obstacle(state, {"position": {"x": 50, "y": 4}})
        assert len(state.events.fire_positions) == 0
        assert int(grid.cells[4, 50]) != FIRE

    # -- Bug 3: remove_obstacle restores original cell type ----------

    def test_remove_fire_restores_seat(self, default_grid: Grid):
        assert int(default_grid.cells[15, 45]) == SEAT
        default_grid.inject_obstacle(45, 15, "fire")
        assert int(default_grid.cells[15, 45]) == FIRE
        default_grid.remove_obstacle(45, 15)
        assert int(default_grid.cells[15, 45]) == SEAT

    def test_remove_fire_restores_empty(self, default_grid: Grid):
        assert int(default_grid.cells[4, 50]) == EMPTY
        default_grid.inject_obstacle(50, 4, "fire")
        default_grid.remove_obstacle(50, 4)
        assert int(default_grid.cells[4, 50]) == EMPTY

    def test_hazard_stores_original_type(self, default_grid: Grid):
        default_grid.inject_obstacle(45, 15, "fire")
        hazard = next(h for h in default_grid.hazards if h["x"] == 45 and h["y"] == 15)
        assert hazard["original"] == SEAT

    # -- Bug 4: duplicate hazard entries -----------------------------

    def test_no_duplicate_hazards_on_double_inject(self, default_grid: Grid):
        default_grid.inject_obstacle(50, 4, "fire")
        default_grid.inject_obstacle(50, 4, "fire")
        matching = [h for h in default_grid.hazards if h["x"] == 50 and h["y"] == 4]
        assert len(matching) == 1

    def test_inject_same_cell_updates_type(self, default_grid: Grid):
        default_grid.inject_obstacle(50, 4, "fire")
        default_grid.inject_obstacle(50, 4, "blockage")
        matching = [h for h in default_grid.hazards if h["x"] == 50 and h["y"] == 4]
        assert len(matching) == 1
        assert matching[0]["type"] == "blockage"
        assert int(default_grid.cells[4, 50]) == BARRICADE

    # -- Bug 5: fire spread event emitted once with correct count ----

    def test_fire_spread_single_event_per_tick(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)
        em.add_fire(default_grid, 30, 4, tick=0)

        events = em.update(default_grid, 50)
        spread_events = [e for e in events if e["type"] == "fire_spreading"]
        assert len(spread_events) <= 1, \
            f"Expected at most 1 fire_spreading event, got {len(spread_events)}"

    def test_fire_spread_count_accurate(self, default_grid: Grid):
        em = EventManager()
        em.add_fire(default_grid, 50, 4, tick=0)

        events = em.update(default_grid, 50)
        spread_events = [e for e in events if e["type"] == "fire_spreading"]
        if spread_events:
            total_new = len(em.fire_positions) - 1
            assert spread_events[0]["count"] == total_new

    # -- Bug 6: simulation_complete event spam -----------------------

    def test_simulation_complete_emitted_once(self):
        grid = Grid()
        grid.build_default_stadium()
        agents = [
            Agent(id=0, x=50.5, y=0.5, state="evacuated", target_exit="A"),
            Agent(id=1, x=50.5, y=0.5, state="evacuated", target_exit="A"),
        ]
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True

        for _ in range(50):
            simulation_tick(state)

        complete_events = [e for e in state.event_queue if e["type"] == "simulation_complete"]
        assert len(complete_events) == 1, \
            f"Expected exactly 1 simulation_complete event, got {len(complete_events)}"

    def test_complete_flag_reset_on_handle_reset(self):
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        state._complete_emitted = True
        handle_reset(state, 50)
        assert state._complete_emitted is False


# ── Demo Hardening Tests ─────────────────────────────────────────


class TestDemoHardening:

    @pytest.mark.parametrize("scenario_id", ["default", "north_fire", "exit_collapse"])
    def test_scenario_smoke(self, scenario_id: str):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        state = SimulationState(grid=grid)
        load_scenario(state, scenario_id)
        state.evacuation_triggered = True
        for _ in range(3000):
            simulation_tick(state)
        resolved = sum(
            1 for a in state.agents if a.state in ("evacuated", "trapped")
        )
        assert resolved >= len(state.agents) * 0.5, (
            f"Only {resolved}/{len(state.agents)} resolved in {scenario_id}"
        )
        assert "evacuated" in state.metrics
        assert "trapped" in state.metrics
        assert "active" in state.metrics

    def test_500_agent_stress(self):
        import time

        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        agents = spawn_agents(grid, 500)
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True
        state.events.add_fire(grid, 50, 4, tick=0)

        times: list[float] = []
        for i in range(500):
            t0 = time.perf_counter()
            simulation_tick(state)
            times.append(time.perf_counter() - t0)

        avg_ms = (sum(times) / len(times)) * 1000
        assert avg_ms < 100, f"Avg tick time {avg_ms:.1f}ms exceeds 100ms"

    def test_astar_finds_path_around_fire(self):
        from simulation.pathfinding import astar_to_nearest_exit

        grid = Grid()
        grid.build_default_stadium()
        gx, gy = 50, 4
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                nx, ny = gx + dx, gy + dy
                if 0 <= nx < grid.width and 0 <= ny < grid.height:
                    grid.inject_obstacle(nx, ny, "fire")

        path = astar_to_nearest_exit(grid, gx, gy)
        assert len(path) > 0, "A* should find a path around the fire"

    def test_astar_disabled_agents_get_trapped(self):
        np.random.seed(42)
        grid = Grid()
        grid.build_default_stadium()
        for e in list(grid.exits):
            grid.close_exit(e["id"])
        agent = Agent(id=0, x=50.5, y=15.5, stuck_ticks=0, state="evacuating")
        agents = [agent]
        state = SimulationState(grid=grid, agents=agents)
        state.grid.dirty = True
        state.evacuation_triggered = True
        state.astar_enabled = False

        for _ in range(500):
            simulation_tick(state)

        assert agent.state == "trapped"
        assert agent.astar_waypoints is None
