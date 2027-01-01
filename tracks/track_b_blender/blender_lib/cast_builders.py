"""v4.4 Connected-Anatomy Characters & Realistic Branched Foliage Builders (1 BU = 1m)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy

DEFAULT_SKIN_HEXES = ["#C6865A", "#9E643E", "#D9A47A", "#7C4D30", "#B57B52"]
DEFAULT_HAIR_HEXES = ["#1A1412", "#2E1F16", "#4A3628", "#121215"]
DEFAULT_OUTFIT_PALETTES = [
    ("#8C2E28", "#353A44"),
    ("#224F64", "#3E3A36"),
    ("#2D5A43", "#4A4035"),
    ("#3A3F58", "#7A5B47"),
    ("#6A3854", "#3B3935"),
    ("#9C5926", "#2E343B"),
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
            bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.5, radius2=0.42, depth=1.0, matrix=mat
        )
    else:
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def _loft_cloth(bm: bmesh.types.BMesh, rings: list[tuple[float, float, float]],
                segments: int = 24, folds: float = 0.0) -> None:
    rows = []
    for z, rx, ry in rings:
        rows.append([
            bm.verts.new((rx * math.cos(angle) * (1 + folds * math.cos(8 * angle)),
                          ry * math.sin(angle) * (1 + folds * math.cos(8 * angle)), z))
            for angle in (2 * math.pi * index / segments for index in range(segments))
        ])
    for lower, upper in zip(rows, rows[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            bm.faces.new((lower[i], lower[j], upper[j], upper[i]))
    bm.faces.new(tuple(reversed(rows[0])))
    bm.faces.new(tuple(rows[-1]))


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
    """Build a connected, properly jointed metric human (ZERO detached floating cylinders):
    overlapping shoulders, bent elbows, hands, pelvis, knees, shoes/feet grounded at Z=0,
    asymmetric natural stance, and matte cloth PBR shaders."""
    pal = palette or {}
    default_primary, default_secondary = DEFAULT_OUTFIT_PALETTES[variant_seed % len(DEFAULT_OUTFIT_PALETTES)]
    skin_hex = pal.get("skin") or DEFAULT_SKIN_HEXES[variant_seed % len(DEFAULT_SKIN_HEXES)]
    hair_hex = pal.get("hair") or DEFAULT_HAIR_HEXES[variant_seed % len(DEFAULT_HAIR_HEXES)]
    primary_hex = pal.get("outfit_primary") or default_primary
    secondary_hex = pal.get("outfit_secondary") or default_secondary
    accent_hex = pal.get("accent") or "#B58D3D"

    is_child = size_class == "human_child" or "child" in role.lower()
    target_h = height_m if height_m is not None else (1.05 if is_child else (1.66 + (variant_seed % 4) * 0.035))
    s = (target_h / 1.72) * scale_factor

    skin_mat = safe_bpy.make_material(f"{name}_Skin", safe_bpy.hex_to_rgba(skin_hex), metallic=0.0, roughness=0.58)
    hair_mat = safe_bpy.make_material(f"{name}_Hair", safe_bpy.hex_to_rgba(hair_hex), metallic=0.02, roughness=0.72)
    eye_mat = safe_bpy.make_material(f"{name}_Eyes", safe_bpy.hex_to_rgba("#E6DDD1"), metallic=0.0, roughness=0.6)
    cloth_a = materials.make_fabric(f"{name}_ClothA", primary_hex, silk=False)
    cloth_b = materials.make_fabric(f"{name}_ClothB", secondary_hex, silk=False)
    shoe_mat = safe_bpy.make_material(f"{name}_Shoes", safe_bpy.hex_to_rgba("#1E1A18"), metallic=0.05, roughness=0.68)
    accent_mat = materials.make_brushed_metal(f"{name}_Accent", accent_hex, roughness=0.35)

    bm_skin, bm_hair, bm_a, bm_b, bm_shoe, bm_acc, bm_eye = (bmesh.new() for _ in range(7))
    articulated_parts = []

    # Head, neck & hair (slight natural head turn per variant_seed)
    head_turn = (-10.0 if variant_seed % 2 == 0 else 12.0)
    head_z = 1.56 * s
    _add_part(bm_skin, "cyl", (0.0, 0.0, 1.40 * s), (0.095 * s, 0.095 * s, 0.14 * s))
    _add_part(bm_skin, "sphere", (0.0, 0.0, head_z), (0.205 * s, 0.215 * s, 0.245 * s), (0, 0, head_turn))
    _add_part(bm_hair, "sphere", (0.0, -0.02 * s, head_z + 0.045 * s), (0.22 * s, 0.225 * s, 0.195 * s), (0, 0, head_turn))
    for side in (-1, 1):
        _add_part(bm_skin, "sphere", (side * 0.101 * s, 0, head_z), (0.034 * s, 0.045 * s, 0.065 * s))
        _add_part(bm_eye, "sphere", (side * 0.041 * s, 0.098 * s, head_z + 0.012 * s), (0.037 * s, 0.018 * s, 0.021 * s))
        _add_part(bm_hair, "sphere", (side * 0.041 * s, 0.108 * s, head_z + 0.012 * s), (0.012 * s, 0.01 * s, 0.014 * s))
    _add_part(bm_skin, "sphere", (0, 0.108 * s, head_z - 0.018 * s), (0.029 * s, 0.036 * s, 0.050 * s))
    _add_part(bm_hair, "sphere", (0, 0.101 * s, head_z - 0.066 * s), (0.046 * s, 0.008 * s, 0.008 * s))
    if headgear_type == "crown":
        _add_part(bm_acc, "cyl", (0, 0, head_z + 0.125 * s), (0.20 * s, 0.20 * s, 0.06 * s))
        for side in (-1, 0, 1):
            _add_part(bm_acc, "sphere", (side * 0.06 * s, 0.0, head_z + 0.17 * s), (0.035 * s, 0.035 * s, 0.08 * s))
    elif headgear_type == "turban":
        _add_part(bm_a, "sphere", (0, 0, head_z + 0.105 * s), (0.235 * s, 0.235 * s, 0.15 * s))

    # Tapered chest/torso + waist/belt + pelvis (connected core)
    _loft_cloth(bm_a, [(z * s, x * s, y * s) for z, x, y in (
        (0.84, 0.15, 0.10), (0.98, 0.14, 0.10), (1.14, 0.17, 0.11),
        (1.27, 0.19, 0.105), (1.34, 0.12, 0.075),
    )])
    _add_part(bm_acc, "cyl", (0.0, 0.0, 0.86 * s), (0.32 * s, 0.21 * s, 0.05 * s))  # belt
    _add_part(bm_b, "sphere", (0.0, 0.0, 0.81 * s), (0.32 * s, 0.22 * s, 0.16 * s))  # pelvis
    if "robe" in silhouette_style.lower() or "drape" in silhouette_style.lower():
        _loft_cloth(bm_b, [(z * s, x * s, y * s) for z, x, y in (
            (0.08, 0.26, 0.17), (0.36, 0.22, 0.15), (0.64, 0.18, 0.12), (0.84, 0.15, 0.10),
        )], folds=0.045)
        _add_part(bm_b, "sphere", (0, 0.095 * s, 1.08 * s), (0.24 * s, 0.045 * s, 0.46 * s), (0, 18, 0))

    # Connected Shoulders -> Upper Arms -> Elbows -> Bent Forearms -> Hands (ZERO gaps!)
    for idx, sx in enumerate((-1, 1)):
        arm_cloth, arm_skin = bmesh.new(), bmesh.new()
        # Asymmetric natural stance (slight swing)
        fwd_swing = 14.0 if (idx == 0 and variant_seed % 2 == 0) else -6.0
        sh_x, sh_y, sh_z = sx * 0.185 * s, 0.0, 1.29 * s
        _add_part(arm_cloth, "sphere", (sh_x, sh_y, sh_z), (0.125 * s, 0.12 * s, 0.12 * s))

        # Upper arm descending from shoulder
        ua_x, ua_y, ua_z = sx * 0.205 * s, (0.02 if fwd_swing > 0 else -0.01) * s, 1.14 * s
        _add_part(arm_cloth, "cyl", (ua_x, ua_y, ua_z), (0.095 * s, 0.095 * s, 0.29 * s), (fwd_swing, sx * -7.0, 0.0))

        # Elbow joint sphere
        el_x, el_y, el_z = sx * 0.215 * s, (0.04 if fwd_swing > 0 else -0.02) * s, 1.00 * s
        _add_part(arm_cloth, "sphere", (el_x, el_y, el_z), (0.088 * s, 0.088 * s, 0.088 * s))

        # Forearm slightly bent forward
        fa_x, fa_y, fa_z = sx * 0.205 * s, (0.09 if fwd_swing > 0 else 0.03) * s, 0.87 * s
        _add_part(arm_skin, "cyl", (fa_x, fa_y, fa_z), (0.072 * s, 0.072 * s, 0.26 * s), (22.0, sx * 5.0, 0.0))

        # Hand sphere
        _add_part(arm_skin, "sphere", (sx * 0.195 * s, (0.13 if fwd_swing > 0 else 0.07) * s, 0.75 * s), (0.068 * s, 0.085 * s, 0.09 * s))
        articulated_parts.append((f"Arm_{idx}", (sh_x, sh_y, sh_z), [(arm_cloth, cloth_a), (arm_skin, skin_mat)]))

    # Connected Hips -> Thighs -> Knees -> Shins -> Shoes grounded at Z=0
    stride_y = (0.06, -0.05) if variant_seed % 2 == 0 else (-0.04, 0.05)
    for idx, sx in enumerate((-1, 1)):
        leg_cloth, leg_shoe = bmesh.new(), bmesh.new()
        hip_x, hip_z = sx * 0.095 * s, 0.78 * s
        sy = stride_y[idx] * s
        _add_part(leg_cloth, "sphere", (hip_x, 0.0, hip_z), (0.13 * s, 0.13 * s, 0.12 * s))
        _add_part(leg_cloth, "cyl", (hip_x, sy * 0.45, 0.59 * s), (0.125 * s, 0.125 * s, 0.38 * s), (-sy * 120.0, 0.0, 0.0))
        _add_part(leg_cloth, "sphere", (hip_x, sy * 0.75, 0.41 * s), (0.108 * s, 0.108 * s, 0.10 * s))
        _add_part(leg_cloth, "cyl", (hip_x, sy * 0.90, 0.22 * s), (0.098 * s, 0.098 * s, 0.36 * s))
        # Shoe resting squarely at Z=0
        _add_part(leg_shoe, "sphere", (hip_x, sy * 0.95 + 0.045 * s, 0.045 * s), (0.10 * s, 0.22 * s, 0.09 * s))
        articulated_parts.append((f"Leg_{idx}", (hip_x, 0.0, hip_z), [(leg_cloth, cloth_b), (leg_shoe, shoe_mat)]))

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
        ("Shoes", bm_shoe, shoe_mat),
        ("Accent", bm_acc, accent_mat),
        ("Eyes", bm_eye, eye_mat),
    ):
        if len(bm.verts) > 0:
            obj = safe_bpy.link_bmesh_object(f"{name}_{suffix}", bm, material=mat, smooth=True)
            obj.parent = root
            objs.append(obj)
        else:
            bm.free()
    for label, pivot_location, parts in articulated_parts:
        pivot = bpy.data.objects.new(f"{name}_{label}Pivot", None)
        pivot.parent = root
        pivot.location = pivot_location
        bpy.context.scene.collection.objects.link(pivot)
        objs.append(pivot)
        for i, (bm, material) in enumerate(parts):
            for vert in bm.verts:
                vert.co.x -= pivot_location[0]
                vert.co.y -= pivot_location[1]
                vert.co.z -= pivot_location[2]
            obj = safe_bpy.link_bmesh_object(f"{name}_{label}_{i}", bm, material=material, smooth=True)
            obj.parent = pivot
            objs.append(obj)
    return objs


def build_animal(
    name: str,
    kind: str = "quadruped",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotation_z_deg: float = 0.0,
) -> list[bpy.types.Object]:
    body_mat = safe_bpy.make_material(f"{name}_Body", safe_bpy.hex_to_rgba("#5A5652"), metallic=0.05, roughness=0.78)
    bm = bmesh.new()
    _add_part(bm, "sphere", (0.0, 0.0, 1.35), (1.1, 2.0, 1.0))
    for lx in (-0.38, 0.38):
        for ly in (-0.65, 0.65):
            _add_part(bm, "cyl", (lx, ly, 0.62), (0.28, 0.28, 1.24))
    _add_part(bm, "sphere", (0.0, 1.15, 1.45), (0.58, 0.65, 0.56))
    obj = safe_bpy.link_bmesh_object(name, bm, material=body_mat, smooth=True)
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, math.radians(rotation_z_deg))
    return [obj]


def build_foliage_tree(
    name: str,
    kind: str = "broadleaf",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float = 1.0,
) -> list[bpy.types.Object]:
    """Build a realistic branched broadleaf tree with dark bark & deep green layered canopy
    (NO pastel cartoon bubble-cloud apple trees)."""
    bark_mat = materials.make_aged_wood(f"{name}_Bark", "#3D2B1F", "#211610")
    leaf_a = safe_bpy.make_material(f"{name}_LeafDark", safe_bpy.hex_to_rgba("#244528"), metallic=0.0, roughness=0.78)
    leaf_b = safe_bpy.make_material(f"{name}_LeafMid", safe_bpy.hex_to_rgba("#355E34"), metallic=0.0, roughness=0.74)

    bm_trunk = bmesh.new()
    bm_leaf_a = bmesh.new()
    bm_leaf_b = bmesh.new()

    s = scale
    # Tapered trunk + 5 crooked primary branches
    _add_part(bm_trunk, "cyl", (0.0, 0.0, 2.1 * s), (0.62 * s, 0.62 * s, 4.2 * s))
    branch_specs = [
        ((0.8, 0.4, 4.1), (0.26, 0.26, 2.6), (18, 28, 15)),
        ((-0.9, -0.2, 4.2), (0.25, 0.25, 2.8), (-12, -32, 0)),
        ((0.1, 0.9, 4.4), (0.22, 0.22, 2.4), (32, 6, 0)),
        ((-0.2, -0.8, 4.3), (0.22, 0.22, 2.5), (-28, -8, 0)),
        ((0.2, 0.1, 4.8), (0.28, 0.28, 2.7), (6, 8, 0)),
    ]
    for loc, sc, rot in branch_specs:
        _add_part(bm_trunk, "cyl", tuple(v * s for v in loc), tuple(v * s for v in sc), rot)

    # Irregular layered dark/mid-green foliage clusters
    canopy_a = [
        (0.0, 0.0, 6.2, 3.6, 3.4, 2.4),
        (1.6, 0.8, 5.4, 2.8, 2.5, 1.9),
        (-1.7, -0.5, 5.6, 2.9, 2.6, 2.0),
        (0.3, -1.6, 5.2, 2.5, 2.3, 1.8),
    ]
    canopy_b = [
        (0.2, 1.5, 5.9, 2.6, 2.4, 1.8),
        (-1.1, 0.9, 6.3, 2.4, 2.2, 1.7),
        (1.2, -0.9, 5.8, 2.3, 2.2, 1.6),
        (0.0, 0.2, 7.2, 2.7, 2.5, 1.7),
    ]
    for cx, cy, cz, sx, sy, sz in canopy_a:
        _add_part(bm_leaf_a, "sphere", (cx * s, cy * s, cz * s), (sx * s, sy * s, sz * s))
    for cx, cy, cz, sx, sy, sz in canopy_b:
        _add_part(bm_leaf_b, "sphere", (cx * s, cy * s, cz * s), (sx * s, sy * s, sz * s))

    root = bpy.data.objects.new(name, None)
    root.location = location
    bpy.context.scene.collection.objects.link(root)

    objs = [root]
    for suf, bm, mat in (("Trunk", bm_trunk, bark_mat), ("LeafA", bm_leaf_a, leaf_a), ("LeafB", bm_leaf_b, leaf_b)):
        o = safe_bpy.link_bmesh_object(f"{name}_{suf}", bm, material=mat, smooth=True)
        o.parent = root
        objs.append(o)
    return objs
