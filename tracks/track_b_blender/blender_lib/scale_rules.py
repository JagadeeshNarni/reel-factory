"""Strict Real-World Metric Scale System (1 Blender unit = 1 meter) for Blender 5.3."""

from __future__ import annotations

from typing import Iterable

import bpy
from mathutils import Vector

# Universal real-world metric size classes (1 Blender unit = 1 meter)
SIZE_CLASSES_M: dict[str, float] = {
    "human_adult": 1.70,
    "human_child": 1.05,
    "animal_small": 0.50,
    "animal_medium": 1.55,
    "animal_large": 2.90,
    "prop_handheld": 0.85,
    "prop_furniture": 1.05,
    "vehicle": 2.80,
    "foliage_shrub": 1.20,
    "foliage_tree": 10.00,
    "building_small": 5.80,
    "building_mid": 13.50,
    "landmark_tall": 38.00,
}

TARGET_HEIGHTS_M = SIZE_CLASSES_M


def compute_world_bbox(objs: Iterable[bpy.types.Object]) -> tuple[Vector, Vector] | None:
    """Return world-space (min_v, max_v) across all MESH objects in objs."""
    bpy.context.view_layer.update()
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    found = False
    for obj in objs:
        if obj.type != "MESH":
            continue
        found = True
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)
    return (min_v, max_v) if found else None


def normalize_asset_height(
    objs: list[bpy.types.Object],
    target_meters: float,
    ground_z: float = 0.0,
    location_xy: tuple[float, float] | None = None,
    rotation_z_rad: float | None = None,
) -> bpy.types.Object | None:
    """Parent imported/procedural objs under a metric root Empty, scale to target_meters,
    and seat cleanly on ground_z (Z=0 by default).
    """
    if not objs:
        return None
    bbox = compute_world_bbox(objs)
    if bbox is None:
        return None

    min_v, max_v = bbox
    cur_h = max(1e-4, max_v.z - min_v.z)
    scale_f = target_meters / cur_h
    center_x = (min_v.x + max_v.x) * 0.5
    center_y = (min_v.y + max_v.y) * 0.5

    # Only move top-level objects (those without a parent in objs)
    obj_set = set(objs)
    roots = [o for o in objs if o.parent not in obj_set]

    parent = bpy.data.objects.new(f"{roots[0].name}_MetricRoot", None)
    bpy.context.scene.collection.objects.link(parent)

    for r in roots:
        r.location.x -= center_x
        r.location.y -= center_y
        r.location.z -= min_v.z
        r.parent = parent

    parent.scale = (scale_f, scale_f, scale_f)
    if rotation_z_rad is not None:
        parent.rotation_euler = (0.0, 0.0, rotation_z_rad)
    if location_xy is not None:
        parent.location = (location_xy[0], location_xy[1], ground_z)
    else:
        parent.location = (0.0, 0.0, ground_z)

    bpy.context.view_layer.update()
    return parent


def validate_scene_scales(
    scene: bpy.types.Scene,
    expected_heights: dict[str, float] | None = None,
) -> dict[str, object]:
    """Log actual heights of key scene objects and flag metric scale violations.

    Fails QA if any character exceeds its declared height_m by >20% (or >2.2m default)
    or exceeds 15% of an adjacent tall landmark's height.
    """
    bpy.context.view_layer.update()
    character_heights: dict[str, float] = {}
    landmark_heights: dict[str, float] = {}
    other_heights: dict[str, float] = {}

    groups: dict[str, list[bpy.types.Object]] = {}
    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        root = obj
        while root.parent is not None:
            root = root.parent
        groups.setdefault(root.name, []).append(obj)

    for gname, members in groups.items():
        bbox = compute_world_bbox(members)
        if bbox is None:
            continue
        h = round(bbox[1].z - bbox[0].z, 2)
        low = gname.lower()
        if low.startswith("char_") or low.startswith("human_"):
            character_heights[gname] = h
        elif any(k in low for k in ("landmark", "tower", "building_mid", "monument", "structure")):
            landmark_heights[gname] = h
        else:
            other_heights[gname] = h

    max_landmark_h = max(landmark_heights.values(), default=0.0)
    violations: list[str] = []
    expected = expected_heights or {}

    for cname, ch in character_heights.items():
        declared = expected.get(cname)
        if declared is not None and abs(ch - declared) / max(declared, 0.1) > 0.20:
            violations.append(
                f"SCALE FAIL: Character '{cname}' is {ch:.2f}m vs declared {declared:.2f}m (>20% deviation)."
            )
        elif ch > 2.2:
            violations.append(f"SCALE FAIL: Character '{cname}' is {ch:.2f}m tall (max allowed 2.20m).")
        if max_landmark_h >= 18.0 and ch > max_landmark_h * 0.15:
            violations.append(
                f"SCALE FAIL: Character '{cname}' ({ch:.2f}m) exceeds 15% of landmark height ({max_landmark_h:.2f}m)."
            )

    print(
        f"[scale_rules] Metric audit: characters={character_heights}, landmarks={landmark_heights}, "
        f"violations={len(violations)}"
    )
    return {
        "character_heights": character_heights,
        "landmark_heights": landmark_heights,
        "max_landmark_height_m": max_landmark_h,
        "violations": violations,
        "passed": len(violations) == 0,
    }
