"""Smart Vietnamese address & house-number geocoder for Hanoi (Nominatim + Photon + Street fallback)."""

import concurrent.futures
import json
import math
import re
import ssl
import unicodedata
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional
from map_data.network import HANOI_BOUNDS, is_inside_hanoi, distance_metres

HANOI_CENTER = {"lat": 21.0285, "lon": 105.8524}
_SEARCH_CACHE: Dict[str, List[Dict[str, Any]]] = {}

POPULAR_HANOI_PLACES: List[Dict[str, Any]] = [
    {
        "name": "Hồ Hoàn Kiếm (Bờ Hồ)",
        "subtitle": "Phố Đinh Tiên Hoàng, Hoàn Kiếm, Hà Nội",
        "display": "Hồ Hoàn Kiếm, Hoàn Kiếm, Hà Nội",
        "lat": 21.0287,
        "lon": 105.8523,
        "matchType": "poi",
    },
    {
        "name": "54 Phố Liễu Giai (Lotte Center)",
        "subtitle": "54 Liễu Giai, Cống Vị, Ba Đình, Hà Nội",
        "display": "54 Phố Liễu Giai, Ba Đình, Hà Nội",
        "lat": 21.0319,
        "lon": 105.8124,
        "matchType": "exact",
    },
    {
        "name": "191 Bà Triệu (Vincom Center)",
        "subtitle": "191 Bà Triệu, Lê Đại Hành, Hai Bà Trưng, Hà Nội",
        "display": "191 Phố Bà Triệu, Hai Bà Trưng, Hà Nội",
        "lat": 21.0116,
        "lon": 105.8495,
        "matchType": "exact",
    },
    {
        "name": "72A Nguyễn Trãi (Royal City)",
        "subtitle": "72A Nguyễn Trãi, Thượng Đình, Thanh Xuân, Hà Nội",
        "display": "72A Đường Nguyễn Trãi, Thanh Xuân, Hà Nội",
        "lat": 21.0029,
        "lon": 105.8155,
        "matchType": "exact",
    },
    {
        "name": "458 Minh Khai (Times City)",
        "subtitle": "458 Minh Khai, Vĩnh Tuy, Hai Bà Trưng, Hà Nội",
        "display": "458 Phố Minh Khai, Hai Bà Trưng, Hà Nội",
        "lat": 20.9949,
        "lon": 105.8685,
        "matchType": "exact",
    },
    {
        "name": "27 Cổ Linh (Aeon Mall Long Biên)",
        "subtitle": "27 Cổ Linh, Long Biên, Hà Nội",
        "display": "27 Đường Cổ Linh, Long Biên, Hà Nội",
        "lat": 21.0268,
        "lon": 105.8992,
        "matchType": "exact",
    },
    {
        "name": "Sân bay Quốc tế Nội Bài (Nhà ga T1)",
        "subtitle": "Phú Minh, Sóc Sơn, Hà Nội",
        "display": "Sân bay Quốc tế Nội Bài, Sóc Sơn, Hà Nội",
        "lat": 21.2187,
        "lon": 105.8042,
        "matchType": "poi",
    },
]


def _build_ssl_context() -> ssl.SSLContext:
    """Create an SSL context using `certifi` CA certificates when available."""
    try:
        import certifi  # type: ignore
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_SSL_CTX = _build_ssl_context()


def http_get_json(url: str, timeout: float = 10.0) -> Any:
    """Perform an HTTP GET request and parse the response body as JSON."""
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Accept-Language": "vi,en;q=0.9",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except ssl.SSLError:
        # Retry with an unverified SSL context if certificate verification fails locally
        unverified = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=unverified) as resp:
            return json.loads(resp.read().decode("utf-8"))


