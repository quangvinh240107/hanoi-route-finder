# Hanoi Route Finder (Python Edition)

A full-stack web application for **turn-by-turn route finding, smart Vietnamese address geocoding, GPS geolocation, and shortest-path algorithm benchmarking** across **Hanoi, Vietnam**, powered by a zero-dependency **Python 3.9+** backend and an interactive **Leaflet + OpenStreetMap** map interface.

---

## Key Features

### 1. Hanoi Turn-by-Turn Route Finding (100% Local Python Heap-Dijkstra)
* **Local Heap-Dijkstra on OpenStreetMap (`map_data/osm_network.py`)**: Run `python3 map_data/download_hanoi_map.py` once to download Hanoi's drivable road network from OpenStreetMap into `data/hanoi_roads.json`. The Python server builds a directed road graph (respecting one-way streets and pruning dead-end components via Kosaraju's SCC algorithm) and computes every route locally using `find_route_path` (`algorithms/router.py`, `source: "local-dijkstra"`).
* **Built-In Arterial Fallback (`map_data/fallback_network.py`)**: If `data/hanoi_roads.json` has not been downloaded yet, the server automatically computes shortest paths using the exact same Python **Heap-Dijkstra** solver over a connected graph of major Hanoi corridors, ring roads, radial highways, and Red River bridges (`source: "fallback"`).
* **Step-by-Step Navigation Mode**: Interactive leg-by-leg guidance (`Next step` / `Finish`) with street names, turn directions, and remaining distance.

### 2. Smart Vietnamese Address & Coordinate Geocoding (`/api/search`, `/api/reverse`)
* **Structured Vietnamese Address Parser (`parse_vietnamese_address`)**: Parses house numbers (`Số 54B`, `171`), alleys (`ngõ 82`, `ngách`, `hẻm`), street prefixes (`Phố`, `Đường`, `Đại lộ`), and district names with automatic diacritic normalization (`strip_diacritics`).
* **Multi-Engine Search & Street-Level Fallback**: Combines Nominatim and Photon geocoders in parallel, deduplicates results by spatial proximity, and falls back to street-level search when an exact house number is unmapped in OpenStreetMap.
* **Direct Coordinate & Map URL Support**: Paste raw `lat, lon` coordinates or Google Maps / OpenStreetMap URLs directly into either search box.
* **Interactive Map Pinning & Reverse Geocoding**: Click anywhere inside Hanoi on the map to resolve the street address and set it as the starting point or destination.

### 3. GPS Current Location with Hanoi Geofence Validation
* **One-Click Origin Detection (`Use current location`)**: Located directly below the Destination input field; uses the browser Geolocation API and reverse-geocodes the user's coordinates into a Vietnamese street address.
* **Strict Hanoi Boundary Check**: Validates whether the resolved GPS coordinates lie within Hanoi's administrative polygon (`isInsideHanoi`). If the user is outside Hanoi, displays an immediate error notice (`"Hiện tại bạn đang không ở trong Hà Nội."`).

### 4. Exact Hanoi Administrative Boundary Mask & Viewport Lock
* **Polygon-Exact Boundary Masking (`/api/hanoi-boundary`)**: Fetches Hanoi's official OpenStreetMap GeoJSON polygon (with an embedded 44-vertex fallback ring) and renders an opaque `evenodd` SVG mask outside Hanoi's administrative border so neighboring provinces are completely hidden.
* **Dynamic Zoom & Pan Lock**: Enforces dynamic minimum zoom (`enforceHanoiMapBounds`) and hard `maxBoundsViscosity: 1.0` so the viewport remains centered on Hanoi at all screen sizes.

### 5. Python Developer Mode & Algorithm Benchmark Lab (`/api/benchmark`)
* Toggle **Dev Mode** via the top-right button or `Alt + D` (or open `http://127.0.0.1:8000/?dev=1`).
* **Live Route Telemetry**: Displays Python solver latency, polyline vertex count, turn count, and total route distance beneath the directions card.
* **City-Scale Graph Benchmarks (`V = 12,000`, `E ≈ 48,800`)**: Empirically compares three shortest-path solvers implemented in pure Python:
  * **Heap-Dijkstra (`heapq` Binary Min-Heap)** — `O((V + E) log V)`
  * **Array-Dijkstra (Linear Scan)** — `O(V² + E)`
  * **Brute Force (Exhaustive DFS with exploration cap)** — `O(V!) / O(b^d)`

