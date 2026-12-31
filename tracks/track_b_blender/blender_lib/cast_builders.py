"""Articulated stylized human, animal, and tree builders for Blender 5.3 (zero featureless blobs/cones)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _add_part(
    bm: bmesh.types.BMesh,
    kind: str,
    loc: tuple[float, float, float],
    scale: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    rx, ry, rz = (math.radians(a) for a in rot_deg)
    mat = (
        Matrix.Translation(loc)
        @ Matrix.Rotation(rz, 4, "Z")
        @ Matrix.Rotation(ry, 4, "Y")
        @ Matrix.Rotation(rx, 4, "X")
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    if kind == "sphere":
        bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=0.5, matrix=mat)
    elif kind == "cyl":
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.5, radius2=0.45, depth=1.0, matrix=mat
        )
    else:
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def build_human_figure(
    name: str,
    role: str = "villager",
    pose: str = "standing",
    location: tuple[float, float, float] = (0.0, 0.0, -1.65),
    rotation_z_deg: float = 0.0,
    scale_factor: float = 1.0,
) -> list[bpy.types.Object]:
    """Build an articulated human silhouette (head, torso, draped garment, posed arms/legs, crown/spear)."""
    skin_mat = safe_bpy.make_material(f"{name}_Skin", (0.48, 0.27, 0.16, 1.0), metallic=0.0, roughness=0.55)
    role_l = role.lower()
    if "king" in role_l or "queen" in role_l or "meenakshi" in role_l:
        garment_col = (0.68, 0.10, 0.14, 1.0)
        has_crown = True
    elif "priest" in role_l:
        garment_col = (0.90, 0.56, 0.12, 1.0)
        has_crown = False
    elif "soldier" in role_l or "warrior" in role_l:
        garment_col = (0.22, 0.26, 0.34, 1.0)
        has_crown = False
    else:
        garment_col = (0.82, 0.74, 0.58, 1.0)
        has_crown = False

    garment_mat = safe_bpy.make_material(f"{name}_Garment", garment_col, metallic=0.05, roughness=0.62)
    gold_mat = materials.make_gold_leaf(f"{name}_Gold")

    s = scale_factor * (0.65 if "child" in role_l else 1.0)
    sitting = "sit" in pose.lower()
    praying = "pray" in pose.lower()
    z_off = -0.34 * s if sitting else 0.0

    bm_skin = bmesh.new()
    bm_cloth = bmesh.new()
    bm_gold = bmesh.new()

    # Head & neck
    _add_part(bm_skin, "sphere", (0.0, 0.0, (1.56 + z_off) * s), (0.24 * s, 0.24 * s, 0.28 * s))
    _add_part(bm_skin, "cyl", (0.0, 0.0, (1.39 + z_off) * s), (0.10 * s, 0.10 * s, 0.12 * s))

    # Torso & draped lower dhoti/robe
    _add_part(bm_cloth, "cyl", (0.0, 0.0, (1.06 + z_off) * s), (0.36 * s, 0.24 * s, 0.52 * s))
    if sitting:
        _add_part(bm_cloth, "sphere", (0.0, 0.10 * s, 0.24 * s), (0.56 * s, 0.46 * s, 0.32 * s))
    else:
        _add_part(bm_cloth, "cyl", (0.0, 0.0, 0.52 * s), (0.40 * s, 0.30 * s, 0.62 * s))
        for sx in (-0.11, 0.11):
            _add_part(bm_skin, "cyl", (sx * s, 0.0, 0.16 * s), (0.11 * s, 0.11 * s, 0.32 * s))

    # Posed arms (praying hands together vs raised/standing)
    if praying:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.20 * s, 0.14 * s, (1.10 + z_off) * s), (0.09 * s, 0.09 * s, 0.40 * s), (58, sx * -22, 0))
    else:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.24 * s, 0.02 * s, (1.04 + z_off) * s), (0.09 * s, 0.09 * s, 0.46 * s), (12, sx * 10, 0))

    # Royal crown / jewelry or warrior spear
    if has_crown:
        _add_part(bm_gold, "cyl", (0.0, 0.0, (1.76 + z_off) * s), (0.18 * s, 0.18 * s, 0.24 * s))
        _add_part(bm_gold, "sphere", (0.0, 0.0, (1.90 + z_off) * s), (0.09 * s, 0.09 * s, 0.12 * s))
    if "soldier" in role_l or "warrior" in role_l:
        _add_part(bm_gold, "cyl", (0.34 * s, 0.10 * s, 1.15 * s), (0.035 * s, 0.035 * s, 1.85 * s))

    objs: list[bpy.types.Object] = []
    for suffix, bm, mat in (("Skin", bm_skin, skin_mat), ("Cloth", bm_cloth, garment_mat), ("Trim", bm_gold, gold_mat)):
        if len(bm.verts) > 0:
            obj = safe_bpy.link_bmesh_object(f"{name}_{suffix}", bm, material=mat, location=location, smooth=True)
            obj.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
            objs.append(obj)
        else:
            bm.free()
    return objs


def build_animal(
    name: str,
    kind: str = "horses",
    location: tuple[float, float, float] = (0.0, 0.0, -1.65),
    rotation_z_deg: float = 0.0,
) -> list[bpy.types.Object]:
    """Build articulated stylized horse or temple elephant."""
    is_elephant = "elephant" in kind.lower()
    col = (0.28, 0.27, 0.29, 1.0) if is_elephant else (0.36, 0.20, 0.10, 1.0)
    mat = safe_bpy.make_material(f"{name}_Mat", col, metallic=0.02, roughness=0.68)
    bm = bmesh.new()

    if is_elephant:
        _add_part(bm, "sphere", (0.0, 0.0, 1.25), (1.05, 1.65, 1.10))
        _add_part(bm, "sphere", (0.0, 0.92, 1.50), (0.72, 0.72, 0.72))
        _add_part(bm, "cyl", (0.0, 1.26, 0.95), (0.20, 0.20, 0.95), (22, 0, 0))
        for sx in (-0.42, 0.42):
            _add_part(bm, "box", (sx, 0.80, 1.55), (0.12, 0.50, 0.62), (0, 0, sx * 28))
        for lx in (-0.36, 0.36):
            for ly in (-0.52, 0.48):
                _add_part(bm, "cyl", (lx, ly, 0.55), (0.26, 0.26, 1.10))
    else:
        _add_part(bm, "sphere", (0.0, 0.0, 1.08), (0.52, 1.25, 0.56))
        _add_part(bm, "cyl", (0.0, 0.58, 1.46), (0.24, 0.30, 0.62), (-28, 0, 0))
        _add_part(bm, "box", (0.0, 0.84, 1.68), (0.20, 0.44, 0.24), (24, 0, 0))
        for lx in (-0.18, 0.18):
            for ly in (-0.42, 0.42):
                _add_part(bm, "cyl", (lx, ly, 0.48), (0.11, 0.11, 0.96))

    obj = safe_bpy.link_bmesh_object(name, bm, material=mat, location=location, smooth=True)
    obj.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
    return [obj]


def build_foliage_tree(
    name: str,
    kind: str = "coconut_palms",
    location: tuple[float, float, float] = (0.0, 0.0, -1.65),
    scale: float = 1.0,
) -> list[bpy.types.Object]:
    """Build articulated coconut palm or banyan tree with branched canopy."""
    trunk_mat = materials.make_weathered_stone(f"{name}_Trunk", "#6B4C35", "#3E2A1C", bump_strength=0.35)
    leaf_mat = materials.make_weathered_stone(f"{name}_Leaves", "#2D6A4F", "#1B4332", bump_strength=0.30)
    bm_trunk = bmesh.new()
    bm_leaves = bmesh.new()

    if "palm" in kind.lower():
        # Segmented gently curved palm trunk + 8 radiating fronds
        for seg in range(6):
            z = (0.28 + seg * 0.46) * scale
            lean = math.sin(seg * 0.22) * 0.22 * scale
            r = (0.14 - seg * 0.012) * scale
            _add_part(bm_trunk, "cyl", (lean, 0.0, z), (r * 2, r * 2, 0.50 * scale), (0, seg * 3.5, 0))
        top_x = math.sin(5 * 0.22) * 0.22 * scale
        top_z = (0.28 + 5.5 * 0.46) * scale
        for f in range(8):
            ang = f * 45.0
            rad = math.radians(ang)
            fx = top_x + math.cos(rad) * 0.65 * scale
            fy = math.sin(rad) * 0.65 * scale
            _add_part(bm_leaves, "box", (fx, fy, top_z + 0.05 * scale), (1.35 * scale, 0.26 * scale, 0.06 * scale), (0, 22, ang))
    else:
        # Banyan / courtyard shade tree with multi-cluster canopy
        _add_part(bm_trunk, "cyl", (0.0, 0.0, 0.95 * scale), (0.36 * scale, 0.36 * scale, 1.90 * scale))
        clusters = [
            (0.0, 0.0, 2.25, 1.35),
            (0.68, 0.35, 1.95, 0.92),
            (-0.65, 0.40, 2.02, 0.95),
            (0.25, -0.68, 1.92, 0.88),
            (-0.45, -0.52, 1.88, 0.84),
        ]
        for cx, cy, cz, cr in clusters:
            _add_part(bm_leaves, "sphere", (cx * scale, cy * scale, cz * scale), (cr * scale, cr * scale, cr * 0.78 * scale))

    return [
        safe_bpy.link_bmesh_object(f"{name}_Trunk", bm_trunk, material=trunk_mat, location=location, smooth=True),
        safe_bpy.link_bmesh_object(f"{name}_Canopy", bm_leaves, material=leaf_mat, location=location, smooth=True),
    ]
