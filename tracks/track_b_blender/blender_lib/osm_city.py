"""v4.0 Metric (1 BU = 1m) OpenStreetMap City Extruder + Top-Down Satellite Ortho Draping."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _drape_ortho_ground(
    maps_dir: Path,
    ground_z: float = 0.0,
) -> bpy.types.Object | None:
    """Drape workspace/<id>/maps/ground_ortho.png onto a 1:1 metric UV-mapped terrain plane."""
    ortho_png = maps_dir / "ground_ortho.png"
    meta_json = maps_dir / "ground_ortho_meta.json"
    if not ortho_png.is_file():
        return None

    width_m, height_m, ox, oy = 600.0, 600.0, 0.0, 0.0
    if meta_json.is_file():
        meta = json.loads(meta_json.read_text(encoding="utf-8"))
        width_m = float(meta.get("width_m", 600.0))
        height_m = float(meta.get("height_m", 600.0))
        ox = float(meta.get("offset_x_m", 0.0))
        oy = float(meta.get("offset_y_m", 0.0))

    mat = bpy.data.materials.new("GroundOrthoMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(ortho_png), check_existing=True)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Metallic"].default_value = 0.0

    # Create UV-mapped plane matching exact metric ortho bounds
    mesh = bpy.data.meshes.new("OrthoTerrain_Mesh")
    hw, hh = width_m * 0.5, height_m * 0.5
    verts = [(-hw, -hh, ground_z), (hw, -hh, ground_z), (hw, hh, ground_z), (-hw, hh, ground_z)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for i, uv in enumerate(uvs):
        uv_layer.data[i].uv = uv

    obj = bpy.data.objects.new("OSM_OrthoTerrain", mesh)
    obj.location = (ox, oy, 0.0)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def build_osm_city_surroundings(
    osm_layout_path: Path,
    scale_m_to_bu: float = 1.0,
    hero_clearing_radius_bu: float = 28.0,
    ground_z: float = 0.0,
) -> list[bpy.types.Object]:
    """Drape real satellite ortho imagery + extrude metric 1:1 OSM roads, color-varied South Indian
    town buildings (4.5m-7.5m), water tank, and street trees around the 42m hero landmark.
    """
    if not osm_layout_path.is_file():
        return []

    data = json.loads(osm_layout_path.read_text(encoding="utf-8"))
    objs: list[bpy.types.Object] = []

    ortho = _drape_ortho_ground(osm_layout_path.parent, ground_z=ground_z + 0.02)
    if ortho is not None:
        objs.append(ortho)

    wall_mats, roof_mats = materials.make_town_building_materials()
    road_mat = materials.make_weathered_stone("OSM_RoadStone", "#4B4845", "#2B2927", bump_strength=0.18, scale=8.0)
    water_mat = materials.make_reflective_water("OSM_WaterTank", "#0B5D60")
    foliage_mat = materials.make_weathered_stone("OSM_TreeCanopy", "#2D6A4F", "#1B4332", bump_strength=0.35, scale=4.0)
    trunk_mat = materials.make_weathered_stone("OSM_TreeTrunk", "#5C4033", "#3B271E", bump_strength=0.30, scale=6.0)

    # 1. Metric OSM roads + street trees (7m-10m)
    bm_roads = bmesh.new()
    bm_trunks = bmesh.new()
    bm_leaves = bmesh.new()
    tree_count = 0

    for road in data.get("roads", [])[:160]:
        pts = road.get("points") or []
        width = 7.5 if road.get("kind") in ("primary", "secondary") else 5.0
        for i in range(len(pts) - 1):
            x0, y0 = pts[i][0] * scale_m_to_bu, pts[i][1] * scale_m_to_bu
            x1, y1 = pts[i + 1][0] * scale_m_to_bu, pts[i + 1][1] * scale_m_to_bu
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            dist = math.hypot(mx, my)
            if dist < hero_clearing_radius_bu * 0.85 or dist > 260.0:
                continue
            seg_len = math.hypot(x1 - x0, y1 - y0)
            if seg_len < 1.5:
                continue
            ang = math.atan2(y1 - y0, x1 - x0)
            mat = (
                Matrix.Translation((mx, my, ground_z + 0.08))
                @ Matrix.Rotation(ang, 4, "Z")
                @ Matrix.Diagonal((seg_len + 0.6, width, 0.12, 1.0))
            )
            bmesh.ops.create_cube(bm_roads, size=1.0, matrix=mat)

            if tree_count < 48 and i % 3 == 0 and dist > hero_clearing_radius_bu + 4.0:
                nx = -math.sin(ang) * (width * 0.5 + 2.8)
                ny = math.cos(ang) * (width * 0.5 + 2.8)
                tx, ty = mx + nx, my + ny
                bmesh.ops.create_cone(
                    bm_trunks, cap_ends=True, cap_tris=False, segments=8,
                    radius1=0.35, radius2=0.22, depth=4.5,
                    matrix=Matrix.Translation((tx, ty, ground_z + 2.25))
                )
                bmesh.ops.create_icosphere(
                    bm_leaves, subdivisions=2, radius=2.6,
                    matrix=Matrix.Translation((tx, ty, ground_z + 5.8))
                )
                tree_count += 1

    for name, bm, mat, sm in (
        ("OSM_Streets", bm_roads, road_mat, False),
        ("OSM_StreetTreeTrunks", bm_trunks, trunk_mat, True),
        ("OSM_StreetTreeCanopies", bm_leaves, foliage_mat, True),
    ):
        if len(bm.verts) > 0:
            objs.append(safe_bpy.link_bmesh_object(name, bm, material=mat, smooth=sm))
        else:
            bm.free()

    # 2. Color-varied surrounding town buildings (4.5m-7.8m heights, 6 wall + 4 roof palettes)
    bm_walls_list = [bmesh.new() for _ in wall_mats]
    bm_roofs_list = [bmesh.new() for _ in roof_mats]

    for idx, bldg in enumerate(data.get("buildings", [])[:260]):
        pts = bldg.get("points") or []
        if len(pts) < 3:
            continue
        scaled = [(p[0] * scale_m_to_bu, p[1] * scale_m_to_bu) for p in pts]
        cx = sum(p[0] for p in scaled) / len(scaled)
        cy = sum(p[1] for p in scaled) / len(scaled)
        dist = math.hypot(cx, cy)
        if dist < hero_clearing_radius_bu or dist > 260.0:
            continue

        xs = [p[0] for p in scaled]
        ys = [p[1] for p in scaled]
        bw = max(5.0, min(28.0, max(xs) - min(xs)))
        bd = max(5.0, min(28.0, max(ys) - min(ys)))
        levels = int(bldg.get("levels", 2))
        bh = max(4.5, min(8.2, 4.4 + (levels - 1) * 1.4 + (bldg["id"] % 4) * 0.45))

        w_bm = bm_walls_list[(bldg["id"] + idx) % len(bm_walls_list)]
        r_bm = bm_roofs_list[(bldg["id"] * 3 + idx) % len(bm_roofs_list)]

        bmesh.ops.create_cube(
            w_bm, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + bh * 0.5)) @ Matrix.Diagonal((bw, bd, bh, 1.0))
        )
        bmesh.ops.create_cube(
            r_bm, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + bh + 0.35)) @ Matrix.Diagonal((bw * 1.03, bd * 1.03, 0.7, 1.0))
        )

    for i, (bm_w, mat_w) in enumerate(zip(bm_walls_list, wall_mats)):
        if len(bm_w.verts) > 0:
            objs.append(safe_bpy.link_bmesh_object(f"OSM_TownWalls_{i}", bm_w, material=mat_w, smooth=False))
        else:
            bm_w.free()
    for i, (bm_r, mat_r) in enumerate(zip(bm_roofs_list, roof_mats)):
        if len(bm_r.verts) > 0:
            objs.append(safe_bpy.link_bmesh_object(f"OSM_TownRoofs_{i}", bm_r, material=mat_r, smooth=False))
        else:
            bm_r.free()

    # 3. Water bodies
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
        ww = max(8.0, min(55.0, max(xs) - min(xs)))
        wd = max(8.0, min(55.0, max(ys) - min(ys)))
        bmesh.ops.create_cube(
            bm_water, size=1.0,
            matrix=Matrix.Translation((cx, cy, ground_z + 0.14)) @ Matrix.Diagonal((ww, wd, 0.2, 1.0))
        )
    if len(bm_water.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_WaterBodies", bm_water, material=water_mat, smooth=False))
    else:
        bm_water.free()

    return objs
