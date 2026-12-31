"""100% Topic-Agnostic Data-Driven Metric Character, Animal & Foliage Builders (1 BU = 1m)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy

DEFAULT_SKIN_HEXES = ["#C6865A", "#9E643E", "#E0AC84", "#7C4D30", "#B57B52"]
DEFAULT_HAIR_HEXES = ["#1A1412", "#3B281E", "#5A4230", "#111114"]
DEFAULT_OUTFIT_PALETTES = [
    ("#A6322B", "#E2B649"),
    ("#1E5F74", "#E6D9B8"),
    ("#2D6A4F", "#D9A441"),
    ("#3D405B", "#E07A5F"),
    ("#7A3E65", "#E8C56B"),
    ("#C46D29", "#EAE0CC"),
]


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
            bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.5, radius2=0.44, depth=1.0, matrix=mat
        )
    else:
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def build_human_figure(
    name: str,
    role: str = "character",
    pose: str = "standing",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
    scale_factor: float = 1.0,
    variant_seed: int = 0,
    size_class: str = "human_adult",
    height_m: float | None = None,
    silhouette_style: str = "casual",
    headgear_type: str = "none",
    held_item: str | None = None,
    palette: dict[str, str] | None = None,
) -> list[bpy.types.Object]:
    """Build a 100% data-driven metric character reading palette, silhouette_style
    (fitted|layered_robe|armored|cloak|casual), headgear_type (none|crown|helmet|hat|hood|turban),
    held_item, and pose directly from episode_manifest.json.
    """
    pal = palette or {}
    default_primary, default_secondary = DEFAULT_OUTFIT_PALETTES[variant_seed % len(DEFAULT_OUTFIT_PALETTES)]
    skin_hex = pal.get("skin") or DEFAULT_SKIN_HEXES[variant_seed % len(DEFAULT_SKIN_HEXES)]
    hair_hex = pal.get("hair") or DEFAULT_HAIR_HEXES[variant_seed % len(DEFAULT_HAIR_HEXES)]
    primary_hex = pal.get("outfit_primary") or default_primary
    secondary_hex = pal.get("outfit_secondary") or default_secondary
    accent_hex = pal.get("accent") or "#D4A032"

    is_child = size_class == "human_child" or "child" in role.lower()
    target_h = height_m if height_m is not None else (1.05 if is_child else (1.64 + (variant_seed % 5) * 0.035))
    s = (target_h / 1.72) * scale_factor

    skin_mat = safe_bpy.make_material(f"{name}_Skin", safe_bpy.hex_to_rgba(skin_hex), metallic=0.0, roughness=0.52)
    hair_mat = safe_bpy.make_material(f"{name}_Hair", safe_bpy.hex_to_rgba(hair_hex), metallic=0.05, roughness=0.65)
    cloth_a = materials.make_fabric(f"{name}_ClothA", primary_hex, silk=(silhouette_style in ("layered_robe", "cloak")))
    cloth_b = materials.make_fabric(f"{name}_ClothB", secondary_hex, silk=False)
    accent_mat = (
        materials.make_brushed_metal(f"{name}_Accent", accent_hex)
        if silhouette_style == "armored"
        else materials.make_polished_gold(f"{name}_Accent")
    )

    sitting = "sit" in pose.lower()
    gesture_fwd = any(k in pose.lower() for k in ("pray", "gesture", "talk", "hold"))
    z_off = -0.46 * s if sitting else 0.0

    bm_skin = bmesh.new()
    bm_hair = bmesh.new()
    bm_a = bmesh.new()
    bm_b = bmesh.new()
    bm_acc = bmesh.new()

    # Head, facial nose bridge, neck & hair
    head_z = (1.55 + z_off) * s
    _add_part(bm_skin, "sphere", (0.0, 0.0, head_z), (0.21 * s, 0.22 * s, 0.25 * s))
    _add_part(bm_skin, "box", (0.0, 0.105 * s, head_z - 0.01 * s), (0.04 * s, 0.05 * s, 0.06 * s))
    _add_part(bm_skin, "cyl", (0.0, 0.0, (1.39 + z_off) * s), (0.095 * s, 0.095 * s, 0.12 * s))
    _add_part(bm_hair, "sphere", (0.0, -0.02 * s, head_z + 0.05 * s), (0.225 * s, 0.225 * s, 0.19 * s))

    # Torso & silhouette_style variations
    torso_z = (1.08 + z_off) * s
    torso_w = 0.40 * s if silhouette_style == "armored" else 0.35 * s
    _add_part(bm_a, "cyl", (0.0, 0.0, torso_z), (torso_w, 0.24 * s, 0.50 * s))
    _add_part(bm_acc, "cyl", (0.0, 0.0, (0.84 + z_off) * s), (torso_w * 0.96, 0.25 * s, 0.06 * s))

    if silhouette_style == "layered_robe":
        _add_part(bm_b, "box", (0.0, 0.03 * s, torso_z + 0.02 * s), (0.38 * s, 0.26 * s, 0.15 * s), (0, 26, 0))
    elif silhouette_style == "cloak":
        _add_part(bm_a, "box", (0.0, -0.18 * s, (0.88 + z_off) * s), (0.46 * s, 0.04 * s, 0.96 * s), (10, 0, 0))
    elif silhouette_style == "armored":
        for sx in (-0.24, 0.24):
            _add_part(bm_acc, "sphere", (sx * s, 0.0, (1.28 + z_off) * s), (0.18 * s, 0.18 * s, 0.16 * s))

    # Lower body
    if sitting:
        _add_part(bm_b, "sphere", (0.0, 0.10 * s, 0.20 * s), (0.58 * s, 0.48 * s, 0.34 * s))
    elif silhouette_style in ("layered_robe", "cloak"):
        _add_part(bm_b, "cyl", (0.0, 0.0, 0.46 * s), (0.42 * s, 0.32 * s, 0.68 * s))
        for sx in (-0.11, 0.11):
            _add_part(bm_skin, "cyl", (sx * s, 0.0, 0.10 * s), (0.095 * s, 0.12 * s, 0.18 * s))
    else:
        for sx in (-0.11, 0.11):
            _add_part(bm_b, "cyl", (sx * s, 0.0, 0.44 * s), (0.15 * s, 0.15 * s, 0.72 * s))

    # Articulated arms
    if gesture_fwd:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.21 * s, 0.12 * s, (1.12 + z_off) * s), (0.085 * s, 0.085 * s, 0.36 * s), (54, sx * -24, 0))
    else:
        for sx in (-1, 1):
            _add_part(bm_skin, "cyl", (sx * 0.24 * s, 0.02 * s, (1.06 + z_off) * s), (0.085 * s, 0.085 * s, 0.46 * s), (10, sx * 8, 0))

    # Parameterized headgear
    if headgear_type == "crown":
        _add_part(bm_acc, "cyl", (0.0, 0.0, head_z + 0.17 * s), (0.19 * s, 0.19 * s, 0.20 * s))
    elif headgear_type == "helmet":
        _add_part(bm_acc, "sphere", (0.0, 0.0, head_z + 0.05 * s), (0.25 * s, 0.26 * s, 0.23 * s))
    elif headgear_type == "hat":
        _add_part(bm_b, "cyl", (0.0, 0.0, head_z + 0.11 * s), (0.42 * s, 0.42 * s, 0.03 * s))
        _add_part(bm_b, "cyl", (0.0, 0.0, head_z + 0.19 * s), (0.22 * s, 0.22 * s, 0.15 * s))
    elif headgear_type == "hood":
        _add_part(bm_a, "sphere", (0.0, -0.02 * s, head_z + 0.04 * s), (0.27 * s, 0.28 * s, 0.28 * s))
    elif headgear_type == "turban":
        _add_part(bm_b, "sphere", (0.0, 0.0, head_z + 0.11 * s), (0.28 * s, 0.28 * s, 0.17 * s))

    # Optional parametric held_item attached to right hand
    if held_item:
        item_l = held_item.lower()
        if any(k in item_l for k in ("staff", "spear", "pole", "torch")):
            _add_part(bm_acc, "cyl", (0.30 * s, 0.14 * s, (1.05 + z_off) * s), (0.035 * s, 0.035 * s, 1.65 * s), (12, 0, 0))
        elif any(k in item_l for k in ("lantern", "lamp", "light")):
            _add_part(bm_acc, "cyl", (0.28 * s, 0.24 * s, (0.98 + z_off) * s), (0.14 * s, 0.14 * s, 0.24 * s))
        else:
            _add_part(bm_acc, "box", (0.32 * s, 0.18 * s, (1.02 + z_off) * s), (0.04 * s, 0.08 * s, 0.85 * s), (22, 0, 0))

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
        ("Accent", bm_acc, accent_mat),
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
    kind: str = "horse",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
) -> list[bpy.types.Object]:
    """Build metric stylized large (2.9m) or medium (1.55m) quadruped fallback."""
    is_large = any(k in kind.lower() for k in ("elephant", "mammoth", "rhino"))
    col = (0.28, 0.27, 0.29, 1.0) if is_large else (0.36, 0.19, 0.09, 1.0)
    mat = safe_bpy.make_material(f"{name}_Mat", col, metallic=0.02, roughness=0.68)
    bm = bmesh.new()

    if is_large:
        _add_part(bm, "sphere", (0.0, 0.0, 1.85), (1.55, 2.45, 1.65))
        _add_part(bm, "sphere", (0.0, 1.38, 2.25), (1.05, 1.05, 1.05))
        _add_part(bm, "cyl", (0.0, 1.92, 1.42), (0.30, 0.30, 1.45), (22, 0, 0))
        for lx in (-0.52, 0.52):
            for ly in (-0.78, 0.72):
                _add_part(bm, "cyl", (lx, ly, 0.80), (0.38, 0.38, 1.60))
    else:
        _add_part(bm, "sphere", (0.0, 0.0, 1.12), (0.55, 1.45, 0.62))
        _add_part(bm, "cyl", (0.0, 0.68, 1.52), (0.26, 0.32, 0.66), (-28, 0, 0))
        _add_part(bm, "box", (0.0, 0.96, 1.78), (0.22, 0.48, 0.25), (24, 0, 0))
        for lx in (-0.20, 0.20):
            for ly in (-0.48, 0.48):
                _add_part(bm, "cyl", (lx, ly, 0.52), (0.12, 0.12, 1.04))

    root = bpy.data.objects.new(name, None)
    root.location = location
    root.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
    bpy.context.scene.collection.objects.link(root)
    body = safe_bpy.link_bmesh_object(f"{name}_Body", bm, material=mat, smooth=True)
    body.parent = root
    return [root, body]


def build_foliage_tree(
    name: str,
    kind: str = "tree",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float = 1.0,
) -> list[bpy.types.Object]:
    """Build metric 9m-11m palm or broadleaf shade tree seated at Z=0."""
    trunk_mat = materials.make_aged_wood(f"{name}_Trunk")
    leaf_mat = materials.make_soil_grass(f"{name}_Leaves", "#2D6A4F", "#1B4332")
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
        for cx, cy, cz, cr in [(0.0, 0.0, 6.2, 4.2), (2.2, 1.1, 5.4, 3.0), (-2.1, 1.2, 5.6, 3.1), (0.8, -2.1, 5.3, 2.9)]:
            _add_part(bm_leaves, "sphere", (cx * scale, cy * scale, cz * scale), (cr * scale, cr * scale, cr * 0.72 * scale))

    root = bpy.data.objects.new(name, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)
    tr = safe_bpy.link_bmesh_object(f"{name}_Trunk", bm_trunk, material=trunk_mat, smooth=True)
    tr.parent = root
    ca = safe_bpy.link_bmesh_object(f"{name}_Canopy", bm_leaves, material=leaf_mat, smooth=True)
    ca.parent = root
    return [root, tr, ca]
