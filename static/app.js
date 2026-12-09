// Thin browser UI controller communicating with the Python backend APIs.
const HANOI_BOUNDS = { south: 20.560, west: 105.332, north: 21.390, east: 106.030 };
const DEFAULT_CENTER = [21.0285, 105.8524];
const MAX_BOUNDS_LATLNG = L.latLngBounds(
  [HANOI_BOUNDS.south, HANOI_BOUNDS.west],
  [HANOI_BOUNDS.north, HANOI_BOUNDS.east]
);

// Clockwise [lat, lon] administrative boundary ring of Hanoi (all 30 districts & towns)
const HANOI_FALLBACK_RING = [
  [21.055, 105.334],
  [21.115, 105.336],
  [21.175, 105.355],
  [21.235, 105.382],
  [21.258, 105.415],
  [21.215, 105.448],
  [21.175, 105.485],
  [21.158, 105.545],
  [21.142, 105.615],
  [21.125, 105.665],
  [21.175, 105.672],
  [21.225, 105.715],
  [21.275, 105.755],
  [21.355, 105.775],
  [21.388, 105.815],
  [21.365, 105.865],
  [21.305, 105.895],
  [21.225, 105.915],
  [21.145, 105.935],
  [21.102, 105.948],
  [21.088, 105.988],
  [21.055, 106.025],
  [21.003, 105.995],
  [20.964, 105.985],
  [20.964, 105.961],
  [20.967, 105.949],
  [20.968, 105.935],
  [20.969, 105.927],
  [20.947, 105.924],
  [20.933, 105.912],
  [20.913, 105.905],
  [20.900, 105.892],
  [20.865, 105.915],
  [20.805, 105.928],
  [20.745, 105.948],
  [20.685, 105.955],
  [20.655, 105.915],
  [20.635, 105.855],
  [20.625, 105.795],
  [20.568, 105.755],
  [20.605, 105.712],
  [20.675, 105.695],
  [20.745, 105.675],
  [20.805, 105.645],
  [20.855, 105.605],
  [20.895, 105.575],
  [20.928, 105.545],
  [20.962, 105.495],
  [20.992, 105.445],
  [21.025, 105.385],
  [21.055, 105.334],
];

let activeHanoiRings = [HANOI_FALLBACK_RING];
let hanoiMaskLayerGroup = null;

const YOU = "#1A73E8";
const DEST = "#D93025";
const RECENT_STORAGE_KEY = "hanoi_route_recent_places_py_v1";

const state = { start: null, end: null, nav: null };
const fields = {};
let map = null;
let routeLayerGroup = null;
let markersLayerGroup = null;
let route = null;
let popularPlaces = [];

