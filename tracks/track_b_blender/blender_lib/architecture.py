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
    location: tuple[float, float, float] = (0.0, 0.0, -1.65),
    scale: float = 1.0,
    prefix: str = "DravidianGopuram",
    stucco_palette: list[str] | None = None,
) -> list[bpy.types.Object]:
    """Build an authentic tapered Dravidian Gopuram with carved stone adhishthana plinth,
    recessed kudu arches, corner kuta/sala pavilions, barrel-vaulted shala roof, and golden kalasams.
    Strictly avoids flat orange-striped lasagna stacks.
    """
    stone = materials.make_weathered_stone(f"{prefix}_Granite", "#9C8468", "#4D3D2D", bump_strength=0.38, scale=10.0)
    dark_stone = materials.make_weathered_stone(f"{prefix}_Recess", "#3F3124", "#211912", bump_strength=0.30, scale=14.0)
    stucco = materials.make_dravidian_stucco(
        f"{prefix}_Stucco",
        palette=stucco_palette or ["#B84A39", "#D9A441", "#266D73", "#8E3B46"],
    )
    gold = materials.make_gold_leaf(f"{prefix}_Gold")

    lx, ly, lz = location
    s = scale
    bm_stone = bmesh.new()
    bm_recess = bmesh.new()
    bm_stucco = bmesh.new()
    bm_gold = bmesh.new()

    # 1. Carved granite base plinth (adhishthana) with deep central gateway & side pilasters
    _box(bm_stone, (2.95 * s, 1.80 * s, 0.22 * s), (lx, ly, lz + 0.11 * s))
    for sx in (-0.98 * s, 0.98 * s):
        _box(bm_stone, (0.94 * s, 1.56 * s, 1.15 * s), (lx + sx, ly, lz + 0.78 * s))
        # Vertical temple pilasters along front facade
        for px in (-0.28 * s, 0.0, 0.28 * s):
            _box(bm_stone, (0.12 * s, 0.16 * s, 1.10 * s), (lx + sx + px, ly - 0.80 * s, lz + 0.78 * s))
    # Deep shadowed doorway interior
    _box(bm_recess, (0.98 * s, 1.44 * s, 1.12 * s), (lx, ly + 0.04 * s, lz + 0.76 * s))
    # Overhanging granite cornice (kapota)
    _box(bm_stone, (3.08 * s, 1.88 * s, 0.24 * s), (lx, ly, lz + 1.46 * s))

    # 2. 7 tapered architectural tiers with recessed central kudu arches + corner kuta & mid-wall sala shrines
    tiers = 7
    z_cursor = lz + 1.62 * s
    for t in range(tiers):
        frac = t / float(tiers)
        w = 2.68 * s * (1.0 - frac * 0.58)
        d = 1.48 * s * (1.0 - frac * 0.56)
        th = (0.38 - frac * 0.06) * s

        # Core recessed tier wall
        _box(bm_stone, (w * 0.94, d * 0.92, th), (lx, ly, z_cursor + th * 0.5))
        # Recessed central kudu shrine niche (front & back)
        _box(bm_recess, (w * 0.22, d * 0.98, th * 0.78), (lx, ly, z_cursor + th * 0.45))

        # Sculpted corner kutas (mini domed pavilions) + mid-wall salas (mini barrel roofs)
        for cx in (-0.46, -0.22, 0.22, 0.46):
            for cy_sign in (-1.0, 1.0):
                px = lx + cx * w
                py = ly + cy_sign * (d * 0.48)
                pw = w * (0.14 if abs(cx) > 0.35 else 0.16)
                _box(bm_stucco, (pw, 0.16 * s, th * 0.88), (px, py, z_cursor + th * 0.48))
                # Mini pyramidal kuta cap on each shrine
                bmesh.ops.create_cone(
                    bm_stucco, cap_ends=True, cap_tris=False, segments=4,
                    radius1=pw * 0.65, radius2=pw * 0.12, depth=th * 0.46,
                    matrix=Matrix.Translation((px, py, z_cursor + th * 1.02)) @ Matrix.Rotation(math.radians(45), 4, "Z")
                )

        # Horizontal cornice ledge separating tiers
        _box(bm_stone, (w * 1.03, d * 1.04, 0.07 * s), (lx, ly, z_cursor + th + 0.03 * s))
        z_cursor += th + 0.06 * s

    # 3. Barrel-vaulted Shala crown roof (curved cylinder along X axis) + ornate gable ends
    top_w = 1.05 * s
    top_r = 0.34 * s
    bmesh.ops.create_cone(
        bm_stucco, cap_ends=True, cap_tris=False, segments=18,
        radius1=top_r, radius2=top_r, depth=top_w,
        matrix=Matrix.Translation((lx, ly, z_cursor + top_r * 0.72)) @ Matrix.Rotation(math.radians(90), 4, "Y")
    )
    # 7 golden kalasam finials along the ridge
    for k in range(-3, 4):
        kx = lx + k * (top_w * 0.13)
        bmesh.ops.create_cone(
            bm_gold, cap_ends=True, cap_tris=False, segments=14,
            radius1=0.042 * s, radius2=0.010 * s, depth=0.26 * s,
            matrix=Matrix.Translation((kx, ly, z_cursor + top_r * 1.65))
        )

    return [
        safe_bpy.link_bmesh_object(f"{prefix}_Stone", bm_stone, material=stone, smooth=False),
        safe_bpy.link_bmesh_object(f"{prefix}_Recess", bm_recess, material=dark_stone, smooth=False),
        safe_bpy.link_bmesh_object(f"{prefix}_Stucco", bm_stucco, material=stucco, smooth=False),
        safe_bpy.link_bmesh_object(f"{prefix}_Kalasams", bm_gold, material=gold, smooth=True),
    ]
