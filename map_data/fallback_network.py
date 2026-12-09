"""Connected Hanoi road network graph with one-way traffic rules & virtual edge-snapping for Python Heap-Dijkstra."""

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple
from algorithms.graph import Graph
from .network import RoadNetwork, distance_metres
from algorithms.router import find_route_path

_FALLBACK_NET: Optional[RoadNetwork] = None

# Each entry: (street_name, oneway, [(lat, lon), ...])
# When oneway=True, edges are strictly directed from point[i] -> point[i+1].
HANOI_CORRIDORS: List[Tuple[str, bool, List[Tuple[float, float]]]] = [
    # --- Central Hoàn Kiếm / Hai Bà Trưng One-Way & Two-Way Grid ---
    # Phố Bà Triệu: ONE-WAY North -> South
    ("Phố Bà Triệu", True, [
        (21.0282, 105.8489),
        (21.0262, 105.8492),
        (21.0222, 105.8493),
        (21.0195, 105.8494),
        (21.0185, 105.8494),
        (21.0165, 105.8495),
        (21.0116, 105.8495),
        (21.0095, 105.8528),
    ]),
    # Phố Huế: ONE-WAY South -> North
    ("Phố Huế", True, [
        (21.0095, 105.8528),
        (21.0138, 105.8524),
        (21.0165, 105.8520),
        (21.0175, 105.8518),
        (21.0195, 105.8520),
        (21.0222, 105.8515),
        (21.0245, 105.8512),
    ]),
    # Phố Hàng Bài: ONE-WAY South -> North
    ("Phố Hàng Bài", True, [
        (21.0245, 105.8512),
        (21.0262, 105.8518),
        (21.0282, 105.8522),
    ]),
    # Phố Quang Trung: ONE-WAY North -> South
    ("Phố Quang Trung", True, [
        (21.0265, 105.8465),
        (21.0222, 105.8465),
        (21.0195, 105.8465),
        (21.0185, 105.8465),
        (21.0165, 105.8465),
        (21.0138, 105.8465),
    ]),
    # Phố Ngô Quyền: ONE-WAY South -> North
    ("Phố Ngô Quyền", True, [
        (21.0195, 105.8555),
        (21.0222, 105.8552),
        (21.0245, 105.8548),
        (21.0262, 105.8545),
        (21.0282, 105.8542),
    ]),
    # Phố Phan Chu Trinh: ONE-WAY North -> South
    ("Phố Phan Chu Trinh", True, [
        (21.0262, 105.8565),
        (21.0245, 105.8565),
        (21.0222, 105.8568),
        (21.0195, 105.8572),
    ]),
    # Phố Hai Bà Trưng: ONE-WAY East -> West
    ("Phố Hai Bà Trưng", True, [
        (21.0245, 105.8565),
        (21.0245, 105.8548),
        (21.0245, 105.8512),
        (21.0262, 105.8492),
        (21.0265, 105.8465),
        (21.0265, 105.8415),
        (21.0282, 105.8358),
    ]),
    # Phố Lý Thường Kiệt: ONE-WAY West -> East
    ("Phố Lý Thường Kiệt", True, [
        (21.0235, 105.8415),
        (21.0222, 105.8465),
        (21.0222, 105.8493),
        (21.0222, 105.8515),
        (21.0222, 105.8552),
        (21.0222, 105.8568),
    ]),
    # Phố Tràng Tiền: ONE-WAY West -> East
    ("Phố Tràng Tiền", True, [
        (21.0245, 105.8512),
        (21.0245, 105.8548),
        (21.0245, 105.8565),
    ]),
    # Phố Tràng Thi: ONE-WAY East -> West
    ("Phố Tràng Thi", True, [
        (21.0262, 105.8492),
        (21.0265, 105.8465),
        (21.0265, 105.8415),
    ]),
    # Phố Đinh Tiên Hoàng (around Hoàn Kiếm Lake): ONE-WAY South -> North
    ("Phố Đinh Tiên Hoàng", True, [
        (21.0245, 105.8512),
        (21.0287, 105.8523),
        (21.0325, 105.8532),
        (21.0325, 105.8512),
    ]),
    # Phố Lê Thái Tổ: ONE-WAY North -> South
    ("Phố Lê Thái Tổ", True, [
        (21.0325, 105.8512),
        (21.0282, 105.8505),
        (21.0262, 105.8492),
    ]),
    # Phố Trần Hưng Đạo: Two-way
    ("Phố Trần Hưng Đạo", False, [
        (21.0235, 105.8415),
        (21.0195, 105.8465),
        (21.0195, 105.8494),
        (21.0195, 105.8520),
        (21.0195, 105.8555),
        (21.0195, 105.8572),
        (21.0195, 105.8645),
    ]),
    # Phố Nguyễn Du: ONE-WAY East -> West
    ("Phố Nguyễn Du", True, [
        (21.0175, 105.8518),
        (21.0185, 105.8494),
        (21.0185, 105.8465),
        (21.0185, 105.8416),
    ]),
    # Phố Trần Nhân Tông: Two-way
    ("Phố Trần Nhân Tông", False, [
        (21.0185, 105.8416),
        (21.0165, 105.8465),
        (21.0165, 105.8495),
        (21.0165, 105.8520),
    ]),
    # Phố Lê Đại Hành: ONE-WAY North -> South
    ("Phố Lê Đại Hành", True, [
        (21.0138, 105.8524),
        (21.0116, 105.8495),
    ]),

    # --- South-West / Đống Đa / Thanh Xuân / Hai Bà Trưng Spine ---
    ("Đường Nguyễn Trãi", False, [
        (20.9805, 105.7880), (20.9885, 105.7985), (20.9965, 105.8080),
        (21.0029, 105.8155), (21.0038, 105.8198),
    ]),
    ("Phố Tây Sơn", False, [
        (21.0038, 105.8198), (21.0068, 105.8235), (21.0108, 105.8272), (21.0148, 105.8305),
    ]),
    ("Phố Chùa Bộc", False, [
        (21.0068, 105.8235), (21.0075, 105.8280), (21.0082, 105.8325), (21.0088, 105.8368),
    ]),
    ("Phố Phạm Ngọc Thạch", False, [
        (21.0088, 105.8368), (21.0115, 105.8362), (21.0145, 105.8355),
    ]),
    ("Phố Xã Đàn", False, [
        (21.0148, 105.8305), (21.0145, 105.8355), (21.0132, 105.8415), (21.0112, 105.8478),
    ]),
    ("Phố Tôn Đức Thắng", False, [
        (21.0148, 105.8305), (21.0215, 105.8332), (21.0282, 105.8358),
    ]),
    ("Phố Nguyễn Lương Bằng", False, [
        (21.0108, 105.8272), (21.0148, 105.8305),
    ]),
    ("Phố Thái Hà", False, [
        (21.0068, 105.8235), (21.0125, 105.8205), (21.0175, 105.8178),
    ]),
    ("Đường Láng", False, [
        (21.0038, 105.8198), (21.0105, 105.8135), (21.0175, 105.8075),
        (21.0235, 105.8025), (21.0288, 105.7995),
    ]),
    ("Đường Trường Chinh", False, [
        (21.0038, 105.8198), (21.0018, 105.8285), (21.0002, 105.8365), (20.9992, 105.8418),
    ]),
    ("Đường Đại La", False, [
        (20.9992, 105.8418), (20.9982, 105.8485), (20.9972, 105.8555), (20.9962, 105.8625),
    ]),
    ("Phố Minh Khai", False, [
        (20.9962, 105.8625), (20.9949, 105.8685), (20.9975, 105.8735), (21.0005, 105.8775),
    ]),
    ("Đường Đại Cồ Việt", False, [
        (21.0112, 105.8478), (21.0095, 105.8528), (21.0082, 105.8578),
    ]),
    ("Phố Trần Khát Chân", False, [
        (21.0082, 105.8578), (21.0098, 105.8635), (21.0118, 105.8685), (21.0138, 105.8725),
    ]),
    ("Đường Giải Phóng", False, [
        (21.0082, 105.8418), (20.9992, 105.8418), (20.9885, 105.8415), (20.9765, 105.8412),
    ]),
    ("Phố Lê Duẩn", False, [
        (21.0265, 105.8415), (21.0235, 105.8415), (21.0185, 105.8416),
        (21.0132, 105.8415), (21.0112, 105.8478), (21.0082, 105.8418),
    ]),
    ("Đường Trần Quang Khải", False, [
        (21.0355, 105.8548), (21.0305, 105.8565), (21.0245, 105.8585), (21.0195, 105.8645),
    ]),
    ("Đường Trần Khánh Dư", False, [
        (21.0195, 105.8645), (21.0138, 105.8725),
    ]),
    ("Đường Nguyễn Khoái", False, [
        (21.0138, 105.8725), (21.0065, 105.8755), (21.0005, 105.8775), (20.9925, 105.8845),
    ]),
    ("Đường Yên Phụ", False, [
        (21.0485, 105.8415), (21.0425, 105.8485), (21.0355, 105.8548),
    ]),

    # --- Red River Bridges ---
    ("Cầu Chương Dương", False, [
        (21.0355, 105.8548), (21.0385, 105.8635), (21.0412, 105.8715),
    ]),
    ("Cầu Long Biên", False, [
        (21.0415, 105.8515), (21.0438, 105.8615), (21.0458, 105.8705),
    ]),
    ("Cầu Vĩnh Tuy", False, [
        (21.0005, 105.8775), (21.0055, 105.8865), (21.0108, 105.8955),
    ]),
    ("Cầu Thanh Trì", False, [
        (20.9825, 105.8915), (20.9885, 105.9015), (20.9945, 105.9115),
    ]),
    ("Cầu Nhật Tân", False, [
        (21.0785, 105.8165), (21.0935, 105.8215), (21.1085, 105.8265),
    ]),
    ("Cầu Thăng Long", False, [
        (21.0845, 105.7835), (21.0995, 105.7855), (21.1145, 105.7875),
    ]),

    # --- Long Biên / Gia Lâm Network ---
    ("Đường Nguyễn Văn Cừ", False, [
        (21.0412, 105.8715), (21.0435, 105.8765), (21.0465, 105.8815),
        (21.0515, 105.8865), (21.0565, 105.8915),
    ]),
    ("Phố Ngọc Lâm", False, [
        (21.0458, 105.8705), (21.0468, 105.8765), (21.0465, 105.8815),
    ]),
    ("Phố Hoàng Minh Đạo", False, [
        (21.0435, 105.8765), (21.0415, 105.8805), (21.0405, 105.8835), (21.0385, 105.8865),
    ]),
    ("Phố Lâm Hạ", False, [
        (21.0412, 105.8715), (21.0385, 105.8775), (21.0365, 105.8835), (21.0385, 105.8865),
    ]),
    ("Đường Nguyễn Sơn", False, [
        (21.0465, 105.8815), (21.0425, 105.8855), (21.0385, 105.8865), (21.0345, 105.8895),
    ]),
    ("Đường Cổ Linh", False, [
        (21.0345, 105.8895), (21.0295, 105.8945), (21.0268, 105.8992),
        (21.0215, 105.9025), (21.0108, 105.8955),
    ]),
    ("Đường Đàm Quang Trung", False, [
        (21.0108, 105.8955), (21.0195, 105.8965), (21.0268, 105.8992),
    ]),
    ("Đường Ngô Gia Tự", False, [
        (21.0565, 105.8915), (21.0645, 105.8975), (21.0735, 105.9045),
    ]),
    ("Đường Nguyễn Văn Linh (QL5)", False, [
        (21.0565, 105.8915), (21.0455, 105.9025), (21.0345, 105.9135), (21.0225, 105.9265),
    ]),

    # --- West / North / Suburban Radial Avenues ---
    ("Đường Kim Mã", False, [
        (21.0282, 105.8358), (21.0305, 105.8265), (21.0315, 105.8175), (21.0295, 105.8095),
    ]),
    ("Phố Liễu Giai", False, [
        (21.0315, 105.8175), (21.0319, 105.8124), (21.0375, 105.8122),
    ]),
    ("Đường Văn Cao", False, [
        (21.0375, 105.8122), (21.0445, 105.8135),
    ]),
    ("Đường Hoàng Hoa Thám", False, [
        (21.0415, 105.8325), (21.0435, 105.8225), (21.0445, 105.8135), (21.0465, 105.8055),
    ]),
    ("Đường Thanh Niên", False, [
        (21.0485, 105.8415), (21.0445, 105.8365), (21.0415, 105.8325),
    ]),
    ("Đường Cầu Giấy", False, [
        (21.0295, 105.8095), (21.0315, 105.8015), (21.0345, 105.7925),
    ]),
    ("Đường Xuân Thủy", False, [
        (21.0345, 105.7925), (21.0365, 105.7845), (21.0375, 105.7785),
    ]),
    ("Đường Hồ Tùng Mậu (QL32)", False, [
        (21.0375, 105.7785), (21.0415, 105.7645), (21.0485, 105.7425),
        (21.0645, 105.7125), (21.0885, 105.6685), (21.1185, 105.5955), (21.1390, 105.5050),
    ]),
    ("Đường Phạm Hùng (Vành đai 3)", False, [
        (21.0375, 105.7785), (21.0255, 105.7795), (21.0125, 105.7815), (20.9995, 105.7845),
    ]),
    ("Đường Khuất Duy Tiến (Vành đai 3)", False, [
        (20.9995, 105.7845), (20.9925, 105.7925), (20.9885, 105.7985),
    ]),
    ("Đường Nghiêm Xuân Yêm (Vành đai 3)", False, [
        (20.9885, 105.7985), (20.9765, 105.8165), (20.9685, 105.8315), (20.9765, 105.8412),
    ]),
    ("Đường Võ Chí Công", False, [
        (21.0465, 105.8055), (21.0625, 105.8115), (21.0785, 105.8165),
    ]),
    ("Đường Võ Nguyên Giáp", False, [
        (21.1085, 105.8265), (21.1485, 105.8215), (21.1885, 105.8125), (21.2187, 105.8042),
    ]),
    ("Đại lộ Thăng Long", False, [
        (20.9995, 105.7845), (21.0025, 105.7455), (21.0055, 105.6855),
        (21.0065, 105.6155), (21.0050, 105.5350),
    ]),
    ("Quốc lộ 21A (Sơn Tây - Hòa Lạc - Xuân Mai)", False, [
        (21.1390, 105.5050), (21.0750, 105.5220), (21.0050, 105.5350),
        (20.9450, 105.5620), (20.8950, 105.5850),
    ]),
    ("Quốc lộ 6 (Hà Đông - Chương Mỹ - Xuân Mai)", False, [
        (20.9805, 105.7880), (20.9625, 105.7525), (20.9355, 105.6955),
        (20.9125, 105.6355), (20.8950, 105.5850),
    ]),
    ("Tỉnh lộ 414 (Sơn Tây - Ba Vì)", False, [
        (21.1390, 105.5050), (21.1280, 105.4450), (21.1150, 105.3800),
    ]),
    ("Quốc lộ 1A cũ (Giải Phóng - Thường Tín - Phú Xuyên)", False, [
        (20.9765, 105.8412), (20.9255, 105.8555), (20.8655, 105.8685),
        (20.8055, 105.8925), (20.7350, 105.9150),
    ]),
]


