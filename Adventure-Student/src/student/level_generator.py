"""Build a level using the supplied terrain generator."""

from collections import deque
from random import Random

from src.api import (
    ArtifactDefinition, CharacterDefinition, EnemyDefinition, GenerationFailure,
    LevelDefinition, LevelSpecification, Position, TerrainGeneratorContract,
    TerrainTopology,
)


class LevelGenerator:
    """Use the supplied terrain generator; do not create a new one."""

    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        self._terrain_generator = terrain_generator

    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        rng = Random(seed)
        terrain_spec = specification.terrain_spec
        terrain = self._terrain_generator.generate_terrain(terrain_spec, seed)

        # 1. List all floor cells.
        cells = []
        for row in range(terrain.rows):
            for column in range(terrain.columns):
                position = Position(row, column)
                if terrain.is_traversable(position):
                    cells.append(position)

        # 2. Choose the start and exit.
        start, exit_position = self._chooseEndpoints(terrain, cells, specification, rng)

        # 3. Place artifacts and enemies (never on the start or exit).
        free = [cell for cell in cells if cell != start and cell != exit_position]
        rng.shuffle(free)
        total = specification.artifact_count + specification.enemy_count

        if total > len(free) and not specification.allow_entity_overlap:
            raise GenerationFailure("LevelGenerator", "NOT_ENOUGH_CELLS")

        spots = []
        for index in range(total):
            spots.append(free[index % len(free)])

        artifacts = []
        for index in range(specification.artifact_count):
            value = rng.randint(specification.artifact_value_min, specification.artifact_value_max)
            artifacts.append(ArtifactDefinition(f"artifact-{index}", spots[index], value))

        enemies = []
        for index in range(specification.enemy_count):
            penalty = rng.randint(specification.enemy_penalty_min, specification.enemy_penalty_max)
            position = spots[specification.artifact_count + index]
            enemies.append(EnemyDefinition(f"enemy-{index}", position, penalty))

        return LevelDefinition(
            level_id=specification.level_id,
            profile_id=specification.profile_id,
            seed=seed,
            terrain=terrain,
            start=start,
            exit=exit_position,
            character=CharacterDefinition(specification.agent_id),
            artifacts=tuple(artifacts),
            enemies=tuple(enemies),
        )

    def _neighbors(self, terrain, position):
        result = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            neighbor = Position(position.row + dr, position.column + dc)
            if terrain.is_traversable(neighbor):
                result.append(neighbor)
        return result

    def _distances(self, terrain, start):
        distances = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in self._neighbors(terrain, current):
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)
        return distances

    def _chooseEndpoints(self, terrain, cells, specification, rng):
        # Paths and trees must start and end at a dead end.
        candidates = cells
        if specification.terrain_spec.topology != TerrainTopology.GENERAL:
            candidates = [c for c in cells if len(self._neighbors(terrain, c)) == 1]

        pairs = []
        for start in candidates:
            distances = self._distances(terrain, start)
            for end in candidates:
                moves = distances.get(end, 0)
                if (start != end
                        and specification.min_route_moves <= moves <= specification.max_route_moves):
                    pairs.append((start, end))

        if specification.require_alternate_path:
            pairs = [p for p in pairs if self._hasTwoRoutes(terrain, p[0], p[1])]

        if not pairs:
            raise GenerationFailure("LevelGenerator", "NO_VALID_ENDPOINTS")
        return rng.choice(pairs)

    def _hasTwoRoutes(self, terrain, start, end):
        # Find one route, then block each of its steps and search again.
        parents = {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in self._neighbors(terrain, current):
                if neighbor not in parents:
                    parents[neighbor] = current
                    queue.append(neighbor)

        child = end
        while child != start:
            blocked = {child, parents[child]}
            seen = {start}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbor in self._neighbors(terrain, current):
                    if {current, neighbor} != blocked and neighbor not in seen:
                        seen.add(neighbor)
                        queue.append(neighbor)
            if end in seen:
                return True
            child = parents[child]
        return False
