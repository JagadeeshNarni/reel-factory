"""Poly Haven CC0 asset fetcher (zero API key required) -> gitignored assets/env/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

from engine.utils import COMMON_ASSETS_DIR

API_BASE = "https://api.polyhaven.com"
USER_AGENT = "reel-factory/4.0 (https://github.com/JagadeeshNarni/ai-agent)"

ENV_DIR = COMMON_ASSETS_DIR / "env"
HDRI_DIR = ENV_DIR / "hdri"
TEX_DIR = ENV_DIR / "textures"
MODEL_DIR = COMMON_ASSETS_DIR / "foliage"

HDRI_PRESET_SLUGS: dict[str, list[str]] = {
    "golden_hour": ["kloofendal_48d_partly_cloudy_puresky", "kiara_1_dawn", "golden_bay"],
    "clear_daylight": ["kloppenheim_06_puresky", "kloofendal_48d_partly_cloudy_puresky", "symmetrical_garden_02"],
    "mountain_dusk": ["kiara_1_dawn", "evening_road_01_puresky", "mud_road_puresky"],
    "night_stars": ["kloppenheim_02", "moonlit_golf", "rogland_clear_night"],
}

TEXTURE_PRESET_KEYWORDS: dict[str, list[str]] = {
    "sandstone": ["sandstone_blocks_05", "stone_wall", "sandstone"],
    "carved_stone": ["castle_wall_slates", "stone_brick_wall_001", "stone"],
    "granite_floor": ["cobblestone_floor_04", "granite", "paving"],
    "grass_soil": ["aerial_grass_rock", "grass", "soil"],
    "wood": ["dark_wooden_planks", "wood_planks", "wood"],
    "painted_plaster": ["painted_plaster_wall", "plaster", "stucco"],
}

MODEL_PRESET_KEYWORDS: dict[str, list[str]] = {
    "tree": ["tree", "palm", "jacaranda", "shrub", "bush", "plant"],
    "rock": ["rock", "boulder", "stone"],
    "lantern": ["lantern", "lamp", "candle"],
    "potted_plant": ["potted_plant", "plant", "fern"],
}


def _get_json(url: str) -> dict[str, Any]:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=25)
    resp.raise_for_status()
    return resp.json()


def _download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 1024:
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, headers={"User-Agent": USER_AGENT}, stream=True, timeout=90) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=131072):
                if chunk:
                    fh.write(chunk)
    tmp.replace(dest)
    return dest


def _find_asset_slug(asset_type: str, candidates: list[str]) -> str:
    catalog = _get_json(f"{API_BASE}/assets?t={asset_type}")
    for c in candidates:
        if c in catalog:
            return c
    # Keyword match against slug, name, or tags
    for kw in candidates:
        kw_l = kw.lower()
        for slug, meta in catalog.items():
            tags = [str(t).lower() for t in (meta.get("tags") or [])]
            if kw_l in slug.lower() or kw_l in str(meta.get("name", "")).lower() or kw_l in tags:
                return slug
    # Fallback to first available asset
    return next(iter(catalog.keys()))


def fetch_hdri(preset: str = "golden_hour", resolution: str = "2k") -> Path:
    """Download & cache a CC0 HDRI sky into assets/env/hdri/<preset>.hdr."""
    HDRI_DIR.mkdir(parents=True, exist_ok=True)
    cached = HDRI_DIR / f"{preset}.hdr"
    if cached.is_file() and cached.stat().st_size > 10_000:
        return cached

    candidates = HDRI_PRESET_SLUGS.get(preset, HDRI_PRESET_SLUGS["golden_hour"])
    slug = _find_asset_slug("hdris", candidates)
    files = _get_json(f"{API_BASE}/files/{slug}")
    hdri_section = files.get("hdri", {})
    res_block = hdri_section.get(resolution) or hdri_section.get("1k") or next(iter(hdri_section.values()))
    fmt_block = res_block.get("hdr") or res_block.get("exr") or next(iter(res_block.values()))
    url = fmt_block["url"]
    ext = ".exr" if url.lower().endswith(".exr") else ".hdr"
    dest = HDRI_DIR / f"{preset}{ext}"
    _download(url, dest)
    print(f"[polyhaven] Cached CC0 HDRI '{slug}' -> {dest}")
    return dest


def fetch_pbr_texture(name: str = "sandstone", resolution: str = "1k") -> dict[str, str]:
    """Download & cache CC0 PBR diffuse/roughness/normal maps into assets/env/textures/<name>/."""
    out_dir = TEX_DIR / name
    meta_path = out_dir / "texture_manifest.json"
    if meta_path.is_file():
        return json.loads(meta_path.read_text(encoding="utf-8"))

    candidates = TEXTURE_PRESET_KEYWORDS.get(name, [name, "stone"])
    slug = _find_asset_slug("textures", candidates)
    files = _get_json(f"{API_BASE}/files/{slug}")

    result: dict[str, str] = {"slug": slug}
    for map_key in ("Diffuse", "Rough", "nor_gl"):
        section = files.get(map_key)
        if not isinstance(section, dict):
            continue
        res_block = section.get(resolution) or section.get("1k") or next(iter(section.values()), None)
        if not isinstance(res_block, dict):
            continue
        fmt_block = res_block.get("jpg") or res_block.get("png") or next(iter(res_block.values()), None)
        if isinstance(fmt_block, dict) and "url" in fmt_block:
            url = fmt_block["url"]
            ext = Path(url.split("?")[0]).suffix or ".jpg"
            dest = out_dir / f"{map_key.lower()}{ext}"
            _download(url, dest)
            result[map_key.lower()] = str(dest)

    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"[polyhaven] Cached CC0 PBR texture '{slug}' -> {out_dir}")
    return result


def fetch_cc0_model(kind: str = "tree", resolution: str = "1k") -> Path:
    """Download & cache a CC0 3D environment model (.gltf + sibling buffers/textures) into assets/env/models/<kind>/."""
    out_dir = MODEL_DIR / kind
    existing = list(out_dir.glob("*.glb")) + list(out_dir.glob("*.gltf")) if out_dir.exists() else []
    if existing:
        return existing[0]

    candidates = MODEL_PRESET_KEYWORDS.get(kind, [kind])
    slug = _find_asset_slug("models", candidates)
    files = _get_json(f"{API_BASE}/files/{slug}")

    gltf_sec = files.get("gltf", {})
    res_block = gltf_sec.get(resolution) or gltf_sec.get("1k") or next(iter(gltf_sec.values()))
    gltf_info = res_block.get("gltf") or next(iter(res_block.values()))
    main_url = gltf_info["url"]
    main_name = Path(main_url.split("?")[0]).name
    main_dest = out_dir / main_name
    _download(main_url, main_dest)

    # Download included .bin buffers & textures so Blender imports the GLTF with full materials
    for rel_path, inc_meta in (gltf_info.get("include") or {}).items():
        if isinstance(inc_meta, dict) and "url" in inc_meta:
            inc_dest = out_dir / rel_path
            _download(inc_meta["url"], inc_dest)

    print(f"[polyhaven] Cached CC0 3D model '{slug}' -> {main_dest}")
    return main_dest
