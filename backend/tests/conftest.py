import numpy as np
import pytest

from simulation.grid import EMPTY, EXIT, SEAT, WALL, Grid
from simulation.agent import Agent, spawn_agents
from simulation.pathfinding import generate_all_flow_fields_with_costs
from simulation.engine import SimulationState
from simulation.events import EventManager


@pytest.fixture
def default_grid() -> Grid:
    g = Grid()
    g.build_default_stadium()
    return g


@pytest.fixture
def small_grid() -> Grid:
    """10x10 grid: walls on edges, one exit at top-center (x=5, y=0)."""
    g = Grid(width=10, height=10)
    g.cells = np.zeros((10, 10), dtype=np.int8)
    g.cells[0, :] = WALL
    g.cells[9, :] = WALL
    g.cells[:, 0] = WALL
    g.cells[:, 9] = WALL

    g.cells[0, 5] = EXIT
    g.exits = [{"id": "X", "x": 5, "y": 0, "width": 1, "type": "main", "status": "open"}]

    g.cells[3:7, 3:7] = SEAT
    g.dirty = True
    return g


@pytest.fixture
def default_state(default_grid: Grid) -> SimulationState:
    agents = spawn_agents(default_grid, 200)
    state = SimulationState(grid=default_grid, agents=agents)
    state.grid.dirty = True
    flows, costs = generate_all_flow_fields_with_costs(state.grid)
    state.flow_fields = flows
    state.cost_fields = costs
    state.grid.dirty = False
    state.metrics = {
        "evacuated": 0, "trapped": 0,
        "active": len(agents), "total": len(agents),
        "tick": 0, "exitThroughput": {}, "bottlenecks": [],
    }
    return state


@pytest.fixture
def fresh_state() -> SimulationState:
    """State with dirty grid — first tick will generate flow fields."""
    grid = Grid()
    grid.build_default_stadium()
    agents = spawn_agents(grid, 50)
    state = SimulationState(grid=grid, agents=agents)
    state.grid.dirty = True
    return state