// Shorthand helper to look up a DOM element by ID.
const $ = (id) => document.getElementById(id);
// Escape HTML special characters before interpolating strings into markup.
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// Format a distance in metres into a human-readable km or m string.
const distText = (m) => (m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${Math.round(m)} m`);

// Check whether (lat, lon) lies inside a polygon ring using ray casting.
function pointInRing(lat, lon, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const yi = ring[i][0], xi = ring[i][1];
    const yj = ring[j][0], xj = ring[j][1];
    const intersect = ((yi > lat) !== (yj > lat)) &&
      (lon < ((xj - xi) * (lat - yi)) / ((yj - yi) || 1e-12) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

// Return true if (lat, lon) is within Hanoi's bounding box and active boundary rings.
function isInsideHanoi(lat, lon) {
  if (
    typeof lat !== "number" ||
    typeof lon !== "number" ||
    lat < HANOI_BOUNDS.south ||
    lat > HANOI_BOUNDS.north ||
    lon < HANOI_BOUNDS.west ||
    lon > HANOI_BOUNDS.east
  ) {
    return false;
  }
  return activeHanoiRings.some((ring) => pointInRing(lat, lon, ring));
}

// Compute great-circle distance in metres between two WGS84 points using Haversine.
function distanceMetres(lat1, lon1, lat2, lon2) {
  const r = 6371000, rad = Math.PI / 180;
  const dp = (lat2 - lat1) * rad, dl = (lon2 - lon1) * rad;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

// Show or hide the map overlay message banner.
function setMapOverlay(text) {
  const el = $("map-overlay");
  if (!el) return;
  if (!text) {
    el.hidden = true;
    return;
  }
  el.textContent = text;
  el.hidden = false;
}

// Display or clear the status/error notice banner in the UI.
function notice(text, error) {
  const el = $("notice");
  el.textContent = text || "";
  el.hidden = !text;
  el.classList.toggle("error", !!error);
}

// Load up to four recently selected places from localStorage.
function loadRecentPlaces() {
  try {
    const raw = localStorage.getItem(RECENT_STORAGE_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr.slice(0, 4) : [];
  } catch (_) {
    return [];
  }
}

// Prepend a place to recent history in localStorage, deduplicating within 40 m.
function saveRecentPlace(item) {
  if (!item || !Number.isFinite(item.lat) || !Number.isFinite(item.lon)) return;
  try {
    const existing = loadRecentPlaces().filter(
      (x) => distanceMetres(x.lat, x.lon, item.lat, item.lon) > 40
    );
    const updated = [{
      name: item.name || item.display,
      subtitle: item.subtitle || "Hà Nội",
      display: item.display || item.name,
      lat: item.lat,
      lon: item.lon,
      matchType: "recent",
    }, ...existing].slice(0, 4);
    localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify(updated));
  } catch (_) {}
}

// Update an address input's text value and toggle its clear button visibility.
function setFieldText(key, text) {
  const ctx = fields[key];
  if (!ctx) return;
  ctx.input.value = text || "";
  if (ctx.clearBtn) ctx.clearBtn.hidden = !ctx.input.value;
}

// Enforce minimum zoom and keep the map viewport panned inside Hanoi's bounds.
function enforceHanoiMapBounds() {
  if (!map) return;
  // `inside = true` computes the minimum zoom at which the viewport stays 100% inside Hanoi
  const fitInsideZoom = map.getBoundsZoom(MAX_BOUNDS_LATLNG, true);
  const strictMinZoom = Math.max(12, Number.isFinite(fitInsideZoom) ? fitInsideZoom : 12);
  map.setMinZoom(strictMinZoom);
  if (map.getZoom() < strictMinZoom) {
    map.setZoom(strictMinZoom, { animate: false });
  }
  map.panInsideBounds(MAX_BOUNDS_LATLNG, { animate: false });
}

// Render an inverted mask outside Hanoi's boundary and draw the administrative border outline.
function renderHanoiScopeMask() {
  if (!map) return;
  if (!map.getPane("hanoiMaskPane")) {
    const pane = map.createPane("hanoiMaskPane");
    pane.style.zIndex = "350";
    pane.style.pointerEvents = "none";
  }
  if (!hanoiMaskLayerGroup) {
    hanoiMaskLayerGroup = L.layerGroup().addTo(map);
  }
  hanoiMaskLayerGroup.clearLayers();

  const worldOuter = [
    [-85, -180],
    [85, -180],
    [85, 180],
    [-85, 180],
  ];

  // Solid inverted mask outside Hanoi's administrative polygon so neighboring provinces
  // (including the area to the left of Hanoi) are completely hidden.
  L.polygon([worldOuter, ...activeHanoiRings], {
    pane: "hanoiMaskPane",
    fillRule: "evenodd",
    stroke: false,
    fillColor: "#E8ECEF",
    fillOpacity: 1.0,
    interactive: false,
  }).addTo(hanoiMaskLayerGroup);

  // Crisp administrative outline tracing Hanoi's border
  activeHanoiRings.forEach((ring) => {
    L.polygon(ring, {
      pane: "hanoiMaskPane",
      color: "#1B2A4E",
      weight: 2,
      opacity: 0.85,
      fill: false,
      interactive: false,
    }).addTo(hanoiMaskLayerGroup);
  });
}

// Fetch Hanoi's administrative polygon from the Python backend API.
async function loadExactHanoiBoundary() {
  try {
    const res = await fetch("/api/hanoi-boundary");
    if (res.ok) {
      const data = await res.json();
      if (data && Array.isArray(data.rings) && data.rings.length > 0 && data.rings[0].length >= 10) {
        activeHanoiRings = data.rings;
        renderHanoiScopeMask();
      }
    }
  } catch (_) {}
}

// Initialize the Leaflet map, tile layer, boundary mask, resize listeners, and click popups.
function initMap() {
  if (typeof L === "undefined") {
    setMapOverlay("Could not load Leaflet map library. Check your internet connection.");
    return;
  }

  map = L.map("map", {
    center: DEFAULT_CENTER,
    zoom: 12.5,
    minZoom: 12,
    maxZoom: 18,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    wheelPxPerZoomLevel: 90,
    maxBounds: MAX_BOUNDS_LATLNG,
    maxBoundsViscosity: 1.0,
    bounceAtZoomLimits: false,
  });

  const tileLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    bounds: MAX_BOUNDS_LATLNG,
    attribution: "&copy; OpenStreetMap contributors",
  });

  tileLayer.on("tileerror", () => setMapOverlay(""));
  tileLayer.addTo(map);
  setMapOverlay("");

  renderHanoiScopeMask();
  loadExactHanoiBoundary();
  enforceHanoiMapBounds();

  routeLayerGroup = L.layerGroup().addTo(map);
  markersLayerGroup = L.layerGroup().addTo(map);

  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(() => {
      if (map) {
        map.invalidateSize({ animate: false });
        enforceHanoiMapBounds();
      }
    }).observe($("map"));
  }

  window.addEventListener("resize", () => {
    if (map) {
      map.invalidateSize({ animate: false });
      enforceHanoiMapBounds();
    }
  });

  map.on("zoomend moveend", () => {
    if (!map) return;
    const minZ = map.getMinZoom();
    if (map.getZoom() < minZ) {
      map.setZoom(minZ, { animate: false });
    }
  });

  map.on("click", async (ev) => {
    const { lat, lng } = ev.latlng;
    if (!isInsideHanoi(lat, lng)) {
      notice("This point is outside Hanoi. Please select a location inside Hanoi.", true);
      return;
    }
    let resolvedLabel = `Pinned point (${lat.toFixed(5)}, ${lng.toFixed(5)})`;

    const container = document.createElement("div");
    container.className = "map-popup";
    container.innerHTML = `
      <div class="popup-addr" style="font-size:13px;font-weight:600;color:#14213D;line-height:1.35">Finding address...</div>
      <div style="font-size:11px;color:#5B6478;margin-top:2px">${lat.toFixed(5)}, ${lng.toFixed(5)}</div>
      <div>
        <button type="button" class="primary" data-pick="start">From here</button>
        <button type="button" class="primary" data-pick="end">To here</button>
      </div>`;

    container.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.pick;
        setFieldText(key, resolvedLabel);
        choose(key, resolvedLabel, lat, lng);
        map.closePopup();
      });
    });

    L.popup({ closeButton: true, maxWidth: 260 })
      .setLatLng([lat, lng])
      .setContent(container)
      .openOn(map);

    try {
      let rev = null;
      const res = await fetch(`/api/reverse?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`);
      if (res.ok) {
        const data = await res.json();
        rev = data && data.place;
      }
      const addrEl = container.querySelector(".popup-addr");
      if (rev && rev.display) {
        resolvedLabel = rev.display;
        if (addrEl) addrEl.textContent = rev.display;
      } else if (addrEl) {
        addrEl.textContent = resolvedLabel;
      }
    } catch (_) {
      const addrEl = container.querySelector(".popup-addr");
      if (addrEl) addrEl.textContent = resolvedLabel;
    }
  });
}

// Build and bind an autocomplete search combobox for the "start" or "end" endpoint slot.
function initSearch(key) {
  const slot = $(key + "-slot");
  const combo = document.createElement("div");
  combo.className = "combo";

  const fieldBox = document.createElement("div");
  fieldBox.className = "field";

  const input = document.createElement("input");
  input.type = "text";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.placeholder = "House number, street, place, or lat, lon";
  input.setAttribute("aria-label", key === "start" ? "Starting point" : "Destination");
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-autocomplete", "list");

  const clearBtn = document.createElement("button");
  clearBtn.type = "button";
  clearBtn.className = "field-clear";
  clearBtn.setAttribute("aria-label", "Clear address");
  clearBtn.textContent = "×";
  clearBtn.hidden = true;

  const list = document.createElement("ul");
  list.className = "combo-list";
  list.setAttribute("role", "listbox");
  list.hidden = true;

  fieldBox.append(input, clearBtn);
  combo.append(fieldBox, list);
  slot.append(combo);

  const ctx = { input, clearBtn, list, items: [], active: -1, timer: null, reqId: 0, headerText: "" };
  fields[key] = ctx;

  // Hide the suggestion dropdown and reset active keyboard selection.
  const closeList = () => {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    ctx.active = -1;
  };

  // Apply a chosen suggestion to the input, save recents, and trigger route calculation.
  const selectSuggestion = async (slotKey, item) => {
    setFieldText(slotKey, item.display);
    closeList();
    saveRecentPlace(item);
    await choose(slotKey, item.display, item.lat, item.lon);
  };

  // Render the current list of suggestion items or an empty-state message.
  const renderSuggestions = () => {
    list.innerHTML = "";
    if (!ctx.items.length) {
      const empty = document.createElement("li");
      empty.className = "combo-empty";
      empty.textContent = "No matching address found in Hanoi. Try entering house number + street (e.g. 54 Liễu Giai).";
      list.append(empty);
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      return;
    }

    if (ctx.headerText) {
      const hdr = document.createElement("li");
      hdr.className = "combo-hdr";
      hdr.textContent = ctx.headerText;
      list.append(hdr);
    }

    ctx.items.forEach((item, idx) => {
      const li = document.createElement("li");
      li.className = "combo-item";
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", idx === ctx.active ? "true" : "false");
      const icClass = item.matchType === "exact" ? "exact" : item.matchType === "street" ? "street" : item.matchType === "recent" ? "recent" : "";
      li.innerHTML = `
        <span class="combo-ic ${icClass}" aria-hidden="true">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="#fff"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5z"/></svg>
        </span>
        <span class="combo-body">
          <span class="combo-top">
            <span class="combo-name" title="${esc(item.display)}">${esc(item.name)}</span>
          </span>
          <span class="combo-sub" title="${esc(item.subtitle || item.display)}">${esc(item.subtitle || item.display)}</span>
        </span>`;

      li.addEventListener("mousedown", (e) => {
        e.preventDefault();
        selectSuggestion(key, item);
      });
      list.append(li);
    });

    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };

  // Populate the dropdown with recent and popular Hanoi places when the input is empty.
  const showDefaultSuggestions = () => {
    const recents = loadRecentPlaces();
    ctx.items = [...recents, ...popularPlaces].slice(0, 7);
    ctx.active = -1;
    ctx.headerText = recents.length ? "Recent & Popular Hanoi Addresses" : "Popular Hanoi Addresses & Landmarks";
    renderSuggestions();
  };

  // Fetch live search matches from /api/search and optionally pick the first result.
  const runLiveSearch = async (q, autoPickFirst = false) => {
    const myReq = ++ctx.reqId;
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const results = data.results || [];

      if (myReq !== ctx.reqId) return;
      ctx.items = results.slice(0, 8);
      ctx.active = -1;
      ctx.headerText = "";
      if (autoPickFirst && ctx.items.length > 0) {
        await selectSuggestion(key, ctx.items[0]);
      } else {
        renderSuggestions();
      }
    } catch (_) {
      if (myReq !== ctx.reqId) return;
      ctx.items = [];
      closeList();
      notice("Place search is temporarily unavailable. Try clicking directly on the map.", true);
    }
  };

  clearBtn.addEventListener("mousedown", (e) => {
    e.preventDefault();
    setFieldText(key, "");
    state[key] = null;
    notice("");
    findRoute();
    input.focus();
    showDefaultSuggestions();
  });

  input.addEventListener("focus", () => {
    if (!input.value.trim()) {
      showDefaultSuggestions();
    } else if (ctx.items.length) {
      renderSuggestions();
    }
  });

  input.addEventListener("input", () => {
    const q = input.value.trim();
    clearBtn.hidden = !input.value;
    clearTimeout(ctx.timer);
    if (!q) {
      showDefaultSuggestions();
      return;
    }
    if (q.length < 2) {
      ctx.items = [];
      closeList();
      return;
    }
    ctx.timer = setTimeout(() => runLiveSearch(q, false), 220);
  });

  input.addEventListener("keydown", async (e) => {
    if (e.key === "ArrowDown" && !list.hidden) {
      e.preventDefault();
      ctx.active = Math.min(ctx.active + 1, ctx.items.length - 1);
      renderSuggestions();
    } else if (e.key === "ArrowUp" && !list.hidden) {
      e.preventDefault();
      ctx.active = Math.max(ctx.active - 1, 0);
      renderSuggestions();
    } else if (e.key === "Enter") {
      e.preventDefault();
      clearTimeout(ctx.timer);
      if (!list.hidden && ctx.active >= 0 && ctx.items[ctx.active]) {
        await selectSuggestion(key, ctx.items[ctx.active]);
      } else if (!list.hidden && ctx.items.length > 0 && input.value.trim()) {
        await selectSuggestion(key, ctx.items[0]);
      } else if (input.value.trim().length >= 2) {
        await runLiveSearch(input.value.trim(), true);
      }
    } else if (e.key === "Escape") {
      closeList();
    }
  });

  input.addEventListener("blur", () => {
    setTimeout(closeList, 140);
  });
}

// Validate a coordinate against Hanoi's bounds, store it in state[key], and recompute the route.
async function choose(key, name, lat, lon) {
  if (!isInsideHanoi(lat, lon)) {
    notice(`${name} is outside Hanoi. Please select a location inside Hanoi.`, true);
    setFieldText(key, state[key] ? state[key].name : "");
    return false;
  }
  notice("");
  state[key] = { name, lat, lon };
  await findRoute();
  return true;
}

// Swap the start and destination endpoints, update inputs, and recompute the route.
function swapEndpoints() {
  if (!state.start && !state.end) return;
  [state.start, state.end] = [state.end, state.start];
  setFieldText("start", state.start ? state.start.name : "");
  setFieldText("end", state.end ? state.end.name : "");
  findRoute();
}

// Format a route step's maneuver and street name into HTML instruction text.
function describeManoeuvre(step) {
  const street = step.name && step.name.trim() ? step.name.trim() : "Local Road";
  const m = step.maneuver || {};
  const type = m.type || "";
  const mod = m.modifier || "";
  if (type === "depart") return `Head ${mod || "forward"} on <b>${esc(street)}</b>`;
  if (type === "arrive") return `Arrive at <b>${esc(street)}</b>`;
  if (type === "roundabout" || type === "rotary") return `Enter roundabout onto <b>${esc(street)}</b>`;
  if (mod) return `${esc(mod.charAt(0).toUpperCase() + mod.slice(1))} onto <b>${esc(street)}</b>`;
  return `Continue onto <b>${esc(street)}</b>`;
}

// Compute the shortest route between state.start and state.end using the backend Heap-Dijkstra API.
async function findRoute() {
  state.nav = null;
  route = null;

  if (!state.start || !state.end) {
    renderResult();
    renderNav();
    renderMap(true);
    return;
  }

  $("result").innerHTML = `<div class="empty-title">Finding route...</div><p class="empty-text">Calculating the best route in Hanoi with Heap-Dijkstra...</p>`;

  if (distanceMetres(state.start.lat, state.start.lon, state.end.lat, state.end.lon) < 5) {
    route = {
      coords: [[state.start.lat, state.start.lon]],
      distance: 0,
      steps: [],
      singlePoint: true,
    };
    devState.lastRouteTelemetry = { fetchMs: 0, vertexCount: 1, stepCount: 0, distance: 0 };
    renderResult();
    renderNav();
    renderRouteTelemetry();
    renderMap(true);
    return;
  }

  try {
    const qs = new URLSearchParams({
      start_lat: String(state.start.lat),
      start_lon: String(state.start.lon),
      end_lat: String(state.end.lat),
      end_lon: String(state.end.lon),
    });
    const res = await fetch(`/api/route?${qs.toString()}`);
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Route API failed (${res.status})`);
    }

    route = {
      coords: data.coords || [[state.start.lat, state.start.lon], [state.end.lat, state.end.lon]],
      distance: Number(data.distance) || 0,
      steps: data.steps || [],
      singlePoint: Boolean(data.singlePoint),
    };
    devState.lastRouteTelemetry = data.telemetry || null;
  } catch (err) {
    route = null;
    devState.lastRouteTelemetry = null;
    if (err && err.message && !err.message.startsWith("Route API failed")) {
      notice(err.message, true);
    }
  }

  renderResult();
  renderNav();
  renderRouteTelemetry();
  renderMap(true);
}

