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


# Varied natural South Indian skin tones & vibrant crowd cloth palettes
SKIN_TONES = [
    (0.46, 0.25, 0.14, 1.0),
    (0.38, 0.20, 0.11, 1.0),
    (0.54, 0.31, 0.18, 1.0),
    (0.32, 0.17, 0.09, 1.0),
]

CROWD_CLOTH_PALETTES = [
    ((0.68, 0.18, 0.14, 1.0), (0.92, 0.72, 0.24, 1.0)),  # Crimson & gold
    ((0.12, 0.42, 0.48, 1.0), (0.90, 0.80, 0.55, 1.0)),  # Peacock teal & cream
    ((0.76, 0.44, 0.10, 1.0), (0.94, 0.86, 0.68, 1.0)),  # Saffron & ivory
    ((0.18, 0.44, 0.24, 1.0), (0.86, 0.62, 0.20, 1.0)),  # Temple emerald & gold
    ((0.46, 0.14, 0.36, 1.0), (0.94, 0.78, 0.38, 1.0)),  # Royal magenta & gold
    ((0.20, 0.28, 0.52, 1.0), (0.88, 0.82, 0.70, 1.0)),  # Indigo & sand
]


def build_human_figure(
    name: str,
    role: str = "villager",
    pose: str = "standing",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    scale_factor: float = 1.0,
    variant_seed: int = 0,
) -> list[bpy.types.Object]:
    """Build a metric (1.70m adult / 1.02m child) costumed human with hair/beard/bun, facial depth,
    role-specific robes/crowns/dhotis/armor, and story accessories (NEVER blank monochrome tubes).
    """
    role_l = role.lower()
    is_child = "child" in role_l or "baby" in role_l
    is_king = "king" in role_l
    is_queen = "queen" in role_l or ("meenakshi" in role_l and not is_child)
    is_priest = "priest" in role_l
    is_warrior = "soldier" in role_l or "warrior" in role_l or is_queen

    target_h = 1.02 if is_child else (1.66 + (variant_seed % 5) * 0.03)
    s = (target_h / 1.72) * scale_factor

    skin_col = SKIN_TONES[variant_seed % len(SKIN_TONES)]
    skin_mat = safe_bpy.make_material(f"{name}_Skin", skin_col, metallic=0.0, roughness=0.52)
    hair_mat = safe_bpy.make_material(f"{name}_Hair", (0.04, 0.03, 0.025, 1.0), metallic=0.05, roughness=0.65)
    gold_mat = materials.make_gold_leaf(f"{name}_Gold")

    if is_king:
        primary_col, secondary_col = (0.64, 0.07, 0.10, 1.0), (0.94, 0.72, 0.18, 1.0)
    elif is_queen:
        primary_col, secondary_col = (0.10, 0.44, 0.36, 1.0), (0.86, 0.16, 0.18, 1.0)
    elif is_child:
        primary_col, secondary_col = (0.82, 0.14, 0.34, 1.0), (0.96, 0.76, 0.18, 1.0)
    elif is_priest:
        primary_col, secondary_col = (0.90, 0.46, 0.08, 1.0), (0.95, 0.92, 0.84, 1.0)
    elif is_warrior:
        primary_col, secondary_col = (0.24, 0.28, 0.36, 1.0), (0.66, 0.14, 0.12, 1.0)
    else:
        primary_col, secondary_col = CROWD_CLOTH_PALETTES[variant_seed % len(CROWD_CLOTH_PALETTES)]

    cloth_a = safe_bpy.make_material(f"{name}_ClothA", primary_col, metallic=0.05, roughness=0.60)
    cloth_b = safe_bpy.make_material(f"{name}_ClothB", secondary_col, metallic=0.08, roughness=0.54)

    sitting = "sit" in pose.lower()
    praying = "pray" in pose.lower()
    z_off = -0.46 * s if sitting else 0.0

    bm_skin = bmesh.new()
    bm_hair = bmesh.new()
    bm_a = bmesh.new()
    bm_b = bmesh.new()
    bm_gold = bmesh.new()

    head_z = (1.55 + z_off) * s
    _add_part(bm_skin, "sphere", (0.0, 0.0, head_z), (0.21 * s, 0.22 * s, 0.25 * s))
    _add_part(bm_skin, "box", (0.0, 0.105 * s, head_z - 0.01 * s), (0.04 * s, 0.05 * s, 0.06 * s))
    _add_part(bm_skin, "cyl", (0.0, 0.0, (1.39 + z_off) * s), (0.095 * s, 0.095 * s, 0.12 * s))
    _add_part(bm_hair, "sphere", (0.0, -0.02 * s, head_z + 0.05 * s), (0.225 * s, 0.225 * s, 0.19 * s))
    if is_queen or is_child or is_priest:
        _add_part(bm_hair, "sphere", (0.0, -0.13 * s, head_z - 0.02 * s), (0.11 * s, 0.11 * s, 0.11 * s))
    if is_king or (is_priest and variant_seed % 2 == 0):
        _add_part(bm_hair, "sphere", (0.0, 0.08 * s, head_z - 0.10 * s), (0.12 * s, 0.08 * s, 0.10 * s))

    torso_z = (1.08 + z_off) * s
    _add_part(bm_a, "cyl", (0.0, 0.0, torso_z), (0.36 * s, 0.24 * s, 0.50 * s))
    _add_part(bm_b, "box", (0.0, 0.03 * s, torso_z + 0.02 * s), (0.38 * s, 0.26 * s, 0.14 * s), (0, 26, 0))
    _add_part(bm_gold, "cyl", (0.0, 0.0, (0.84 + z_off) * s), (0.35 * s, 0.25 * s, 0.06 * s))

    if sitting:
        _add_part(bm_b, "sphere", (0.0, 0.10 * s, 0.20 * s), (0.58 * s, 0.48 * s, 0.34 * s))
    else:
        _add_part(bm_b, "cyl", (0.0, 0.0, 0.46 * s), (0.42 * s, 0.32 * s, 0.68 * s))
        for sx in (-0.11, 0.11):
            _add_part(bm_skin, "cyl", (sx * s, 0.0, 0.10 * s), (0.095 * s, 0.12 * s, 0.18 * s))

    if praying:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.21 * s, 0.12 * s, (1.12 + z_off) * s), (0.085 * s, 0.085 * s, 0.36 * s), (54, sx * -24, 0))
            _add_part(bm_gold, "cyl", (sx * 0.12 * s, 0.24 * s, (1.12 + z_off) * s), (0.095 * s, 0.095 * s, 0.04 * s))
    else:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.24 * s, 0.02 * s, (1.06 + z_off) * s), (0.085 * s, 0.085 * s, 0.46 * s), (10, sx * 8, 0))
            _add_part(bm_gold, "cyl", (sx * 0.25 * s, 0.04 * s, (1.18 + z_off) * s), (0.095 * s, 0.095 * s, 0.05 * s))

    if is_king or is_queen:
        _add_part(bm_gold, "cyl", (0.0, 0.0, head_z + 0.17 * s), (0.19 * s, 0.19 * s, 0.22 * s))
        _add_part(bm_gold, "sphere", (0.0, 0.0, head_z + 0.31 * s), (0.08 * s, 0.08 * s, 0.11 * s))
        _add_part(bm_a, "box", (0.0, -0.18 * s, (0.88 + z_off) * s), (0.44 * s, 0.04 * s, 0.92 * s), (10, 0, 0))
    if is_child:
        _add_part(bm_gold, "cyl", (0.0, 0.0, head_z + 0.14 * s), (0.15 * s, 0.15 * s, 0.12 * s))
        _add_part(bm_gold, "cyl", (0.0, -0.14 * s, head_z + 0.04 * s), (0.42 * s, 0.42 * s, 0.025 * s), (90, 0, 0))
    if is_priest:
        _add_part(bm_gold, "cyl", (0.16 * s, 0.36 * s, (0.98 + z_off) * s), (0.025 * s, 0.025 * s, 0.58 * s), (76, 0, 0))
    if is_warrior:
        _add_part(bm_gold, "box", (0.34 * s, 0.18 * s, (1.02 + z_off) * s), (0.04 * s, 0.08 * s, 0.92 * s), (22, 0, 0))
        _add_part(bm_gold, "cyl", (-0.34 * s, 0.10 * s, (1.02 + z_off) * s), (0.46 * s, 0.46 * s, 0.05 * s), (90, 0, 20))

    root = bpy.data.objects.new(name, None)
    root.location = location
    root.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
    bpy.context.scene.collection.objects.link(root)

    objs: list[bpy.types.Object] = [root]
    for suffix, bm, mat in (
        ("Skin", bm_skin, skin_mat),
        ("Hair", bm_hair, hair_mat),
        ("ClothA", bm_a, cloth_a),
        ("ClothB", bm_b, cloth_b),
        ("Gold", bm_gold, gold_mat),
    ):
        if len(bm.verts) > 0:
            obj = safe_bpy.link_bmesh_object(f"{name}_{suffix}", bm, material=mat, smooth=True)
            obj.parent = root
            objs.append(obj)
        else:
            bm.free()
    return objs


