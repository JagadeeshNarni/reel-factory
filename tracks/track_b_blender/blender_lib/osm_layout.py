"""100% Topic-Agnostic Metric (1 BU = 1m) OpenStreetMap + Satellite Ortho Layout Extruder."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _polygon_points(points: list, scale: float) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    for point in points:
        xy = (float(point[0]) * scale, float(point[1]) * scale)
        if not result or xy != result[-1]:
            result.append(xy)
    if len(result) > 1 and result[0] == result[-1]:
        result.pop()
    return result


def _add_footprint(walls: bmesh.types.BMesh, roof: bmesh.types.BMesh,
                   points: list[tuple[float, float]], base: float, height: float) -> None:
    """Extrude the actual OSM polygon rather than an axis-aligned bounding box."""
    bottom = [walls.verts.new((x, y, base)) for x, y in points]
    top = [walls.verts.new((x, y, base + height)) for x, y in points]
    for i in range(len(points)):
        j = (i + 1) % len(points)
        walls.faces.new((bottom[i], bottom[j], top[j], top[i]))
    roof.faces.new([roof.verts.new((x, y, base + height)) for x, y in points])


def _drape_ortho_ground(maps_dir: Path, ground_z: float = 0.0) -> bpy.types.Object | None:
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

    mesh = bpy.data.meshes.new("OrthoTerrain_Mesh")
    hw, hh = width_m * 0.5, height_m * 0.5
    verts = [(-hw, -hh, ground_z), (hw, -hh, ground_z), (hw, hh, ground_z), (-hw, hh, ground_z)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for i, uv in enumerate([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        uv_layer.data[i].uv = uv

    obj = bpy.data.objects.new("OSM_OrthoTerrain", mesh)
    obj.location = (ox, oy, 0.0)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _project_ortho_material(maps_dir: Path, scale_m_to_bu: float) -> bpy.types.Material | None:
    image_path = maps_dir / "ground_ortho.png"
    meta_path = maps_dir / "ground_ortho_meta.json"
    if not image_path.is_file() or not meta_path.is_file():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    width = float(meta["width_m"]) * scale_m_to_bu
    height = float(meta["height_m"]) * scale_m_to_bu
    ox = float(meta["offset_x_m"]) * scale_m_to_bu
    oy = float(meta["offset_y_m"]) * scale_m_to_bu
    if width <= 0 or height <= 0:
        raise ValueError("Invalid satellite plane dimensions")
    mat = bpy.data.materials.new("OSM_ProjectedSatellite")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(node for node in nt.nodes if node.type == "BSDF_PRINCIPLED")
    position = nt.nodes.new("ShaderNodeNewGeometry")
    separate = nt.nodes.new("ShaderNodeSeparateXYZ")
    combine = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(position.outputs["Position"], separate.inputs[0])
    for axis, size, offset in (("X", width, ox), ("Y", height, oy)):
        adjust = nt.nodes.new("ShaderNodeMath")
        adjust.operation = "MULTIPLY_ADD"
        adjust.inputs[1].default_value = 1.0 / size
        adjust.inputs[2].default_value = 0.5 - offset / size
        nt.links.new(separate.outputs[axis], adjust.inputs[0])
        nt.links.new(adjust.outputs[0], combine.inputs[axis])
    texture = nt.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(image_path), check_existing=True)
    nt.links.new(combine.outputs[0], texture.inputs["Vector"])
    nt.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.88
    return mat


def build_osm_layout(
    osm_layout_path: Path,
    building_palette: list[str] | None = None,
    scale_m_to_bu: float = 1.0,
    hero_clearing_radius_bu: float = 26.0,
    ground_z: float = 0.0,
) -> list[bpy.types.Object]:
    """Drape satellite ground_ortho.png + extrude metric 1:1 OSM roads, color-varied buildings
    (4.5m-7.5m default), water polygons, and street trees for ANY real-world coordinates.
    """
    if not osm_layout_path.is_file():
        return []

    data = json.loads(osm_layout_path.read_text(encoding="utf-8"))
    objs: list[bpy.types.Object] = []

    ortho = _drape_ortho_ground(osm_layout_path.parent, ground_z=ground_z + 0.02)
    if ortho is not None:
        objs.append(ortho)

    wall_mats, roof_mats = materials.make_varied_building_materials(palette=building_palette)
    projected = _project_ortho_material(osm_layout_path.parent, scale_m_to_bu)
    road_mat = projected or materials.make_asphalt("OSM_RoadSurface")
    if projected is not None:
        roof_mats = [projected] * len(roof_mats)
    water_mat = materials.make_reflective_water("OSM_WaterSurface", "#155E63")
    foliage_mat = materials.make_soil_grass("OSM_TreeCanopy", "#2D6A4F", "#1B4332")
    trunk_mat = materials.make_aged_wood("OSM_TreeTrunk")

    # 1. Metric OSM roads + street trees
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

    # 2. Color-varied surrounding buildings (4.5m-7.8m default height variance)
    bm_walls_list = [bmesh.new() for _ in wall_mats]
    bm_roofs_list = [bmesh.new() for _ in roof_mats]

    for idx, bldg in enumerate(data.get("buildings", [])[:260]):
        pts = bldg.get("points") or []
        if len(pts) < 3:
            continue
        scaled = _polygon_points(pts, scale_m_to_bu)
        if len(set(scaled)) < 3 or len(set(scaled)) != len(scaled):
            print(f"[osm_layout] Skipping invalid building footprint {bldg['id']}")
            continue
        cx = sum(p[0] for p in scaled) / len(scaled)
        cy = sum(p[1] for p in scaled) / len(scaled)
        dist = math.hypot(cx, cy)
        if dist < hero_clearing_radius_bu or dist > 260.0:
            continue

        levels = int(bldg.get("levels", 2))
        bh = max(4.5, min(8.5, 4.5 + (levels - 1) * 1.4 + (bldg["id"] % 4) * 0.45))

        w_bm = bm_walls_list[(bldg["id"] + idx) % len(bm_walls_list)]
        r_bm = bm_roofs_list[(bldg["id"] * 3 + idx) % len(bm_roofs_list)]

        _add_footprint(w_bm, r_bm, scaled, ground_z, bh)

    for i, (bm_w, mat_w) in enumerate(zip(bm_walls_list, wall_mats)):
        if len(bm_w.verts) > 0:
            objs.append(safe_bpy.link_bmesh_object(f"OSM_Buildings_{i}", bm_w, material=mat_w, smooth=False))
        else:
            bm_w.free()
    for i, (bm_r, mat_r) in enumerate(zip(bm_roofs_list, roof_mats)):
        if len(bm_r.verts) > 0:
            objs.append(safe_bpy.link_bmesh_object(f"OSM_Roofs_{i}", bm_r, material=mat_r, smooth=False))
        else:
            bm_r.free()

    # 3. Water polygons
    bm_water = bmesh.new()
    for wb in data.get("water_bodies", [])[:15]:
        pts = wb.get("points") or []
        if len(pts) < 3:
            continue
        scaled = _polygon_points(pts, scale_m_to_bu)
        if len(set(scaled)) < 3 or len(set(scaled)) != len(scaled):
            print(f"[osm_layout] Skipping invalid water footprint {wb.get('id')}")
            continue
        bm_water.faces.new([bm_water.verts.new((x, y, ground_z + 0.14)) for x, y in scaled])
    if len(bm_water.verts) > 0:
        objs.append(safe_bpy.link_bmesh_object("OSM_WaterBodies", bm_water, material=water_mat, smooth=False))
    else:
        bm_water.free()

    return objs