def get_fallback_road_network() -> RoadNetwork:
    """Build and cache the connected Hanoi road network graph with one-way constraints."""
    global _FALLBACK_NET
    if _FALLBACK_NET is not None:
        return _FALLBACK_NET

    net = RoadNetwork()
    for street_name, is_oneway, pts in HANOI_CORRIDORS:
        for i in range(len(pts) - 1):
            lat1, lon1 = pts[i]
            lat2, lon2 = pts[i + 1]
            net.add_segment(lat1, lon1, lat2, lon2, street=street_name, oneway=is_oneway)
    _FALLBACK_NET = net
    return net


def _project_point_onto_segment(
    lat: float,
    lon: float,
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> Tuple[float, float, float]:
    """Project `(lat, lon)` onto segment `(lat1, lon1) -> (lat2, lon2)` and return `(proj_lat, proj_lon, dist_m)`."""
    cos_lat = math.cos(math.radians(lat))
    ax = (lon1 - lon) * cos_lat
    ay = lat1 - lat
    bx = (lon2 - lon) * cos_lat
    by = lat2 - lat
    dx = bx - ax
    dy = by - ay
    denom = dx * dx + dy * dy
    if denom <= 1e-18:
        t = 0.0
    else:
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / denom))
    proj_lat = lat1 + t * (lat2 - lat1)
    proj_lon = lon1 + t * (lon2 - lon1)
    return proj_lat, proj_lon, distance_metres(lat, lon, proj_lat, proj_lon)