def build_animal(
    name: str,
    kind: str = "horses",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
) -> list[bpy.types.Object]:
    """Build metric stylized temple elephant (2.9m) or royal horse (1.55m shoulder)."""
    is_elephant = "elephant" in kind.lower()
    col = (0.26, 0.25, 0.27, 1.0) if is_elephant else (0.36, 0.19, 0.09, 1.0)
    mat = safe_bpy.make_material(f"{name}_Mat", col, metallic=0.02, roughness=0.68)
    gold = materials.make_gold_leaf(f"{name}_Caparison")
    bm = bmesh.new()
    bm_g = bmesh.new()

    if is_elephant:
        _add_part(bm, "sphere", (0.0, 0.0, 1.85), (1.55, 2.45, 1.65))
        _add_part(bm, "sphere", (0.0, 1.38, 2.25), (1.05, 1.05, 1.05))
        _add_part(bm, "cyl", (0.0, 1.92, 1.42), (0.30, 0.30, 1.45), (22, 0, 0))
        _add_part(bm_g, "box", (0.0, 1.85, 2.20), (0.68, 0.12, 0.95), (-12, 0, 0))
        for sx in (-0.62, 0.62):
            _add_part(bm, "box", (sx, 1.18, 2.30), (0.16, 0.72, 0.92), (0, 0, sx * 22))
        for lx in (-0.52, 0.52):
            for ly in (-0.78, 0.72):
                _add_part(bm, "cyl", (lx, ly, 0.80), (0.38, 0.38, 1.60))
    else:
        _add_part(bm, "sphere", (0.0, 0.0, 1.12), (0.55, 1.45, 0.62))
        _add_part(bm, "cyl", (0.0, 0.68, 1.52), (0.26, 0.32, 0.66), (-28, 0, 0))
        _add_part(bm, "box", (0.0, 0.96, 1.78), (0.22, 0.48, 0.25), (24, 0, 0))
        _add_part(bm_g, "box", (0.0, 0.0, 1.44), (0.58, 0.54, 0.10))
        for lx in (-0.20, 0.20):
            for ly in (-0.48, 0.48):
                _add_part(bm, "cyl", (lx, ly, 0.52), (0.12, 0.12, 1.04))

    root = bpy.data.objects.new(name, None)
    root.location = location
    root.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
    bpy.context.scene.collection.objects.link(root)

    body = safe_bpy.link_bmesh_object(f"{name}_Body", bm, material=mat, smooth=True)
    body.parent = root
    trim = safe_bpy.link_bmesh_object(f"{name}_Trim", bm_g, material=gold, smooth=True)
    trim.parent = root
    return [root, body, trim]


