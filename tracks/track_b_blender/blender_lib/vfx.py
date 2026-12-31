"""Real animated VFX for Blender 5.3 EEVEE: sacred Yajnam fire, rising embers, reflective lotus water, divine glow."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def build_sacred_fire_yajnam(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, -1.65),
    frame_start: int = 1,
    frame_end: int = 90,
) -> list[bpy.types.Object]:
    """Stepped stone Yajna Kund + animated flickering multi-layer flames + rising embers + warm flickering point light."""
    lx, ly, lz = location
    stone = materials.make_weathered_stone("YajnaKundStone", "#7D5A44", "#3E2A1E", bump_strength=0.35)
    inner_flame_mat = safe_bpy.make_material(
        "FlameCoreMat", (1.0, 0.92, 0.45, 1.0), metallic=0.0, roughness=0.1,
        emission_color=(1.0, 0.85, 0.30, 1.0), emission_strength=14.0
    )
    outer_flame_mat = safe_bpy.make_material(
        "FlameOuterMat", (1.0, 0.35, 0.04, 1.0), metallic=0.0, roughness=0.15,
        emission_color=(1.0, 0.32, 0.03, 1.0), emission_strength=8.5
    )

    objs: list[bpy.types.Object] = []

    # Stepped carved brick/stone Yajna Kund pit
    bm_kund = bmesh.new()
    for step, (w, h, z) in enumerate([(1.75, 0.22, 0.11), (1.42, 0.20, 0.31), (1.12, 0.18, 0.49)]):
        bmesh.ops.create_cube(
            bm_kund, size=1.0,
            matrix=Matrix.Translation((0.0, 0.0, z)) @ Matrix.Diagonal((w, w, h, 1.0))
        )
    objs.append(safe_bpy.link_bmesh_object("YajnaKundPit", bm_kund, material=stone, location=location, smooth=False))

    # Multi-layered animated flame tongues (keyframed flicker)
    flame_specs = [
        ("FlameCore", (0.0, 0.0, 0.62), 0.22, 0.95, inner_flame_mat),
        ("FlameTongueA", (-0.18, 0.10, 0.58), 0.15, 0.72, outer_flame_mat),
        ("FlameTongueB", (0.19, -0.09, 0.58), 0.14, 0.68, outer_flame_mat),
        ("FlameTongueC", (0.06, 0.18, 0.56), 0.13, 0.60, outer_flame_mat),
        ("FlameTongueD", (-0.09, -0.17, 0.56), 0.12, 0.56, outer_flame_mat),
    ]
    for idx, (fname, rel, rad, height, mat) in enumerate(flame_specs):
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=False, segments=10,
            radius1=rad, radius2=0.015, depth=height,
            matrix=Matrix.Translation((0.0, 0.0, height * 0.45))
        )
        obj = safe_bpy.link_bmesh_object(
            fname, bm, material=mat, location=(lx + rel[0], ly + rel[1], lz + rel[2]), smooth=True
        )
        step = max(3, (frame_end - frame_start) // 10)
        for f in range(frame_start, frame_end + 1, step):
            wave = math.sin(f * 0.45 + idx * 1.4)
            obj.scale = (1.0 + 0.12 * wave, 1.0 - 0.10 * wave, 1.0 + 0.24 * abs(wave))
            obj.rotation_euler = (0.08 * wave, -0.08 * wave, f * 0.05)
            obj.keyframe_insert(data_path="scale", frame=f)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)
        objs.append(obj)

    # Rising glowing ember sparks
    for e in range(10):
        bm_e = bmesh.new()
        bmesh.ops.create_icosphere(bm_e, subdivisions=1, radius=0.025)
        ang = e * 36.0
        r0 = 0.12 + (e % 3) * 0.11
        ex0 = lx + math.cos(math.radians(ang)) * r0
        ey0 = ly + math.sin(math.radians(ang)) * r0
        ez0 = lz + 0.85 + (e % 4) * 0.18
        ember = safe_bpy.link_bmesh_object(
            f"FireEmber_{e:02d}", bm_e, material=inner_flame_mat, location=(ex0, ey0, ez0), smooth=True
        )
        ember.keyframe_insert(data_path="location", frame=frame_start)
        ember.location = (ex0 + 0.18 * math.cos(e), ey0 + 0.18 * math.sin(e), ez0 + 1.45)
        ember.keyframe_insert(data_path="location", frame=frame_end)
        objs.append(ember)

    # Warm flickering orange Point Light casting real illumination onto surrounding priests/pillars
    light_data = bpy.data.lights.new("YajnaFireLight_Data", type="POINT")
    light_data.color = (1.0, 0.46, 0.10)
    light_data.energy = 320.0
    light_data.shadow_soft_size = 0.35
    light_obj = bpy.data.objects.new("YajnaFireLight", light_data)
    light_obj.location = (lx, ly, lz + 1.25)
    scene.collection.objects.link(light_obj)
    for f in range(frame_start, frame_end + 1, max(4, (frame_end - frame_start) // 8)):
        light_data.energy = 280.0 + 95.0 * math.sin(f * 0.6)
        light_data.keyframe_insert(data_path="energy", frame=f)
    objs.append(light_obj)

    return objs


def build_lotus_water_pool(
    location: tuple[float, float, float] = (0.0, 0.0, -1.62),
    size_xy: tuple[float, float] = (3.4, 2.6),
) -> list[bpy.types.Object]:
    """Reflective sacred tank water with stone stepped border & floating golden lotus blossoms."""
    stone = materials.make_weathered_stone("TankBorderStone", "#8B7355", "#4A3B2B")
    water = materials.make_reflective_water("SacredTankWater", "#0A5A5E")
    gold = materials.make_gold_leaf("GoldenLotusBloom")

    wx, wy = size_xy
    bm_water = bmesh.new()
    bmesh.ops.create_grid(bm_water, x_segments=10, y_segments=10, size=0.5,
                          matrix=Matrix.Diagonal((wx, wy, 1.0, 1.0)))
    w_obj = safe_bpy.link_bmesh_object("LotusWaterSurface", bm_water, material=water, location=location, smooth=True)

    bm_border = bmesh.new()
    t = 0.28
    for sx, sy, bx, by in [(wx + t * 2, t, 0, wy * 0.5 + t * 0.5), (wx + t * 2, t, 0, -wy * 0.5 - t * 0.5),
                           (t, wy, wx * 0.5 + t * 0.5, 0), (t, wy, -wx * 0.5 - t * 0.5, 0)]:
        bmesh.ops.create_cube(
            bm_border, size=1.0,
            matrix=Matrix.Translation((bx, by, 0.08)) @ Matrix.Diagonal((sx, sy, 0.22, 1.0))
        )
    b_obj = safe_bpy.link_bmesh_object("LotusTankSteps", bm_border, material=stone, location=location, smooth=False)

    bm_lotus = bmesh.new()
    for lx, ly in [(0.0, 0.0), (-0.75, 0.45), (0.82, -0.35), (-0.42, -0.58), (0.55, 0.52)]:
        for p in range(8):
            ang = math.radians(p * 45.0)
            px = lx + math.cos(ang) * 0.14
            py = ly + math.sin(ang) * 0.14
            mat = (
                Matrix.Translation((px, py, 0.06))
                @ Matrix.Rotation(ang, 4, "Z")
                @ Matrix.Rotation(math.radians(38), 4, "Y")
                @ Matrix.Diagonal((0.12, 0.07, 0.18, 1.0))
            )
            bmesh.ops.create_icosphere(bm_lotus, subdivisions=1, radius=0.5, matrix=mat)
    l_obj = safe_bpy.link_bmesh_object("GoldenLotuses", bm_lotus, material=gold, location=location, smooth=True)
    return [w_obj, b_obj, l_obj]


def build_divine_glow_aura(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, -0.4),
) -> bpy.types.Object:
    """Soft golden-warm divine backlight aura (zero opaque spheres)."""
    light_data = bpy.data.lights.new("DivineAura_Data", type="POINT")
    light_data.color = (1.0, 0.82, 0.35)
    light_data.energy = 260.0
    light_data.shadow_soft_size = 0.8
    obj = bpy.data.objects.new("DivineAuraLight", light_data)
    obj.location = location
    scene.collection.objects.link(obj)
    return obj
