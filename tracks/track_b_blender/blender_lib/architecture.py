"""Anti-Lasagna Dravidian Temple Architecture Builder for Blender 5.3 EEVEE."""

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


def build_dravidian_gopuram(
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    target_height_m: float = 42.0,
    prefix: str = "DravidianGopuram",
) -> list[bpy.types.Object]:
    """Build a massive real-world 42m tall Dravidian South Gopuram (1 BU = 1m) with
    weathered dark granite base tier, vibrant multi-colored Dravidian pigments
    (deep crimson, temple blue, gold, emerald, ivory, terracotta), deep dark alcoves,
    barrel-vaulted shala roof, and 9 golden kalasams.
    """
    s = target_height_m / 42.0

    granite_dark = materials.make_weathered_stone(f"{prefix}_Granite", "#5A4D40", "#2C241D", bump_strength=0.42, scale=4.0)
    recess_mat = materials.make_weathered_stone(f"{prefix}_Alcove", "#221A14", "#100C09", bump_strength=0.30, scale=6.0)
    gold = materials.make_gold_leaf(f"{prefix}_Gold")

    tier_pigments = [
        materials.make_weathered_stone(f"{prefix}_Crimson", "#A62624", "#631312", bump_strength=0.38, scale=8.0),
        materials.make_weathered_stone(f"{prefix}_TempleBlue", "#1D5B79", "#0E3447", bump_strength=0.38, scale=8.0),
        materials.make_weathered_stone(f"{prefix}_OchreGold", "#D49A2A", "#8A5E12", bump_strength=0.38, scale=8.0),
        materials.make_weathered_stone(f"{prefix}_Emerald", "#266941", "#133D24", bump_strength=0.38, scale=8.0),
        materials.make_weathered_stone(f"{prefix}_IvoryStucco", "#DFD2B5", "#9B8D72", bump_strength=0.36, scale=8.0),
        materials.make_weathered_stone(f"{prefix}_Terracotta", "#B84A2C", "#702814", bump_strength=0.38, scale=8.0),
    ]

    bm_granite = bmesh.new()
    bm_recess = bmesh.new()
    bm_gold = bmesh.new()
    bm_pigments = [bmesh.new() for _ in tier_pigments]

    # 1. Massive dark granite base plinth (10.5m tall, 25m wide, 15m deep) with 7.6m central gateway
    _box(bm_granite, (25.0 * s, 15.0 * s, 1.4 * s), (0.0, 0.0, 0.7 * s))
    for sx in (-8.2 * s, 8.2 * s):
        _box(bm_granite, (8.0 * s, 13.4 * s, 8.2 * s), (sx, 0.0, 5.5 * s))
        for px in (-2.6 * s, 0.0, 2.6 * s):
            _box(bm_granite, (0.9 * s, 1.2 * s, 7.8 * s), (sx + px, -6.9 * s, 5.5 * s))
    _box(bm_recess, (8.4 * s, 12.6 * s, 7.6 * s), (0.0, 0.2 * s, 5.2 * s))
    _box(bm_granite, (26.2 * s, 15.8 * s, 1.6 * s), (0.0, 0.0, 10.4 * s))

    # 2. 9 tapered architectural tiers rising from 11.2m -> 37.6m
    tiers = 9
    z_cursor = 11.2 * s
    for t in range(tiers):
        frac = t / float(tiers)
        w = 22.8 * s * (1.0 - frac * 0.58)
        d = 12.8 * s * (1.0 - frac * 0.56)
        th = (3.15 - frac * 0.55) * s

        _box(bm_granite, (w * 0.94, d * 0.92, th), (0.0, 0.0, z_cursor + th * 0.5))
        _box(bm_recess, (w * 0.20, d * 0.98, th * 0.80), (0.0, 0.0, z_cursor + th * 0.46))

        shrine_xs = (-0.46, -0.30, -0.15, 0.15, 0.30, 0.46)
        for s_idx, cx in enumerate(shrine_xs):
            pig_idx = (t * 2 + s_idx) % len(bm_pigments)
            bm_p = bm_pigments[pig_idx]
            for cy_sign in (-1.0, 1.0):
                px = cx * w
                py = cy_sign * (d * 0.48)
                pw = w * (0.12 if abs(cx) > 0.35 else 0.13)
                _box(bm_p, (pw, 1.25 * s, th * 0.86), (px, py, z_cursor + th * 0.48))
                bmesh.ops.create_cone(
                    bm_p, cap_ends=True, cap_tris=False, segments=4,
                    radius1=pw * 0.62, radius2=pw * 0.12, depth=th * 0.42,
                    matrix=Matrix.Translation((px, py, z_cursor + th * 1.00)) @ Matrix.Rotation(math.radians(45), 4, "Z")
                )

        _box(bm_granite, (w * 1.03, d * 1.04, 0.38 * s), (0.0, 0.0, z_cursor + th + 0.18 * s))
        z_cursor += th + 0.36 * s

    # 3. Barrel-vaulted Shala crown roof + 9 golden kalasams (-> 42.0m)
    top_w = 9.4 * s
    top_r = 2.4 * s
    bmesh.ops.create_cone(
        bm_pigments[2], cap_ends=True, cap_tris=False, segments=20,
        radius1=top_r, radius2=top_r, depth=top_w,
        matrix=Matrix.Translation((0.0, 0.0, z_cursor + top_r * 0.72)) @ Matrix.Rotation(math.radians(90), 4, "Y")
    )
    for k in range(-4, 5):
        kx = k * (top_w * 0.105)
        bmesh.ops.create_cone(
            bm_gold, cap_ends=True, cap_tris=False, segments=14,
            radius1=0.28 * s, radius2=0.06 * s, depth=1.85 * s,
            matrix=Matrix.Translation((kx, 0.0, z_cursor + top_r * 1.68))
        )

    root = bpy.data.objects.new(prefix, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    objs: list[bpy.types.Object] = [root]
    for name_s, bm, mat, sm in (
        ("Granite", bm_granite, granite_dark, False),
        ("Alcoves", bm_recess, recess_mat, False),
        ("Kalasams", bm_gold, gold, True),
    ):
        o = safe_bpy.link_bmesh_object(f"{prefix}_{name_s}", bm, material=mat, smooth=sm)
        o.parent = root
        objs.append(o)

    for idx, (bm_p, mat_p) in enumerate(zip(bm_pigments, tier_pigments)):
        if len(bm_p.verts) > 0:
            o = safe_bpy.link_bmesh_object(f"{prefix}_Pigment{idx}", bm_p, material=mat_p, smooth=False)
            o.parent = root
            objs.append(o)
        else:
            bm_p.free()

    return objs
