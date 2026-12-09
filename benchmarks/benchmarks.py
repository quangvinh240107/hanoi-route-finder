"""Shortest-path algorithm suite & benchmark runner in Python for Hanoi road networks."""

import math
import time
from typing import Any, Dict, List, Tuple
from algorithms.graph import Graph
from algorithms.priority_queue import MinPriorityQueue
from algorithms.reconstructor import rebuild_path
from map_data.network import distance_metres

ALGORITHM_META: List[Dict[str, str]] = [
    {
        "id": "heap",
        "name": "Heap-Dijkstra (Python heapq Binary Min-Heap)",
        "shortName": "Heap-Dijkstra",
        "structure": "Binary Min-Heap (heapq)",
        "complexity": "O((V + E) log V)",
        "color": "#1A73E8",
        "description": "Extracts the closest unvisited node in O(log V) time using MinPriorityQueue (heapq). Ideal for sparse road graphs.",
    },
    {
        "id": "array",
        "name": "Array-Dijkstra (Linear Scan)",
        "shortName": "Array-Dijkstra",
        "structure": "Unsorted List Scan",
        "complexity": "O(V² + E)",
        "color": "#E8A100",
        "description": "Scans all unvisited vertices linearly O(V) on every step to find the minimum distance node.",
    },
    {
        "id": "brute",
        "name": "Brute Force (Exhaustive DFS)",
        "shortName": "Brute Force",
        "structure": "Backtracking Stack",
        "complexity": "O(V!) / O(b^d)",
        "color": "#D93025",
        "description": "Enumerates all simple paths between start and destination. Protected by an exploration cap.",
    },
]

BENCHMARK_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "city",
        "label": "Greater Hanoi · Toàn Thành Phố (V = 12,000)",
        "subtitle": "City-wide road network across Hanoi (~35,000 directed edges)",
        "nodes": 12000,
        "cols": 120,
        "rows": 100,
        "centerLat": 21.0285,
        "centerLon": 105.8524,
        "spanLat": 0.55,
        "spanLon": 0.55,
        "iterations": 3,
        "bruteCap": 100000,
    },
]


def _mulberry32(seed: int):
    """Create a deterministic Mulberry32 PRNG function seeded by `seed` for reproducible runs."""
    a = seed & 0xFFFFFFFF

    def rand() -> float:
        """Advance the PRNG state and return the next pseudo-random float in `[0.0, 1.0)`."""
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = (t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) ^ t
        t &= 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    return rand


def generate_hanoi_benchmark_graph(preset: Dict[str, Any], seed: int = 2026) -> Dict[str, Any]:
    """Build a synthetic grid-like road `Graph` with jittered coordinates and weighted segments."""
    rand = _mulberry32(seed)
    cols = int(preset["cols"])
    rows = int(preset["rows"])
    center_lat = float(preset["centerLat"])
    center_lon = float(preset["centerLon"])
    span_lat = float(preset["spanLat"])
    span_lon = float(preset["spanLon"])

    graph = Graph()
    coords: List[Tuple[float, float]] = []
    edges: List[Tuple[int, int, int]] = []

    start_lat = center_lat - span_lat / 2.0
    start_lon = center_lon - span_lon / 2.0
    d_lat = span_lat / (rows - 1) if rows > 1 else 0.0
    d_lon = span_lon / (cols - 1) if cols > 1 else 0.0

    for r in range(rows):
        for c in range(cols):
            node_id = r * cols + c
            jitter_lat = (rand() - 0.5) * d_lat * 0.28
            jitter_lon = (rand() - 0.5) * d_lon * 0.28
            lat = start_lat + r * d_lat + jitter_lat
            lon = start_lon + c * d_lon + jitter_lon
            graph.add_node(node_id)
            coords.append((lat, lon))

    def connect(u: int, v: int, factor: float = 1.0) -> None:
        """Add a weighted directed edge from `u` to `v` scaled by `factor` and record it."""
        lat1, lon1 = coords[u]
        lat2, lon2 = coords[v]
        dist = max(10, round(distance_metres(lat1, lon1, lat2, lon2) * factor))
        graph.add_edge(u, v, dist)
        edges.append((u, v, dist))

    for r in range(rows):
        for c in range(cols):
            u = r * cols + c
            # East-West road
            if c + 1 < cols:
                v = r * cols + (c + 1)
                w1 = 1.0 + rand() * 0.22
                w2 = 1.0 + rand() * 0.22
                connect(u, v, w1)
                if rand() > 0.08:
                    connect(v, u, w2)
            # North-South road
            if r + 1 < rows:
                v = (r + 1) * cols + c
                w1 = 1.0 + rand() * 0.22
                w2 = 1.0 + rand() * 0.22
                connect(u, v, w1)
                if rand() > 0.08:
                    connect(v, u, w2)
            # Occasional diagonal arterial avenue
            if r + 1 < rows and c + 1 < cols and rand() < 0.14:
                v = (r + 1) * cols + (c + 1)
                connect(u, v, 1.05)
                connect(v, u, 1.05)

    start_node = 0
    end_node = rows * cols - 1

    return {
        "graph": graph,
        "coords": coords,
        "edges": edges,
        "nodeCount": rows * cols,
        "edgeCount": len(edges),
        "startNode": start_node,
        "endNode": end_node,
    }


