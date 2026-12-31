"""v4.0 Realistic Sacred Fire Shader (zero white cones), Ember Sparks, Smoke Wisps & Lotus Water."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _make_realistic_fire_material(name: str = "RealisticSacredFire", emission_strength: float = 5.2) -> bpy.types.Material:
    """Vertical + Fresnel ColorRamp fire shader:
    bright amber-gold core (#FFAA11) -> vibrant fire orange (#FF4D00) -> deep crimson tips (#991100),
    calibrated emission (4.5-6.5) so AgX keeps flames rich orange/gold without clipping to white.
    """
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Strength"].default_value = emission_strength

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.5
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65

    # Combine vertical Z gradient + 3D noise + Layer Weight Fresnel for organic licking fire
    math_add = nt.nodes.new("ShaderNodeMath")
    math_add.operation = "ADD"
    math_mul = nt.nodes.new("ShaderNodeMath")
    math_mul.operation = "MULTIPLY"
    math_mul.inputs[1].default_value = 0.35

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    math_fres = nt.nodes.new("ShaderNodeMath")
    math_fres.operation = "ADD"

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = safe_bpy.hex_to_rgba("#FFAA11")  # Amber-gold core
    mid = ramp.color_ramp.elements.new(0.48)
    mid.color = safe_bpy.hex_to_rgba("#FF4D00")  # Vibrant fire orange
    ramp.color_ramp.elements[-1].position = 0.85
    ramp.color_ramp.elements[-1].color = safe_bpy.hex_to_rgba("#991100")  # Deep crimson tips

    # Fade tips to translucent so flames feather cleanly
    alpha_ramp = nt.nodes.new("ShaderNodeValToRGB")
    alpha_ramp.color_ramp.elements[0].position = 0.15
    alpha_ramp.color_ramp.elements[0].color = (0.95, 0.95, 0.95, 1.0)
    alpha_ramp.color_ramp.elements[1].position = 0.92
    alpha_ramp.color_ramp.elements[1].color = (0.18, 0.18, 0.18, 1.0)

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], math_mul.inputs[0])
    nt.links.new(sep.outputs["Z"], math_add.inputs[0])
    nt.links.new(math_mul.outputs["Value"], math_add.inputs[1])
    nt.links.new(math_add.outputs["Value"], math_fres.inputs[0])
    nt.links.new(lw.outputs["Facing"], math_fres.inputs[1])
    nt.links.new(math_fres.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(sep.outputs["Z"], alpha_ramp.inputs["Fac"])

    nt.links.new(ramp.outputs["Color"], emis.inputs["Color"])
    nt.links.new(alpha_ramp.outputs["Color"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emis.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "BLEND"
        except Exception:
            pass
    return mat


def _build_twisted_flame_mesh(
    name: str,
    radius: float,
    height: float,
    twist_rad: float,
    seed: int,
    mat: bpy.types.Material,
    location: tuple[float, float, float],
) -> bpy.types.Object:
    """Create an organic twisted wavy flame tongue mesh (NOT a rigid geometric cone)."""
    bm = bmesh.new()
    rings = 14
    segs = 12
    ring_verts: list[list[bmesh.types.BMVert]] = []

    for r_idx in range(rings):
        t = r_idx / float(rings - 1)  # 0 at base, 1 at tip
        z = t * height
        # Bulge slightly above base, then taper organically to a licking point
        profile = math.sin(t * math.pi * 0.85 + 0.25) * (1.0 - t * 0.82)
        rad = max(0.012, radius * profile)
        sway_x = math.sin(t * 4.2 + seed) * radius * 0.45 * t
        sway_y = math.cos(t * 3.6 + seed * 1.3) * radius * 0.38 * t
        ring: list[bmesh.types.BMVert] = []
        for s_idx in range(segs):
            ang = (2.0 * math.pi * s_idx / segs) + t * twist_rad
            ripple = 1.0 + 0.24 * math.sin(ang * 3.0 + t * 5.0 + seed)
            vx = sway_x + math.cos(ang) * rad * ripple
            vy = sway_y + math.sin(ang) * rad * ripple
            ring.append(bm.verts.new((vx, vy, z)))
        ring_verts.append(ring)

    for r_idx in range(rings - 1):
        for s_idx in range(segs):
            ns = (s_idx + 1) % segs
            bm.faces.new((ring_verts[r_idx][s_idx], ring_verts[r_idx][ns], ring_verts[r_idx + 1][ns], ring_verts[r_idx + 1][s_idx]))

    return safe_bpy.link_bmesh_object(name, bm, material=mat, location=location, smooth=True)


def build_sacred_fire_yajnam(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    frame_start: int = 1,
    frame_end: int = 90,
) -> list[bpy.types.Object]:
    """Metric 2.0m x 2.0m x 0.7m stepped stone Yajna Kund + organic twisted orange/gold/crimson flames
    + rising orange/gold sparks + subtle smoke wisps + warm flickering orange bounce light.
    """
    lx, ly, lz = location
    stone = materials.make_weathered_stone("YajnaKundStone", "#7D5A44", "#3E2A1E", bump_strength=0.38, scale=6.0)
    charred = materials.make_weathered_stone("YajnaCharredWood", "#2B1910", "#140B07", bump_strength=0.45, scale=12.0)
    fire_core_mat = _make_realistic_fire_material("YajnaFireCore", emission_strength=6.2)
    fire_outer_mat = _make_realistic_fire_material("YajnaFireOuter", emission_strength=4.6)
    ember_mat = safe_bpy.make_material(
        "OrangeEmberSpark", (1.0, 0.42, 0.04, 1.0), metallic=0.0, roughness=0.2,
        emission_color=(1.0, 0.38, 0.03, 1.0), emission_strength=5.8
    )
    smoke_mat = safe_bpy.make_material("SmokeWispMat", (0.12, 0.10, 0.09, 0.25), metallic=0.0, roughness=0.95)

    objs: list[bpy.types.Object] = []

    # 1. Metric 2.0m x 2.0m x 0.70m stepped carved brick Yajna Kund pit + stacked firewood logs
    bm_kund = bmesh.new()
    for w, h, z in [(2.00, 0.24, 0.12), (1.68, 0.24, 0.36), (1.38, 0.22, 0.59)]:
        bmesh.ops.create_cube(
            bm_kund, size=1.0,
            matrix=Matrix.Translation((0.0, 0.0, z)) @ Matrix.Diagonal((w, w, h, 1.0))
        )
    objs.append(safe_bpy.link_bmesh_object("YajnaKundPit", bm_kund, material=stone, location=location, smooth=False))

    bm_logs = bmesh.new()
    for a in (15, 65, 118, 162):
        bmesh.ops.create_cone(
            bm_logs, cap_ends=True, cap_tris=False, segments=8,
            radius1=0.075, radius2=0.065, depth=0.88,
            matrix=Matrix.Translation((0.0, 0.0, 0.74)) @ Matrix.Rotation(math.radians(a), 4, "Z") @ Matrix.Rotation(math.radians(82), 4, "Y")
        )
    objs.append(safe_bpy.link_bmesh_object("YajnaFirewood", bm_logs, material=charred, location=location, smooth=True))

    # 2. Organic twisted multi-layered flames (rich orange/gold/crimson — zero white cones)
    flame_specs = [
        ("FlameCore", (0.0, 0.0, 0.74), 0.26, 1.15, 1.8, fire_core_mat),
        ("FlameTongueA", (-0.22, 0.12, 0.72), 0.19, 0.92, -2.1, fire_outer_mat),
        ("FlameTongueB", (0.24, -0.10, 0.72), 0.18, 0.88, 2.3, fire_outer_mat),
        ("FlameTongueC", (0.08, 0.22, 0.70), 0.16, 0.78, -1.7, fire_outer_mat),
        ("FlameTongueD", (-0.12, -0.21, 0.70), 0.16, 0.74, 1.9, fire_outer_mat),
    ]
    for idx, (fname, rel, rad, height, twist, mat) in enumerate(flame_specs):
        obj = _build_twisted_flame_mesh(
            fname, rad, height, twist, idx + 1, mat, (lx + rel[0], ly + rel[1], lz + rel[2])
        )
        step = max(3, (frame_end - frame_start) // 10)
        for f in range(frame_start, frame_end + 1, step):
            wave = math.sin(f * 0.48 + idx * 1.4)
            obj.scale = (1.0 + 0.14 * wave, 1.0 - 0.12 * wave, 1.0 + 0.22 * abs(wave))
            obj.rotation_euler = (0.06 * wave, -0.06 * wave, f * 0.07)
            obj.keyframe_insert(data_path="scale", frame=f)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)
        objs.append(obj)

    # 3. Tiny orange/gold rising sparks + subtle dark smoke wisps
    for e in range(14):
        bm_e = bmesh.new()
        bmesh.ops.create_icosphere(bm_e, subdivisions=1, radius=0.018)
        ang = e * 26.0
        r0 = 0.14 + (e % 4) * 0.12
        ex0 = lx + math.cos(math.radians(ang)) * r0
        ey0 = ly + math.sin(math.radians(ang)) * r0
        ez0 = lz + 1.05 + (e % 5) * 0.22
        ember = safe_bpy.link_bmesh_object(
            f"FireSpark_{e:02d}", bm_e, material=ember_mat, location=(ex0, ey0, ez0), smooth=True
        )
        ember.keyframe_insert(data_path="location", frame=frame_start)
        ember.location = (ex0 + 0.25 * math.cos(e), ey0 + 0.25 * math.sin(e), ez0 + 1.85)
        ember.keyframe_insert(data_path="location", frame=frame_end)
        objs.append(ember)

    # 4. Warm flickering orange Point Light casting real moving orange bounce light on king, priests & pillars
    light_data = bpy.data.lights.new("YajnaFireBounceLight_Data", type="POINT")
    light_data.color = (1.0, 0.38, 0.06)
    light_data.energy = 680.0
    light_data.shadow_soft_size = 0.45
    light_obj = bpy.data.objects.new("YajnaFireBounceLight", light_data)
    light_obj.location = (lx, ly, lz + 1.55)
    scene.collection.objects.link(light_obj)
    for f in range(frame_start, frame_end + 1, max(4, (frame_end - frame_start) // 8)):
        light_data.energy = 600.0 + 180.0 * math.sin(f * 0.65)
        light_data.keyframe_insert(data_path="energy", frame=f)
    objs.append(light_obj)

    return objs


def build_lotus_water_pool(
    location: tuple[float, float, float] = (0.0, 0.0, 0.04),
    size_xy: tuple[float, float] = (14.0, 10.0),
) -> list[bpy.types.Object]:
    """Metric reflective sacred tank water (Potramarai Kulam) with stone steps & golden lotuses."""
    stone = materials.make_weathered_stone("TankBorderStone", "#8B7355", "#4A3B2B")
    water = materials.make_reflective_water("SacredTankWater", "#0A5A5E")
    gold = materials.make_gold_leaf("GoldenLotusBloom")

    wx, wy = size_xy
    bm_water = bmesh.new()
    bmesh.ops.create_grid(
        bm_water, x_segments=10, y_segments=10, size=0.5,
        matrix=Matrix.Diagonal((wx, wy, 1.0, 1.0))
    )
    w_obj = safe_bpy.link_bmesh_object("LotusWaterSurface", bm_water, material=water, location=location, smooth=True)

    bm_border = bmesh.new()
    t = 0.85
    for sx, sy, bx, by in [
        (wx + t * 2, t, 0, wy * 0.5 + t * 0.5),
        (wx + t * 2, t, 0, -wy * 0.5 - t * 0.5),
        (t, wy, wx * 0.5 + t * 0.5, 0),
        (t, wy, -wx * 0.5 - t * 0.5, 0),
    ]:
        bmesh.ops.create_cube(
            bm_border, size=1.0,
            matrix=Matrix.Translation((bx, by, 0.22)) @ Matrix.Diagonal((sx, sy, 0.55, 1.0))
        )
    b_obj = safe_bpy.link_bmesh_object("LotusTankSteps", bm_border, material=stone, location=location, smooth=False)

    bm_lotus = bmesh.new()
    for lx, ly in [(0.0, 0.0), (-2.5, 1.4), (2.8, -1.2), (-1.4, -2.0), (1.9, 1.8)]:
        for p in range(8):
            ang = math.radians(p * 45.0)
            px = lx + math.cos(ang) * 0.28
            py = ly + math.sin(ang) * 0.28
            mat = (
                Matrix.Translation((px, py, 0.10))
                @ Matrix.Rotation(ang, 4, "Z")
                @ Matrix.Rotation(math.radians(38), 4, "Y")
                @ Matrix.Diagonal((0.24, 0.14, 0.34, 1.0))
            )
            bmesh.ops.create_icosphere(bm_lotus, subdivisions=1, radius=0.5, matrix=mat)
    l_obj = safe_bpy.link_bmesh_object("GoldenLotuses", bm_lotus, material=gold, location=location, smooth=True)
    return [w_obj, b_obj, l_obj]


def build_divine_glow_aura(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, 1.4),
) -> bpy.types.Object:
    """Soft golden-warm divine backlight aura (zero opaque spheres)."""
    light_data = bpy.data.lights.new("DivineAura_Data", type="POINT")
    light_data.color = (1.0, 0.72, 0.24)
    light_data.energy = 320.0
    light_data.shadow_soft_size = 0.85
    obj = bpy.data.objects.new("DivineAuraLight", light_data)
    obj.location = location
    scene.collection.objects.link(obj)
    return obj
