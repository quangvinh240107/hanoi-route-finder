"""Priority queue ordered by smallest distance first."""

import heapq
from typing import List, Tuple


class MinPriorityQueue:
    """Binary Min-Heap storing (distance, node_id) pairs."""

    def __init__(self) -> None:
        # Initialize an empty list backing the binary min-heap ordered by distance
        self._items: List[Tuple[float, int]] = []

    def push(self, distance: float, node_id: int) -> None:
        """Insert a `(distance, node_id)` pair into the heap while preserving min-heap order."""
        heapq.heappush(self._items, (distance, node_id))

    def pop(self) -> Tuple[float, int]:
        """Remove and return the `(distance, node_id)` pair with the smallest distance."""
        return heapq.heappop(self._items)

    def is_empty(self) -> bool:
        """Return True if the priority queue contains no elements, otherwise False."""
        return len(self._items) == 0

    def __len__(self) -> int:
        """Return the number of `(distance, node_id)` entries currently in the queue."""
        return len(self._items)
