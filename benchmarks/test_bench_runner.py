#!/usr/bin/env python3
"""Standalone CLI unit test & benchmark suite for the Python Hanoi Route Finder."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from algorithms.graph import Graph
from algorithms.router import find_route_path
from algorithms.smart_search import parse_direct_coordinates, parse_vietnamese_address
from benchmarks.benchmarks import BENCHMARK_PRESETS, run_preset_benchmark
from map_data.fallback_network import compute_fallback_dijkstra_route
from map_data.network import RoadNetwork, is_inside_hanoi
from map_data.osm_network import OsmRoadNetwork


def main() -> None:
    """Run unit checks for routing, geocoding, and OSM parsing, then execute benchmarks."""
    # 1. Verify Graph + Heap-Dijkstra router
    g = Graph()
    for node_id in range(4):
        g.add_node(node_id)
    g.add_edge(0, 1, 100.0)
    g.add_edge(1, 2, 150.0)
    g.add_edge(0, 2, 320.0)
    g.add_edge(2, 3, 80.0)
    path, dist = find_route_path(g, 0, 3)
    assert path == [0, 1, 2, 3] and dist == 330.0

    # 2. Verify Hanoi bounds & fallback Heap-Dijkstra routing
    assert is_inside_hanoi(21.0285, 105.8524) is True
    assert is_inside_hanoi(10.7781, 106.7019) is False

    net = RoadNetwork()
    assert net.add_segment(21.0285, 105.8524, 21.0295, 105.8524, "Đinh Tiên Hoàng") is True
    assert net.add_segment(21.0295, 105.8524, 21.0295, 105.8540, "Lê Thái Tổ") is True
    assert net.node_count == 3 and net.edge_count == 2

    fb = compute_fallback_dijkstra_route(21.0287, 105.8523, 21.0116, 105.8495)
    assert fb["source"] == "fallback" and fb["distance"] > 0 and len(fb["steps"]) > 0

    # 3. Verify Vietnamese house-number address & coordinate parsers
    p1 = parse_vietnamese_address("Số 54B ngõ 82 Phố Liễu Giai, Ba Đình")
    assert p1["houseNumber"] == "54B" and p1["alley"] == "ngõ 82" and p1["street"] == "Liễu Giai"

    p2 = parse_vietnamese_address("191 Bà Triệu, Hai Bà Trưng")
    assert p2["houseNumber"] == "191" and p2["street"] == "Bà Triệu"

    c1 = parse_direct_coordinates("https://www.google.com/maps/@21.0285,105.8542,17z")
    assert c1 == {"lat": 21.0285, "lon": 105.8542}

    # 4. Verify OSM map loading: one-way rules, dead-end pruning and local Dijkstra routing
    def node(i, lat, lon):
        """Build a synthetic OSM node dictionary with coordinates."""
        return {"type": "node", "id": i, "lat": lat, "lon": lon}

    def way(refs, **tags):
        """Build a synthetic OSM way dictionary with node references and road tags."""
        return {"type": "way", "id": refs[0], "nodes": refs, "tags": {"highway": "residential", **tags}}

    osm = OsmRoadNetwork(
        {
            "elements": [
                node(1, 21.000, 105.800),
                node(2, 21.000, 105.801),
                node(3, 21.001, 105.801),
                node(4, 21.001, 105.800),
                node(5, 21.002, 105.802),
                way([1, 2], oneway="yes", name="A"),
                way([3, 2], oneway="-1", name="B"),
                way([3, 4], name="C"),
                way([4, 1], name="D"),
                way([3, 5], oneway="yes", name="Dead end"),
            ]
        }
    )
    assert osm.node_count == 4  # node 5 can be entered but never left
    direct = osm.route(21.000, 105.800, 21.000, 105.801)
    assert [s["name"] for s in direct["steps"]] == ["A"]
    detour = osm.route(21.000, 105.801, 21.000, 105.800)  # against the one-way street
    assert [s["name"] for s in detour["steps"]] == ["B", "C", "D"]
    assert detour["source"] == "local-dijkstra" and detour["distance"] > 3 * direct["distance"] - 20

    # 5. Run Python routing algorithm benchmarks
    bench = run_preset_benchmark(BENCHMARK_PRESETS[0])
    print("=== HANOI PYTHON BENCHMARK SUMMARY ===")
    print(f"Nodes (V): {bench['nodeCount']} | Edges (E): {bench['edgeCount']}")
    print(f"Optimal Path Distance: {bench['optimalDistance']:.2f} m ({bench['optimalHops']} hops)")
    for row in bench["results"]:
        print(
            f"{row['shortName']:16s} | avgMs={row['avgMs']:8.4f} | "
            f"settled={row['settled']:7d} | dist={row['distance']} | capped={row['capped']}"
        )
        if not row["capped"]:
            assert abs(row["distance"] - bench["optimalDistance"]) < 1e-6
    print("HANOI PYTHON BENCHMARK TEST PASSED!")


if __name__ == "__main__":
    main()
