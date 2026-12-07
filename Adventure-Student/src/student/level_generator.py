"""TODO: build a canonical level using the injected terrain generator."""

from collections import deque
from random import Random

from src.api import (
    ArtifactDefinition, CharacterDefinition, EnemyDefinition, GenerationFailure,
    LevelDefinition, LevelSpecification, Position, TerrainGeneratorContract,
    TerrainTopology,
)

_DELTAS = ((-1, 0), (1, 0), (0, -1), (0, 1))

class LevelGenerator:
    """Use the supplied TerrainGeneratorContract; do not instantiate a replacement."""

    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        if not callable(getattr(terrain_generator, "generate_terrain", None)):
            raise TypeError("terrain_generator must provide generate_terrain().")
        self._terrain_generator = terrain_generator

    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        rng = Random(seed)
        terrain = self._terrain_generator.generate_terrain(specification.terrain_specification, seed)
        artifact_cells = self._select_cells(terrain, specification.artifact_count, rng)
        enemy_cells = self._select_cells(terrain, specification.enemy_count, rng)
        start_cell = self._select_start_cell(terrain, rng)
        exit_cell = self._select_exit_cell(terrain, rng)

        artifacts = tuple(
            ArtifactDefinition(
                artifact_id=f"artifact-{index}",
                position=Position(*cell),
                value=rng.randint(specification.artifact_value_min, specification.artifact_value_max),
            )
            for index, cell in enumerate(artifact_cells)
                )
        enemies = tuple(
                    EnemyDefinition(
                        enemy_id=f"enemy-{index}",
                        position=Position(*cell),
                        encounter_penalty=rng.randint(specification.enemy_penalty_min, specification.enemy_penalty_max),
                    )
                    for index, cell in enumerate(enemy_cells)
                )
        return LevelDefinition(
                    level_id=specification.level_id,
                    profile_id=specification.profile_id,
                    seed=seed,
                    terrain=terrain,
                    start=Position(*start_cell),
                    exit=Position(*exit_cell),
                    character=CharacterDefinition(specification.agent_id),
                    artifacts=artifacts,
                    enemies=enemies,
                )

        raise GenerationFailure("LevelGenerator", "NO_VALID_LEVEL_WITHIN_ATTEMPTS")

    @staticmethod
    def _graph(cells):
        available = set(cells)
        return {p: tuple((p[0] + dr, p[1] + dc) for dr, dc in _DELTAS
                         if (p[0] + dr, p[1] + dc) in available) for p in cells}

    @staticmethod
    def _endpoint_pairs(cells, graph, topology):
        if topology in (TerrainTopology.STRAIGHT_PATH, TerrainTopology.BENT_PATH):
            leaves = [p for p in cells if len(graph[p]) == 1]
            if len(leaves) != 2:
                return []
            pairs = [(leaves[0], leaves[1])]
        else:
            pairs = [(a, b) for i, a in enumerate(cells) for b in cells[i + 1:]]
        result = []
        for start, end in pairs:
            distances = {start: 0}
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for neighbor in graph[current]:
                    if neighbor not in distances:
                        distances[neighbor] = distances[current] + 1
                        queue.append(neighbor)
            if end in distances:
                result.append((start, end, distances[end]))
        return result

    @staticmethod
    def _shape_is_valid(specification, graph, start, end):
        degrees = {p: len(neighbors) for p, neighbors in graph.items()}
        branches = sum(degree >= 3 for degree in degrees.values())
        dead_ends = sum(degree == 1 for degree in degrees.values())
        if branches < specification.min_branch_tiles or dead_ends > specification.max_dead_end_tiles:
            return False
        if specification.require_alternate_path:
            # An alternate route exists iff an edge on a start-to-exit path is not a bridge.
            parent = {start: None}
            discovery = {start: 0}
            low = {start: 0}
            bridges = set()
            stack = [(start, iter(graph[start]))]
            while stack:
                node, iterator = stack[-1]
                neighbor = next(iterator, None)
                if neighbor is None:
                    stack.pop()
                    previous = parent[node]
                    if previous is not None:
                        if low[node] > discovery[previous]:
                            bridges.add((previous, node))
                        low[previous] = min(low[previous], low[node])
                    continue
                if neighbor == parent[node]:
                    continue
                if neighbor in discovery:
                    low[node] = min(low[node], discovery[neighbor])
                else:
                    parent[neighbor] = node
                    discovery[neighbor] = low[neighbor] = len(discovery)
                    stack.append((neighbor, iter(graph[neighbor])))
            node = end
            while node != start:
                previous = parent.get(node)
                if previous is None:
                    return False
                if (previous, node) not in bridges:
                    return True
                node = previous
            return False
        return True

        # Preserve specification identities and seed; choose valid opposite endpoints.
        raise NotImplementedError("TODO LevelGenerator.generate_level")
