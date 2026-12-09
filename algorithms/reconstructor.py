"""Reconstructs the ordered sequence of waypoints from start to end."""

from typing import Dict, List


def rebuild_path(previous: Dict[int, int], start: int, end: int) -> List[int]:
    """Reconstruct the ordered path from `start` to `end` using parent links in `previous`."""
    # Start at `end` and follow predecessor pointers backward until reaching `start`
    path = [end]
    while path[-1] != start:
        path.append(previous[path[-1]])
    # Reverse in place so the returned list runs forward from `start` to `end`
    path.reverse()
    return path