const arrowSvg = '<span class="dir-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20V5M12 5l-6 6M12 5l6 6"/></svg></span>';
const pinSvg = '<span class="dir-icon end"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" fill-rule="evenodd" aria-hidden="true"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5z"/></svg></span>';

// Render the route summary, total distance, and turn-by-turn directions card.
function renderResult() {
  const card = $("result");
  if (!state.start || !state.end) {
    card.innerHTML = `
      <div class="empty-icon"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1B2A4E" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11l18-8-8 18-2-8z"/></svg></div>
      <div class="empty-title">Where to?</div>
      <p class="empty-text">Search for a place in Hanoi or click directly on the map to get directions.</p>`;
    return;
  }
  if (!route) {
    card.innerHTML = `
      <div class="empty-icon"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#B3382C" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/></svg></div>
      <div class="empty-title">No route found</div>
      <p class="empty-text">Could not find a connecting route between ${esc(state.start.name)} and ${esc(state.end.name)} in Hanoi.</p>`;
    return;
  }
  if (route.singlePoint) {
    card.innerHTML = `
      <div class="empty-title">You are already there</div>
      <p class="empty-text">Your starting point and destination are at the same location.</p>`;
    return;
  }

  const rows = (route.steps || []).map((st) => `
    <li class="dir-row">${arrowSvg}
      <div class="dir-main"><span>${describeManoeuvre(st)}</span><span class="dir-sub"><span>${distText(st.distance)}</span></span></div>
    </li>`).join("");

  const total = route.distance >= 1000
    ? `${(route.distance / 1000).toFixed(2)} <span class="res-sub">km</span>`
    : `${Math.round(route.distance)} <span class="res-sub">m</span>`;

  card.innerHTML = `
    <div class="res-top">
      <div><div class="res-label">Shortest Distance</div><div class="res-total">${total}</div></div>
    </div>
    <div class="res-via"><span>${esc(state.start.name)}</span><span class="rv-sep" aria-hidden="true">→</span><span>${esc(state.end.name)}</span></div>
    <ol class="dir-list">${rows}
      <li class="dir-row">${pinSvg}<div class="dir-main"><span>Arrive at <b>${esc(state.end.name)}</b></span></div></li>
    </ol>`;
}

