"""Hanoi geographic bounds, distance helpers, and spatial road network graph."""

import math
from typing import Any, Dict, List, Sequence, Tuple
from algorithms.graph import Graph

# Tightened bounding box covering Hanoi's true administrative extent
HANOI_BOUNDS: Dict[str, float] = {
    "south": 20.560,
    "west": 105.332,
    "north": 21.390,
    "east": 106.030,
}

# Clockwise [lat, lon] administrative boundary ring of Hanoi (all 30 districts & towns)
HANOI_BOUNDARY_RING: List[Tuple[float, float]] = [
    (21.055, 105.334),
    (21.115, 105.336),
    (21.175, 105.355),
    (21.235, 105.382),
    (21.258, 105.415),
    (21.215, 105.448),
    (21.175, 105.485),
    (21.158, 105.545),
    (21.142, 105.615),
    (21.125, 105.665),
    (21.175, 105.672),
    (21.225, 105.715),
    (21.275, 105.755),
    (21.355, 105.775),
    (21.388, 105.815),
    (21.365, 105.865),
    (21.305, 105.895),
    (21.225, 105.915),
    (21.145, 105.935),
    (21.102, 105.948),
    (21.088, 105.988),
    (21.055, 106.025),
    (21.003, 105.995),
    (20.964, 105.985),
    (20.964, 105.961),
    (20.967, 105.949),
    (20.968, 105.935),
    (20.969, 105.927),
    (20.947, 105.924),
    (20.933, 105.912),
    (20.913, 105.905),
    (20.900, 105.892),
    (20.865, 105.915),
    (20.805, 105.928),
    (20.745, 105.948),
    (20.685, 105.955),
    (20.655, 105.915),
    (20.635, 105.855),
    (20.625, 105.795),
    (20.568, 105.755),
    (20.605, 105.712),
    (20.675, 105.695),
    (20.745, 105.675),
    (20.805, 105.645),
    (20.855, 105.605),
    (20.895, 105.575),
    (20.928, 105.545),
    (20.962, 105.495),
    (20.992, 105.445),
    (21.025, 105.385),
    (21.055, 105.334),
]

_ACTIVE_HANOI_RINGS: List[Sequence[Tuple[float, float]]] = [HANOI_BOUNDARY_RING]


def set_hanoi_boundary_rings(rings: Sequence[Sequence[Sequence[float]]]) -> None:
    """Update active backend boundary rings (e.g. from exact OSM GeoJSON)."""
    global _ACTIVE_HANOI_RINGS
    parsed: List[Sequence[Tuple[float, float]]] = []
    for ring in rings or ():
        pts = [(float(pt[0]), float(pt[1])) for pt in ring if len(pt) >= 2]
        if len(pts) >= 4:
            parsed.append(pts)
    if parsed:
        _ACTIVE_HANOI_RINGS = parsed


def _point_in_ring(lat: float, lon: float, ring: Sequence[Tuple[float, float]]) -> bool:
    """Test whether `(lat, lon)` lies inside `ring` using the even-odd ray-casting algorithm."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        yi, xi = ring[i]
        yj, xj = ring[j]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def is_inside_hanoi(lat: float, lon: float) -> bool:
    """Return True if `(lat, lon)` is numeric, finite, and inside Hanoi's boundary polygon."""
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return False
    if math.isnan(lat) or math.isnan(lon):
        return False
    if not (
        HANOI_BOUNDS["south"] <= lat <= HANOI_BOUNDS["north"]
        and HANOI_BOUNDS["west"] <= lon <= HANOI_BOUNDS["east"]
    ):
        return False
    return any(_point_in_ring(lat, lon, ring) for ring in _ACTIVE_HANOI_RINGS)


def distance_metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in metres between two WGS84 points using Haversine."""
    r = 6371000.0
    rad = math.pi / 180.0
    dp = (lat2 - lat1) * rad
    dl = (lon2 - lon1) * rad
    h = (
        math.sin(dp / 2.0) ** 2
        + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin(dl / 2.0) ** 2
    )
    return 2.0 * r * math.asin(min(1.0, math.sqrt(max(0.0, h))))


class RoadNetwork:
    """Spatial road network graph storing vertices and directed/bidirectional road segments."""

    def __init__(self) -> None:
        """Initialize the underlying `Graph` and segment deduplication tables."""
        self.graph = Graph()
        self.nodes: List[Dict[str, float]] = []
        self.edges: List[Dict[str, Any]] = []
        self.node_key_map: Dict[Tuple[int, int], int] = {}
        self.seen_segments = set()

    @property
    def node_count(self) -> int:
        """Return the total number of vertices in the road network."""
        return len(self.nodes)

    @property
    def edge_count(self) -> int:
        """Return the total number of stored road edges in the network."""
        return len(self.edges)

    def get_or_create_node(self, lat: float, lon: float) -> int:
        """Return an existing snapped vertex ID near `(lat, lon)` or create a new one."""
        key = (round(lat * 35000), round(lon * 35000))
        if key in self.node_key_map:
            return self.node_key_map[key]

        node_id = len(self.nodes)
        self.nodes.append({"lat": lat, "lon": lon})
        self.graph.add_node(node_id)
        self.node_key_map[key] = node_id
        return node_id

    def add_segment(
        self,
        lat1: float,
        lon1: float,
        lat2: float,
        lon2: float,
        street: str = "",
        oneway: bool = False,
    ) -> bool:
        """Validate and add a one-way or bidirectional road segment between two Hanoi coordinates."""
        if not is_inside_hanoi(lat1, lon1) or not is_inside_hanoi(lat2, lon2):
            return False
        u = self.get_or_create_node(lat1, lon1)
        v = self.get_or_create_node(lat2, lon2)
        if u == v:
            return False

        dir_key = (u, v) if oneway else (min(u, v), max(u, v))
        if dir_key in self.seen_segments:
            return False
        self.seen_segments.add(dir_key)

        d = distance_metres(
            self.nodes[u]["lat"],
            self.nodes[u]["lon"],
            self.nodes[v]["lat"],
            self.nodes[v]["lon"],
        )
        if d < 0.5:
            return False

        edge = {
            "from": u,
            "to": v,
            "distance": d,
            "oneway": bool(oneway),
            "street": street or "Local Road",
        }
        self.edges.append(edge)
        self.graph.add_edge(u, v, d)

        if not oneway:
            self.graph.add_edge(v, u, d)
        return True