def solve_heap_dijkstra(graph: Graph, start: int, end: int) -> Dict[str, Any]:
    """Compute shortest path from `start` to `end` using Dijkstra with a binary min-heap.

    Tracks settled vertices and edge relaxations; uses lazy deletion for stale heap entries.
    """
    settled = 0
    relaxations = 0
    if start == end:
        return {"path": [start], "distance": 0.0, "settled": 1, "relaxations": 0, "capped": False}

    distances: Dict[int, float] = {start: 0.0}
    previous: Dict[int, int] = {}
    queue = MinPriorityQueue()
    queue.push(0.0, start)
    adj = graph.adjacency

    while not queue.is_empty():
        current_distance, current = queue.pop()
        if current_distance != distances.get(current):
            continue
        settled += 1
        if current == end:
            return {
                "path": rebuild_path(previous, start, end),
                "distance": current_distance,
                "settled": settled,
                "relaxations": relaxations,
                "capped": False,
            }

        for neighbour, weight in adj.get(current, ()):
            relaxations += 1
            candidate = current_distance + weight
            if candidate < distances.get(neighbour, math.inf):
                distances[neighbour] = candidate
                previous[neighbour] = current
                queue.push(candidate, neighbour)

    return {"path": [], "distance": math.inf, "settled": settled, "relaxations": relaxations, "capped": False}


def solve_array_dijkstra(graph: Graph, start: int, end: int) -> Dict[str, Any]:
    """Compute shortest path from `start` to `end` using Dijkstra with a linear min scan.

    Scans the remaining unvisited vertex list to select the closest node on each step.
    """
    settled = 0
    relaxations = 0
    if start == end:
        return {"path": [start], "distance": 0.0, "settled": 1, "relaxations": 0, "capped": False}

    n = len(graph.adjacency)
    inf = math.inf
    dist = [inf] * n
    prev = [-1] * n
    visited = [False] * n
    unvisited = list(range(n))
    dist[start] = 0.0
    adj = graph.adjacency

    while unvisited:
        best_pos = -1
        best = inf
        for pos, v_id in enumerate(unvisited):
            d = dist[v_id]
            if d < best:
                best = d
                best_pos = pos
        if best_pos == -1 or best == inf:
            break
        u = unvisited[best_pos]
        unvisited[best_pos] = unvisited[-1]
        unvisited.pop()
        visited[u] = True
        settled += 1
        if u == end:
            path: List[int] = []
            cur = end
            while cur != -1:
                path.append(cur)
                cur = prev[cur]
            path.reverse()
            return {
                "path": path,
                "distance": best,
                "settled": settled,
                "relaxations": relaxations,
                "capped": False,
            }

        for v, weight in adj.get(u, ()):
            if visited[v]:
                continue
            relaxations += 1
            candidate = best + weight
            if candidate < dist[v]:
                dist[v] = candidate
                prev[v] = u

    return {"path": [], "distance": inf, "settled": settled, "relaxations": relaxations, "capped": False}


