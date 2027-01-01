"""100% Topic-Agnostic Physically Grounded VFX: create_fire(), create_water(), create_particles()."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib import materials, safe_bpy


def _make_realistic_fire_material(name: str = "RealisticFireMat", emission_strength: float = 5.2) -> bpy.types.Material:
    """Vertical + Fresnel ColorRamp fire shader:
    amber-gold core (#FFAA11) -> vivid fire orange (#FF4D00) -> deep crimson tips (#991100),
    calibrated emission (4.0-7.5) under AgX so flames stay rich orange/gold without clipping to white.
    """
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Strength"].default_value = min(4.2, max(2.8, emission_strength * 0.72))

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.5
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65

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
    # Strict real combustion hues (ZERO pink/magenta AgX shift!)
    ramp.color_ramp.elements[0].position = 0.10
    ramp.color_ramp.elements[0].color = safe_bpy.hex_to_rgba("#FFCC22")
    mid = ramp.color_ramp.elements.new(0.46)
    mid.color = safe_bpy.hex_to_rgba("#FF5500")
    ramp.color_ramp.elements[-1].position = 0.86
    ramp.color_ramp.elements[-1].color = safe_bpy.hex_to_rgba("#B82500")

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
    """Organic twisted wavy flame tongue mesh (strictly bans rigid geometric cones)."""
    bm = bmesh.new()
    rings = 14
    segs = 12
    ring_verts: list[list[bmesh.types.BMVert]] = []

    for r_idx in range(rings):
        t = r_idx / float(rings - 1)
        z = t * height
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


def create_torch_flame(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, 1.6),
    name: str = "TorchFlame",
    scale: float = 1.0,
    frame_start: int = 1,
    frame_end: int = 72,
) -> list[bpy.types.Object]:
    """Slender luminous golden-amber torch flame with soft glow halo & dancing orange Point light."""
    flame_mat = _make_realistic_fire_material(f"{name}_Mat", emission_strength=6.8)
    pole_mat = materials.make_aged_wood(f"{name}_Pole", "#3D2618", "#1E120B")

    bm_pole = bmesh.new()
    bmesh.ops.create_cone(
        bm_pole, cap_ends=True, segments=10,
        radius1=0.045 * scale, radius2=0.065 * scale, depth=1.55 * scale,
        matrix=Matrix.Translation((location[0], location[1], location[2] - 0.78 * scale)),
    )
    pole = safe_bpy.link_bmesh_object(f"{name}_Pole", bm_pole, material=pole_mat, smooth=True)
    tongue = _build_twisted_flame_mesh(
        f"{name}_Tongue", 0.14 * scale, 0.62 * scale, 2.2, 1, flame_mat, location
    )
    ld = bpy.data.lights.new(f"{name}_LightData", type="POINT")
    ld.energy = 320.0 * scale
    ld.color = (1.0, 0.64, 0.24)
    ld.shadow_soft_size = 0.25
    lo = bpy.data.objects.new(f"{name}_Light", ld)
    lo.location = (location[0], location[1], location[2] + 0.35 * scale)
    scene.collection.objects.link(lo)

    for i in range(0, 13):
        t = i / 12.0
        fr = int(round(frame_start + t * max(1, frame_end - frame_start)))
        ld.energy = max(120.0, 320.0 * scale * (1.0 + 0.25 * math.sin(t * 20.0) + 0.12 * math.sin(t * 37.0)))
        ld.keyframe_insert(data_path="energy", frame=fr)
        tongue.scale = (1.0 + 0.08 * math.sin(t * 18.0), 1.0 + 0.08 * math.cos(t * 21.0), 1.0 + 0.14 * math.sin(t * 24.0))
        tongue.keyframe_insert(data_path="scale", frame=fr)
    return [pole, tongue, lo]


def create_fire(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: float = 1.0,
    with_stone_hearth: bool = True,
    frame_start: int = 1,
    frame_end: int = 90,
) -> list[bpy.types.Object]:
    """Universal physically plausible firepit/hearth: optional stone pit + charred logs + organic twisted
    orange/gold/crimson flames + rising sparks + warm flickering orange bounce light.
    """
    lx, ly, lz = location
    s = scale
    stone = materials.make_weathered_stone("FireHearthStone", "#6B5A4C", "#362C24", bump_strength=0.38, scale=6.0)
    charred = materials.make_weathered_stone("CharredLogs", "#2B1910", "#140B07", bump_strength=0.45, scale=12.0)
    fire_core_mat = _make_realistic_fire_material("FireCoreShader", emission_strength=6.2)
    fire_outer_mat = _make_realistic_fire_material("FireOuterShader", emission_strength=4.6)

    objs: list[bpy.types.Object] = []
    base_z = 0.0

    if with_stone_hearth:
        bm_pit = bmesh.new()
        for w, h, z in [(1.90 * s, 0.22 * s, 0.11 * s), (1.55 * s, 0.22 * s, 0.33 * s), (1.26 * s, 0.20 * s, 0.54 * s)]:
            bmesh.ops.create_cube(
                bm_pit, size=1.0,
                matrix=Matrix.Translation((0.0, 0.0, z)) @ Matrix.Diagonal((w, w, h, 1.0))
            )
        objs.append(safe_bpy.link_bmesh_object("FireHearthPit", bm_pit, material=stone, location=location, smooth=False))
        base_z = 0.66 * s

    bm_logs = bmesh.new()
    for a in (15, 65, 118, 162):
        bmesh.ops.create_cone(
            bm_logs, cap_ends=True, cap_tris=False, segments=8,
            radius1=0.07 * s, radius2=0.06 * s, depth=0.85 * s,
            matrix=Matrix.Translation((0.0, 0.0, base_z + 0.06 * s)) @ Matrix.Rotation(math.radians(a), 4, "Z") @ Matrix.Rotation(math.radians(82), 4, "Y")
        )
    objs.append(safe_bpy.link_bmesh_object("FireLogs", bm_logs, material=charred, location=location, smooth=True))

    flame_specs = [
        ("FlameCore", (0.0, 0.0, base_z + 0.06 * s), 0.26 * s, 1.15 * s, 1.8, fire_core_mat),
        ("FlameTongueA", (-0.21 * s, 0.12 * s, base_z + 0.04 * s), 0.19 * s, 0.92 * s, -2.1, fire_outer_mat),
        ("FlameTongueB", (0.22 * s, -0.10 * s, base_z + 0.04 * s), 0.18 * s, 0.88 * s, 2.3, fire_outer_mat),
        ("FlameTongueC", (0.08 * s, 0.21 * s, base_z + 0.02 * s), 0.16 * s, 0.78 * s, -1.7, fire_outer_mat),
        ("FlameTongueD", (-0.12 * s, -0.20 * s, base_z + 0.02 * s), 0.16 * s, 0.74 * s, 1.9, fire_outer_mat),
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

    objs.extend(
        create_particles(
            kind="embers",
            location=(lx, ly, lz + base_z + 0.35 * s),
            count=14,
            frame_start=frame_start,
            frame_end=frame_end,
        )
    )

    light_data = bpy.data.lights.new("FireBounceLight_Data", type="POINT")
    light_data.color = (1.0, 0.38, 0.06)
    light_data.energy = 720.0 * s
    light_data.shadow_soft_size = 0.45 * s
    light_obj = bpy.data.objects.new("FireBounceLight", light_data)
    light_obj.location = (lx, ly, lz + base_z + 0.90 * s)
    scene.collection.objects.link(light_obj)
    for f in range(frame_start, frame_end + 1, max(4, (frame_end - frame_start) // 8)):
        light_data.energy = (640.0 + 180.0 * math.sin(f * 0.65)) * s
        light_data.keyframe_insert(data_path="energy", frame=f)
    objs.append(light_obj)
    return objs


def create_water(
    location: tuple[float, float, float] = (0.0, 0.0, 0.04),
    size_xy: tuple[float, float] = (12.0, 9.0),
    with_stone_border: bool = True,
) -> list[bpy.types.Object]:
    """Reflective animated normal-bump water surface with optional stone border."""
    water = materials.make_reflective_water("WaterSurfaceMat", "#125D66")
    wx, wy = size_xy
    bm_w = bmesh.new()
    bmesh.ops.create_grid(bm_w, x_segments=10, y_segments=10, size=0.5, matrix=Matrix.Diagonal((wx, wy, 1.0, 1.0)))
    objs = [safe_bpy.link_bmesh_object("WaterSurface", bm_w, material=water, location=location, smooth=True)]

    if with_stone_border:
        stone = materials.make_weathered_stone("WaterBorderStone", "#8B7D6B", "#4A4239")
        bm_b = bmesh.new()
        t = 0.75
        for sx, sy, bx, by in [
            (wx + t * 2, t, 0, wy * 0.5 + t * 0.5),
            (wx + t * 2, t, 0, -wy * 0.5 - t * 0.5),
            (t, wy, wx * 0.5 + t * 0.5, 0),
            (t, wy, -wx * 0.5 - t * 0.5, 0),
        ]:
            bmesh.ops.create_cube(
                bm_b, size=1.0,
                matrix=Matrix.Translation((bx, by, 0.20)) @ Matrix.Diagonal((sx, sy, 0.48, 1.0))
            )
        objs.append(safe_bpy.link_bmesh_object("WaterBorder", bm_b, material=stone, location=location, smooth=False))
    return objs


def create_particles(
    kind: str = "embers",
    location: tuple[float, float, float] = (0.0, 0.0, 1.0),
    count: int = 16,
    frame_start: int = 1,
    frame_end: int = 90,
) -> list[bpy.types.Object]:
    """Configurable ambient particles: embers, dust_motes, rain, snow, fireflies, energy_sparks."""
    k = kind.lower()
    palette_map = {
        "embers": ("#FF6611", 5.8, 0.018, 1.8),
        "dust_motes": ("#FFE4B5", 2.0, 0.016, 0.4),
        "fireflies": ("#C8FF44", 6.5, 0.022, 0.8),
        "energy_sparks": ("#38BDF8", 7.0, 0.022, 1.5),
        "snow": ("#F8FAFC", 1.2, 0.032, -2.5),
        "rain": ("#BAE6FD", 1.4, 0.014, -4.5),
    }
    hex_c, strength, radius, dz = palette_map.get(k, ("#FFAA22", 4.5, 0.018, 1.2))
    mat = materials.make_emissive_glow(f"Particle_{k}", hex_c, strength=strength)
    lx, ly, lz = location
    objs: list[bpy.types.Object] = []

    for i in range(count):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=radius)
        ang = i * (360.0 / max(1, count))
        r0 = 0.16 + (i % 5) * (0.14 if k == "embers" else 0.75)
        px = lx + math.cos(math.radians(ang)) * r0
        py = ly + math.sin(math.radians(ang)) * r0
        pz = lz + (i % 5) * 0.25
        p_obj = safe_bpy.link_bmesh_object(f"Particle_{k}_{i:02d}", bm, material=mat, location=(px, py, pz), smooth=True)
        p_obj.keyframe_insert(data_path="location", frame=frame_start)
        p_obj.location = (px + 0.24 * math.cos(i), py + 0.24 * math.sin(i), pz + dz)
        p_obj.keyframe_insert(data_path="location", frame=frame_end)
        objs.append(p_obj)
    return objs


def create_point_glow(
    scene: bpy.types.Scene,
    location: tuple[float, float, float] = (0.0, 0.0, 1.6),
    color: tuple[float, float, float] = (1.0, 0.76, 0.32),
    energy: float = 300.0,
) -> bpy.types.Object:
    """Soft ambient rim/backlight point glow."""
    ld = bpy.data.lights.new("AmbientGlow_Data", type="POINT")
    ld.color = color
    ld.energy = energy
    ld.shadow_soft_size = 0.8
    obj = bpy.data.objects.new("AmbientGlowLight", ld)
    obj.location = location
    scene.collection.objects.link(obj)
    return obj
