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
    hdri_dir = root / "assets" / "env" / "hdri"
    if not hdri_dir.exists():
        return None
    for ext in (".hdr", ".exr"):
        cand = hdri_dir / f"{preset}{ext}"
        if cand.is_file() and cand.stat().st_size > 10_000:
            return cand
    # Fall back to any cached HDRI in assets/env/hdri/
    for ext in ("*.hdr", "*.exr"):
        matches = sorted(hdri_dir.glob(ext))
        if matches:
            return matches[0]
    return None


def setup_sky_and_atmosphere(
    scene: bpy.types.Scene,
    style: str = "explainer_3d",
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
) -> None:
    """Attach a cached Poly Haven CC0 HDRI sky or Nishita physical sun-sky (never flat void)."""
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ReelFactoryWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")

    hdri_path = _find_cached_hdri(hdri_preset, repo_root=repo_root)
    if hdri_path is not None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(28.0))
        env_tex = nt.nodes.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(str(hdri_path), check_existing=True)
        bg.inputs["Strength"].default_value = 1.15
        nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env_tex.inputs["Vector"])
        nt.links.new(env_tex.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        return

    try:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        if style == "mythology_3d":
            sky.sun_elevation = math.radians(16.0)
            sky.sun_rotation = math.radians(38.0)
            sky.air_density = 1.4
            sky.dust_density = 1.6
            bg.inputs["Strength"].default_value = 0.72
        else:
            sky.sun_elevation = math.radians(28.0)
            sky.sun_rotation = math.radians(52.0)
            sky.air_density = 1.1
            sky.dust_density = 1.0
            bg.inputs["Strength"].default_value = 0.65
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    except Exception:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (0.45, 0.58, 0.78, 1.0)
        ramp.color_ramp.elements[1].color = (0.12, 0.28, 0.55, 1.0)
        bg.inputs["Strength"].default_value = 1.0
        nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])

    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def _configure_cinematic_color_and_bloom(scene: bpy.types.Scene) -> None:
    """Enable AgX Medium High Contrast, EEVEE AO/shadows, and subtle compositor glare for fire/divine glow."""
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.1

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True

    try:
        scene.use_nodes = True
        nt = scene.node_tree
        if nt is not None:
            rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
            comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
            if rl and comp:
                glare = nt.nodes.new("CompositorNodeGlare")
                glare.glare_type = "FOG_GLOW"
                glare.threshold = 1.4
                glare.size = 7
                nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
                nt.links.new(glare.outputs["Image"], comp.inputs["Image"])
    except Exception:
        pass


def build_horizon_courtyard(
    style: str = "explainer_3d",
    ground_z: float = -1.65,
) -> bpy.types.Object:
    """Create a large weathered stone courtyard plane extending toward the horizon."""
    bm = bmesh.new()
    bmesh.ops.create_grid(
        bm,
        x_segments=12,
        y_segments=12,
        size=45.0,
        matrix=Matrix.Translation((0.0, 0.0, ground_z)),
    )
    if style == "mythology_3d":
        mat = make_weathered_stone(
            "CourtyardSandstone", "#7A5B42", "#3D2B1F", bump_strength=0.30, scale=14.0
        )
    else:
        mat = make_weathered_stone(
            "StudioFloorSlate", "#3A4659", "#1B2230", bump_strength=0.18, scale=12.0
        )
    return link_bmesh_object("HorizonCourtyard", bm, material=mat, smooth=False)


def setup_environment(
    scene: bpy.types.Scene,
    style: str = "explainer_3d",
    ground_z: float = -1.65,
    hdri_preset: str = "golden_hour",
    repo_root: Path | None = None,
) -> bpy.types.Object:
    """Apply Poly Haven HDRI sky (or Nishita fallback) + courtyard ground + warm rim sun + AgX contrast."""
    setup_sky_and_atmosphere(scene, style=style, hdri_preset=hdri_preset, repo_root=repo_root)
    _configure_cinematic_color_and_bloom(scene)
    ground = build_horizon_courtyard(style=style, ground_z=ground_z)

    sun_data = bpy.data.lights.new("EnvSun_Data", type="SUN")
    sun_data.energy = 2.8 if style == "mythology_3d" else 2.2
    sun_data.color = (1.0, 0.86, 0.66) if style == "mythology_3d" else (0.95, 0.97, 1.0)
    sun_data.angle = math.radians(3.0)
    sun_obj = bpy.data.objects.new("EnvSun", sun_data)
    sun_obj.rotation_euler = (math.radians(48), math.radians(14), math.radians(40))
    scene.collection.objects.link(sun_obj)
    return ground
