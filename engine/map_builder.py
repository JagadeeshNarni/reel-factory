"""Real-world Map Engine: Mode A (OSM Overpass 3D City Layout) & Mode B (Animated Route Basemap)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw

from engine.schema import MapSpec, RouteWaypoint
from engine.utils import ensure_episode_workspace, load_yaml

USER_AGENT = "reel-factory/4.0 (https://github.com/JagadeeshNarni/ai-agent; educational video pipeline)"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def geocode_place(place_name: str) -> tuple[float, float]:
    """Resolve any real-world place_name to (lat, lon) via OpenStreetMap Nominatim."""
    resp = requests.get(
        NOMINATIM_URL,
        params={"q": place_name, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if data:
        return float(data[0]["lat"]), float(data[0]["lon"])
    raise ValueError(f"Could not geocode place {place_name!r}. Pass explicit --lat and --lon.")


def _latlon_to_local_m(lat: float, lon: float, center_lat: float, center_lon: float) -> tuple[float, float]:
    """Project EPSG:3857 offsets into local ground meters at the center latitude."""
    x, y = latlon_to_mercator(lat, lon)
    cx, cy = latlon_to_mercator(center_lat, center_lon)
    scale = math.cos(math.radians(center_lat))
    return (x - cx) * scale, (y - cy) * scale


def _tile_mercator_bounds(x0: int, y0: int, cols: int, rows: int, zoom: int) -> dict[str, float]:
    """Return bounds of the actual stitched tile grid, in EPSG:3857 meters."""
    n = 2 ** zoom
    if cols <= 0 or rows <= 0 or x0 < 0 or y0 < 0 or x0 + cols > n or y0 + rows > n:
        raise ValueError("Satellite tile grid crosses the Web Mercator world boundary")
    world = 2 * math.pi * EARTH_RADIUS_M
    return {
        "min_x": (x0 / n - .5) * world,
        "max_x": ((x0 + cols) / n - .5) * world,
        "min_y": (.5 - (y0 + rows) / n) * world,
        "max_y": (.5 - y0 / n) * world,
    }


def _normalized_mercator_point(lat: float, lon: float, bounds: dict[str, float]) -> tuple[float, float]:
    x, y = latlon_to_mercator(lat, lon)
    return ((x - bounds["min_x"]) / (bounds["max_x"] - bounds["min_x"]),
            (y - bounds["min_y"]) / (bounds["max_y"] - bounds["min_y"]))


def fetch_osm_layout(
    episode_id: str,
    place_name: str,
    lat: float | None = None,
    lon: float | None = None,
    radius_m: int = 500,
) -> Path:
    """Mode A: Fetch real OSM buildings, roads, and water bodies into workspace/<id>/maps/osm_layout.json."""
    ep_dir = ensure_episode_workspace(episode_id)
    maps_dir = ep_dir / "maps"
    maps_dir.mkdir(exist_ok=True)

    if lat is None or lon is None:
        lat, lon = geocode_place(place_name)

    query = f"""
    [out:json][timeout:30];
    (
      way["building"](around:{radius_m},{lat},{lon});
      way["highway"~"primary|secondary|tertiary|residential|pedestrian|living_street|unclassified"](around:{radius_m},{lat},{lon});
      way["natural"="water"](around:{radius_m},{lat},{lon});
      way["waterway"](around:{radius_m},{lat},{lon});
      way["leisure"="park"](around:{radius_m},{lat},{lon});
    );
    out body;
    >;
    out skel qt;
    """

    raw_data: dict[str, Any] | None = None
    last_err: Exception | None = None
    for mirror in OVERPASS_MIRRORS:
        try:
            resp = requests.post(
                mirror,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=35,
            )
            resp.raise_for_status()
            raw_data = resp.json()
            break
        except Exception as exc:
            last_err = exc
            print(f"[map_builder] Overpass mirror {mirror} failed: {exc}")

    if raw_data is None:
        raise RuntimeError(f"All Overpass mirrors failed: {last_err}")

    fetch_ground_ortho(episode_id, place_name, lat=lat, lon=lon, radius_m=radius_m)
    ortho_meta = json.loads((maps_dir / "ground_ortho_meta.json").read_text(encoding="utf-8"))
    bounds = ortho_meta["mercator_bounds"]
    nodes: dict[int, tuple[float, float]] = {}
    node_uvs: dict[int, tuple[float, float]] = {}
    for el in raw_data.get("elements", []):
        if el.get("type") == "node":
            nodes[int(el["id"])] = _latlon_to_local_m(
                float(el["lat"]), float(el["lon"]), lat, lon
            )
            node_uvs[int(el["id"])] = _normalized_mercator_point(
                float(el["lat"]), float(el["lon"]), bounds
            )

    buildings: list[dict[str, Any]] = []
    roads: list[dict[str, Any]] = []
    water_bodies: list[dict[str, Any]] = []
    parks: list[dict[str, Any]] = []

    for el in raw_data.get("elements", []):
        if el.get("type") != "way":
            continue
        tags = el.get("tags") or {}
        pts = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
        uvs = [node_uvs[nid] for nid in el.get("nodes", []) if nid in node_uvs]
        if len(pts) < 2:
            continue

        if "building" in tags and len(pts) >= 3:
            levels_raw = tags.get("building:levels", "2")
            try:
                levels = max(1, min(8, int(float(str(levels_raw).split(";")[0]))))
            except Exception:
                levels = 2
            buildings.append(
                {
                    "id": el["id"],
                    "kind": tags.get("building", "yes"),
                    "name": tags.get("name", ""),
                    "levels": levels,
                    "points": pts,
                    "normalized_points": uvs,
                }
            )
        elif "highway" in tags:
            roads.append(
                {
                    "id": el["id"],
                    "kind": tags.get("highway", "residential"),
                    "name": tags.get("name", ""),
                    "points": pts,
                    "normalized_points": uvs,
                }
            )
        elif tags.get("natural") == "water" or "waterway" in tags:
            water_bodies.append(
                {
                    "id": el["id"],
                    "name": tags.get("name", ""),
                    "points": pts,
                    "normalized_points": uvs,
                }
            )
        elif tags.get("leisure") == "park":
            parks.append({"id": el["id"], "points": pts, "normalized_points": uvs})

    layout = {
        "place_name": place_name,
        "center": {"lat": lat, "lon": lon},
        "radius_m": radius_m,
        "mercator_bounds": bounds,
        "stats": {
            "buildings": len(buildings),
            "roads": len(roads),
            "water_bodies": len(water_bodies),
            "parks": len(parks),
        },
        "buildings": buildings[:350],
        "roads": roads[:220],
        "water_bodies": water_bodies[:30],
        "parks": parks[:20],
    }

    out_path = maps_dir / "osm_layout.json"
    out_path.write_text(json.dumps(layout, indent=2), encoding="utf-8")
    print(
        f"[map_builder] Saved OSM 3D layout -> {out_path} "
        f"(buildings={len(buildings)}, roads={len(roads)}, water={len(water_bodies)})"
    )
    return out_path


def fetch_ground_ortho(
    episode_id: str,
    place_name: str,
    lat: float | None = None,
    lon: float | None = None,
    radius_m: int = 400,
    zoom: int = 17,
) -> Path:
    """Fetch top-down Esri World Imagery satellite tiles into workspace/<id>/maps/ground_ortho.png
    with exact metric geo bounds (ground_ortho_meta.json) for 1:1 Blender terrain draping.
    """
    from io import BytesIO

    ep_dir = ensure_episode_workspace(episode_id)
    maps_dir = ep_dir / "maps"
    maps_dir.mkdir(exist_ok=True)

    if lat is None or lon is None:
        lat, lon = geocode_place(place_name)

    cx, cy = _latlon_to_tile_xy(lat, lon, zoom)
    grid_tiles = int(load_yaml("visual_guardrails.yaml")["map"]["satellite_grid_tiles"])
    if grid_tiles <= 0 or grid_tiles % 2:
        raise ValueError("map.satellite_grid_tiles must be a positive even number")
    half_tiles = grid_tiles // 2
    x0 = int(math.floor(cx)) - half_tiles
    y0 = int(math.floor(cy)) - half_tiles
    x1 = x0 + half_tiles * 2 - 1
    y1 = y0 + half_tiles * 2 - 1
    cols = x1 - x0 + 1
    rows = y1 - y0 + 1
    bounds = _tile_mercator_bounds(x0, y0, cols, rows, zoom)

    canvas = Image.new("RGB", (cols * 256, rows * 256), (92, 84, 72))
    headers = {"User-Agent": USER_AGENT}
    fetched = 0

    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            with Image.open(BytesIO(resp.content)) as source:
                tile = source.convert("RGB")
            if tile.size != (256, 256):
                raise ValueError(f"Unexpected satellite tile dimensions {tile.size} for {zoom}/{ty}/{tx}")
            canvas.paste(tile, ((tx - x0) * 256, (ty - y0) * 256))
            fetched += 1

    out_png = maps_dir / "ground_ortho.png"
    canvas.save(out_png)

    scale = math.cos(math.radians(lat))
    center_x, center_y = latlon_to_mercator(lat, lon)
    width_m = (bounds["max_x"] - bounds["min_x"]) * scale
    height_m = (bounds["max_y"] - bounds["min_y"]) * scale
    offset_x_m = ((bounds["min_x"] + bounds["max_x"]) / 2 - center_x) * scale
    offset_y_m = ((bounds["min_y"] + bounds["max_y"]) / 2 - center_y) * scale

    meta = {
        "place_name": place_name,
        "center": {"lat": lat, "lon": lon},
        "zoom": zoom,
        "tiles_fetched": fetched,
        "image_size_px": [canvas.width, canvas.height],
        "mercator_bounds": bounds,
        "width_m": width_m,
        "height_m": height_m,
        "offset_x_m": offset_x_m,
        "offset_y_m": offset_y_m,
    }
    (maps_dir / "ground_ortho_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"[map_builder] Saved top-down ortho imagery ({canvas.width}x{canvas.height}, {width_m:.0f}m x {height_m:.0f}m) -> {out_png}")
    return out_png


EARTH_RADIUS_M = 6_378_137.0


def latlon_to_mercator(lat: float, lon: float) -> tuple[float, float]:
    """Unified EPSG:3857 Web Mercator projection (meters)."""
    clamped_lat = max(-85.0511, min(85.0511, lat))
    x = math.radians(lon) * EARTH_RADIUS_M
    y = math.log(math.tan(math.pi * 0.25 + math.radians(clamped_lat) * 0.5)) * EARTH_RADIUS_M
    return x, y


def mercator_to_pixel(
    mx: float,
    my: float,
    min_x: float,
    max_x: float,
    min_y: float,
    max_y: float,
    img_w: int,
    img_h: int,
) -> tuple[float, float]:
    """Project EPSG:3857 meters to exact stitched pixel (x_px, y_px) against recorded tile bounds."""
    px = ((mx - min_x) / max(1e-6, max_x - min_x)) * img_w
    py = ((max_y - my) / max(1e-6, max_y - min_y)) * img_h
    return round(px, 2), round(py, 2)


def _latlon_to_tile_xy(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    lat_rad = math.radians(max(-85.0, min(85.0, lat)))
    n = 2.0 ** zoom
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def _download_basemap_tiles(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    out_img: Path,
    zoom: int = 5,
) -> tuple[int, int, float, float, float, float]:
    """Download Carto Voyager / Positron tiles covering bbox and stitch into out_img.
    Returns (img_w, img_h, x0_tile, y0_tile, x1_tile, y1_tile).
    """
    tx_min_f, ty_min_f = _latlon_to_tile_xy(max_lat, min_lon, zoom)
    tx_max_f, ty_max_f = _latlon_to_tile_xy(min_lat, max_lon, zoom)
    x0 = max(0, int(math.floor(tx_min_f)) - 1)
    y0 = max(0, int(math.floor(ty_min_f)) - 1)
    x1 = min((1 << zoom) - 1, int(math.floor(tx_max_f)) + 1)
    y1 = min((1 << zoom) - 1, int(math.floor(ty_max_f)) + 1)

    cols = max(1, min(6, x1 - x0 + 1))
    rows = max(1, min(6, y1 - y0 + 1))
    x1 = x0 + cols - 1
    y1 = y0 + rows - 1

    canvas = Image.new("RGB", (cols * 256, rows * 256), (236, 224, 200))
    headers = {"User-Agent": USER_AGENT}
    fetched_any = False

    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            tile_urls = [
                f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Physical_Map/MapServer/tile/{zoom}/{ty}/{tx}",
                f"https://tile.openstreetmap.org/{zoom}/{tx}/{ty}.png",
            ]
            for url in tile_urls:
                try:
                    resp = requests.get(url, headers=headers, timeout=15)
                    if resp.status_code == 200 and len(resp.content) > 1500:
                        from io import BytesIO

                        tile = Image.open(BytesIO(resp.content)).convert("RGB")
                        canvas.paste(tile, ((tx - x0) * 256, (ty - y0) * 256))
                        fetched_any = True
                        break
                except Exception:
                    continue

    if not fetched_any:
        # Clean stylized parchment relief grid fallback if offline
        draw = ImageDraw.Draw(canvas)
        w, h = canvas.size
        for gx in range(0, w, 64):
            draw.line([(gx, 0), (gx, h)], fill=(214, 198, 170), width=1)
        for gy in range(0, h, 64):
            draw.line([(0, gy), (w, gy)], fill=(214, 198, 170), width=1)

    canvas.save(out_img)
    return canvas.width, canvas.height, float(x0), float(y0), float(x1 + 1), float(y1 + 1)


def build_route_map(
    episode_id: str,
    waypoint_names: list[str],
    route_title: str = "Historic Journey",
    zoom: int = 5,
) -> MapSpec:
    """Mode B: Geocode waypoints, download Carto basemap tiles, and export pixel-projected route manifest."""
    if len(waypoint_names) < 2:
        raise ValueError("build_route_map requires at least 2 waypoints.")

    ep_dir = ensure_episode_workspace(episode_id)
    maps_dir = ep_dir / "maps"
    maps_dir.mkdir(exist_ok=True)

    coords: list[tuple[str, float, float]] = []
    for name in waypoint_names:
        lat, lon = geocode_place(name)
        coords.append((name, lat, lon))

    lats = [c[1] for c in coords]
    lons = [c[2] for c in coords]
    basemap_path = maps_dir / "route_basemap.png"

    img_w, img_h, x0, y0, x1, y1 = _download_basemap_tiles(
        min(lats), max(lats), min(lons), max(lons), basemap_path, zoom=zoom
    )

    # Exact EPSG:3857 Mercator bounds matching the stitched tile grid (0..img_w, 0..img_h)
    world_span = 2.0 * math.pi * EARTH_RADIUS_M
    n = 2.0 ** zoom
    merc_min_x = (x0 / n) * world_span - world_span * 0.5
    merc_max_x = (x1 / n) * world_span - world_span * 0.5
    merc_max_y = world_span * 0.5 - (y0 / n) * world_span
    merc_min_y = world_span * 0.5 - (y1 / n) * world_span

    waypoints: list[RouteWaypoint] = []
    for idx, (name, lat, lon) in enumerate(coords):
        mx, my = latlon_to_mercator(lat, lon)
        px, py = mercator_to_pixel(mx, my, merc_min_x, merc_max_x, merc_min_y, merc_max_y, img_w, img_h)
        # Store normalized 0..1000 matching image pixel space 1:1 (exact aspect recorded in map_manifest.json)
        nx = (px / max(1, img_w)) * 1000.0
        ny = (py / max(1, img_h)) * 1000.0
        waypoints.append(
            RouteWaypoint(
                name=name,
                lat=round(lat, 5),
                lon=round(lon, 5),
                x=round(nx, 2),
                y=round(ny, 2),
                era_label=f"STOP {idx + 1}",
            )
        )

    map_manifest = {
        "mode": "route_2d",
        "crs": "EPSG:3857",
        "zoom": zoom,
        "image_width_px": img_w,
        "image_height_px": img_h,
        "mercator_bounds": {
            "min_x": round(merc_min_x, 2),
            "max_x": round(merc_max_x, 2),
            "min_y": round(merc_min_y, 2),
            "max_y": round(merc_max_y, 2),
        },
        "basemap_image": "maps/route_basemap.png",
        "route_title": route_title,
        "waypoints": [wp.model_dump() for wp in waypoints],
    }
    (maps_dir / "map_manifest.json").write_text(json.dumps(map_manifest, indent=2), encoding="utf-8")

    spec = MapSpec(
        mode="route_2d",
        place_name=waypoint_names[0],
        lat=coords[0][1],
        lon=coords[0][2],
        basemap_image="maps/route_basemap.png",
        route_title=route_title,
        waypoints=waypoints,
    )
    out_json = maps_dir / "route_manifest.json"
    out_json.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    print(f"[map_builder] Saved route map ({len(waypoints)} waypoints, {img_w}x{img_h}) -> {out_json}")
    return spec
