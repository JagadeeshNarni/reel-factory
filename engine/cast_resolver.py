"""Scene cast resolver mapping humans, animals, foliage, HDRIs, and landmarks to real assets or articulated builders."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from engine.polyhaven_fetcher import fetch_cc0_model, fetch_hdri, fetch_pbr_texture
from engine.script_gen import load_beats
from engine.utils import ASSETS_DIR, ensure_episode_workspace


def _find_asset_glb(category: str, name: str, ep_dir: Path) -> Path | None:
    search_dirs = [
        ep_dir / "assets",
        ASSETS_DIR / "3d" / category,
        ASSETS_DIR / "env" / "models" / name,
    ]
    for folder in search_dirs:
        if not folder.exists():
            continue
        for ext in (".glb", ".gltf", ".fbx"):
            cand = folder / f"{name}{ext}"
            if cand.is_file():
                return cand
        # Also match any gltf/glb inside named folder
        if folder.name == name:
            for ext in ("*.glb", "*.gltf"):
                matches = list(folder.glob(ext))
                if matches:
                    return matches[0]
    return None


def resolve_episode_cast(
    episode_id: str,
    download_polyhaven: bool = True,
) -> dict[str, Any]:
    """Resolve HDRIs, PBR textures, humans, animals, foliage, and hero props across all beats."""
    ep_dir = ensure_episode_workspace(episode_id)
    beats = load_beats(episode_id)

    resolved: dict[str, Any] = {
        "episode_id": episode_id,
        "hdris": {},
        "textures": {},
        "humans": {},
        "animals": {},
        "foliage": {},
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
                glb = _find_asset_glb("characters", h.role, ep_dir)
                resolved["humans"][h.role] = {
                    "source": "glb" if glb else "articulated_builder",
                    "path": str(glb) if glb else None,
                    "pose": h.pose,
                    "count": h.count,
                }

        for a in sc.animals:
            if a not in resolved["animals"]:
                glb = _find_asset_glb("animals", a, ep_dir)
                resolved["animals"][a] = {
                    "source": "glb" if glb else "articulated_builder",
                    "path": str(glb) if glb else None,
                }

        for f in sc.foliage:
            need_trees = True
            if f not in resolved["foliage"]:
                glb = _find_asset_glb("foliage", f, ep_dir)
                resolved["foliage"][f] = {
                    "source": "glb" if glb else "articulated_builder",
                    "path": str(glb) if glb else None,
                }

        if b.prop_name and b.prop_name not in resolved["hero_props"]:
            glb = _find_asset_glb("hero_props", b.prop_name, ep_dir)
            resolved["hero_props"][b.prop_name] = {
                "source": "glb" if glb else "upgraded_architecture_builder",
                "path": str(glb) if glb else None,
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

        if need_trees:
            try:
                tree_path = fetch_cc0_model("tree")
                resolved["foliage"].setdefault("polyhaven_tree", {})
                resolved["foliage"]["polyhaven_tree"] = {
                    "source": "polyhaven_cc0",
                    "path": str(tree_path),
                }
            except Exception as exc:
                print(f"[cast_resolver] CC0 tree fetch note: {exc}")

    out_path = ep_dir / "cast_manifest.json"
    out_path.write_text(json.dumps(resolved, indent=2), encoding="utf-8")
    print(f"[cast_resolver] Saved cast manifest -> {out_path}")
    return resolved
