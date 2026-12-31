"""100% Topic-Agnostic Parametric Structure & Landmark Builder (1 BU = 1m)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _box(bm: bmesh.types.BMesh, size: tuple[float, float, float], loc: tuple[float, float, float]) -> None:
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation(loc) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    )


def build_parametric_landmark(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    target_height_m: float = 34.0,
    palette: list[str] | None = None,
    prefix: str = "HeroLandmark",
) -> list[bpy.types.Object]:
    """Build a multi-tiered architectural landmark driven purely by target_height_m and palette.
    Works for civic towers, monuments, plazas, or sci-fi/historical focal structures when no .glb is provided.
    """
    s = target_height_m / 34.0
    cols = palette or ["#8C7B6B", "#C45B3E", "#2C5E7A", "#D4A24C", "#DDD3C0"]
    while len(cols) < 4:
        cols.append("#9A8E80")

    base_mat = materials.make_weathered_stone(f"{prefix}_Base", "#5A534C", "#2E2A26", bump_strength=0.35, scale=4.0)
    recess_mat = materials.make_weathered_stone(f"{prefix}_Recess", "#24211E", "#12100E", bump_strength=0.25, scale=6.0)
    trim_mat = materials.make_polished_gold(f"{prefix}_Accent")
    tier_mats = [
        materials.make_plaster_wall(f"{prefix}_Tier{i}", col, variation_seed=i)
        for i, col in enumerate(cols[:4])
    ]

    bm_base = bmesh.new()
    bm_recess = bmesh.new()
    bm_trim = bmesh.new()
    bm_tiers = [bmesh.new() for _ in tier_mats]

    # 1. Ground-level stone colonnade base (9m tall, 20m wide, 14m deep) with recessed central portal
    _box(bm_base, (21.0 * s, 14.5 * s, 1.2 * s), (0.0, 0.0, 0.6 * s))
    for sx in (-6.8 * s, 6.8 * s):
        _box(bm_base, (6.4 * s, 12.6 * s, 7.4 * s), (sx, 0.0, 4.9 * s))
        for px in (-2.2 * s, 0.0, 2.2 * s):
            _box(bm_base, (0.75 * s, 1.0 * s, 7.0 * s), (sx + px, -6.5 * s, 4.9 * s))
    _box(bm_recess, (7.0 * s, 11.8 * s, 6.8 * s), (0.0, 0.2 * s, 4.6 * s))
    _box(bm_base, (22.0 * s, 15.2 * s, 1.2 * s), (0.0, 0.0, 9.2 * s))

    # 2. 6 stepped architectural stories with varied facade bays & shadow alcoves
    z_cursor = 9.8 * s
    for t in range(6):
        frac = t / 6.0
        w = 18.8 * s * (1.0 - frac * 0.52)
        d = 11.8 * s * (1.0 - frac * 0.50)
        th = (3.4 - frac * 0.5) * s

        _box(bm_base, (w * 0.94, d * 0.92, th), (0.0, 0.0, z_cursor + th * 0.5))
        _box(bm_recess, (w * 0.22, d * 0.98, th * 0.76), (0.0, 0.0, z_cursor + th * 0.48))

        for b_idx, cx in enumerate((-0.44, -0.22, 0.22, 0.44)):
            bm_t = bm_tiers[(t + b_idx) % len(bm_tiers)]
            for cy_sign in (-1.0, 1.0):
                px = cx * w
                py = cy_sign * (d * 0.48)
                pw = w * 0.16
                _box(bm_t, (pw, 1.0 * s, th * 0.84), (px, py, z_cursor + th * 0.48))

        _box(bm_base, (w * 1.04, d * 1.05, 0.36 * s), (0.0, 0.0, z_cursor + th + 0.18 * s))
        z_cursor += th + 0.36 * s

    # 3. Crown dome / vault + finial spire
    top_r = 2.6 * s
    bmesh.ops.create_uvsphere(
        bm_trim, u_segments=20, v_segments=12, radius=top_r,
        matrix=Matrix.Translation((0.0, 0.0, z_cursor + top_r * 0.55)) @ Matrix.Diagonal((1.4, 0.9, 0.75, 1.0))
    )
    bmesh.ops.create_cone(
        bm_trim, cap_ends=True, cap_tris=False, segments=14,
        radius1=0.35 * s, radius2=0.05 * s, depth=2.2 * s,
        matrix=Matrix.Translation((0.0, 0.0, z_cursor + top_r * 1.55))
    )

    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    objs: list[bpy.types.Object] = [root]
    for name_s, bm, mat, sm in (
        ("Base", bm_base, base_mat, False),
        ("Recess", bm_recess, recess_mat, False),
        ("Crown", bm_trim, trim_mat, True),
    ):
        o = safe_bpy.link_bmesh_object(f"{prefix}_{name_s}", bm, material=mat, smooth=sm)
        o.parent = root
        objs.append(o)
    for idx, (bm_t, mat_t) in enumerate(zip(bm_tiers, tier_mats)):
        if len(bm_t.verts) > 0:
            o = safe_bpy.link_bmesh_object(f"{prefix}_Bay{idx}", bm_t, material=mat_t, smooth=False)
            o.parent = root
            objs.append(o)
        else:
            bm_t.free()
    return objs


def build_interior_room(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    width_m: float = 12.0,
    depth_m: float = 12.0,
    height_m: float = 5.0,
    prefix: str = "InteriorHall",
) -> list[bpy.types.Object]:
    """Build a generic stone/wood interior hall with corner columns & hearth backdrop for indoor scenes."""
    wall_mat = materials.make_weathered_stone(f"{prefix}_Wall", "#5E554B", "#2F2A24", bump_strength=0.35, scale=5.0)
    wood_mat = materials.make_aged_wood(f"{prefix}_Beam")

    bm_w = bmesh.new()
    bm_b = bmesh.new()
    hw, hd = width_m * 0.5, depth_m * 0.5
    # Back and side walls (front open for camera)
    _box(bm_w, (width_m, 0.4, height_m), (0.0, hd, height_m * 0.5))
    _box(bm_w, (0.4, depth_m, height_m), (-hw, 0.0, height_m * 0.5))
    _box(bm_w, (0.4, depth_m, height_m), (hw, 0.0, height_m * 0.5))
    # Corner stone pillars & overhead timber beams
    for sx in (-hw + 0.8, hw - 0.8):
        for sy in (-hd + 1.2, hd - 0.8):
            _box(bm_w, (0.55, 0.55, height_m), (sx, sy, height_m * 0.5))
    for by in (-2.5, 0.0, 2.5):
        _box(bm_b, (width_m, 0.35, 0.38), (0.0, by, height_m - 0.25))

    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)
    w_obj = safe_bpy.link_bmesh_object(f"{prefix}_Walls", bm_w, material=wall_mat, smooth=False)
    w_obj.parent = root
    b_obj = safe_bpy.link_bmesh_object(f"{prefix}_Beams", bm_b, material=wood_mat, smooth=False)
    b_obj.parent = root
    return [root, w_obj, b_obj]
