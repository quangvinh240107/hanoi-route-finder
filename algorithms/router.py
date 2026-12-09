"""Shortest-path route solver over the road network."""

import math
from typing import Dict, List, Tuple
from .graph import Graph
from .priority_queue import MinPriorityQueue
from .reconstructor import rebuild_path


def find_route_path(graph: Graph, start: int, end: int) -> Tuple[List[int], float]:
    """Compute `(path, total_distance)` for the shortest route from `start` to `end` using Dijkstra's algorithm.

    Uses lazy deletion on `MinPriorityQueue` to skip outdated distance entries,
    and returns `([], math.inf)` if `end` is not reachable from `start`.
    """
    # Return immediately when the origin and destination are the same junction
    if start == end:
        return [start], 0.0

    # Track the shortest known distance from `start` to each reached node
    distances: Dict[int, float] = {start: 0.0}
    # Record parent nodes to reconstruct the optimal route once `end` is reached
    previous: Dict[int, int] = {}
    queue = MinPriorityQueue()
    queue.push(0.0, start)

    while not queue.is_empty():
        current_distance, current = queue.pop()

        # Ignore stale heap entries if a shorter distance to `current` was already recorded
        if current_distance != distances.get(current):
            continue

        # The first time `end` is popped, its shortest path is guaranteed optimal (non-negative weights)
        if current == end:
            return rebuild_path(previous, start, end), current_distance

        # Relax outgoing road segments and push improved neighbour distances onto the heap
        for neighbour, road_distance in graph.neighbours(current):
            new_distance = current_distance + road_distance
            if new_distance < distances.get(neighbour, math.inf):
                distances[neighbour] = new_distance
                previous[neighbour] = current
                queue.push(new_distance, neighbour)

    # Queue exhausted without reaching `end`
    return [], math.inf