---

## Project Structure

```text
hanoi-route-finder/
├── app.py                        # Multi-threaded HTTP server (ThreadingHTTPServer) & REST API
├── Dockerfile                    # Container image definition for Google Cloud Run deployment
├── README.md                     # Project documentation
├── algorithms/
│   ├── graph.py                  # Directed weighted adjacency-list Graph class
│   ├── priority_queue.py         # Binary Min-Heap priority queue wrapping Python heapq
│   ├── reconstructor.py          # Parent-pointer waypoint path reconstructor
│   ├── router.py                 # Heap-Dijkstra shortest-path solver
│   └── smart_search.py           # Vietnamese house-number/alley parser, multi-engine geocoder & reverse geocoder
├── map_data/
│   ├── download_hanoi_map.py     # Downloads Hanoi roads from OpenStreetMap into data/hanoi_roads.json
│   ├── osm_network.py            # OSM road graph, Kosaraju SCC pruning, snapping & local routing
│   ├── network.py                # Hanoi administrative polygon, Haversine distance & RoadNetwork
│   └── fallback_network.py       # Connected Hanoi arterial road graph for fallback Heap-Dijkstra routing
├── benchmarks/
│   ├── benchmarks.py             # Deterministic Hanoi graph generator & 3-algorithm benchmark suite
│   └── test_bench_runner.py      # Standalone CLI unit tests & Python algorithm benchmark runner
├── data/
│   └── hanoi_roads.json          # Downloaded Hanoi OSM road graph (~74 MB, generated by download_hanoi_map.py; ignored in Git)
└── static/
    ├── index.html                # Main UI layout (Directions view + Python Benchmark Lab view)
    ├── styles.css                # Responsive styling & Dev Mode dashboard components
    └── app.js                    # Interactive Leaflet map, boundary mask, GPS geolocation & API client
```

---

## Requirements & Setup

* **Python 3.9+** (uses only the Python standard library — **zero external `pip` packages required**).
* An internet connection for loading OpenStreetMap map tiles and live geocoding queries (once `data/hanoi_roads.json` is downloaded, all routing and benchmarks run 100% locally in Python).

---

## Running the Application

0. **Download the road map (once)**:
   ```bash
   python3 map_data/download_hanoi_map.py
   ```

1. **Start the Python web server**:
   ```bash
   cd hanoi-route-finder
   python3 app.py
   ```
   By default, the server listens on `http://127.0.0.1:8000`. You can customize the host or port via environment variables:
   ```bash
   HOST=0.0.0.0 PORT=8080 python3 app.py
   ```
   to deploy:
gcloud run deploy hanoi-route-finder \
  --source /Users/trieuquangvinh/Documents/30066679/hanoi-route-finder \
  --project hanoi-server-hosting \
  --region asia-southeast1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 1 \
  --timeout 300



2. **Open in your browser**:
   * Standard Navigation UI: `http://127.0.0.1:8000`
   * Direct to Python Benchmark Lab: `http://127.0.0.1:8000/?dev=1`

3. **Run CLI unit tests & benchmarks**:
   ```bash
   python3 benchmarks/test_bench_runner.py
   ```

---

## REST API Endpoints

| Method | Endpoint | Query Parameters | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | — | Health check returning server status and coverage area (`Hanoi`). |
| `GET` | `/api/hanoi-boundary` | — | Returns Hanoi's administrative boundary polygon rings (`[[lat, lon], ...]`). |
| `GET` | `/api/popular` | — | Returns curated popular Hanoi landmarks and transport hubs. |
| `GET` | `/api/search` | `q` | Smart geocoding for Vietnamese addresses, alleys, POIs, or coordinates inside Hanoi. |
| `GET` | `/api/reverse` | `lat`, `lon` | Reverse-geocodes coordinates into a formatted Vietnamese street address. |
| `GET` | `/api/route` | `start_lat`, `start_lon`, `end_lat`, `end_lon` | Computes the shortest driving route and turn-by-turn steps inside Hanoi using Python Heap-Dijkstra. |
| `GET` | `/api/benchmark` | `preset` (default: `city`) | Runs the Python Heap-Dijkstra vs. Array-Dijkstra vs. Brute Force benchmark suite. |