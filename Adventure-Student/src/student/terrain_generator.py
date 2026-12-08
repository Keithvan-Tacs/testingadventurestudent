"""TODO: generate canonical terrain deterministically from specification and seed."""

from random import Random
from src.api import Terrain, TerrainGenerationSpec, TerrainTopology, GenerationFailure

_DELTAS = ((-1,  0), (1, 0), (0, -1), (0, 1))

class TerrainGenerator:
    """Keep state local; identical inputs must also agree across fresh instances."""

    def __init__(self) -> None:
        pass

       

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        rng = Random(seed)
        rows = specification.rows
        columns = specification.columns
        count = specification.max_open_tiles
        topology = specification.topology

        if topology == TerrainTopology.STRAIGHT_PATH:
            cells = self._straight_path(rows, columns, min(count, max(rows, columns)), rng)
        elif topology == TerrainTopology.BENT_PATH:
            cells = self._bent_path(rows, columns, min(count, rows + columns - 1), rng)
        elif topology == TerrainTopology.BRANCHING_TREE:
            cells = self._branching_tree(rows, columns, count, rng)
        else:
            cells = self._general(rows, columns, count, rng)

        if cells is None:
            raise GenerationFailure("TerrainGenerator", "NO_VALID_TERRAIN_WITHIN_ATTEMPTS")

        grid = [["#"] * columns for _ in range(rows)]
        for row, column in cells:
            grid[row][column] = "."
        return Terrain(tuple("".join(line) for line in grid))

    @staticmethod
    def _straight_path(rows, columns, count, rng):
        if count == 0:
            return set()
        options = []
        if count <= columns:
            for row in range(rows):
                start = rng.randrange(columns - count + 1)
                options.append({(row, c) for c in range(start, start + count)})
        if count <= rows:
            for column in range(columns):
                start = rng.randrange(rows - count + 1)
                options.append({(r, column) for r in range(start, start + count)})
        return rng.choice(options) if options else None

    @staticmethod
    def _bent_path(rows, columns, count, rng):
        if count < 3 or rows < 2 or columns < 2 or count > rows + columns - 1:
            return None
        # Pick a corner and split the path into a horizontal and vertical arm.
        horizontal = rng.randint(2, min(columns, count - 1))
        vertical = count - horizontal + 1
        if vertical < 2 or vertical > rows:
            horizontal = count - min(rows, count - 1) + 1
            vertical = count - horizontal + 1
        if not (2 <= horizontal <= columns and 2 <= vertical <= rows):
            return None
        top = rng.choice((0, rows - 1))
        left = rng.choice((0, columns - 1))
        dc = 1 if left == 0 else -1
        dr = 1 if top == 0 else -1
        corner = (top, left)
        cells = { (top, left + dc * offset) for offset in range(horizontal) }
        end_column = left + dc * (horizontal - 1)
        cells.update((top + dr * offset, end_column) for offset in range(1, vertical))
        return cells

    @staticmethod
    def _general(rows, columns, count, rng):
        total = rows * columns
        if count > total:
            return None
        if count == 0:
            return set()
        cells = {(rng.randrange(rows), rng.randrange(columns))}
        while len(cells) < count:
            frontier = set()
            for row, column in cells:
                for dr, dc in _DELTAS:
                    point = (row + dr, column + dc)
                    if 0 <= point[0] < rows and 0 <= point[1] < columns and point not in cells:
                        frontier.add(point)
            if not frontier:
                return None
            cells.add(rng.choice(sorted(frontier)))
        return cells

    @staticmethod
    def _branching_tree(rows, columns, count, rng):
        if count < 4 or rows * columns < count:
            return None
        for _ in range(500):
            cells = {(rng.randrange(rows), rng.randrange(columns))}
            parents = {}
            while len(cells) < count:
                choices = []
                for row, column in cells:
                    for dr, dc in _DELTAS:
                        point = (row + dr, column + dc)
                        if not (0 <= point[0] < rows and 0 <= point[1] < columns) or point in cells:
                            continue
                        # Adding a tile beside only its parent prevents cycles.
                        neighbors = sum((point[0] + ar, point[1] + ac) in cells for ar, ac in _DELTAS)
                        if neighbors == 1:
                            choices.append((point, (row, column)))
                if not choices:
                    break
                point, parent = rng.choice(choices)
                cells.add(point)
                parents[point] = parent
            if len(cells) == count:
                degrees = {p: sum((p[0] + dr, p[1] + dc) in cells for dr, dc in _DELTAS) for p in cells}
                if any(degree >= 3 for degree in degrees.values()):
                    return cells
        return None
