"""Strict Real-World Metric Scale System (1 Blender unit = 1 meter) for Blender 5.3."""

from __future__ import annotations

from typing import Iterable

import bpy
from mathutils import Vector

# Canonical real-world target heights in meters (1 BU = 1m)
TARGET_HEIGHTS_M: dict[str, float] = {
    "adult_human": 1.70,
    "child_human": 1.02,
    "horse": 1.55,
    "elephant": 2.90,
    "town_house": 5.50,
    "palm_tree": 10.50,
    "banyan_tree": 11.50,
    "tree": 9.50,
    "temple_mandapam": 12.00,
    "temple_gopuram": 42.00,
    "sword": 0.95,
    "bow": 1.35,
    "spear": 2.10,
    "shield": 0.75,
    "yajna_kund": 0.70,
    "oil_lamp": 0.85,
    "kalasham": 0.42,
    "chariot": 2.60,
}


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


def validate_scene_scales(scene: bpy.types.Scene) -> dict[str, object]:
    """Log actual heights of key scene objects and flag scale violations.

    Fails QA if any human exceeds 2.2m OR exceeds 15% of a hero temple's height.
    """
    bpy.context.view_layer.update()
    human_heights: dict[str, float] = {}
    temple_heights: dict[str, float] = {}
    other_heights: dict[str, float] = {}

    # Group by top-level root or individual mesh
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
        if any(k in low for k in ("human_", "king", "queen", "priest", "villager", "soldier", "warrior", "child_", "meenakshi")):
            human_heights[gname] = h
        elif any(k in low for k in ("gopuram", "temple", "sanctum", "vimana")):
            temple_heights[gname] = h
        else:
            other_heights[gname] = h

    max_temple_h = max(temple_heights.values(), default=0.0)
    violations: list[str] = []

    for hname, hh in human_heights.items():
        if hh > 2.2:
            violations.append(f"SCALE FAIL: Human '{hname}' is {hh:.2f}m tall (max allowed 2.20m).")
        if max_temple_h >= 15.0 and hh > max_temple_h * 0.15:
            violations.append(
                f"SCALE FAIL: Human '{hname}' ({hh:.2f}m) exceeds 15% of hero temple height ({max_temple_h:.2f}m)."
            )

    print(
        f"[scale_rules] Metric audit: humans={human_heights}, temples={temple_heights}, "
        f"violations={len(violations)}"
    )
    return {
        "human_heights": human_heights,
        "temple_heights": temple_heights,
        "max_temple_height_m": max_temple_h,
        "violations": violations,
        "passed": len(violations) == 0,
    }
