"""Adjacency-list road network representation."""

from typing import Dict, List, Tuple


class Graph:
    """Directed weighted graph representing road intersections and segments."""

    def __init__(self) -> None:
        # Initialize an empty adjacency list mapping each node ID to a list of (neighbour_id, distance) pairs
        self.adjacency: Dict[int, List[Tuple[int, float]]] = {}

    def add_node(self, node_id: int) -> None:
        """Add a road junction to the graph if it does not already exist."""
        # Avoid overwriting existing outgoing edges when a node is registered more than once
        if node_id not in self.adjacency:
            self.adjacency[node_id] = []

    def add_edge(self, start: int, end: int, distance: float) -> None:
        """Add a directed road segment from `start` to `end` weighted by `distance`."""
        # Append a one-way edge; assumes `start` has already been added to `self.adjacency`
        self.adjacency[start].append((end, distance))

    def neighbours(self, node_id: int) -> List[Tuple[int, float]]:
        """Return outgoing road segments as `(neighbour_id, distance)` pairs for `node_id`."""
        # Return an empty list if `node_id` is not present or has no outgoing edges
        return self.adjacency.get(node_id, [])