def _find_nearest_edge_snap(net: RoadNetwork, lat: float, lon: float) -> Optional[Dict[str, Any]]:
    """Find the closest road segment in `net` to `(lat, lon)` and return its projection details."""
    best: Optional[Dict[str, Any]] = None
    for idx, edge in enumerate(net.edges):
        u = edge["from"]
        v = edge["to"]
        n1 = net.nodes[u]
        n2 = net.nodes[v]
        p_lat, p_lon, d = _project_point_onto_segment(lat, lon, n1["lat"], n1["lon"], n2["lat"], n2["lon"])
        if best is None or d < best["distance"]:
            best = {
                "edge_idx": idx,
                "edge": edge,
                "proj_lat": p_lat,
                "proj_lon": p_lon,
                "distance": d,
            }
    return best


def compute_fallback_dijkstra_route(
    start_lat: float, start_lon: float, end_lat: float, end_lon: float
) -> Dict[str, Any]:
    """Compute a one-way-compliant route across Hanoi using Python Heap-Dijkstra with virtual edge projection."""
    net = get_fallback_road_network()
    s_snap = _find_nearest_edge_snap(net, start_lat, start_lon)
    e_snap = _find_nearest_edge_snap(net, end_lat, end_lon)
    if not s_snap or not e_snap:
        raise RuntimeError("No nearby road segment in Hanoi fallback network.")

    # Build a temporary query graph cloning base adjacency + virtual edge-projected nodes
    q_graph = Graph()
    node_coords: Dict[int, Tuple[float, float]] = {}
    edge_streets: Dict[Tuple[int, int], str] = {}

    for nid, nd in enumerate(net.nodes):
        q_graph.add_node(nid)
        node_coords[nid] = (nd["lat"], nd["lon"])

    for edge in net.edges:
        u = edge["from"]
        v = edge["to"]
        d = edge["distance"]
        q_graph.add_edge(u, v, d)
        edge_streets[(u, v)] = edge["street"]
        if not edge["oneway"]:
            q_graph.add_edge(v, u, d)
            edge_streets[(v, u)] = edge["street"]

    def _insert_virtual_node(vid: int, snap: Dict[str, Any]) -> None:
        """Insert a virtual snapped node `vid` along the matched road segment respecting one-way rules."""
        q_graph.add_node(vid)
        p_lat, p_lon = snap["proj_lat"], snap["proj_lon"]
        node_coords[vid] = (p_lat, p_lon)
        edge = snap["edge"]
        u, v, street = edge["from"], edge["to"], edge["street"]
        u_lat, u_lon = node_coords[u]
        v_lat, v_lon = node_coords[v]
        d_uv = distance_metres(u_lat, u_lon, p_lat, p_lon)
        d_vv = distance_metres(p_lat, p_lon, v_lat, v_lon)

        # Forward edge direction u -> vid -> v
        q_graph.add_edge(u, vid, d_uv)
        q_graph.add_edge(vid, v, d_vv)
        edge_streets[(u, vid)] = street
        edge_streets[(vid, v)] = street

        # Reverse direction v -> vid -> u only if two-way
        if not edge["oneway"]:
            q_graph.add_edge(v, vid, d_vv)
            q_graph.add_edge(vid, u, d_uv)
            edge_streets[(v, vid)] = street
            edge_streets[(vid, u)] = street

    base_count = len(net.nodes)
    v_start = base_count
    v_end = base_count + 1
    _insert_virtual_node(v_start, s_snap)
    _insert_virtual_node(v_end, e_snap)

    # If both snap onto the exact same road segment, also allow direct connection if direction permits
    if s_snap["edge_idx"] == e_snap["edge_idx"]:
        edge = s_snap["edge"]
        u_lat, u_lon = node_coords[edge["from"]]
        d_s = distance_metres(u_lat, u_lon, s_snap["proj_lat"], s_snap["proj_lon"])
        d_e = distance_metres(u_lat, u_lon, e_snap["proj_lat"], e_snap["proj_lon"])
        seg_dist = distance_metres(
            s_snap["proj_lat"], s_snap["proj_lon"], e_snap["proj_lat"], e_snap["proj_lon"]
        )
        if not edge["oneway"] or d_s <= d_e:
            q_graph.add_edge(v_start, v_end, seg_dist)
            edge_streets[(v_start, v_end)] = edge["street"]

    node_path, graph_dist = find_route_path(q_graph, v_start, v_end)
    if not node_path:
        raise RuntimeError("Unreachable in Hanoi fallback network.")

    # Construct clean, overshoot-free coordinates
    coords: List[List[float]] = []
    if s_snap["distance"] > 4.0:
        coords.append([start_lat, start_lon])
    for nid in node_path:
        pt = list(node_coords[nid])
        if not coords or distance_metres(coords[-1][0], coords[-1][1], pt[0], pt[1]) > 2.0:
            coords.append(pt)
    if e_snap["distance"] > 4.0:
        coords.append([end_lat, end_lon])

    # Group consecutive segments by street name into clean turn-by-turn steps
    steps: List[Dict[str, Any]] = []
    prev_bearing: Optional[float] = None
    for i in range(len(node_path) - 1):
        u = node_path[i]
        v = node_path[i + 1]
        lat1, lon1 = node_coords[u]
        lat2, lon2 = node_coords[v]
        seg_d = distance_metres(lat1, lon1, lat2, lon2)
        if seg_d < 1.0:
            continue
        street = edge_streets.get((u, v), "Local Road")
        bearing = math.degrees(math.atan2(lon2 - lon1, lat2 - lat1))
        if steps and steps[-1]["name"] == street:
            steps[-1]["distance"] += seg_d
        else:
            modifier = "straight"
            if prev_bearing is not None:
                diff = (bearing - prev_bearing + 540.0) % 360.0 - 180.0
                if diff > 25.0:
                    modifier = "right"
                elif diff < -25.0:
                    modifier = "left"
            steps.append(
                {
                    "name": street,
                    "distance": float(seg_d),
                    "maneuver": {
                        "type": "depart" if not steps else "turn",
                        "modifier": modifier,
                    },
                }
            )
        prev_bearing = bearing

    total_dist = float(graph_dist + s_snap["distance"] + e_snap["distance"])
    return {
        "coords": coords,
        "distance": total_dist,
        "steps": steps,
        "singlePoint": False,
        "source": "fallback",
        "telemetry": {
            "fetchMs": 1.5,
            "vertexCount": len(coords),
            "stepCount": len(steps),
            "distance": total_dist,
        },
    }