def solve_brute_force(graph: Graph, start: int, end: int, max_explorations: int = 100000) -> Dict[str, Any]:
    """Search simple paths from `start` to `end` via iterative DFS up to `max_explorations`.

    Stops early and sets `capped=True` when the exploration budget is reached.
    """
    explored = 0
    relaxations = 0
    best_dist = math.inf
    best_path: List[int] = []
    capped = False
    adj = graph.adjacency

    visited = {start}
    current_path = [start]
    stack = [(start, 0.0, iter(adj.get(start, ())))]

    while stack:
        u, dist_so_far, nbr_iter = stack[-1]
        if u == end:
            if dist_so_far < best_dist:
                best_dist = dist_so_far
                best_path = list(current_path)
            stack.pop()
            current_path.pop()
            visited.remove(u)
            continue

        try:
            v, weight = next(nbr_iter)
            relaxations += 1
            if v not in visited:
                explored += 1
                if explored >= max_explorations:
                    capped = True
                    break
                visited.add(v)
                current_path.append(v)
                stack.append((v, dist_so_far + weight, iter(adj.get(v, ()))))
        except StopIteration:
            stack.pop()
            current_path.pop()
            visited.remove(u)

    return {
        "path": best_path,
        "distance": best_dist,
        "settled": explored,
        "relaxations": relaxations,
        "capped": capped,
    }


def run_preset_benchmark(preset: Dict[str, Any]) -> Dict[str, Any]:
    """Execute Heap-Dijkstra, Array-Dijkstra, and Brute Force on a preset and return metrics."""
    dataset = generate_hanoi_benchmark_graph(preset, 2026)
    graph = dataset["graph"]
    node_count = dataset["nodeCount"]
    edge_count = dataset["edgeCount"]
    start_node = dataset["startNode"]
    end_node = dataset["endNode"]

    # Warmup
    solve_heap_dijkstra(graph, start_node, end_node)

    runners = {
        "heap": lambda: solve_heap_dijkstra(graph, start_node, end_node),
        "array": lambda: solve_array_dijkstra(graph, start_node, end_node),
        "brute": lambda: solve_brute_force(graph, start_node, end_node, int(preset["bruteCap"])),
    }

    results: List[Dict[str, Any]] = []
    for meta in ALGORITHM_META:
        fn = runners[meta["id"]]
        runs = 1 if meta["id"] in ("brute", "array") else int(preset["iterations"])
        last_out = None
        t0 = time.perf_counter()
        for _ in range(runs):
            last_out = fn()
        elapsed_total = (time.perf_counter() - t0) * 1000.0
        avg_ms = elapsed_total / runs

        dist_val = last_out["distance"]
        results.append(
            {
                **meta,
                "avgMs": avg_ms,
                "totalMs": elapsed_total,
                "runs": runs,
                "distance": dist_val if math.isfinite(dist_val) else None,
                "pathLength": len(last_out["path"]),
                "settled": last_out["settled"],
                "relaxations": last_out["relaxations"],
                "capped": last_out["capped"],
            }
        )

    reference = next((r for r in results if r["id"] == "heap"), None)
    heap_ms = max(reference["avgMs"], 0.0001) if reference else 0.0001
    ref_dist = reference["distance"] if reference else None

    for r in results:
        r["ratioVsHeap"] = r["avgMs"] / heap_ms
        r["matchesOptimal"] = (
            not r["capped"]
            and ref_dist is not None
            and r["distance"] is not None
            and abs(r["distance"] - ref_dist) < 1e-6
        )

    return {
        "preset": preset,
        "nodeCount": node_count,
        "edgeCount": edge_count,
        "optimalDistance": ref_dist,
        "optimalHops": reference["pathLength"] if reference else 0,
        "results": results,
    }
