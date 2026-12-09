#!/usr/bin/env python3
"""Hanoi Route Finder — Python Web Server & Routing/Geocoding/Benchmark REST API.

Run:
    python3 app.py
Then open:
    http://127.0.0.1:8000
"""

import json
import mimetypes
import os
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from algorithms.smart_search import (
    POPULAR_HANOI_PLACES,
    http_get_json,
    reverse_geocode_hanoi,
    smart_search_hanoi,
)
from benchmarks.benchmarks import BENCHMARK_PRESETS, run_preset_benchmark
from map_data.fallback_network import compute_fallback_dijkstra_route
from map_data.network import (
    HANOI_BOUNDARY_RING,
    distance_metres,
    is_inside_hanoi,
    set_hanoi_boundary_rings,
)
from map_data.osm_network import OsmRoadNetwork, load_road_network

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

# Set at start-up when data/hanoi_roads.json exists; routes always use our own Heap-Dijkstra
ROAD_NETWORK: Optional[OsmRoadNetwork] = None
_CACHED_HANOI_RINGS: Optional[Any] = None


def compute_route(start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> Dict[str, Any]:
    """Always compute the shortest route using the project's own Heap-Dijkstra solver."""
    if not is_inside_hanoi(start_lat, start_lon) or not is_inside_hanoi(end_lat, end_lon):
        raise ValueError("Start and destination must be inside Hanoi.")

    if distance_metres(start_lat, start_lon, end_lat, end_lon) < 5.0:
        return {
            "coords": [[start_lat, start_lon]],
            "distance": 0.0,
            "steps": [],
            "singlePoint": True,
            "source": "direct",
            "telemetry": {"fetchMs": 0.0, "vertexCount": 1, "stepCount": 0, "distance": 0.0},
        }

    t0 = time.perf_counter()
    if ROAD_NETWORK is not None:
        result = ROAD_NETWORK.route(start_lat, start_lon, end_lat, end_lon)
        result["telemetry"]["fetchMs"] = (time.perf_counter() - t0) * 1000.0
        return result

    fallback_res = compute_fallback_dijkstra_route(start_lat, start_lon, end_lat, end_lon)
    fallback_res["telemetry"]["fetchMs"] = (time.perf_counter() - t0) * 1000.0
    return fallback_res


def get_hanoi_boundary_rings() -> Any:
    """Return list of outer [lat, lon] polygon rings for Hanoi (live OSM GeoJSON with fallback)."""
    global _CACHED_HANOI_RINGS
    if _CACHED_HANOI_RINGS is not None:
        return _CACHED_HANOI_RINGS

    fallback = [[list(pt) for pt in HANOI_BOUNDARY_RING]]
    try:
        url = (
            "https://nominatim.openstreetmap.org/search"
            "?q=Hanoi,+Vietnam&format=geojson&polygon_geojson=1&polygon_threshold=0.0015&limit=1"
        )
        data = http_get_json(url, timeout=6.0)
        features = data.get("features") if isinstance(data, dict) else None
        if features:
            geom = features[0].get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            rings = []
            if gtype == "Polygon" and coords:
                rings.append([[lat, lon] for lon, lat in coords[0]])
            elif gtype == "MultiPolygon" and coords:
                for poly in coords:
                    if poly and poly[0]:
                        rings.append([[lat, lon] for lon, lat in poly[0]])
            if rings:
                _CACHED_HANOI_RINGS = rings
                set_hanoi_boundary_rings(rings)
                return rings
    except Exception:
        pass

    _CACHED_HANOI_RINGS = fallback
    return fallback


class RouteFinderHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving static UI files and Python JSON API endpoints."""

    def log_message(self, fmt: str, *args: Any) -> None:
        """Write formatted HTTP access logs to stdout with a timestamp."""
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def _send_json(self, status: int, payload: Any) -> None:
        """Serialize `payload` to UTF-8 JSON and send an HTTP response with `status`."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, url_path: str) -> None:
        """Serve a safe file under `STATIC_DIR` with its inferred MIME type, or return 404."""
        rel_path = "index.html" if url_path in ("", "/") else url_path.lstrip("/")
        candidate = (STATIC_DIR / rel_path).resolve()
        if not str(candidate).startswith(str(STATIC_DIR.resolve())) or not candidate.is_file():
            self.send_error(404, "File not found")
            return

        mime, _ = mimetypes.guess_type(str(candidate))
        content_type = mime or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"

        data = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        """Dispatch GET requests across `/api/*` endpoints and static asset files."""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {"status": "ok", "backend": "python", "coverage": "Hanoi"})
            return

        if path == "/api/hanoi-boundary":
            self._send_json(200, {"rings": get_hanoi_boundary_rings()})
            return

        if path == "/api/popular":
            self._send_json(200, {"places": POPULAR_HANOI_PLACES})
            return

        if path == "/api/search":
            q = (qs.get("q") or [""])[0].strip()
            try:
                results = smart_search_hanoi(q)
                self._send_json(200, {"results": results})
            except Exception as exc:
                self._send_json(502, {"error": str(exc), "results": []})
            return

        if path == "/api/reverse":
            try:
                lat = float((qs.get("lat") or [""])[0])
                lon = float((qs.get("lon") or [""])[0])
            except ValueError:
                self._send_json(400, {"error": "Invalid lat/lon parameters"})
                return
            place = reverse_geocode_hanoi(lat, lon)
            self._send_json(200, {"place": place})
            return

        if path == "/api/route":
            try:
                s_lat = float((qs.get("start_lat") or [""])[0])
                s_lon = float((qs.get("start_lon") or [""])[0])
                e_lat = float((qs.get("end_lat") or [""])[0])
                e_lon = float((qs.get("end_lon") or [""])[0])
            except ValueError:
                self._send_json(400, {"error": "Invalid start/end coordinates"})
                return
            try:
                route_data = compute_route(s_lat, s_lon, e_lat, e_lon)
                self._send_json(200, route_data)
            except Exception as exc:
                payload = {"error": str(exc)}
                if ROAD_NETWORK is not None:
                    payload["engine"] = "local-dijkstra"
                self._send_json(400 if isinstance(exc, ValueError) else 502, payload)
            return

        if path == "/api/benchmark":
            preset_id = (qs.get("preset") or ["city"])[0]
            preset = next((p for p in BENCHMARK_PRESETS if p["id"] == preset_id), BENCHMARK_PRESETS[0])
            bench = run_preset_benchmark(preset)
            self._send_json(200, bench)
            return

        self._serve_static(path)


def main() -> None:
    """Load the road network if available and start the threaded HTTP server."""
    global ROAD_NETWORK
    print("Loading road map...")
    ROAD_NETWORK = load_road_network()
    if ROAD_NETWORK is None:
        print("WARNING: data/hanoi_roads.json not found; using built-in fallback graph with Heap-Dijkstra.")
    else:
        print(
            f"Routing with local Heap-Dijkstra: {ROAD_NETWORK.node_count:,} vertices, "
            f"{ROAD_NETWORK.edge_count:,} directed edges"
        )
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), RouteFinderHandler)
    print(f"Hanoi Route Finder (Python) running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
