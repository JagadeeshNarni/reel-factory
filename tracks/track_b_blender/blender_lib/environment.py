"""Physical sky, atmospheric horizon, and textured courtyard ground (bans flat void backgrounds)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib.materials import make_weathered_stone
from blender_lib.safe_bpy import link_bmesh_object


def setup_sky_and_atmosphere(
    scene: bpy.types.Scene,
    style: str = "explainer_3d",
) -> None:
    """Configure Nishita physical sky or golden-hour gradient world (never flat void)."""
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ReelFactoryWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")

    try:
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "NISHITA"
        if style == "mythology_3d":
            sky.sun_elevation = math.radians(14.0)
            sky.sun_rotation = math.radians(38.0)
            sky.air_density = 1.6
            sky.dust_density = 2.2
            bg.inputs["Strength"].default_value = 0.65
        else:
            sky.sun_elevation = math.radians(28.0)
            sky.sun_rotation = math.radians(52.0)
            sky.air_density = 1.2
            sky.dust_density = 1.1
            bg.inputs["Strength"].default_value = 0.55
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    except Exception:
        # Clean golden-hour / studio vertical gradient fallback
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        if style == "mythology_3d":
            ramp.color_ramp.elements[0].color = (0.36, 0.16, 0.08, 1.0)
            ramp.color_ramp.elements[1].color = (0.06, 0.08, 0.18, 1.0)
        else:
            ramp.color_ramp.elements[0].color = (0.14, 0.22, 0.34, 1.0)
            ramp.color_ramp.elements[1].color = (0.03, 0.05, 0.11, 1.0)
        bg.inputs["Strength"].default_value = 1.0
        nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])

    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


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
) -> bpy.types.Object:
    """Apply physical sky + horizon ground plane + warm rim sunlight."""
    setup_sky_and_atmosphere(scene, style=style)
    ground = build_horizon_courtyard(style=style, ground_z=ground_z)

    # Warm directional sun rim light for crisp soft shadows
    sun_data = bpy.data.lights.new("EnvSun_Data", type="SUN")
    sun_data.energy = 2.6 if style == "mythology_3d" else 2.2
    sun_data.color = (1.0, 0.84, 0.62) if style == "mythology_3d" else (0.95, 0.97, 1.0)
    sun_data.angle = math.radians(3.5)
    sun_obj = bpy.data.objects.new("EnvSun", sun_data)
    sun_obj.rotation_euler = (math.radians(52), math.radians(12), math.radians(38))
    scene.collection.objects.link(sun_obj)
    return ground