def build_foliage_tree(
    name: str,
    kind: str = "coconut_palms",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float = 1.0,
) -> list[bpy.types.Object]:
    """Build metric 9m-11m coconut palm or banyan shade tree seated at Z=0."""
    trunk_mat = materials.make_weathered_stone(f"{name}_Trunk", "#6B4C35", "#3E2A1C", bump_strength=0.35)
    leaf_mat = materials.make_weathered_stone(f"{name}_Leaves", "#2D6A4F", "#1B4332", bump_strength=0.30)
    bm_trunk = bmesh.new()
    bm_leaves = bmesh.new()

    if "palm" in kind.lower():
        for seg in range(7):
            z = (0.45 + seg * 1.35) * scale
            lean = math.sin(seg * 0.20) * 0.65 * scale
            r = (0.28 - seg * 0.022) * scale
            _add_part(bm_trunk, "cyl", (lean, 0.0, z), (r * 2, r * 2, 1.45 * scale), (0, seg * 3.0, 0))
        top_x = math.sin(6 * 0.20) * 0.65 * scale
        top_z = (0.45 + 6.5 * 1.35) * scale
        for f in range(9):
            ang = f * 40.0
            rad = math.radians(ang)
            fx = top_x + math.cos(rad) * 1.95 * scale
            fy = math.sin(rad) * 1.95 * scale
            _add_part(bm_leaves, "box", (fx, fy, top_z + 0.1 * scale), (3.9 * scale, 0.72 * scale, 0.12 * scale), (0, 22, ang))
    else:
        _add_part(bm_trunk, "cyl", (0.0, 0.0, 2.4 * scale), (1.15 * scale, 1.15 * scale, 4.8 * scale))
        clusters = [
            (0.0, 0.0, 6.2, 4.2),
            (2.2, 1.1, 5.4, 3.0),
            (-2.1, 1.2, 5.6, 3.1),
            (0.8, -2.1, 5.3, 2.9),
            (-1.4, -1.7, 5.2, 2.7),
        ]
        for cx, cy, cz, cr in clusters:
            _add_part(bm_leaves, "sphere", (cx * scale, cy * scale, cz * scale), (cr * scale, cr * scale, cr * 0.72 * scale))

    root = bpy.data.objects.new(name, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)
    tr = safe_bpy.link_bmesh_object(f"{name}_Trunk", bm_trunk, material=trunk_mat, smooth=True)
    tr.parent = root
    ca = safe_bpy.link_bmesh_object(f"{name}_Canopy", bm_leaves, material=leaf_mat, smooth=True)
    ca.parent = root
    return [root, tr, ca]
