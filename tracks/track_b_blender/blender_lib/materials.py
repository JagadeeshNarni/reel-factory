"""Procedural PBR material library for Blender 5.3 EEVEE (zero untextured flat primitives)."""

from __future__ import annotations

import bpy

from blender_lib.safe_bpy import hex_to_rgba


def _new_principled(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return mat, nt, bsdf


def make_weathered_stone(
    name: str = "WeatheredStone",
    color_a_hex: str = "#8B6F52",
    color_b_hex: str = "#4A3A2C",
    bump_strength: float = 0.35,
    scale: float = 8.0,
) -> bpy.types.Material:
    """Weathered sandstone / carved granite with multi-octave procedural noise + bump."""
    mat, nt, bsdf = _new_principled(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = hex_to_rgba(color_b_hex)
    ramp.color_ramp.elements[1].position = 0.76
    ramp.color_ramp.elements[1].color = hex_to_rgba(color_a_hex)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.08

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.72
    return mat


def make_dravidian_stucco(
    name: str = "DravidianStucco",
    palette: list[str] | None = None,
) -> bpy.types.Material:
    """Rich multi-colored Dravidian carved stucco shader (weathered stone relief + vibrant temple pigments)."""
    mat, nt, bsdf = _new_principled(name)
    colors = palette or ["#B8332A", "#D49B2A", "#1E5F74", "#2E6F40", "#E6D5B8"]
    while len(colors) < 5:
        colors.append("#D49B2A")

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 3.2
    vor.feature = "F1"

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba(colors[0])
    for pos, col in ((0.22, colors[1]), (0.44, colors[2]), (0.66, colors[3]), (0.84, colors[4])):
        el = ramp.color_ramp.elements.new(pos)
        el.color = hex_to_rgba(col)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 8.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.45

    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(vor.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = 0.06
    bsdf.inputs["Roughness"].default_value = 0.58
    return mat


def make_town_building_materials() -> tuple[list[bpy.types.Material], list[bpy.types.Material]]:
    """Return realistic South Indian town wall & roof material palettes (never identical orange blocks)."""
    wall_specs = [
        ("TownWall_CreamPlaster", "#DFD3BE", "#A89982"),
        ("TownWall_OchreStucco", "#CFA46B", "#8F6A3B"),
        ("TownWall_SlateStone", "#8B8E94", "#54575C"),
        ("TownWall_FadedTeal", "#8EA9A6", "#566F6C"),
        ("TownWall_WarmSand", "#C8B197", "#8B755D"),
        ("TownWall_MutedRose", "#C29B92", "#87655D"),
    ]
    roof_specs = [
        ("TownRoof_MutedTerracotta", "#9A4B32", "#632B1A"),
        ("TownRoof_WeatheredSlate", "#595E66", "#353940"),
        ("TownRoof_SunbakedClay", "#AD6B48", "#704028"),
        ("TownRoof_LimeFlat", "#C7BCA8", "#8C8270"),
    ]
    walls = [make_weathered_stone(n, a, b, bump_strength=0.22, scale=9.0) for n, a, b in wall_specs]
    roofs = [make_weathered_stone(n, a, b, bump_strength=0.26, scale=12.0) for n, a, b in roof_specs]
    return walls, roofs


def make_reflective_water(
    name: str = "ReflectiveWater",
    tint_hex: str = "#0B5D60",
) -> bpy.types.Material:
    """Reflective sacred tank water shader with gentle procedural ripples."""
    mat, nt, bsdf = _new_principled(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 4.0

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Base Color"].default_value = hex_to_rgba(tint_hex)
    bsdf.inputs["Metallic"].default_value = 0.15
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.8
    return mat


def make_gold_leaf(name: str = "GoldLeaf") -> bpy.types.Material:
    """Rich hammered temple gold leaf PBR shader."""
    mat, nt, bsdf = _new_principled(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 22.0
    noise.inputs["Detail"].default_value = 5.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08

    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Base Color"].default_value = (0.94, 0.66, 0.14, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.94
    bsdf.inputs["Roughness"].default_value = 0.24
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.72, 0.18, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.35
    return mat


def make_temple_lamp_glow(name: str = "TempleLampGlow") -> bpy.types.Material:
    """Warm flickering oil-lamp / sacred fire emissive shader."""
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = (1.0, 0.62, 0.14, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.2
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.58, 0.12, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 7.0
    return mat
