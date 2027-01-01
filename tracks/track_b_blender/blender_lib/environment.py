"""Physical sky, atmospheric horizon, and textured courtyard ground (bans flat void backgrounds)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from pathlib import Path

from blender_lib.materials import make_weathered_stone
from blender_lib.safe_bpy import link_bmesh_object


def _find_cached_hdri(preset: str, repo_root: Path | None = None) -> Path | None:
    root = repo_root or Path(__file__).resolve().parent.parent.parent.parent
    for hdri_dir in (root / "common-assets" / "env" / "hdri", root / "assets" / "env" / "hdri"):
        if not hdri_dir.exists():
            continue
        for ext in (".hdr", ".exr"):
            cand = hdri_dir / f"{preset}{ext}"
            if cand.is_file() and cand.stat().st_size > 10_000:
                return cand
        for ext in ("*.hdr", "*.exr"):
            matches = sorted(hdri_dir.glob(ext))
            if matches:
                return matches[0]
    return None


MOOD_HDRI_MAP = {
    "golden_hour": "golden_hour",
    "bright_day": "clear_daylight",
    "clear_daylight": "clear_daylight",
    "overcast_moody": "mountain_dusk",
    "blue_hour": "mountain_dusk",
    "mountain_dusk": "mountain_dusk",
    "night_moonlit": "night_stars",
    "night_neon": "night_stars",
    "night_stars": "night_stars",
    "indoor_warm_fire": "mountain_dusk",
    "indoor_dramatic": "mountain_dusk",
}

MOOD_WORLD_STRENGTH = {
    "golden_hour": 1.10,
    "bright_day": 1.25,
    "clear_daylight": 1.25,
    "overcast_moody": 0.70,
    "blue_hour": 0.45,
    "mountain_dusk": 0.65,
    "night_moonlit": 0.22,
    "night_neon": 0.18,
    "night_stars": 0.20,
    "indoor_warm_fire": 0.15,
    "indoor_dramatic": 0.14,
}


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    h = (hex_color or "#808080").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (0.5, 0.5, 0.5)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _merge_render_3d(art_direction: dict | None, beat_override: dict | None = None) -> dict:
    base = dict((art_direction or {}).get("render_3d") or {})
    if beat_override:
        for k, v in beat_override.items():
            if v is not None:
                base[k] = v
    return base


def setup_sky_and_atmosphere(
    scene: bpy.types.Scene,
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
    render_3d: dict | None = None,
) -> None:
    """Attach a cached Poly Haven CC0 HDRI sky or Nishita physical sun-sky driven by render_3d."""
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ReelFactoryWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")

    r3d = render_3d or {}
    hdri_query = str(r3d.get("hdri_search_query") or hdri_preset)
    mapped_preset = MOOD_HDRI_MAP.get(hdri_preset, MOOD_HDRI_MAP.get(hdri_query, hdri_preset))
    strength = MOOD_WORLD_STRENGTH.get(hdri_preset, 0.9)
    fog_hex = r3d.get("fog_color_hex")
    amb_hex = r3d.get("ambient_fill_hex")
    sun_elev_deg = float(r3d.get("sun_elevation_deg", 24.0))
    sun_az_deg = float(r3d.get("sun_azimuth_deg", 135.0))
    fog_density = float(r3d.get("fog_density", 0.008))

    hdri_path = _find_cached_hdri(mapped_preset, repo_root=repo_root)
    if hdri_path is not None and sun_elev_deg > 18.0:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(sun_az_deg * 0.25))
        env_tex = nt.nodes.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(str(hdri_path), check_existing=True)
        bg.inputs["Strength"].default_value = strength
        nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env_tex.inputs["Vector"])
        nt.links.new(env_tex.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    elif sun_elev_deg <= 16.0 and (fog_hex or amb_hex):
        # Deep starry twilight / dusk indigo-to-horizon-amber sky (matches cinematic night storytelling)
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        c_low = _hex_to_rgb01(fog_hex) if fog_hex else (0.36, 0.22, 0.16)
        c_mid = _hex_to_rgb01(amb_hex) if amb_hex else (0.07, 0.11, 0.24)
        c_top = (c_mid[0] * 0.45, c_mid[1] * 0.48, min(1.0, c_mid[2] * 0.62 + 0.04))
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (*c_low, 1.0)
        mid_el = ramp.color_ramp.elements.new(0.28)
        mid_el.color = (*c_mid, 1.0)
        ramp.color_ramp.elements[-1].position = 0.78
        ramp.color_ramp.elements[-1].color = (*c_top, 1.0)

        # Crisp subtle procedural starfield high above horizon
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 260.0
        star_ramp = nt.nodes.new("ShaderNodeValToRGB")
        star_ramp.color_ramp.elements[0].position = 0.0
        star_ramp.color_ramp.elements[0].color = (1.0, 0.96, 0.88, 1.0)
        star_ramp.color_ramp.elements[1].position = 0.055
        star_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
        star_mask = nt.nodes.new("ShaderNodeValToRGB")
        star_mask.color_ramp.elements[0].position = 0.18
        star_mask.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        star_mask.color_ramp.elements[1].position = 0.45
        star_mask.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
        mul_star = nt.nodes.new("ShaderNodeMix")
        mul_star.data_type = "RGBA"
        mul_star.blend_type = "MULTIPLY"
        mul_star.inputs["Factor"].default_value = 1.0
        add_sky = nt.nodes.new("ShaderNodeMix")
        add_sky.data_type = "RGBA"
        add_sky.blend_type = "ADD"
        add_sky.inputs["Factor"].default_value = 0.85

        bg.inputs["Strength"].default_value = max(0.85, strength * 3.6)
        nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(tex_coord.outputs["Generated"], vor.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        nt.links.new(sep.outputs["Z"], star_mask.inputs["Fac"])
        nt.links.new(vor.outputs["Distance"], star_ramp.inputs["Fac"])
        nt.links.new(star_ramp.outputs["Color"], mul_star.inputs["A"])
        nt.links.new(star_mask.outputs["Color"], mul_star.inputs["B"])
        nt.links.new(ramp.outputs["Color"], add_sky.inputs["A"])
        nt.links.new(mul_star.outputs["Result"], add_sky.inputs["B"])
        nt.links.new(add_sky.outputs["Result"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    else:
        try:
            sky = nt.nodes.new("ShaderNodeTexSky")
            sky.sky_type = "NISHITA"
            sky.sun_elevation = math.radians(max(-5.0, min(85.0, sun_elev_deg)))
            sky.sun_rotation = math.radians(sun_az_deg)
            sky.air_density = 1.2
            sky.dust_density = 1.1 + fog_density * 40.0
            bg.inputs["Strength"].default_value = max(0.35, strength * 0.72)
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        except Exception:
            tex_coord = nt.nodes.new("ShaderNodeTexCoord")
            sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            ramp = nt.nodes.new("ShaderNodeValToRGB")
            c_low = _hex_to_rgb01(fog_hex) if fog_hex else (0.35, 0.40, 0.48)
            c_high = _hex_to_rgb01(amb_hex) if amb_hex else (0.08, 0.12, 0.22)
            ramp.color_ramp.elements[0].color = (*c_low, 1.0)
            ramp.color_ramp.elements[1].color = (*c_high, 1.0)
            bg.inputs["Strength"].default_value = strength
            nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
            nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])

        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Note: Do NOT attach homogeneous VolumeScatter to the infinite World Output in EEVEE,
    # as it absorbs 100% of distant HDRI/Sun light (rendering frames black).
    # Atmospheric haze is handled via sky dust density & subtle horizon gradient tint.


def _configure_cinematic_color_and_bloom(
    scene: bpy.types.Scene,
    render_3d: dict | None = None,
) -> None:
    """Enable AgX look, calibrated exposure, EEVEE raytracing/AO/shadows, and compositor Fog Glow."""
    r3d = render_3d or {}
    agx_look = str(r3d.get("agx_look") or "AgX - Medium High Contrast")
    exposure = float(r3d.get("exposure", -0.18))
    bloom_threshold = float(r3d.get("bloom_threshold", 1.8))

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = agx_look
    except Exception:
        pass
    scene.view_settings.exposure = max(-1.0, min(0.5, exposure))

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True
        if hasattr(scene.eevee, "use_raytracing"):
            try:
                scene.eevee.use_raytracing = True
            except Exception:
                pass

    try:
        scene.use_nodes = True
        nt = scene.node_tree
        if nt is not None:
            rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
            comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
            if rl and comp:
                glare = nt.nodes.new("CompositorNodeGlare")
                glare.glare_type = "FOG_GLOW"
                glare.threshold = max(0.8, min(3.2, bloom_threshold * 0.78))
                glare.size = 8
                nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
                nt.links.new(glare.outputs["Image"], comp.inputs["Image"])
    except Exception:
        pass


def build_horizon_courtyard(
    ground_z: float = 0.0,
    art_direction: dict | None = None,
) -> bpy.types.Object:
    """Create a large metric ground plane (360m) tinted strictly by art_direction.palette.environment_tones."""
    bm = bmesh.new()
    bmesh.ops.create_grid(
        bm,
        x_segments=12,
        y_segments=12,
        size=360.0,
        matrix=Matrix.Translation((0.0, 0.0, ground_z)),
    )
    pal = (art_direction or {}).get("palette") or {}
    env_tones = pal.get("environment_tones") or []
    base_hex = env_tones[0] if len(env_tones) >= 1 else (pal.get("background_dark") or "#555555")
    dark_hex = env_tones[3] if len(env_tones) >= 4 else (pal.get("background_dark") or "#333333")
    r3d = (art_direction or {}).get("render_3d") or {}
    finish = str(r3d.get("material_finish") or "weathered_realistic")
    bump = 0.26 if finish == "weathered_realistic" else (0.12 if finish == "clean_modern" else 0.16)
    mat = make_weathered_stone(
        "HorizonGroundMat", base_hex, dark_hex,
        bump_strength=bump, scale=6.5,
        roughness_base=0.78, ao_distance=1.4, ao_strength=0.58,
        texture_keyword="cobble",
    )
    return link_bmesh_object("HorizonCourtyard", bm, material=mat, smooth=False)


def setup_environment(
    scene: bpy.types.Scene,
    ground_z: float = 0.0,
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
    art_direction: dict | None = None,
    beat_override: dict | None = None,
    style: str = "dynamic",
) -> bpy.types.Object:
    """Apply dynamic sky/HDRI + metric ground + sun + AgX driven strictly by art_direction."""
    r3d = _merge_render_3d(art_direction, beat_override)
    setup_sky_and_atmosphere(scene, hdri_preset=hdri_preset, repo_root=repo_root, render_3d=r3d)
    _configure_cinematic_color_and_bloom(scene, render_3d=r3d)
    ground = build_horizon_courtyard(ground_z=ground_z, art_direction=art_direction)

    sun_data = bpy.data.lights.new("EnvSun_Data", type="SUN")
    sun_data.energy = float(r3d.get("sun_intensity", 2.8))
    sun_data.color = _hex_to_rgb01(str(r3d.get("sun_color_hex", "#F5F2EB")))
    sun_data.angle = math.radians(2.8)
    sun_obj = bpy.data.objects.new("EnvSun", sun_data)
    # Enforce 35-65 deg side raking sun azimuth so buildings show sunlit vs shadow sides
    elev = float(r3d.get("sun_elevation_deg", 30.0))
    azim = float(r3d.get("sun_azimuth_deg", 52.0))
    if abs(azim) < 25.0 or abs(azim - 180.0) < 25.0:
        azim = 52.0
    sun_obj.rotation_euler = (math.radians(90.0 - elev), math.radians(10.0), math.radians(azim))
    scene.collection.objects.link(sun_obj)
    return ground
