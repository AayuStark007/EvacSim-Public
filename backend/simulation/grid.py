import numpy as np
from dataclasses import dataclass, field
from typing import Optional

EMPTY = 0
WALL = 1
EXIT = 2
OBSTACLE = 3
SEAT = 4
FIRE = 5
BARRICADE = 6

# cells[y, x] — row-major indexing. y is the row, x is the column.

WALKABLE_TYPES = {EMPTY, EXIT, SEAT}


@dataclass
class Grid:
    width: int = 100
    height: int = 80
    cells: np.ndarray = field(default=None, repr=False)
    exits: list[dict] = field(default_factory=list)
    exit_weights: dict[str, float] = field(default_factory=dict)
    dirty: bool = False
    hazards: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.cells is None:
            self.cells = np.zeros((self.height, self.width), dtype=np.int8)

    def build_default_stadium(self) -> None:
        self.cells = np.zeros((self.height, self.width), dtype=np.int8)
        self.exits.clear()
        self.exit_weights.clear()
        self.hazards.clear()

        W, H = self.width, self.height  # 100, 80

        # ── 1. Outer perimeter walls ─────────────────────────────
        self.cells[0, :] = WALL
        self.cells[H - 1, :] = WALL
        self.cells[:, 0] = WALL
        self.cells[:, W - 1] = WALL

        # ── 2. Inner structural walls (bowl boundary, 2 cells thick) ──
        for dy in (7, 8):
            self.cells[dy, 7:93] = WALL
        for dy in (71, 72):
            self.cells[dy, 7:93] = WALL
        for dx in (7, 8):
            self.cells[7:73, dx] = WALL
        for dx in (91, 92):
            self.cells[7:73, dx] = WALL

        # ── 3. Seating sections ──────────────────────────────────
        self.cells[9:30, 9:91] = SEAT      # north stand
        self.cells[50:71, 9:91] = SEAT      # south stand
        self.cells[30:50, 9:35] = SEAT      # west stand
        self.cells[30:50, 65:91] = SEAT     # east stand

        # ── 4. Central pitch (not walkable, thick border) ────────
        self.cells[30:50, 35:65] = WALL

        # ── 5. Section divider walls within stands ───────────────
        # North stand horizontal dividers (with gaps at aisles)
        for x in range(9, 91):
            if x not in range(24, 28) and x not in range(49, 53) and x not in range(72, 76):
                self.cells[16, x] = WALL
                self.cells[23, x] = WALL
        # South stand horizontal dividers
        for x in range(9, 91):
            if x not in range(24, 28) and x not in range(49, 53) and x not in range(72, 76):
                self.cells[57, x] = WALL
                self.cells[64, x] = WALL
        # West stand vertical divider
        for y in range(30, 50):
            if y not in range(38, 42):
                self.cells[y, 22] = WALL
        # East stand vertical divider
        for y in range(30, 50):
            if y not in range(38, 42):
                self.cells[y, 77] = WALL

        # ── 6. Vertical aisles (3-cell-wide EMPTY corridors) ─────
        for ax in (25, 50, 73):
            self.cells[9:30, ax:ax + 3] = EMPTY
            self.cells[50:71, ax:ax + 3] = EMPTY
        self.cells[30:50, 18:21] = EMPTY
        self.cells[30:50, 79:82] = EMPTY

        # ── 7. Horizontal aisles ─────────────────────────────────
        self.cells[19:22, 9:91] = EMPTY
        self.cells[58:61, 9:91] = EMPTY

        # ── 8. Vomitory gaps in inner walls (4-cell wide) ────────
        for vx in (18, 25, 48, 72, 82):
            gw = 5 if vx == 48 else 4
            self.cells[7:9, vx:vx + gw] = EMPTY
            self.cells[71:73, vx:vx + gw] = EMPTY
        for vy in (15, 19, 38, 58, 65):
            gh = 5 if vy == 38 else 4
            self.cells[vy:vy + gh, 7:9] = EMPTY
            self.cells[vy:vy + gh, 91:93] = EMPTY

        # ── 9. Structural pillars at concourse corners ───────────
        for py, px in [(3, 3), (3, 96), (76, 3), (76, 96)]:
            if 0 <= py < H and 0 <= px < W:
                self.cells[py, px] = WALL
        # Pillars along concourse for realism
        for px in (20, 40, 60, 80):
            self.cells[2, px] = WALL
            self.cells[77, px] = WALL
        for py in (20, 40, 60):
            self.cells[py, 2] = WALL
            self.cells[py, 97] = WALL

        # ── 10. Exits ────────────────────────────────────────────
        mid_x = W // 2
        mid_y = H // 2

        self.cells[0, mid_x - 2:mid_x + 3] = EXIT
        self.exits.append({"id": "A", "x": mid_x, "y": 0, "width": 5, "type": "main", "status": "open"})

        self.cells[H - 1, mid_x - 2:mid_x + 3] = EXIT
        self.exits.append({"id": "B", "x": mid_x, "y": H - 1, "width": 5, "type": "main", "status": "open"})

        self.cells[mid_y - 2:mid_y + 3, 0] = EXIT
        self.exits.append({"id": "C", "x": 0, "y": mid_y, "width": 5, "type": "main", "status": "open"})

        self.cells[mid_y - 2:mid_y + 3, W - 1] = EXIT
        self.exits.append({"id": "D", "x": W - 1, "y": mid_y, "width": 5, "type": "main", "status": "open"})

        self.cells[0, 82:87] = EXIT
        self.exits.append({"id": "G", "x": 84, "y": 0, "width": 5, "type": "main", "status": "open"})

        self.cells[H - 1, 13:18] = EXIT
        self.exits.append({"id": "H", "x": 15, "y": H - 1, "width": 5, "type": "main", "status": "open"})

        self.cells[0, 15:18] = EXIT
        self.exits.append({"id": "E", "x": 16, "y": 0, "width": 3, "type": "emergency", "status": "emergency_only"})

        self.cells[H - 1, 82:85] = EXIT
        self.exits.append({"id": "F", "x": 83, "y": H - 1, "width": 3, "type": "emergency", "status": "emergency_only"})

        self.dirty = True

    # ── layout data for frontend rendering ───────────────────

    def _wall_segments(self, fixed: int, start: int, end: int, axis: str) -> list[dict]:
        """Scan a row or column and return contiguous WALL runs as rectangles."""
        segs: list[dict] = []
        run = None
        for i in range(start, end):
            is_wall = int(self.cells[fixed, i] if axis == "h" else self.cells[i, fixed]) == WALL
            if is_wall:
                if run is None:
                    run = i
            else:
                if run is not None:
                    if axis == "h":
                        segs.append({"x": run, "y": fixed, "w": i - run, "h": 1})
                    else:
                        segs.append({"x": fixed, "y": run, "w": 1, "h": i - run})
                    run = None
        if run is not None:
            length = end - run
            if axis == "h":
                segs.append({"x": run, "y": fixed, "w": length, "h": 1})
            else:
                segs.append({"x": fixed, "y": run, "w": 1, "h": length})
        return segs

    def get_layout_rects(self) -> dict:
        walls = []
        # Inner bowl walls (2 cells thick, scanned for vomitory gaps)
        for row in (7, 8):
            walls.extend(self._wall_segments(row, 7, 93, "h"))
        for row in (71, 72):
            walls.extend(self._wall_segments(row, 7, 93, "h"))
        for col in (7, 8):
            walls.extend(self._wall_segments(col, 7, 73, "v"))
        for col in (91, 92):
            walls.extend(self._wall_segments(col, 7, 73, "v"))
        # Section divider walls
        walls.extend(self._wall_segments(16, 9, 91, "h"))
        walls.extend(self._wall_segments(23, 9, 91, "h"))
        walls.extend(self._wall_segments(57, 9, 91, "h"))
        walls.extend(self._wall_segments(64, 9, 91, "h"))
        walls.extend(self._wall_segments(22, 30, 50, "v"))
        walls.extend(self._wall_segments(77, 30, 50, "v"))
        return {
            "walls": walls,
            "seats": [
                {"x": 9, "y": 9, "w": 82, "h": 7, "section": "north"},
                {"x": 9, "y": 17, "w": 82, "h": 2, "section": "north"},
                {"x": 9, "y": 22, "w": 82, "h": 8, "section": "north"},
                {"x": 9, "y": 50, "w": 82, "h": 7, "section": "south"},
                {"x": 9, "y": 61, "w": 82, "h": 3, "section": "south"},
                {"x": 9, "y": 65, "w": 82, "h": 6, "section": "south"},
                {"x": 9, "y": 30, "w": 26, "h": 20, "section": "west"},
                {"x": 65, "y": 30, "w": 26, "h": 20, "section": "east"},
            ],
            "pitch": {"x": 35, "y": 30, "w": 30, "h": 20},
            "concourse": [
                {"x": 1, "y": 1, "w": 98, "h": 6},
                {"x": 1, "y": 73, "w": 98, "h": 6},
                {"x": 1, "y": 7, "w": 6, "h": 66},
                {"x": 93, "y": 7, "w": 6, "h": 66},
            ],
            "aisles": [
                {"x": 25, "y": 9, "w": 3, "h": 62},
                {"x": 50, "y": 9, "w": 3, "h": 62},
                {"x": 73, "y": 9, "w": 3, "h": 62},
                {"x": 18, "y": 30, "w": 3, "h": 20},
                {"x": 79, "y": 30, "w": 3, "h": 20},
                {"x": 9, "y": 19, "w": 82, "h": 3},
                {"x": 9, "y": 58, "w": 82, "h": 3},
            ],
        }

    # ── queries ──────────────────────────────────────────────

    def is_walkable(self, x: int, y: int) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        return int(self.cells[y, x]) in WALKABLE_TYPES

    def get_exits(self) -> list[dict]:
        return [e for e in self.exits if e["status"] in ("open", "emergency_only")]

    def get_exit(self, exit_id: str) -> Optional[dict]:
        for e in self.exits:
            if e["id"] == exit_id:
                return e
        return None

    def get_exit_cells(self, exit_id: str) -> list[tuple[int, int]]:
        """Return all (x, y) grid cells belonging to an exit."""
        info = self.get_exit(exit_id)
        if info is None:
            return []
        ex, ey, w = info["x"], info["y"], info["width"]
        half = w // 2
        cells: list[tuple[int, int]] = []
        if ey == 0 or ey == self.height - 1:
            for dx in range(-half, half + 1):
                cx = ex + dx
                if 0 <= cx < self.width:
                    cells.append((cx, ey))
        else:
            for dy in range(-half, half + 1):
                cy = ey + dy
                if 0 <= cy < self.height:
                    cells.append((ex, cy))
        return cells

    # ── mutations ────────────────────────────────────────────

    def inject_obstacle(self, x: int, y: int, obstacle_type: str = "fire") -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        current = int(self.cells[y, x])
        if current == EXIT:
            return
        existing = next((h for h in self.hazards if h["x"] == x and h["y"] == y), None)
        if existing is not None:
            existing["type"] = obstacle_type
        else:
            self.hazards.append({"x": x, "y": y, "type": obstacle_type, "original": current})
        cell_val = FIRE if obstacle_type == "fire" else BARRICADE
        self.cells[y, x] = cell_val
        self.dirty = True

    def remove_obstacle(self, x: int, y: int) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return
        restored = EMPTY
        for h in self.hazards:
            if h["x"] == x and h["y"] == y:
                restored = h.get("original", EMPTY)
                break
        self.cells[y, x] = restored
        self.hazards = [h for h in self.hazards if not (h["x"] == x and h["y"] == y)]
        self.dirty = True

    def adjust_exit_weight(self, exit_id: str, penalty: float = 0.0, bonus: float = 0.0) -> None:
        current = self.exit_weights.get(exit_id, 0.0)
        new_val = current + penalty - bonus
        self.exit_weights[exit_id] = max(-5.0, min(new_val, 20.0))
        self.dirty = True

    def open_exit(self, exit_id: str) -> bool:
        info = self.get_exit(exit_id)
        if info is None:
            return False
        if info["status"] == "open":
            return False
        info["status"] = "open"
        for cx, cy in self.get_exit_cells(exit_id):
            self.cells[cy, cx] = EXIT
        self.dirty = True
        return True

    def close_exit(self, exit_id: str) -> bool:
        info = self.get_exit(exit_id)
        if info is None:
            return False
        if info["status"] == "closed":
            return False
        info["status"] = "closed"
        for cx, cy in self.get_exit_cells(exit_id):
            self.cells[cy, cx] = WALL
        self.dirty = True
        return True


