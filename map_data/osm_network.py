"""OpenStreetMap road data -> Graph, so routes are computed by this project's own Heap-Dijkstra."""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from algorithms.graph import Graph
from .network import distance_metres
from algorithms.router import find_route_path

MAP_FILE = Path(__file__).resolve().parent.parent / "data" / "hanoi_roads.json"

# OSM highway=* values a car may drive on (each may also have a "_link" ramp variant)
ROAD_TYPES = (
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "living_street",
)
DRIVABLE = set(ROAD_TYPES) | {f"{name}_link" for name in ROAD_TYPES}

CELL = 0.005  # spatial index cell size in degrees (roughly 500 m)
MAX_SNAP_METRES = 1000.0


def _direction(tags: Dict[str, str]) -> int:
    """Determine road traversal direction: 1 (forward), -1 (reverse), or 0 (bidirectional)."""
    oneway = tags.get("oneway", "")
    if oneway in ("yes", "true", "1"):
        return 1
    if oneway in ("-1", "reverse"):
        return -1
    if oneway == "no":
        return 0
    # Roundabouts and motorways are one-way unless tagged otherwise
    if tags.get("junction") == "roundabout" or tags.get("highway") == "motorway":
        return 1
    return 0


def _is_drivable(tags: Dict[str, str]) -> bool:
    """Return True if an OSM way's `highway` and access tags permit drivable traffic."""
    if tags.get("highway") not in DRIVABLE or tags.get("area") == "yes":
        return False
    # The most specific access tag wins
    for key in ("motorcar", "motor_vehicle", "vehicle", "access"):
        if key in tags:
            return tags[key] not in ("no", "private")
    return True


def _largest_strong_component(adjacency: Dict[int, List[Tuple[int, float]]]) -> List[int]:
    """Find the largest strongly connected component iteratively using Kosaraju's algorithm."""
    visited = set()
    order: List[int] = []
    for root in adjacency:
        if root in visited:
            continue
        visited.add(root)
        stack = [(root, iter(adjacency[root]))]
        while stack:
            node, neighbours = stack[-1]
            for nxt, _ in neighbours:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append((nxt, iter(adjacency[nxt])))
                    break
            else:
                stack.pop()
                order.append(node)

    reverse: Dict[int, List[int]] = {node: [] for node in adjacency}
    for node, edges in adjacency.items():
        for nxt, _ in edges:
            reverse[nxt].append(node)

    assigned = set()
    best: List[int] = []
    for root in reversed(order):
        if root in assigned:
            continue
        assigned.add(root)
        component = [root]
        pending = [root]
        while pending:
            for nxt in reverse[pending.pop()]:
                if nxt not in assigned:
                    assigned.add(nxt)
                    component.append(nxt)
                    pending.append(nxt)
        if len(component) > len(best):
            best = component
    return best


