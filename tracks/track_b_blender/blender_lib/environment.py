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


def setup_sky_and_atmosphere(
    scene: bpy.types.Scene,
    style: str = "explainer_3d",
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
) -> None:
    """Attach a cached Poly Haven CC0 HDRI sky or Nishita physical sun-sky driven by lighting_mood."""
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ReelFactoryWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")

    mapped_preset = MOOD_HDRI_MAP.get(hdri_preset, "golden_hour")
    strength = MOOD_WORLD_STRENGTH.get(hdri_preset, 1.0)
    hdri_path = _find_cached_hdri(mapped_preset, repo_root=repo_root)
    if hdri_path is not None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(28.0))
        env_tex = nt.nodes.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(str(hdri_path), check_existing=True)
        bg.inputs["Strength"].default_value = strength
        nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env_tex.inputs["Vector"])
        nt.links.new(env_tex.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        return

    try:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        sky.sun_elevation = math.radians(14.0 if "night" in hdri_preset or "indoor" in hdri_preset else 24.0)
        sky.sun_rotation = math.radians(42.0)
        sky.air_density = 1.2
        sky.dust_density = 1.3
        bg.inputs["Strength"].default_value = max(0.15, strength * 0.65)
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    except Exception:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.35, 0.48, 0.68, 1.0)
        ramp.color_ramp.elements[1].color = (0.08, 0.16, 0.34, 1.0)
        bg.inputs["Strength"].default_value = strength
        nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])

    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def _configure_cinematic_color_and_bloom(scene: bpy.types.Scene) -> None:
    """Enable AgX Medium High Contrast, calibrated exposure (-0.22), EEVEE raytracing/AO/shadows,
    and compositor Fog Glow (threshold 1.8 so only fire/lamps/gold glow).
    """
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = -0.22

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
                glare.threshold = 1.8
                glare.size = 7
                nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
                nt.links.new(glare.outputs["Image"], comp.inputs["Image"])
    except Exception:
        pass


def build_horizon_courtyard(
    style: str = "explainer_3d",
    ground_z: float = 0.0,
) -> bpy.types.Object:
    """Create a large metric weathered stone courtyard plane (360m) extending toward the horizon."""
    bm = bmesh.new()
    bmesh.ops.create_grid(
        bm,
        x_segments=12,
        y_segments=12,
        size=360.0,
        matrix=Matrix.Translation((0.0, 0.0, ground_z)),
    )
    if style == "mythology_3d":
        mat = make_weathered_stone(
            "CourtyardSandstone", "#7A624B", "#3E2F23", bump_strength=0.28, scale=4.0
        )
    else:
        mat = make_weathered_stone(
            "StudioFloorSlate", "#3A4659", "#1B2230", bump_strength=0.18, scale=6.0
        )
    return link_bmesh_object("HorizonCourtyard", bm, material=mat, smooth=False)


def setup_environment(
    scene: bpy.types.Scene,
    style: str = "explainer_3d",
    ground_z: float = 0.0,
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
) -> bpy.types.Object:
    """Apply Poly Haven HDRI sky (from common-assets/env/) + metric courtyard + warm rim sun + AgX cinema."""
    setup_sky_and_atmosphere(scene, style=style, hdri_preset=hdri_preset, repo_root=repo_root)
    _configure_cinematic_color_and_bloom(scene)
    ground = build_horizon_courtyard(style=style, ground_z=ground_z)

    sun_data = bpy.data.lights.new("EnvSun_Data", type="SUN")
    sun_data.energy = 2.6 if style == "mythology_3d" else 2.2
    sun_data.color = (1.0, 0.85, 0.64) if style == "mythology_3d" else (0.95, 0.97, 1.0)
    sun_data.angle = math.radians(2.8)
    sun_obj = bpy.data.objects.new("EnvSun", sun_data)
    sun_obj.rotation_euler = (math.radians(48), math.radians(14), math.radians(40))
    scene.collection.objects.link(sun_obj)
    return ground
