from __future__ import annotations

from .grid import EMPTY, SEAT, Grid


class EventManager:
    def __init__(self) -> None:
        self.fire_positions: list[tuple[int, int, int]] = []
        self.spread_interval: int = 50
        self.timed_events: list[dict] = []

    def add_fire(self, grid: Grid, x: int, y: int, tick: int) -> None:
        grid.inject_obstacle(x, y, "fire")
        self.fire_positions.append((x, y, tick))

    def remove_fire(self, x: int, y: int) -> None:
        self.fire_positions = [(fx, fy, t) for fx, fy, t in self.fire_positions if not (fx == x and fy == y)]

    def schedule_event(self, event: dict) -> None:
        self.timed_events.append(event)

    def update(self, grid: Grid, current_tick: int) -> list[dict]:
        """Advance fire spread and process timed events.

        Returns a list of event dicts that fired this tick (for the event queue).
        """
        fired_events: list[dict] = []

        for evt in list(self.timed_events):
            if current_tick >= evt.get("tick", 0):
                self.timed_events.remove(evt)
                evt_type = evt.get("type", "")
                if evt_type == "fire":
                    self.add_fire(grid, evt["x"], evt["y"], current_tick)
                    fired_events.append(
                        {"type": "fire_started", "x": evt["x"], "y": evt["y"]}
                    )
                elif evt_type == "blockage":
                    grid.inject_obstacle(evt["x"], evt["y"], "barricade")
                    fired_events.append(
                        {"type": "exit_blocked", "x": evt["x"], "y": evt["y"]}
                    )
                elif evt_type == "close_exit":
                    closed = grid.close_exit(evt["exit_id"])
                    if closed:
                        fired_events.append(
                            {"type": "exit_blocked", "exit_id": evt["exit_id"]}
                        )

        new_fires: list[tuple[int, int, int]] = []
        seen: set[tuple[int, int]] = {(fx, fy) for fx, fy, _ in self.fire_positions}
        for fx, fy, placed_tick in self.fire_positions:
            elapsed = current_tick - placed_tick
            if elapsed > 0 and elapsed % self.spread_interval == 0:
                for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nx, ny = fx + dx, fy + dy
                    if (nx, ny) in seen:
                        continue
                    if 0 <= nx < grid.width and 0 <= ny < grid.height:
                        cell = int(grid.cells[ny, nx])
                        if cell in (EMPTY, SEAT):
                            grid.inject_obstacle(nx, ny, "fire")
                            new_fires.append((nx, ny, current_tick))
                            seen.add((nx, ny))

        if new_fires:
            fired_events.append({"type": "fire_spreading", "count": len(new_fires)})
        self.fire_positions.extend(new_fires)
        return fired_events