class OsmRoadNetwork:
    """Directed road graph built from an Overpass API JSON export."""

    def __init__(self, data: Dict[str, Any]) -> None:
        """Parse Overpass elements, retain the largest SCC, and build the indexed `Graph`."""
        elements = data.get("elements") or []
        positions = {e["id"]: (e["lat"], e["lon"]) for e in elements if e.get("type") == "node"}

        full = Graph()
        names: Dict[Tuple[int, int], Tuple[float, str]] = {}

        def connect(u: int, v: int, metres: float, name: str) -> None:
            """Add a directed edge `u -> v` and keep the shortest road name for that pair."""
            full.add_edge(u, v, metres)
            if (u, v) not in names or metres < names[(u, v)][0]:
                names[(u, v)] = (metres, name)

        for way in elements:
            if way.get("type") != "way":
                continue
            tags = way.get("tags") or {}
            if not _is_drivable(tags):
                continue
            name = tags.get("name") or tags.get("ref") or "Local Road"
            direction = _direction(tags)
            refs = [ref for ref in way.get("nodes") or [] if ref in positions]
            for a, b in zip(refs, refs[1:]):
                if a == b:
                    continue
                full.add_node(a)
                full.add_node(b)
                metres = distance_metres(*positions[a], *positions[b])
                if direction >= 0:
                    connect(a, b, metres, name)
                if direction <= 0:
                    connect(b, a, metres, name)

        # Keep only roads that can all reach each other, so a snapped point is never a dead end
        keep = _largest_strong_component(full.adjacency)
        if len(keep) < 2:
            raise ValueError("The map file contains no connected drivable roads.")
        new_id = {osm_id: index for index, osm_id in enumerate(keep)}

        self.graph = Graph()
        self.coords: List[Tuple[float, float]] = [positions[osm_id] for osm_id in keep]
        self.names: Dict[Tuple[int, int], str] = {}
        self.cells: Dict[Tuple[int, int], List[int]] = {}
        self.edge_count = 0

        for index, (lat, lon) in enumerate(self.coords):
            self.graph.add_node(index)
            self.cells.setdefault(self._cell(lat, lon), []).append(index)

        for osm_id in keep:
            u = new_id[osm_id]
            for neighbour, metres in full.neighbours(osm_id):
                if neighbour in new_id:
                    v = new_id[neighbour]
                    self.graph.add_edge(u, v, metres)
                    self.names[(u, v)] = names[(osm_id, neighbour)][1]
                    self.edge_count += 1

    @property
    def node_count(self) -> int:
        """Return the number of vertices in the pruned connected road graph."""
        return len(self.coords)

    @staticmethod
    def _cell(lat: float, lon: float) -> Tuple[int, int]:
        """Map `(lat, lon)` coordinates to a spatial grid cell index."""
        return math.floor(lat / CELL), math.floor(lon / CELL)

    def nearest_node(self, lat: float, lon: float) -> Optional[Tuple[int, float]]:
        """Find `(node_id, distance_metres)` of the closest vertex within `MAX_SNAP_METRES`."""
        row, col = self._cell(lat, lon)
        best: Optional[Tuple[int, float]] = None
        for d_row in range(-2, 3):
            for d_col in range(-2, 3):
                for node in self.cells.get((row + d_row, col + d_col), ()):
                    metres = distance_metres(lat, lon, *self.coords[node])
                    if metres <= MAX_SNAP_METRES and (best is None or metres < best[1]):
                        best = (node, metres)
        return best

    def _steps(self, path: List[int]) -> List[Dict[str, Any]]:
        """Convert a vertex path into turn-by-turn navigation steps grouped by street name."""
        steps: List[Dict[str, Any]] = []
        previous_bearing: Optional[float] = None
        for u, v in zip(path, path[1:]):
            lat1, lon1 = self.coords[u]
            lat2, lon2 = self.coords[v]
            metres = distance_metres(lat1, lon1, lat2, lon2)
            if metres <= 0.0:
                continue
            bearing = math.degrees(
                math.atan2((lon2 - lon1) * math.cos(math.radians(lat1)), lat2 - lat1)
            )
            name = self.names[(u, v)]
            if steps and steps[-1]["name"] == name:
                steps[-1]["distance"] += metres
            else:
                modifier = "straight"
                if previous_bearing is not None:
                    turn = (bearing - previous_bearing + 540.0) % 360.0 - 180.0
                    if turn > 25.0:
                        modifier = "right"
                    elif turn < -25.0:
                        modifier = "left"
                steps.append(
                    {
                        "name": name,
                        "distance": metres,
                        "maneuver": {"type": "turn" if steps else "depart", "modifier": modifier},
                    }
                )
            previous_bearing = bearing
        return steps

    def route(self, start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> Dict[str, Any]:
        """Compute the shortest route between two coordinates using Heap-Dijkstra."""
        start = self.nearest_node(start_lat, start_lon)
        end = self.nearest_node(end_lat, end_lon)
        if start is None or end is None:
            raise ValueError("No road within 1 km of the selected point.")

        path, road_metres = find_route_path(self.graph, start[0], end[0])
        if not path:
            raise RuntimeError("No route between these points.")

        coords = [[start_lat, start_lon]]
        coords.extend(list(self.coords[node]) for node in path)
        coords.append([end_lat, end_lon])
        steps = self._steps(path)
        total = road_metres + start[1] + end[1]
        return {
            "coords": coords,
            "distance": total,
            "steps": steps,
            "singlePoint": False,
            "source": "local-dijkstra",
            "telemetry": {
                "fetchMs": 0.0,
                "vertexCount": len(coords),
                "stepCount": len(steps),
                "distance": total,
            },
        }


def load_road_network(path: Path = MAP_FILE) -> Optional[OsmRoadNetwork]:
    """Load an `OsmRoadNetwork` from `path` JSON, or return None if the file does not exist."""
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        return OsmRoadNetwork(json.load(handle))
