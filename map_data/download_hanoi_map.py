#!/usr/bin/env python3
"""Download Hanoi's drivable roads from OpenStreetMap (Overpass API) into data/hanoi_roads.json.

Run once:
    python3 download_hanoi_map.py

If the download fails, print the query, run it at https://overpass-turbo.eu,
export the raw data and save it as data/hanoi_roads.json:
    python3 download_hanoi_map.py --print-query
"""

import json
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from map_data.osm_network import MAP_FILE, ROAD_TYPES, OsmRoadNetwork

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

QUERY = f"""[out:json][timeout:600][maxsize:1073741824];
area["ISO3166-2"="VN-HN"]->.hanoi;
way["highway"~"^({"|".join(ROAD_TYPES)})(_link)?$"](area.hanoi);
out body;
>;
out skel qt;
"""


def _ssl_context() -> ssl.SSLContext:
    """Create an SSL context using `certifi` CA certificates if available, else system defaults."""
    try:
        import certifi  # type: ignore
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def download(url: str) -> dict:
    """Send the Overpass query to `url`, validate the JSON response, and return parsed data."""
    request = urllib.request.Request(
        url,
        data=urllib.parse.urlencode({"data": QUERY}).encode("ascii"),
        headers={"User-Agent": "hanoi-route-finder/1.0 (student project)"},
    )
    with urllib.request.urlopen(request, timeout=660, context=_ssl_context()) as response:
        data = json.loads(response.read().decode("utf-8"))
    # Overpass reports time-outs and memory limits in "remark" while still answering HTTP 200
    if "error" in str(data.get("remark", "")).lower():
        raise RuntimeError(data["remark"])
    if not data.get("elements"):
        raise RuntimeError("The server returned no road data.")
    return data


def main() -> None:
    """Print the Overpass query or download and atomically save Hanoi road data to `MAP_FILE`."""
    if "--print-query" in sys.argv:
        print(QUERY)
        return

    for url in ENDPOINTS:
        print(f"Downloading from {url} (this can take several minutes)...")
        try:
            data = download(url)
            network = OsmRoadNetwork(data)
        except Exception as exc:
            print(f"  Failed: {exc}")
            continue
        MAP_FILE.parent.mkdir(exist_ok=True)
        temporary = MAP_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        temporary.replace(MAP_FILE)
        print(f"Saved {MAP_FILE}")
        print(f"Road graph: {network.node_count:,} vertices, {network.edge_count:,} directed edges")
        return

    print("Download failed. See the instructions at the top of this file.")
    print("macOS 'CERTIFICATE_VERIFY_FAILED': run 'Install Certificates.command' in your Python folder.")
    sys.exit(1)


if __name__ == "__main__":
    main()
