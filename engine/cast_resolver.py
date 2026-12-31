"""v4.0 Two-Folder Asset & Cast Resolver: video-specific assets/ -> flat common-assets/ -> Poly Haven -> Kaggle -> builders."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from engine.asset_indexer import FLAT_3D_CATEGORIES, load_or_build_catalog, search_catalog
from engine.polyhaven_fetcher import fetch_cc0_model, fetch_hdri, fetch_pbr_texture
from engine.script_gen import load_beats
from engine.utils import ASSETS_DIR, COMMON_ASSETS_DIR, REPO_ROOT, ensure_episode_workspace


def scan_common_assets_summary() -> dict[str, int]:
    """Directly scan the 7 flat common-assets/ folders and report asset counts."""
    summary: dict[str, int] = {}
    for cat in FLAT_3D_CATEGORIES:
        folder = COMMON_ASSETS_DIR / cat
        if folder.is_dir():
            files = [
                f
                for f in folder.rglob("*")
                if f.is_file() and f.suffix.lower() in (".glb", ".gltf", ".fbx", ".obj")
            ]
            summary[cat] = len(files)
        else:
            summary[cat] = 0
    return summary


_ANIMATION_SYNONYMS: dict[str, tuple[str, ...]] = {
    "idle": ("general", "idle", "stand", "breath"),
    "walk": ("movement_basic", "walk", "movement", "locomotion"),
    "run": ("movement_advanced", "run", "sprint"),
    "sit": ("general", "sit", "idle"),
    "talk": ("general", "talk", "gesture", "idle"),
    "gesture": ("general", "gesture", "interact"),
    "combat": ("combat_melee", "melee", "slash", "sword", "attack"),
    "ranged": ("combat_ranged", "bow", "shoot", "general"),
    "march": ("movement_basic", "walk", "march"),
    "ride": ("general", "ride", "sit"),
}


def _match_in_folder(folder: Path, query: str) -> Path | None:
    if not folder.exists():
        return None
    q_tokens = [t for t in re.split(r"[^a-z0-9]+", query.lower()) if len(t) >= 2]
    expanded = set(q_tokens)
    for t in q_tokens:
        if t.endswith("s") and len(t) > 3:
            expanded.add(t[:-1])

    best_score = 0
    best_path: Path | None = None
    for ext in ("*.glb", "*.gltf", "*.fbx"):
        for cand in sorted(folder.glob(ext)):
            stem_l = cand.stem.lower()
            stem_tokens = set(re.split(r"[^a-z0-9]+", stem_l))
            score = len(expanded & stem_tokens) * 3
            for t in expanded:
                if t in stem_l:
                    score += 2
            if score > best_score:
                best_score = score
                best_path = cand
    return best_path


def resolve_asset_path(
    category: str,
    query: str,
    episode_dir: Path | None = None,
    catalog: dict[str, Any] | None = None,
) -> tuple[Path | None, str]:
    """Strict v4.0 lookup order:
    1) Video-specific assets/<category>/, flat assets/, or workspace/<id>/assets/
    2) Reusable flat common-assets/<category>/ (via asset_catalog.json + direct folder scan)
    Returns (Path | None, source_label).
    """
    video_dirs: list[Path] = [ASSETS_DIR / category, ASSETS_DIR]
    if episode_dir is not None:
        video_dirs.append(episode_dir / "assets")
    for folder in video_dirs:
        hit = _match_in_folder(folder, query)
        if hit is not None:
            return hit, "assets_override"

    effective_query = query
    if category == "animations":
        syns = _ANIMATION_SYNONYMS.get(query.lower().strip())
        if syns:
            effective_query = f"{query} {' '.join(syns)}"

    cat_hit = search_catalog(category, effective_query, catalog=catalog)
    if cat_hit:
        cand = REPO_ROOT / cat_hit["relative_path"]
        if cand.is_file():
            return cand, "common_assets"

    direct_hit = _match_in_folder(COMMON_ASSETS_DIR / category, effective_query)
    if direct_hit is not None:
        return direct_hit, "common_assets"

    return None, "procedural_builder"


def resolve_episode_cast(
    episode_id: str,
    download_polyhaven: bool = True,
) -> dict[str, Any]:
    """Resolve HDRIs, PBR textures, humans, animations, animals, foliage, weapons/props, and hero landmarks."""
    ep_dir = ensure_episode_workspace(episode_id)
    beats = load_beats(episode_id)
    catalog = load_or_build_catalog()

    resolved: dict[str, Any] = {
        "episode_id": episode_id,
        "common_assets_counts": scan_common_assets_summary(),
        "hdris": {},
        "textures": {},
        "humans": {},
        "animations": {},
        "animals": {},
        "foliage": {},
        "weapons_props": {},
        "hero_props": {},
    }

    hdri_presets: set[str] = set()
    need_trees = False

    for b in beats:
        sc = b.scene_cast
        if sc is None:
            hdri_presets.add("golden_hour")
            continue
        hdri_presets.add(sc.hdri_preset)

        for h in sc.humans:
            if h.role not in resolved["humans"]:
                path, src = resolve_asset_path("characters", h.role, ep_dir, catalog=catalog)
                resolved["humans"][h.role] = {
                    "source": src,
                    "path": str(path) if path else None,
                    "pose": h.pose,
                    "count": h.count,
                }
            if h.pose and h.pose not in resolved["animations"]:
                apath, asrc = resolve_asset_path("animations", h.pose, ep_dir, catalog=catalog)
                resolved["animations"][h.pose] = {
                    "source": asrc,
                    "path": str(apath) if apath else None,
                }

        for a in sc.animals:
            if a not in resolved["animals"]:
                path, src = resolve_asset_path("animals", a, ep_dir, catalog=catalog)
                resolved["animals"][a] = {
                    "source": src,
                    "path": str(path) if path else None,
                }

        for f in sc.foliage:
            need_trees = True
            if f not in resolved["foliage"]:
                path, src = resolve_asset_path("foliage", f, ep_dir, catalog=catalog)
                resolved["foliage"][f] = {
                    "source": src,
                    "path": str(path) if path else None,
                }

        if b.prop_name and b.prop_name not in resolved["hero_props"]:
            path, src = resolve_asset_path("hero_props", b.prop_name, ep_dir, catalog=catalog)
            if path is None:
                path, src = resolve_asset_path("structures", b.prop_name, ep_dir, catalog=catalog)
            if path is None:
                path, src = resolve_asset_path("weapons_props", b.prop_name, ep_dir, catalog=catalog)
            resolved["hero_props"][b.prop_name] = {
                "source": src,
                "path": str(path) if path else None,
                "kaggle_configured": bool(
                    os.getenv("KAGGLE_3D_URL") or os.getenv("KAGGLE_3D_API_URL")
                ),
            }

    if download_polyhaven:
        for preset in sorted(hdri_presets):
            try:
                hdr_path = fetch_hdri(preset)
                resolved["hdris"][preset] = str(hdr_path)
            except Exception as exc:
                print(f"[cast_resolver] HDRI fetch note ({preset}): {exc}")

        try:
            resolved["textures"]["sandstone"] = fetch_pbr_texture("sandstone")
        except Exception as exc:
            print(f"[cast_resolver] PBR texture fetch note: {exc}")

        if need_trees and not any(v.get("path") for v in resolved["foliage"].values()):
            try:
                tree_path = fetch_cc0_model("tree")
                resolved["foliage"]["polyhaven_tree"] = {
                    "source": "common_assets_polyhaven",
                    "path": str(tree_path),
                }
            except Exception as exc:
                print(f"[cast_resolver] CC0 tree fetch note: {exc}")

    out_path = ep_dir / "cast_manifest.json"
    out_path.write_text(json.dumps(resolved, indent=2), encoding="utf-8")
    print(f"[cast_resolver] Saved cast manifest -> {out_path}")
    return resolved