def strip_diacritics(text: str) -> str:
    """Normalize `text` to lowercase ASCII by stripping diacritics and mapping `đ`/`Đ` to `d`."""
    s = unicodedata.normalize("NFD", str(text or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("đ", "d").replace("Đ", "D").lower()


def parse_direct_coordinates(raw: str) -> Optional[Dict[str, float]]:
    """Extract `{"lat": ..., "lon": ...}` from raw coordinates or Google Maps / OSM URLs."""
    text = str(raw or "").strip()
    if not text:
        return None

    # Match Google Maps `!3dLAT!4dLON` place coordinate parameters
    m_3d = re.search(r"!3d(-?\d{1,2}\.\d+)!4d(-?\d{1,3}\.\d+)", text)
    if m_3d:
        lat = float(m_3d.group(1))
        lon = float(m_3d.group(2))
        if math.isfinite(lat) and math.isfinite(lon):
            return {"lat": lat, "lon": lon}

    # Match `@LAT,LON` or `#map=Z/LAT/LON` viewport coordinates
    m_at = re.search(r"(?:@|#map=\d+/)(\d{1,2}\.\d+)[,/](\d{2,3}\.\d+)", text)
    if m_at:
        lat = float(m_at.group(1))
        lon = float(m_at.group(2))
        if math.isfinite(lat) and math.isfinite(lon):
            return {"lat": lat, "lon": lon}

    # Match standalone `lat, lon` or `lat lon` pairs
    m_plain = re.match(r"^\(?\s*(-?\d{1,2}\.\d{3,})\s*[,\s]+\s*(-?\d{1,3}\.\d{3,})\s*\)?$", text)
    if m_plain:
        lat = float(m_plain.group(1))
        lon = float(m_plain.group(2))
        if math.isfinite(lat) and math.isfinite(lon):
            return {"lat": lat, "lon": lon}

    return None


def parse_vietnamese_address(raw: str) -> Dict[str, Any]:
    """Parse a Vietnamese address string into house number, alley, street, and district parts."""
    cleaned = re.sub(r"\s+", " ", str(raw or "").strip())
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    head = parts[0] if parts else ""
    tail = ", ".join(parts[1:])

    # Extract optional house number prefix (`Số`, `SN`, `No.`) and number token
    m = re.match(
        r"^(?:số\s*nhà|số|so\s*nha|so|no\.?)?\s*(\d+[a-zA-Z]?(?:[\/-]\d+[a-zA-Z]?)*)\s+(.+)$",
        head,
        flags=re.IGNORECASE,
    )
    house_number = ""
    rest = head
    if m:
        house_number = m.group(1).strip()
        rest = m.group(2).strip()

    # Extract optional alley designator (`ngõ`, `ngách`, `hẻm`)
    alley = ""
    m_alley = re.match(
        r"^((?:ngõ|ngách|hẻm|ngo|ngach|hem)\s*[\w\/-]+)\s+(.+)$",
        rest,
        flags=re.IGNORECASE,
    )
    if m_alley:
        alley = m_alley.group(1).strip()
        rest = m_alley.group(2).strip()

    # Strip common Vietnamese thoroughfare prefixes to isolate the core street name
    street = re.sub(
        r"^(?:đường|phố|đại\s*lộ|duong|pho|dai\s*lo|đ\.|p\.)\s+",
        "",
        rest,
        flags=re.IGNORECASE,
    ).strip()

    return {
        "raw": cleaned,
        "houseNumber": house_number,
        "alley": alley,
        "street": street,
        "district": tail,
        "hasHouseNumber": bool(house_number and street),
    }


def _dedupe_parts(parts: List[str]) -> List[str]:
    """Return non-empty address parts while removing diacritic-equivalent duplicates."""
    unique_sub: List[str] = []
    for p in parts:
        if p and not any(strip_diacritics(u) == strip_diacritics(p) for u in unique_sub):
            unique_sub.append(p)
    return unique_sub


def _format_nominatim_result(d: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a raw Nominatim JSON feature into the application's place result schema."""
    addr = d.get("address") or {}
    house = addr.get("house_number") or ""
    road = (
        addr.get("road")
        or addr.get("pedestrian")
        or addr.get("footway")
        or addr.get("residential")
        or addr.get("suburb")
        or ""
    )
    ward = addr.get("quarter") or addr.get("suburb") or addr.get("neighbourhood") or addr.get("village") or ""
    district = addr.get("city_district") or addr.get("district") or addr.get("county") or addr.get("town") or ""
    name = d.get("name") or ""

    if house and road:
        primary = f"{house} {road}"
    elif name and road and strip_diacritics(name) != strip_diacritics(road):
        primary = f"{name} ({road})"
    elif name:
        primary = name
    elif road:
        primary = road
    else:
        primary = (d.get("display_name") or "Selected place").split(",")[0].strip()

    sub_parts = _dedupe_parts(
        [
            name if (house and road and name and strip_diacritics(name) != strip_diacritics(road)) else "",
            ward,
            district,
            "Hà Nội",
        ]
    )
    subtitle = ", ".join(sub_parts)
    if subtitle and strip_diacritics(district or "hanoi") not in strip_diacritics(primary):
        display = f"{primary}, {subtitle}"
    else:
        display = primary

    return {
        "name": primary,
        "subtitle": subtitle or d.get("display_name") or "Hà Nội",
        "display": display,
        "houseNumber": house,
        "street": road,
        "lat": float(d["lat"]),
        "lon": float(d["lon"]),
        "matchType": "exact" if house else "poi",
        "source": "nominatim",
    }


def _format_photon_result(feat: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Normalize a Photon GeoJSON feature into a place result dict, or None if invalid."""
    props = feat.get("properties") or {}
    geom = feat.get("geometry") or {}
    coords = geom.get("coordinates") or []
    if len(coords) < 2:
        return None
    lon = float(coords[0])
    lat = float(coords[1])

    house = str(props.get("housenumber") or "")
    road = str(props.get("street") or "")
    name = str(props.get("name") or "")
    district = str(props.get("district") or props.get("county") or props.get("locality") or "")

    if house and road:
        primary = f"{house} {road}"
    elif name and road and strip_diacritics(name) != strip_diacritics(road):
        primary = f"{name} ({road})"
    else:
        primary = name or road or "Selected place"

    sub_parts = _dedupe_parts(
        [
            name if (house and road and name and strip_diacritics(name) != strip_diacritics(road)) else "",
            district,
            "Hà Nội",
        ]
    )
    subtitle = ", ".join(sub_parts)
    display = f"{primary}, {subtitle}" if subtitle else primary

    return {
        "name": primary,
        "subtitle": subtitle,
        "display": display,
        "houseNumber": house,
        "street": road,
        "lat": lat,
        "lon": lon,
        "matchType": "exact" if house else "poi",
        "source": "photon",
    }


def _fetch_nominatim(query_text: str = "", structured_street: str = "") -> List[Dict[str, Any]]:
    """Query Nominatim within Hanoi's bounding box and return results inside Hanoi."""
    viewbox = f"{HANOI_BOUNDS['west']},{HANOI_BOUNDS['north']},{HANOI_BOUNDS['east']},{HANOI_BOUNDS['south']}"
    params = {
        "format": "jsonv2",
        "addressdetails": "1",
        "countrycodes": "vn",
        "limit": "8",
        "bounded": "1",
        "viewbox": viewbox,
    }
    if structured_street:
        params["street"] = structured_street
        params["city"] = "Hà Nội"
    else:
        params["q"] = query_text

    url = f"https://nominatim.openstreetmap.org/search?{urllib.parse.urlencode(params)}"
    data = http_get_json(url)
    if not isinstance(data, list):
        return []
    results = []
    for d in data:
        try:
            item = _format_nominatim_result(d)
            if math.isfinite(item["lat"]) and math.isfinite(item["lon"]) and is_inside_hanoi(item["lat"], item["lon"]):
                results.append(item)
        except Exception:
            continue
    return results


def _fetch_photon(query_text: str) -> List[Dict[str, Any]]:
    """Query Photon geocoder biased near central Hanoi and filter to Hanoi's boundary."""
    params = {
        "q": query_text,
        "lat": str(HANOI_CENTER["lat"]),
        "lon": str(HANOI_CENTER["lon"]),
        "limit": "8",
    }
    url = f"https://photon.komoot.io/api/?{urllib.parse.urlencode(params)}"
    data = http_get_json(url)
    features = data.get("features") if isinstance(data, dict) else []
    if not isinstance(features, list):
        return []
    results = []
    for feat in features:
        try:
            item = _format_photon_result(feat)
            if item and math.isfinite(item["lat"]) and math.isfinite(item["lon"]) and is_inside_hanoi(item["lat"], item["lon"]):
                results.append(item)
        except Exception:
            continue
    return results


def _deduplicate_and_rank(items: List[Dict[str, Any]], parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rank candidates by house/street match relevance and remove near-duplicate places."""
    norm_target_num = strip_diacritics(parsed["houseNumber"])
    norm_target_street = strip_diacritics(parsed["street"])

    def score_of(item: Dict[str, Any]) -> int:
        """Compute a relevance score for `item` against the parsed query."""
        score = 0
        norm_name = strip_diacritics(item["name"])
        norm_street = strip_diacritics(item["street"])
        norm_num = strip_diacritics(item["houseNumber"])

        if parsed["hasHouseNumber"]:
            if norm_num and norm_num == norm_target_num:
                score += 120
            elif norm_num and norm_num.startswith(norm_target_num):
                score += 80
            if norm_target_street and (norm_target_street in norm_street or norm_target_street in norm_name):
                score += 60
        elif norm_target_street:
            if norm_name.startswith(norm_target_street):
                score += 70
            elif norm_target_street in norm_name:
                score += 45

        if item["matchType"] == "exact":
            score += 25
        if item.get("source") == "nominatim":
            score += 5
        return score

    sorted_items = sorted(items, key=score_of, reverse=True)
    out: List[Dict[str, Any]] = []
    for item in sorted_items:
        # Treat items within 35 m with the same normalized name as duplicates
        is_dup = any(
            distance_metres(ex["lat"], ex["lon"], item["lat"], item["lon"]) < 35.0
            and strip_diacritics(ex["name"]) == strip_diacritics(item["name"])
            for ex in out
        )
        if not is_dup:
            out.append(item)
    return out


def reverse_geocode_hanoi(lat: float, lon: float) -> Optional[Dict[str, Any]]:
    """Reverse-geocode `(lat, lon)` via Nominatim into a formatted Vietnamese place dict."""
    try:
        params = {
            "format": "jsonv2",
            "lat": str(lat),
            "lon": str(lon),
            "zoom": "18",
            "addressdetails": "1",
        }
        url = f"https://nominatim.openstreetmap.org/reverse?{urllib.parse.urlencode(params)}"
        data = http_get_json(url)
        if not isinstance(data, dict) or data.get("error"):
            return None
        return _format_nominatim_result(data)
    except Exception:
        return None


def smart_search_hanoi(raw_query: str) -> List[Dict[str, Any]]:
    """Search Hanoi addresses, coordinates, or map URLs with street-level fallback.

    Runs Nominatim and Photon queries in parallel, caches results in memory, and
    synthesizes a street-level fallback entry if an exact house number is not found.
    """
    q = str(raw_query or "").strip()
    if not q:
        return []

    # 1. Handle direct coordinates or pasted map URLs before external text search
    direct = parse_direct_coordinates(q)
    if direct:
        lat, lon = direct["lat"], direct["lon"]
        if not is_inside_hanoi(lat, lon):
            return [
                {
                    "name": f"Coordinates ({lat:.5f}, {lon:.5f})",
                    "subtitle": "Outside Hanoi boundaries",
                    "display": f"{lat:.5f}, {lon:.5f}",
                    "lat": lat,
                    "lon": lon,
                    "matchType": "coord",
                }
            ]
        rev = reverse_geocode_hanoi(lat, lon)
        return [
            {
                "name": rev["name"] if rev else f"Pinned ({lat:.5f}, {lon:.5f})",
                "subtitle": rev["subtitle"] if rev else f"{lat:.5f}, {lon:.5f} · Hà Nội",
                "display": rev["display"] if rev else f"{lat:.5f}, {lon:.5f}",
                "lat": lat,
                "lon": lon,
                "matchType": "coord",
            }
        ]

    cache_key = q.lower()
    if cache_key in _SEARCH_CACHE:
        return _SEARCH_CACHE[cache_key]

    parsed = parse_vietnamese_address(q)
    with_city = q if re.search(r"hà nội|ha noi", q, flags=re.IGNORECASE) else f"{q}, Hà Nội"

    tasks = [
        lambda: _fetch_nominatim(query_text=with_city),
        lambda: _fetch_photon(with_city),
    ]

    if parsed["hasHouseNumber"]:
        tasks.append(lambda: _fetch_nominatim(structured_street=f"{parsed['houseNumber']} {parsed['street']}"))
        tasks.append(lambda: _fetch_nominatim(query_text=f"{parsed['street']}, Hà Nội"))

    combined: List[Dict[str, Any]] = []
    any_success = False
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = [pool.submit(fn) for fn in tasks]
        for fut in concurrent.futures.as_completed(futures):
            try:
                res = fut.result()
                any_success = True
                combined.extend(res)
            except Exception:
                continue

    if not any_success:
        raise RuntimeError("All geocoding services failed")

    ranked = _deduplicate_and_rank(combined, parsed)

    # Insert an interpolated street-level option when the exact house number is missing
    if parsed["hasHouseNumber"] and ranked:
        norm_num = strip_diacritics(parsed["houseNumber"])
        norm_street = strip_diacritics(parsed["street"])
        has_exact_house_match = any(
            strip_diacritics(r["houseNumber"]) == norm_num and norm_street in strip_diacritics(r["display"])
            for r in ranked
        )

        if not has_exact_house_match:
            street_candidate = next(
                (
                    r
                    for r in ranked
                    if norm_street in strip_diacritics(r["street"]) or norm_street in strip_diacritics(r["name"])
                ),
                ranked[0],
            )
            full_num_prefix = f"{parsed['houseNumber']} {parsed['alley']}" if parsed["alley"] else parsed["houseNumber"]
            clean_street_title = street_candidate["street"] or parsed["street"]
            district_part = street_candidate["subtitle"] or "Hà Nội"

            ranked.insert(
                0,
                {
                    "name": f"{full_num_prefix} {clean_street_title}",
                    "subtitle": f"Street-level match · {district_part}",
                    "display": f"{full_num_prefix} {clean_street_title}, {district_part}",
                    "houseNumber": parsed["houseNumber"],
                    "street": clean_street_title,
                    "lat": street_candidate["lat"],
                    "lon": street_candidate["lon"],
                    "matchType": "street",
                    "source": "interpolated",
                },
            )

    final_results = ranked[:8]
    _SEARCH_CACHE[cache_key] = final_results
    return final_results