# ── matplotlib visualisation ─────────────────────────────────

_CELL_COLORS = {
    EMPTY: (0.15, 0.15, 0.20),
    WALL: (0.40, 0.40, 0.45),
    EXIT: (0.20, 0.80, 0.40),
    OBSTACLE: (0.60, 0.60, 0.10),
    SEAT: (0.25, 0.35, 0.55),
    FIRE: (0.90, 0.25, 0.15),
    BARRICADE: (0.55, 0.30, 0.10),
}


_CELL_LABELS = {
    EMPTY: "",
    WALL: "W",
    EXIT: "E",
    OBSTACLE: "O",
    SEAT: "S",
    FIRE: "F",
    BARRICADE: "B",
}


def visualise_grid(
    grid: Grid,
    title: str = "Stadium Grid",
    save_path: Optional[str] = None,
    region: Optional[tuple[int, int, int, int]] = None,
) -> None:
    """Render the grid as a colour-mapped image via matplotlib.

    *region* = ``(x0, y0, x1, y1)`` crops to that rectangle and enables
    per-cell grid lines + type labels — useful for debugging exits, fire
    placement, and pathfinding around a small area.  Keep regions ≤ ~40×40
    for readable labels.

    Saves to *save_path* (png, pdf, …) when given, otherwise displays.
    """
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Rectangle

    colors = [_CELL_COLORS.get(i, (0, 0, 0)) for i in range(max(_CELL_COLORS) + 1)]
    cmap = ListedColormap(colors)

    if region:
        x0, y0, x1, y1 = region
        x0, x1 = max(0, x0), min(grid.width, x1)
        y0, y1 = max(0, y0), min(grid.height, y1)
        patch = grid.cells[y0:y1, x0:x1]
        rw, rh = x1 - x0, y1 - y0
        scale = max(0.45, 12 / max(rw, rh))
        fig, ax = plt.subplots(figsize=(rw * scale, rh * scale))

        ax.imshow(
            patch, cmap=cmap, vmin=0, vmax=len(colors) - 1,
            origin="upper", interpolation="nearest",
            extent=(x0 - 0.5, x1 - 0.5, y1 - 0.5, y0 - 0.5),
        )

        for cy in range(y0, y1):
            for cx in range(x0, x1):
                val = int(grid.cells[cy, cx])
                label = _CELL_LABELS.get(val, "?")
                if label:
                    ax.text(
                        cx, cy, label,
                        ha="center", va="center",
                        fontsize=max(6, int(11 - rw * 0.12)),
                        color="white", alpha=0.85,
                    )

        ax.set_xticks(range(x0, x1))
        ax.set_yticks(range(y0, y1))
        ax.set_xlim(x0 - 0.5, x1 - 0.5)
        ax.set_ylim(y1 - 0.5, y0 - 0.5)
        ax.grid(True, color="gray", linewidth=0.5, alpha=0.4)
        ax.tick_params(labelsize=7, colors="gray")
    else:
        fig, ax = plt.subplots(figsize=(12, 9))
        ax.imshow(
            grid.cells, cmap=cmap, vmin=0, vmax=len(colors) - 1,
            origin="upper", interpolation="nearest",
        )

    for e in grid.exits:
        ex, ey = e["x"], e["y"]
        if region and not (x0 <= ex < x1 and y0 <= ey < y1):
            continue
        ax.annotate(
            e["id"],
            (ex, ey),
            fontsize=10,
            fontweight="bold",
            color="white",
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.2", fc="black", alpha=0.6),
        )

    ax.set_title(title, fontsize=14, color="white")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    fig.patch.set_facecolor("#1e1e2e")
    ax.set_facecolor("#1e1e2e")
    ax.tick_params(colors="gray")
    ax.xaxis.label.set_color("gray")
    ax.yaxis.label.set_color("gray")

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
        plt.close(fig)
    else:
        plt.show()