// Render the step-by-step navigation card and bind start, next, and stop controls.
function renderNav() {
  const card = $("nav");
  const steps = route && route.steps ? route.steps : [];
  if (!route || route.singlePoint || steps.length === 0) {
    card.hidden = true;
    card.innerHTML = "";
    return;
  }
  card.hidden = false;

  if (state.nav === null) {
    card.innerHTML = `
      <div class="nav-title">Navigation</div>
      <div class="nav-cell"><div class="res-label">Current location</div>
        <div class="nav-place"><span class="you-dot"></span>${esc(state.start.name)}</div></div>
      <div class="nav-actions"><button type="button" class="btn-primary" id="nav-start">Start navigation</button></div>`;
    $("nav-start").onclick = () => { state.nav = 0; renderNav(); renderMap(false); };
    return;
  }

  const i = state.nav;
  const arrived = i >= steps.length;
  const st = arrived ? null : steps[i];
  const remaining = steps.slice(i).reduce((sum, s) => sum + (Number(s.distance) || 0), 0);

  card.innerHTML = `
    <div class="nav-title">${arrived ? "You have arrived" : "Navigating"}</div>
    <div class="nav-grid">
      <div class="nav-cell"><div class="res-label">Current location</div>
        <div class="nav-place"><span class="you-dot"></span>${esc(i === 0 ? state.start.name : (arrived ? state.end.name : (st.name || "Local Road")))}</div></div>
      <div class="nav-cell"><div class="res-label">${arrived ? "Destination reached" : "Next"}</div>
        <div class="nav-place">${arrived
          ? `<span class="dest-dot"></span>${esc(state.end.name)}`
          : `<span class="next-dot"></span><span>${describeManoeuvre(st)}<span class="nav-sub" style="display:block">${distText(st.distance)}</span></span>`}</div></div>
    </div>
    <div class="nav-remaining">Remaining: <b>${distText(remaining)}</b> · Step <b>${Math.min(i + 1, steps.length)}</b> of <b>${steps.length}</b></div>
    <div class="nav-actions">
      ${arrived
        ? '<button type="button" class="btn-primary" id="nav-next">Finish</button>'
        : '<button type="button" class="btn-primary" id="nav-next">Next step</button><button type="button" class="btn-outline" id="nav-stop">Stop</button>'}
    </div>`;
  $("nav-next").onclick = () => { state.nav = arrived ? null : i + 1; renderNav(); renderMap(false); };
  const stop = $("nav-stop");
  if (stop) stop.onclick = () => { state.nav = null; renderNav(); renderMap(false); };
}

