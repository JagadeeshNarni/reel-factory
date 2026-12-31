"""Extrude real OpenStreetMap city layout (roads, buildings, water tank, street trees) in Blender 5.3."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def build_osm_city_surroundings(
    osm_layout_path: Path,
    scale_m_to_bu: float = 0.045,
    hero_clearing_radius_bu: float = 3.6,
    ground_z: float = -1.65,
) -> list[bpy.types.Object]:
    """Extrude real OSM streets, surrounding buildings, water tanks, and street trees around central hero."""
    if not osm_layout_path.is_file():
        return []

    data = json.loads(osm_layout_path.read_text(encoding="utf-8"))
    objs: list[bpy.types.Object] = []

    wall_mat = materials.make_weathered_stone("OSM_CityWall", "#B89B7A", "#6F5841", bump_strength=0.22, scale=10.0)
    roof_mat = materials.make_weathered_stone("OSM_TerracottaRoof", "#B85C38", "#7A341E", bump_strength=0.25, scale=14.0)
    road_mat = materials.make_weathered_stone("OSM_RoadStone", "#4B4845", "#2D2B29", bump_strength=0.18, scale=18.0)
    water_mat = materials.make_reflective_water("OSM_WaterTank", "#0B5D60")
    foliage_mat = materials.make_weathered_stone("OSM_TreeCanopy", "#2D6A4F", "#1B4332", bump_strength=0.35, scale=8.0)
    trunk_mat = materials.make_weathered_stone("OSM_TreeTrunk", "#5C4033", "#3B271E", bump_strength=0.3, scale=12.0)

    # 1. Extrude real OSM roads as flat paved ribbons + place street trees alongside
    bm_roads = bmesh.new()
    bm_trunks = bmesh.new()
    bm_leaves = bmesh.new()
    tree_count = 0

    for road in data.get("roads", [])[:160]:
        pts = road.get("points") or []
        width = 0.24 if road.get("kind") in ("primary", "secondary") else 0.16
        for i in range(len(pts) - 1):
            x0, y0 = pts[i][0] * scale_m_to_bu, pts[i][1] * scale_m_to_bu
            x1, y1 = pts[i + 1][0] * scale_m_to_bu, pts[i + 1][1] * scale_m_to_bu
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            dist = math.hypot(mx, my)
            if dist < hero_clearing_radius_bu * 0.9 or dist > 26.0:
                continue
            seg_len = math.hypot(x1 - x0, y1 - y0)
            if seg_len < 0.08:
                continue
            ang = math.atan2(y1 - y0, x1 - x0)
            mat = (
                Matrix.Translation((mx, my, ground_z + 0.03))
                @ Matrix.Rotation(ang, 4, "Z")
                @ Matrix.Diagonal((seg_len + 0.05, width, 0.05, 1.0))
            )
            bmesh.ops.create_cube(bm_roads, size=1.0, matrix=mat)

            # Sprinkle street trees along outer avenue segments
            if tree_count < 42 and i % 3 == 0 and dist > hero_clearing_radius_bu + 0.8:
                nx = -math.sin(ang) * (width + 0.32)
                ny = math.cos(ang) * (width + 0.32)
                tx, ty = mx + nx, my + ny
                bmesh.ops.create_cone(
                    bm_trunks, cap_ends=True, cap_tris=False, segments=8,
                    radius1=0.06, radius2=0.035, depth=0.65,
                    matrix=Matrix.Translation((tx, ty, ground_z + 0.32))
                )
                bmesh.ops.create_icosphere(
                    bm_leaves, subdivisions=2, radius=0.32,
                    matrix=Matrix.Translation((tx, ty, ground_z + 0.78))
                )
                tree_count += 1

    if len(bm_roads.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_Streets", bm_roads, material=road_mat, smooth=False))
    else:
        bm_roads.free()

    if len(bm_trunks.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_StreetTreeTrunks", bm_trunks, material=trunk_mat, smooth=True))
    else:
        bm_trunks.free()

    if len(bm_leaves.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_StreetTreeCanopies", bm_leaves, material=foliage_mat, smooth=True))
    else:
        bm_leaves.free()

    # 2. Extrude real surrounding OSM building footprints (keeping central hero landmark clear)
    bm_walls = bmesh.new()
    bm_roofs = bmesh.new()

    for bldg in data.get("buildings", [])[:260]:
        pts = bldg.get("points") or []
        if len(pts) < 3:
            continue
        scaled = [(p[0] * scale_m_to_bu, p[1] * scale_m_to_bu) for p in pts]
        cx = sum(p[0] for p in scaled) / len(scaled)
        cy = sum(p[1] for p in scaled) / len(scaled)
        dist = math.hypot(cx, cy)
        if dist < hero_clearing_radius_bu or dist > 26.0:
            continue

        xs = [p[0] for p in scaled]
        ys = [p[1] for p in scaled]
        bw = max(0.32, min(2.4, max(xs) - min(xs)))
        bd = max(0.32, min(2.4, max(ys) - min(ys)))
        levels = int(bldg.get("levels", 2))
        bh = max(0.36, min(1.55, levels * 0.28 + (bldg["id"] % 3) * 0.12))

        bmesh.ops.create_cube(
            bm_walls, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + bh * 0.5)) @ Matrix.Diagonal((bw, bd, bh, 1.0))
        )
        bmesh.ops.create_cube(
            bm_roofs, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + bh + 0.05)) @ Matrix.Diagonal((bw * 1.05, bd * 1.05, 0.09, 1.0))
        )

    if len(bm_walls.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_CityBuildings", bm_walls, material=wall_mat, smooth=False))
    else:
        bm_walls.free()

    if len(bm_roofs.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_CityRoofs", bm_roofs, material=roof_mat, smooth=False))
    else:
        bm_roofs.free()

    # 3. Extrude OSM water bodies
    bm_water = bmesh.new()
    for wb in data.get("water_bodies", [])[:15]:
        pts = wb.get("points") or []
        if len(pts) < 3:
            continue
        scaled = [(p[0] * scale_m_to_bu, p[1] * scale_m_to_bu) for p in pts]
        cx = sum(p[0] for p in scaled) / len(scaled)
        cy = sum(p[1] for p in scaled) / len(scaled)
        xs = [p[0] for p in scaled]
        ys = [p[1] for p in scaled]
        ww = max(0.6, min(4.5, max(xs) - min(xs)))
        wd = max(0.6, min(4.5, max(ys) - min(ys)))
        bmesh.ops.create_cube(
            bm_water, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + 0.05)) @ Matrix.Diagonal((ww, wd, 0.08, 1.0))
        )
    if len(bm_water.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_WaterBodies", bm_water, material=water_mat, smooth=False))
    else:
        bm_water.free()

    return objs
