"""100% Topic-Agnostic Universal Procedural PBR Material Library for Blender 5.3 EEVEE."""

from __future__ import annotations

import colorsys

import bpy

from blender_lib.safe_bpy import hex_to_rgba


def _new_principled(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return mat, nt, bsdf


def _vary_hex(hex_color: str, seed: int = 0) -> str:
    """Apply subtle per-instance hue/value variation so adjacent buildings/props never look cloned."""
    h = hex_color.lstrip("#")
    if len(h) != 6 or seed == 0:
        return hex_color
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    hue = (hue + ((seed * 37) % 11 - 5) * 0.008) % 1.0
    val = max(0.18, min(0.95, val + ((seed * 23) % 9 - 4) * 0.028))
    sat = max(0.05, min(0.92, sat + ((seed * 17) % 7 - 3) * 0.025))
    nr, ng, nb = colorsys.hsv_to_rgb(hue, sat, val)
    return f"#{int(nr*255):02X}{int(ng*255):02X}{int(nb*255):02X}"


def make_weathered_stone(
    name: str = "WeatheredStone",
    color_a_hex: str = "#8B7D6B",
    color_b_hex: str = "#4A4239",
    bump_strength: float = 0.35,
    scale: float = 8.0,
) -> bpy.types.Material:
    """Weathered stone / masonry with multi-octave procedural noise + bump."""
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


def make_plaster_wall(
    name: str = "PlasterWall",
    base_hex: str = "#DDD3BE",
    variation_seed: int = 0,
) -> bpy.types.Material:
    """Painted plaster / lime wall with subtle weathering & per-instance hue/roughness variation."""
    c_a = _vary_hex(base_hex, variation_seed)
    c_b = _vary_hex(base_hex, variation_seed + 7)
    mat = make_weathered_stone(name, c_a, c_b, bump_strength=0.18, scale=9.0)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.68 + (variation_seed % 4) * 0.05
    return mat


def make_terracotta_roof(name: str = "TerracottaRoof", base_hex: str = "#9E5138", variation_seed: int = 0) -> bpy.types.Material:
    c_a = _vary_hex(base_hex, variation_seed)
    return make_weathered_stone(name, c_a, "#5A2B1D", bump_strength=0.28, scale=14.0)


def make_brushed_metal(name: str = "BrushedMetal", base_hex: str = "#9AA3AD", roughness: float = 0.30) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(base_hex)
    bsdf.inputs["Metallic"].default_value = 0.92
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def make_polished_gold(name: str = "PolishedGold") -> bpy.types.Material:
    """Hammered polished gold / brass PBR shader."""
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
    return mat


def make_aged_wood(name: str = "AgedWood", color_a: str = "#6B4C35", color_b: str = "#3B271A") -> bpy.types.Material:
    return make_weathered_stone(name, color_a, color_b, bump_strength=0.32, scale=12.0)


def make_glass(name: str = "Glass", tint_hex: str = "#CFE8F3") -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(tint_hex)
    bsdf.inputs["Roughness"].default_value = 0.06
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.85
    return mat


def make_asphalt(name: str = "Asphalt") -> bpy.types.Material:
    return make_weathered_stone(name, "#484746", "#272625", bump_strength=0.20, scale=18.0)


def make_soil_grass(name: str = "SoilGrass", color_a: str = "#3C6E47", color_b: str = "#224229") -> bpy.types.Material:
    return make_weathered_stone(name, color_a, color_b, bump_strength=0.34, scale=7.0)


def make_reflective_water(name: str = "ReflectiveWater", tint_hex: str = "#125D66") -> bpy.types.Material:
    """Reflective animated-bump water surface."""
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


def make_fabric(name: str, base_hex: str, silk: bool = False) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(base_hex)
    bsdf.inputs["Metallic"].default_value = 0.12 if silk else 0.02
    bsdf.inputs["Roughness"].default_value = 0.36 if silk else 0.78
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.6 if silk else 0.25
    return mat


def make_emissive_glow(name: str = "WarmEmissive", hex_color: str = "#FF9922", strength: float = 5.5) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    col = hex_to_rgba(hex_color)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Roughness"].default_value = 0.2
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = col
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def make_varied_building_materials(
    palette: list[str] | None = None,
) -> tuple[list[bpy.types.Material], list[bpy.types.Material]]:
    """Generate varied wall & roof PBR shaders driven by an episode's optional building_palette."""
    wall_hexes = palette if palette and len(palette) >= 3 else [
        "#DFD5C3", "#C9A87C", "#8E939B", "#8FA8A4", "#C8B39B", "#BFA099"
    ]
    roof_hexes = ["#9A4F38", "#585E68", "#A87050", "#BEB5A4"]
    walls = [make_plaster_wall(f"BldgWall_{i}", hx, variation_seed=i + 1) for i, hx in enumerate(wall_hexes)]
    roofs = [make_terracotta_roof(f"BldgRoof_{i}", hx, variation_seed=i + 1) for i, hx in enumerate(roof_hexes)]
    return walls, roofs


# Backward-compatible aliases
make_gold_leaf = make_polished_gold
make_town_building_materials = make_varied_building_materials