// Redraw the route polyline and endpoint markers on the map, optionally fitting bounds.
function renderMap(fit) {
  if (!map || !routeLayerGroup || !markersLayerGroup) return;
  routeLayerGroup.clearLayers();
  markersLayerGroup.clearLayers();

  const coords = route && Array.isArray(route.coords) ? route.coords : [];
  if (coords.length > 1) {
    L.polyline(coords, { color: "#ffffff", weight: 10, opacity: 0.95 }).addTo(routeLayerGroup);
    L.polyline(coords, { color: YOU, weight: 6, opacity: 1 }).addTo(routeLayerGroup);
  }

  if (state.end) {
    const pinIcon = L.divIcon({
      className: "osm-dest-marker",
      html: `<svg class="osm-pin-dest" width="30" height="40" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5z" fill="${DEST}" stroke="#fff" stroke-width="1.2"/></svg>`,
      iconSize: [30, 40],
      iconAnchor: [15, 40],
    });
    L.marker([state.end.lat, state.end.lon], {
      icon: pinIcon,
      zIndexOffset: 500,
    }).bindTooltip(esc(state.end.name), { direction: "top", offset: [0, -38] }).addTo(markersLayerGroup);
  }

  if (state.start) {
    const startIcon = L.divIcon({
      className: "",
      html: `<div class="osm-dot-you"></div>`,
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
    L.marker([state.start.lat, state.start.lon], { icon: startIcon }).addTo(markersLayerGroup);
  }

  if (fit) {
    if (coords.length > 1) {
      map.fitBounds(L.latLngBounds(coords), { padding: [70, 70], maxZoom: 16 });
    } else if (state.start && state.end) {
      map.fitBounds(L.latLngBounds([[state.start.lat, state.start.lon], [state.end.lat, state.end.lon]]), { padding: [70, 70], maxZoom: 16 });
    } else if (state.start || state.end) {
      const p = state.start || state.end;
      map.setView([p.lat, p.lon], 15);
    }
  }
}

/* ---------- Python Dev Mode & Benchmark Lab ---------- */

const devState = {
  enabled: false,
  activeView: "route",
  selectedPresetId: "city",
  lastBenchmark: null,
  lastRouteTelemetry: null,
};

// Format a duration in milliseconds into µs or ms with appropriate precision.
const fmtMs = (ms) => {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  if (ms < 0.01) return `${(ms * 1000).toFixed(1)} µs`;
  if (ms < 10) return `${ms.toFixed(3)} ms`;
  return `${ms.toFixed(2)} ms`;
};

// Enable or disable developer mode, updating tab visibility, active view, and localStorage.
function setDevMode(enabled) {
  devState.enabled = !!enabled;
  const toggleBtn = $("dev-toggle");
  const tabs = $("dev-tabs");
  if (toggleBtn) toggleBtn.setAttribute("aria-pressed", devState.enabled ? "true" : "false");
  if (tabs) tabs.hidden = !devState.enabled;

  if (!devState.enabled) switchView("route");
  renderRouteTelemetry();
  try {
    localStorage.setItem("hanoi_route_dev_mode_py", devState.enabled ? "1" : "0");
  } catch (_) {}
}

// Switch between the route view and the benchmark view when dev mode is active.
function switchView(viewName) {
  devState.activeView = viewName === "dev" && devState.enabled ? "dev" : "route";
  $("view-route").hidden = devState.activeView !== "route";
  $("view-dev").hidden = devState.activeView !== "dev";

  document.querySelectorAll(".dev-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === devState.activeView);
  });

  if (devState.activeView === "route" && map) {
    setTimeout(() => {
      map.invalidateSize({ animate: false });
      enforceHanoiMapBounds();
    }, 30);
  } else if (devState.activeView === "dev" && !devState.lastBenchmark) {
    executePythonBenchmark();
  }
}

// Render live route telemetry metrics inside the developer panel when enabled.
function renderRouteTelemetry() {
  const box = $("dev-route-telemetry");
  if (!box) return;
  if (!devState.enabled) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const t = devState.lastRouteTelemetry;
  if (!t) {
    box.innerHTML = `
      <div class="dev-telemetry-head">
        <strong style="font-size:14px;color:var(--navy)">Python Dev Telemetry · Live Route</strong>
        <button type="button" class="btn-mini" id="open-bench-from-card">Open Python Benchmarks →</button>
      </div>
      <p class="hint" style="margin:0">Pick a start and destination on the map to inspect route geometry, Python solver latency, and waypoint count, or open <b>Python Benchmarks</b>.</p>`;
  } else {
    box.innerHTML = `
      <div class="dev-telemetry-head">
        <strong style="font-size:14px;color:var(--navy)">Python Dev Telemetry · Live Route</strong>
        <button type="button" class="btn-mini" id="open-bench-from-card">Benchmark Python Solvers →</button>
      </div>
      <div class="dev-telemetry-grid">
        <div class="dev-telemetry-item"><span>Python Solver Time</span><strong>${fmtMs(t.fetchMs)}</strong></div>
        <div class="dev-telemetry-item"><span>Geometry Vertices</span><strong>${t.vertexCount.toLocaleString()} pts</strong></div>
        <div class="dev-telemetry-item"><span>Turn Maneuvers</span><strong>${t.stepCount} steps</strong></div>
        <div class="dev-telemetry-item"><span>Route Distance</span><strong>${distText(t.distance)}</strong></div>
      </div>`;
  }
  $("open-bench-from-card")?.addEventListener("click", () => switchView("dev"));
}

// Request benchmark metrics from /api/benchmark.
async function executePythonBenchmark() {
  const out = $("dev-output");
  out.innerHTML = `<div class="card"><div class="empty-title">Running solver benchmark...</div><p class="empty-text">Executing Heap-Dijkstra, Array-Dijkstra, and Brute Force DFS on V = 12,000 vertices...</p></div>`;
  try {
    const res = await fetch(`/api/benchmark?preset=${encodeURIComponent(devState.selectedPresetId)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    devState.lastBenchmark = await res.json();
    renderBenchmarkOutput();
  } catch (_) {
    out.innerHTML = `<div class="card"><div class="empty-title">Benchmark unavailable</div><p class="empty-text">Could not reach the Python backend at /api/benchmark.</p></div>`;
  }
}

// Render KPI cards, log-scale execution bars, and detailed metrics for the latest benchmark.
function renderBenchmarkOutput() {
  const out = $("dev-output");
  const data = devState.lastBenchmark;
  if (!out || !data) return;

  const completed = data.results.filter((r) => !r.capped);
  const fastest = completed.reduce((a, b) => (b.avgMs < a.avgMs ? b : a), completed[0]);
  const heapRes = data.results.find((r) => r.id === "heap");
  const arrayRes = data.results.find((r) => r.id === "array");
  const speedupArray = heapRes && arrayRes ? (arrayRes.avgMs / Math.max(heapRes.avgMs, 0.0001)).toFixed(1) : "—";

  const logVals = data.results.map((r) => Math.log10(Math.max(r.avgMs, 0.0005) * 2000 + 1));
  const maxLog = Math.max(...logVals, 1);

  const barsHtml = data.results.map((r, idx) => {
    const pct = Math.max(4, Math.round((logVals[idx] / maxLog) * 100));
    const timeLabel = r.capped ? `${fmtMs(r.avgMs)} (Capped)` : fmtMs(r.avgMs);
    return `
      <div class="dev-bar-row">
        <div>
          <div class="dev-bar-name">${esc(r.shortName)}</div>
          <div class="dev-bar-code">${esc(r.complexity)} · ${esc(r.structure)}</div>
        </div>
        <div class="dev-bar-track">
          <div class="dev-bar-fill" style="width:${pct}%;background:${r.color}"></div>
        </div>
        <div class="dev-bar-val" style="color:${r.capped ? "#A50E0E" : "var(--ink)"}">${timeLabel}</div>
      </div>`;
  }).join("");

  const rowsHtml = data.results.map((r) => {
    const statusPill = r.capped
      ? `<span class="dev-pill warn">Capped (${r.settled.toLocaleString()} paths)</span>`
      : r.matchesOptimal
        ? `<span class="dev-pill ok">Optimal Verified</span>`
        : `<span class="dev-pill info">Completed</span>`;

    const distCell = r.capped && r.distance === null
      ? `<span class="dev-mono" style="color:#A50E0E">Unfinished</span>`
      : r.capped
        ? `<span class="dev-mono">${distText(r.distance)} (partial)</span>`
        : `<span class="dev-mono">${distText(r.distance)}</span>`;

    const ratioText = r.id === "heap"
      ? "1.00× (baseline)"
      : r.capped
        ? `>${r.ratioVsHeap.toFixed(0)}× slower (stopped)`
        : `${r.ratioVsHeap.toFixed(2)}×`;

    return `
      <tr>
        <td><strong>${esc(r.name)}</strong><div style="font-size:12px;color:var(--muted);margin-top:2px">${esc(r.description)}</div></td>
        <td class="dev-mono">${esc(r.complexity)}</td>
        <td class="dev-mono"><strong>${fmtMs(r.avgMs)}</strong><div style="font-size:11px;color:var(--muted)">${r.runs} run${r.runs > 1 ? "s" : ""}</div></td>
        <td class="dev-mono">${ratioText}</td>
        <td class="dev-mono">${r.settled.toLocaleString()}</td>
        <td class="dev-mono">${r.relaxations.toLocaleString()}</td>
        <td>${distCell}</td>
        <td>${statusPill}</td>
      </tr>`;
  }).join("");

  out.innerHTML = `
    <div class="dev-kpis">
      <div class="dev-kpi">
        <div class="dev-kpi-label">Python Graph Topology</div>
        <div class="dev-kpi-val">V = ${data.nodeCount.toLocaleString()} · E = ${data.edgeCount.toLocaleString()}</div>
        <div class="dev-kpi-sub">${esc(data.preset.subtitle)}</div>
      </div>
      <div class="dev-kpi">
        <div class="dev-kpi-label">Fastest Python Solver</div>
        <div class="dev-kpi-val" style="color:#0F9D58">${esc(fastest.shortName)}</div>
        <div class="dev-kpi-sub">Avg ${fmtMs(fastest.avgMs)} · ${fastest.settled.toLocaleString()} nodes settled</div>
      </div>
      <div class="dev-kpi">
        <div class="dev-kpi-label">Heap vs Array Speedup</div>
        <div class="dev-kpi-val" style="color:#1A73E8">${speedupArray}× faster</div>
        <div class="dev-kpi-sub">Heap (${fmtMs(heapRes.avgMs)}) vs Array (${fmtMs(arrayRes.avgMs)})</div>
      </div>
      <div class="dev-kpi">
        <div class="dev-kpi-label">Verified Shortest Path</div>
        <div class="dev-kpi-val">${distText(data.optimalDistance)}</div>
        <div class="dev-kpi-sub">${data.optimalHops} intersections along optimal route</div>
      </div>
    </div>

    <div class="card">
      <h2>Python Execution Time Comparison (Log Scale)</h2>
      <p class="hint" style="margin-top:4px">Lower is faster. Brute Force automatically stops at ${data.preset.bruteCap.toLocaleString()} explored paths.</p>
      <div class="dev-bars">${barsHtml}</div>
    </div>

    <div class="card">
      <h2>Detailed Python Algorithm Metrics</h2>
      <div class="dev-table-wrap">
        <table class="dev-table">
          <thead>
            <tr>
              <th>Algorithm</th>
              <th>Time Complexity</th>
              <th>Avg Time (Python)</th>
              <th>vs Heap-Dijkstra</th>
              <th>Nodes / Paths</th>
              <th>Relaxations</th>
              <th>Distance</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `;
}

// Wire up dev-mode toggle, tabs, benchmark button, Alt+D shortcut, and persisted/URL state.
function initDevMode() {
  $("dev-toggle")?.addEventListener("click", () => setDevMode(!devState.enabled));
  document.querySelectorAll(".dev-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  $("dev-run-single")?.addEventListener("click", executePythonBenchmark);

  window.addEventListener("keydown", (e) => {
    if (e.altKey && (e.key === "d" || e.key === "D")) {
      e.preventDefault();
      setDevMode(!devState.enabled);
    }
  });

  const urlParams = new URLSearchParams(window.location.search);
  let initialDev = urlParams.get("dev") === "1";
  try {
    if (!initialDev && localStorage.getItem("hanoi_route_dev_mode_py") === "1") initialDev = true;
  } catch (_) {}

  setDevMode(initialDev);
  if (urlParams.get("dev") === "1") switchView("dev");
}

// Verify whether resolved geolocation coordinates lie inside Hanoi and show a notice if not.
function handleResolvedLocation(lat, lon) {
  if (!isInsideHanoi(lat, lon)) {
    notice("You are not currently in Hanoi.", true);
    return false;
  }
  return true;
}

// Resolve the user's current GPS position, reverse-geocode it, and set it as the starting point.
async function useCurrentLocation() {
  const btn = $("use-current-loc");
  const labelEl = $("use-current-loc-label");
  if (!navigator.geolocation) {
    notice("Your browser does not support GPS location.", true);
    return;
  }

  notice("");
  if (btn) btn.disabled = true;
  if (labelEl) labelEl.textContent = "Locating...";

  try {
    const pos = await new Promise((resolve, reject) => {
      navigator.geolocation.getCurrentPosition(resolve, reject, {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 30000,
      });
    });

    const lat = pos.coords.latitude;
    const lon = pos.coords.longitude;

    if (!handleResolvedLocation(lat, lon)) {
      return;
    }

    let resolvedLabel = `Current location (${lat.toFixed(5)}, ${lon.toFixed(5)})`;
    try {
      let rev = null;
      const res = await fetch(`/api/reverse?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`);
      if (res.ok) {
        const data = await res.json();
        rev = data && data.place;
      }
      if (rev && rev.display) {
        resolvedLabel = rev.display;
      }
    } catch (_) {}

    setFieldText("start", resolvedLabel);
    await choose("start", resolvedLabel, lat, lon);
  } catch (err) {
    if (err && err.code === 1) {
      notice("Unable to access your location. Please grant location permission to the browser.", true);
    } else if (err && err.code === 2) {
      notice("Your device's current location could not be determined.", true);
    } else if (err && err.code === 3) {
      notice("Timed out while getting your current location. Please try again.", true);
    } else {
      notice("Unable to get your current location.", true);
    }
  } finally {
    if (btn) btn.disabled = false;
    if (labelEl) labelEl.textContent = "Use current location";
  }
}

// Initialize UI controls, map, dev mode, and popular Hanoi places on page load.
async function init() {
  initSearch("start");
  initSearch("end");
  $("swap").addEventListener("click", swapEndpoints);
  $("use-current-loc")?.addEventListener("click", useCurrentLocation);
  $("reset-hanoi")?.addEventListener("click", () => {
    if (map) {
      enforceHanoiMapBounds();
      map.setView(DEFAULT_CENTER, Math.max(12, map.getMinZoom()));
    }
  });
  initMap();
  renderResult();
  renderNav();
  initDevMode();

  try {
    const res = await fetch("/api/popular");
    if (res.ok) {
      const data = await res.json();
      if (data && Array.isArray(data.places) && data.places.length > 0) {
        popularPlaces = data.places;
      }
    }
  } catch (_) {}
}

init();
