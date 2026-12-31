"""100% Topic-Agnostic Story Props & Handheld Items (assets/ -> common-assets/ -> parametric)."""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy, scale_rules


def _try_import_prop_glb(
    prop_key: str,
    repo_root: Path,
    episode_dir: Path | None,
    target_height_m: float,
    location: tuple[float, float, float],
    rotation_z_deg: float = 0.0,
) -> bpy.types.Object | None:
    search_dirs: list[Path] = []
    if episode_dir is not None:
        search_dirs.append(episode_dir / "assets")
    search_dirs.extend(
        [
            repo_root / "assets" / "weapons_props",
            repo_root / "assets",
            repo_root / "common-assets" / "weapons_props",
            repo_root / "common-assets" / "hero_props",
        ]
    )
    tokens = [t for t in prop_key.lower().replace("-", "_").split("_") if len(t) >= 3]
    for folder in search_dirs:
        if not folder.exists():
            continue
        for ext in ("*.glb", "*.gltf", "*.fbx"):
            for cand in sorted(folder.glob(ext)):
                stem_l = cand.stem.lower()
                if all(t in stem_l for t in tokens[:2]) or (tokens and tokens[0] in stem_l):
                    before = set(bpy.data.objects)
                    try:
                        if cand.suffix.lower() == ".fbx":
                            bpy.ops.import_scene.fbx(filepath=str(cand))
                        else:
                            bpy.ops.import_scene.gltf(filepath=str(cand))
                    except Exception:
                        continue
                    imported = [o for o in bpy.data.objects if o not in before]
                    if imported:
                        return scale_rules.normalize_asset_height(
                            imported,
                            target_meters=target_height_m,
                            ground_z=location[2],
                            location_xy=(location[0], location[1]),
                            rotation_z_rad=math.radians(rotation_z_deg),
                        )
    return None


def spawn_story_prop(
    prop_key: str,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    target_height_m: float | None = None,
    repo_root: Path | None = None,
    episode_dir: Path | None = None,
) -> list[bpy.types.Object]:
    """Place a metric-scaled prop (prefers video assets/ -> common-assets/ -> parametric fallback)."""
    root = repo_root or Path(__file__).resolve().parent.parent.parent.parent
    key = prop_key.lower()

    height_map = {
        "sword": 0.95,
        "bow": 1.35,
        "shield": 0.75,
        "spear": 2.00,
        "vehicle": 2.60,
        "vessel": 0.45,
        "lantern": 0.95,
        "lamp": 0.95,
        "banner": 2.80,
        "crate": 0.75,
        "table": 0.85,
    }
    target_h = target_height_m or next((v for k, v in height_map.items() if k in key), 0.90)

    imported_root = _try_import_prop_glb(key, root, episode_dir, target_h, location, rotation_z_deg)
    if imported_root is not None:
        return [imported_root]

    brass = materials.make_polished_gold(f"Prop_{key}_Metal")
    glow = materials.make_emissive_glow(f"Prop_{key}_Glow", "#FF9922", strength=5.0)
    fabric = materials.make_fabric(f"Prop_{key}_Fabric", "#9E2A2B")
    wood = materials.make_aged_wood(f"Prop_{key}_Wood")

    objs: list[bpy.types.Object] = []
    if "lamp" in key or "lantern" in key or "torch" in key:
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.20, radius2=0.09, depth=0.12, matrix=Matrix.Translation((0, 0, 0.06)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.04, radius2=0.03, depth=0.72, matrix=Matrix.Translation((0, 0, 0.48)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.08, radius2=0.18, depth=0.12, matrix=Matrix.Translation((0, 0, 0.88)))
        objs.append(safe_bpy.link_bmesh_object(f"StandingLamp_{int(location[0]*10)}", bm, material=brass, location=location, smooth=True))

        bm_f = bmesh.new()
        bmesh.ops.create_cone(bm_f, cap_ends=True, cap_tris=False, segments=10, radius1=0.038, radius2=0.006, depth=0.13, matrix=Matrix.Translation((0, 0, 1.00)))
        objs.append(safe_bpy.link_bmesh_object(f"LampFlame_{int(location[0]*10)}", bm_f, material=glow, location=location, smooth=True))

    elif "vessel" in key or "pot" in key or "urn" in key:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=12, radius=0.16, matrix=Matrix.Translation((0, 0, 0.16)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.08, radius2=0.11, depth=0.10, matrix=Matrix.Translation((0, 0, 0.34)))
        objs.append(safe_bpy.link_bmesh_object(f"Vessel_{int(location[0]*10)}", bm, material=brass, location=location, smooth=True))

    elif "banner" in key or "flag" in key:
        bm_p = bmesh.new()
        bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=False, segments=10, radius1=0.035, radius2=0.025, depth=2.8, matrix=Matrix.Translation((0, 0, 1.4)))
        objs.append(safe_bpy.link_bmesh_object(f"BannerPole_{int(location[0]*10)}", bm_p, material=wood, location=location, smooth=True))
        bm_c = bmesh.new()
        bmesh.ops.create_cube(bm_c, size=1.0, matrix=Matrix.Translation((0.42, 0, 2.25)) @ Matrix.Diagonal((0.80, 0.03, 0.95, 1.0)))
        objs.append(safe_bpy.link_bmesh_object(f"BannerCloth_{int(location[0]*10)}", bm_c, material=fabric, location=location, smooth=False))

    else:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, target_h * 0.5)) @ Matrix.Diagonal((0.35, 0.35, target_h, 1.0)))
        objs.append(safe_bpy.link_bmesh_object(f"Prop_{key}", bm, material=wood, location=location, smooth=False))

    return objs
