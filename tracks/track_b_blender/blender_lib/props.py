"""Story weapons & ritual props builder (prefers assets/ -> common-assets/weapons_props/ -> procedural)."""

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
    repo_root: Path | None = None,
    episode_dir: Path | None = None,
) -> list[bpy.types.Object]:
    """Place a real-world scaled story weapon or ritual prop (brass lamp, kalasham, sword, bow, chariot, banner)."""
    root = repo_root or Path(__file__).resolve().parent.parent.parent.parent
    key = prop_key.lower()

    height_map = {
        "sword": 0.95,
        "bow": 1.35,
        "shield": 0.75,
        "spear": 2.10,
        "chariot": 2.60,
        "yajna_kalasham": 0.45,
        "ritual_ladle": 0.65,
        "brass_oil_lamps": 1.05,
        "oil_lamp": 1.05,
        "banner": 2.80,
    }
    target_h = next((v for k, v in height_map.items() if k in key), 0.90)

    # 1. Try video-specific assets/ -> common-assets/weapons_props/ first
    imported_root = _try_import_prop_glb(key, root, episode_dir, target_h, location, rotation_z_deg)
    if imported_root is not None:
        return [imported_root]

    # 2. High-detail metric procedural fallback
    gold = materials.make_gold_leaf(f"Prop_{key}_Brass")
    flame = materials.make_temple_lamp_glow(f"Prop_{key}_Flame")
    crimson = safe_bpy.make_material(f"Prop_{key}_Crimson", (0.62, 0.08, 0.10, 1.0), metallic=0.05, roughness=0.55)
    wood = materials.make_weathered_stone(f"Prop_{key}_Wood", "#5C3A21", "#331D0F", bump_strength=0.25)

    objs: list[bpy.types.Object] = []
    if "lamp" in key or "diya" in key:
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.22, radius2=0.10, depth=0.12, matrix=Matrix.Translation((0, 0, 0.06)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.045, radius2=0.032, depth=0.78, matrix=Matrix.Translation((0, 0, 0.50)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.08, radius2=0.20, depth=0.12, matrix=Matrix.Translation((0, 0, 0.92)))
        objs.append(safe_bpy.link_bmesh_object(f"BrassLamp_{int(location[0]*10)}", bm, material=gold, location=location, smooth=True))

        bm_f = bmesh.new()
        bmesh.ops.create_cone(bm_f, cap_ends=True, cap_tris=False, segments=10, radius1=0.04, radius2=0.006, depth=0.14, matrix=Matrix.Translation((0, 0, 1.05)))
        objs.append(safe_bpy.link_bmesh_object(f"BrassLampFlame_{int(location[0]*10)}", bm_f, material=flame, location=location, smooth=True))

    elif "kalash" in key or "pot" in key:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=12, radius=0.16, matrix=Matrix.Translation((0, 0, 0.16)))
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=14, radius1=0.08, radius2=0.11, depth=0.10, matrix=Matrix.Translation((0, 0, 0.34)))
        objs.append(safe_bpy.link_bmesh_object(f"Kalasham_{int(location[0]*10)}", bm, material=gold, location=location, smooth=True))

    elif "banner" in key or "flag" in key:
        bm_p = bmesh.new()
        bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=False, segments=10, radius1=0.035, radius2=0.025, depth=2.8, matrix=Matrix.Translation((0, 0, 1.4)))
        objs.append(safe_bpy.link_bmesh_object(f"BannerPole_{int(location[0]*10)}", bm_p, material=wood, location=location, smooth=True))
        bm_c = bmesh.new()
        bmesh.ops.create_cube(bm_c, size=1.0, matrix=Matrix.Translation((0.42, 0, 2.25)) @ Matrix.Diagonal((0.80, 0.03, 0.95, 1.0)))
        objs.append(safe_bpy.link_bmesh_object(f"BannerCloth_{int(location[0]*10)}", bm_c, material=crimson, location=location, smooth=False))

    else:
        # Ritual ladle / sword / generic brass temple vessel
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0, 0, target_h * 0.5)) @ Matrix.Diagonal((0.06, 0.06, target_h, 1.0)))
        objs.append(safe_bpy.link_bmesh_object(f"StoryProp_{key}", bm, material=gold, location=location, smooth=False))

    return objs
