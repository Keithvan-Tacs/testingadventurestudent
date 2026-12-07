"""TODO: select one public action from each immutable world observation."""

"""Agent controller implementation."""

from collections import deque

from src.api import (
    Position,
    WorldAction,
    WorldActionType,
    WorldSnapshot,
)


class AgentController:
    """Plan safe actions using the current world snapshot."""

    def __init__(self) -> None:
        self._visited_positions = set()
        self._planned_route = []

    def choose_action(self,state: WorldSnapshot,agent_id: str,) -> WorldAction:

        level = state.level
        terrain = state.terrain
        start = state.agent_position
        exit_position = state.exit_position

        allowed = set(state.allowed_actions)

        collected = frozenset(state.collected_artifact_ids)
        defeated = frozenset(state.defeated_enemy_ids)

        artifacts = {
            item.artifact_id: item
            for item in level.artifacts
        }

        patrols = {
            patrol.enemy_id: patrol
            for patrol in level.patrols
        }

        patrol_ids = set(patrols.keys())

        # Only static enemies can be engaged.
        enemies = {
            item.enemy_id: item
            for item in level.enemies
            if item.enemy_id not in patrol_ids
        }

        observations = {
            item.enemy_id: item
            for item in state.enemy_observations
        }

        patrol_phases = {}

        for enemy_id, patrol in patrols.items():
            observation = observations.get(enemy_id)

            if observation is not None and observation.phase is not None:
                patrol_phases[enemy_id] = observation.phase
            else:
                patrol_phases[enemy_id] = (patrol.initial_phase + state.turn) % patrol.period

        directions = (
            (-1, 0, WorldActionType.MOVE_NORTH),
            (1, 0, WorldActionType.MOVE_SOUTH),
            (0, -1, WorldActionType.MOVE_WEST),
            (0, 1, WorldActionType.MOVE_EAST),
        )

        required_artifacts = frozenset(artifacts)

        def patrol_position(enemy_id, elapsed):
            patrol = patrols[enemy_id]
            phase = (patrol_phases[enemy_id] + elapsed) % patrol.period

            return patrol.positions[phase]

        def patrol_collision(position, elapsed):
            for enemy_id in patrols:
                if patrol_position(enemy_id, elapsed) == position:
                    return True
            return False

        def static_occupancy():
            return {
                enemy.position
                for enemy_id, enemy in enemies.items()
                if enemy_id not in defeated
            }

        def within_limits(elapsed):
            next_turn = state.turn + elapsed

            if next_turn > state.max_turns:
                return False

            if (state.deadline_turn is not None
                and next_turn > state.deadline_turn
            ):
                return False

            return True

        # Already at the exit with all artifacts collected.
        if start == exit_position and collected == required_artifacts:
            return WorldAction(WorldActionType.EXIT)

        # BFS state:
        # position, collected IDs, defeated IDs, elapsed actions, first action
        initial = (start, collected, defeated, 0, None)

        queue = deque([initial])
        visited = {
            (start, collected, defeated, 0)
        }

        while queue:
            position, found, defeated_ids, elapsed, first_action = (queue.popleft())

            next_elapsed = elapsed + 1

            if not within_limits(next_elapsed):
                continue

            # Complete the adventure only after all artifacts
            # have been explicitly collected.
            if (
                position == exit_position
                and found == required_artifacts
                and WorldActionType.EXIT in allowed
            ):
                if first_action is not None:
                    return first_action

                return WorldAction(WorldActionType.EXIT)

            occupied = {
                enemy.position
                for enemy_id, enemy in enemies.items()
                if enemy_id not in defeated_ids
            }

            current_patrol_positions = {
                patrol_position(enemy_id, elapsed)
                for enemy_id in patrols
            }

            next_patrol_positions = {
                patrol_position(enemy_id, next_elapsed)
                for enemy_id in patrols
            }

            def add_state(new_position, new_found, new_defeated, action):
                if new_position in next_patrol_positions:
                    return

                key = (new_position, new_found, new_defeated, next_elapsed,)

                if key in visited:
                    return

                visited.add(key)

                selected_action = (action if first_action is None else first_action)

                queue.append((new_position, new_found, new_defeated, next_elapsed, selected_action,))

            # 1. Collect an artifact on the current tile.
            if WorldActionType.COLLECT in allowed:
                for artifact_id, artifact in artifacts.items():
                    if (artifact_id not in found
                        and artifact.position == position
                    ):
                        action = WorldAction(WorldActionType.COLLECT, target_id=artifact_id,)

                        add_state(position, found | {artifact_id}, defeated_ids, action,)

            # 2. Move to a legal neighboring floor tile.
            for dr, dc, action_type in directions:
                if action_type not in allowed:
                    continue

                destination = Position(position.row + dr, position.column + dc,)

                if not terrain.is_traversable(destination):
                    continue

                if destination in occupied:
                    continue

                if destination in current_patrol_positions:
                    continue

                action = WorldAction(action_type)

                add_state(destination, found, defeated_ids, action,)

            # 3. Engage adjacent static enemies only.
            if WorldActionType.ENGAGE in allowed:
                for enemy_id, enemy in enemies.items():
                    if enemy_id in defeated_ids:
                        continue

                    if enemy.position.manhattan_distance(position) == 1:
                        action = WorldAction(WorldActionType.ENGAGE,target_id=enemy_id,)

                        add_state(position, found, defeated_ids | {enemy_id}, action,)

            # 4. Wait when the patrol timing requires it.
            if WorldActionType.WAIT in allowed:
                action = WorldAction.wait()

                add_state(position, found, defeated_ids, action,) 

        # No safe complete route was found.
        if WorldActionType.WAIT in allowed:
            return WorldAction.wait()

        raise RuntimeError("No safe route to the exit was found.")
