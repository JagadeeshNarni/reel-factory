"""v4.2 Cinematic PBR + Crevice Ambient Occlusion Material Library for Blender 5.3 EEVEE."""

from __future__ import annotations

import colorsys
from pathlib import Path

import bpy

from blender_lib.safe_bpy import hex_to_rgba

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _new_principled(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return mat, nt, bsdf


def _vary_hex(hex_color: str, seed: int = 0) -> str:
    """Apply SUBTLE cohesive value/warmth variation (+/- 6% luminance ONLY, NEVER random hues)."""
    h = (hex_color or "#808080").lstrip("#")
    if len(h) != 6 or seed == 0:
        return hex_color
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    hue, sat, val = colorsys.rgb_to_hsv(r, g, b)
    hue = (hue + ((seed * 13) % 5 - 2) * 0.004) % 1.0
    val = max(0.14, min(0.92, val + ((seed * 19) % 7 - 3) * 0.02))
    sat = max(0.05, min(0.88, sat + ((seed * 11) % 5 - 2) * 0.015))
    nr, ng, nb = colorsys.hsv_to_rgb(hue, sat, val)
    return f"#{int(nr*255):02X}{int(ng*255):02X}{int(nb*255):02X}"


def _wire_crevice_ao(
    nt: bpy.types.NodeTree,
    bsdf: bpy.types.Node,
    color_socket: bpy.types.NodeSocket,
    ao_distance: float = 1.2,
    ao_strength: float = 0.55,
) -> None:
    """Wire mandatory Ambient Occlusion crevice dirt into Base Color via Mix (MULTIPLY)."""
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = ao_distance
    if hasattr(ao, "only_local"):
        ao.only_local = False

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    dark = max(0.22, 1.0 - ao_strength)
    ramp.color_ramp.elements[0].color = (dark, dark * 0.96, dark * 0.92, 1.0)
    ramp.color_ramp.elements[1].position = 0.92
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = ao_strength

    nt.links.new(ao.outputs["AO"], ramp.inputs["Fac"])
    nt.links.new(color_socket, mix.inputs["A"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])


def _find_cached_pbr_texture(keyword: str) -> dict[str, Path] | None:
    """Look for distinct Poly Haven CC0 PBR texture sets in common-assets/env/textures/.
    Prioritizes EXACT folder match so cobblestone is never reused on walls or skyscrapers."""
    tex_root = _REPO_ROOT / "common-assets" / "env" / "textures"
    if not tex_root.is_dir():
        return None
    dirs = [d for d in sorted(tex_root.iterdir()) if d.is_dir()]
    exact = [d for d in dirs if d.name.lower() == keyword.lower()]
    partial = [d for d in dirs if keyword.lower() in d.name.lower() and d not in exact]
    for sub in exact + partial:
        files = list(sub.glob("*.jpg")) + list(sub.glob("*.png"))
        found: dict[str, Path] = {}
        for f in files:
            fl = f.stem.lower()
            if "diff" in fl or "albedo" in fl or "col" in fl:
                found["albedo"] = f
            elif "rough" in fl:
                found["roughness"] = f
            elif "nor" in fl:
                found["normal"] = f
        if "albedo" in found:
            return found
    return None


def make_weathered_stone(
    name: str = "WeatheredStone",
    color_a_hex: str = "#8B7D6B",
    color_b_hex: str = "#4A4239",
    bump_strength: float = 0.28,
    scale: float = 8.0,
    roughness_base: float = 0.72,
    ao_distance: float = 1.25,
    ao_strength: float = 0.58,
    texture_keyword: str | None = "stone",
    tint_strength: float = 0.45,
) -> bpy.types.Material:
    """Weathered stone / masonry with Poly Haven PBR textures (when cached), multi-scale noise,
    roughness variation, subtle bump, AND mandatory crevice Ambient Occlusion."""
    mat, nt, bsdf = _new_principled(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    # Optional real Poly Haven CC0 PBR texture set (Object coords + Box Projection at metric scale)
    pbr_set = _find_cached_pbr_texture(texture_keyword) if texture_keyword else None
    if pbr_set and "albedo" in pbr_set:
        print(f"[materials] Loaded PBR texture for {name}: {pbr_set['albedo'].name}")
        mapping = nt.nodes.new("ShaderNodeMapping")
        tile_s = max(0.20, min(0.55, scale * 0.045))
        mapping.inputs["Scale"].default_value = (tile_s, tile_s, tile_s)
        nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

        tex_alb = nt.nodes.new("ShaderNodeTexImage")
        tex_alb.projection = "BOX"
        tex_alb.projection_blend = 0.25
        tex_alb.image = bpy.data.images.load(str(pbr_set["albedo"]), check_existing=True)
        nt.links.new(mapping.outputs["Vector"], tex_alb.inputs["Vector"])

        tint = nt.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs["Factor"].default_value = tint_strength
        tint.inputs["B"].default_value = hex_to_rgba(color_a_hex)
        nt.links.new(tex_alb.outputs["Color"], tint.inputs["A"])
        _wire_crevice_ao(nt, bsdf, tint.outputs["Result"], ao_distance=ao_distance, ao_strength=ao_strength)

        if "roughness" in pbr_set:
            tex_r = nt.nodes.new("ShaderNodeTexImage")
            tex_r.projection = "BOX"
            tex_r.projection_blend = 0.25
            tex_r.image = bpy.data.images.load(str(pbr_set["roughness"]), check_existing=True)
            tex_r.image.colorspace_settings.name = "Non-Color"
            nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = max(0.22, roughness_base - 0.18)
            mr.inputs["To Max"].default_value = min(0.95, roughness_base + 0.16)
            nt.links.new(tex_r.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = roughness_base

        if "normal" in pbr_set:
            tex_n = nt.nodes.new("ShaderNodeTexImage")
            tex_n.projection = "BOX"
            tex_n.projection_blend = 0.25
            tex_n.image = bpy.data.images.load(str(pbr_set["normal"]), check_existing=True)
            tex_n.image.colorspace_settings.name = "Non-Color"
            nrm = nt.nodes.new("ShaderNodeNormalMap")
            nrm.inputs["Strength"].default_value = max(0.85, min(1.25, bump_strength * 3.4))
            nt.links.new(mapping.outputs["Vector"], tex_n.inputs["Vector"])
            nt.links.new(tex_n.outputs["Color"], nrm.inputs["Color"])
            nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])

        bsdf.inputs["Metallic"].default_value = 0.03
        return mat

    # High-relief metric masonry/stone procedural fallback (Brick mortar courses + macro grime + AO)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.inputs["Scale"].default_value = max(0.6, scale * 0.16)
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Color1"].default_value = hex_to_rgba(color_a_hex)
    brick.inputs["Color2"].default_value = hex_to_rgba(_vary_hex(color_a_hex, 3))
    brick.inputs["Mortar"].default_value = hex_to_rgba(color_b_hex)

    macro_noise = nt.nodes.new("ShaderNodeTexNoise")
    macro_noise.inputs["Scale"].default_value = max(0.35, scale * 0.08)
    macro_noise.inputs["Detail"].default_value = 7.0
    macro_noise.inputs["Roughness"].default_value = 0.65

    micro_noise = nt.nodes.new("ShaderNodeTexNoise")
    micro_noise.inputs["Scale"].default_value = max(1.8, scale * 0.45)
    micro_noise.inputs["Detail"].default_value = 10.0
    micro_noise.inputs["Roughness"].default_value = 0.72

    mix_grime = nt.nodes.new("ShaderNodeMix")
    mix_grime.data_type = "RGBA"
    mix_grime.blend_type = "MULTIPLY"
    mix_grime.inputs["Factor"].default_value = 0.42
    grime_ramp = nt.nodes.new("ShaderNodeValToRGB")
    grime_ramp.color_ramp.elements[0].position = 0.25
    grime_ramp.color_ramp.elements[0].color = (0.58, 0.54, 0.50, 1.0)
    grime_ramp.color_ramp.elements[1].position = 0.78
    grime_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    r_ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_ramp.color_ramp.elements[0].position = 0.20
    r_lo = max(0.30, roughness_base - 0.16)
    r_hi = min(0.95, roughness_base + 0.14)
    r_ramp.color_ramp.elements[0].color = (r_lo, r_lo, r_lo, 1.0)
    r_ramp.color_ramp.elements[1].position = 0.82
    r_ramp.color_ramp.elements[1].color = (r_hi, r_hi, r_hi, 1.0)

    bump_mix = nt.nodes.new("ShaderNodeMath")
    bump_mix.operation = "MULTIPLY_ADD"
    bump_mix.inputs[1].default_value = 0.55

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = max(0.38, min(0.65, bump_strength * 1.4))
    bump.inputs["Distance"].default_value = 0.08

    nt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], macro_noise.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], micro_noise.inputs["Vector"])
    nt.links.new(macro_noise.outputs["Fac"], grime_ramp.inputs["Fac"])
    nt.links.new(brick.outputs["Color"], mix_grime.inputs["A"])
    nt.links.new(grime_ramp.outputs["Color"], mix_grime.inputs["B"])
    nt.links.new(micro_noise.outputs["Fac"], r_ramp.inputs["Fac"])
    nt.links.new(r_ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(brick.outputs["Fac"], bump_mix.inputs[0])
    nt.links.new(micro_noise.outputs["Fac"], bump_mix.inputs[2])
    nt.links.new(bump_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _wire_crevice_ao(nt, bsdf, mix_grime.outputs["Result"], ao_distance=ao_distance, ao_strength=ao_strength)
    bsdf.inputs["Metallic"].default_value = 0.04
    return mat


def make_plaster_wall(
    name: str = "PlasterWall",
    base_hex: str = "#DDD3BE",
    variation_seed: int = 0,
    tint_strength: float = 0.45,
) -> bpy.types.Material:
    """Distinct weathered plaster/sandstone wall (uses plastered_wall, NOT floor cobblestone)."""
    c_a = _vary_hex(base_hex, variation_seed)
    c_b = _vary_hex(base_hex, variation_seed + 3)
    return make_weathered_stone(
        name, c_a, c_b, bump_strength=0.22, scale=8.5,
        roughness_base=0.78, ao_distance=1.2, ao_strength=0.60,
        texture_keyword="plastered_wall", tint_strength=tint_strength,
    )


def make_urban_concrete(
    name: str = "UrbanConcrete",
    base_hex: str = "#3B4048",
    variation_seed: int = 0,
) -> bpy.types.Material:
    """Distinct dark weathered concrete wall for modern/night buildings (NEVER cobblestone)."""
    c_a = _vary_hex(base_hex, variation_seed)
    c_b = _vary_hex(base_hex, variation_seed + 4)
    return make_weathered_stone(
        name, c_a, c_b, bump_strength=0.26, scale=7.5,
        roughness_base=0.74, ao_distance=1.35, ao_strength=0.62, texture_keyword="concrete_wall",
    )


def make_terracotta_roof(name: str = "TerracottaRoof", base_hex: str = "#9E5138", variation_seed: int = 0) -> bpy.types.Material:
    c_a = _vary_hex(base_hex, variation_seed)
    return make_weathered_stone(name, c_a, "#5A2B1D", bump_strength=0.26, scale=14.0, texture_keyword="brick")


def make_brushed_metal(name: str = "BrushedMetal", base_hex: str = "#8E99A6", roughness: float = 0.30) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(base_hex)
    bsdf.inputs["Metallic"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def make_polished_gold(name: str = "PolishedGold") -> bpy.types.Material:
    """Hammered polished brass/gold PBR shader with subtle surface breakup."""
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
    bsdf.inputs["Base Color"].default_value = (0.90, 0.64, 0.16, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.94
    bsdf.inputs["Roughness"].default_value = 0.25
    return mat


def make_aged_wood(name: str = "AgedWood", color_a: str = "#6B4C35", color_b: str = "#3B271A") -> bpy.types.Material:
    return make_weathered_stone(name, color_a, color_b, bump_strength=0.30, scale=12.0, roughness_base=0.76, texture_keyword="wood")


def make_warm_interior_glow(name: str = "WarmInterior", color_hex: str = "#E89B48", strength: float = 2.6) -> bpy.types.Material:
    """Subtle warm interior bounce shader so doorways/windows NEVER render as flat dead-black planes."""
    mat, nt, bsdf = _new_principled(name)
    col = hex_to_rgba(color_hex)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Roughness"].default_value = 0.85
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = col
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def make_glass(name: str = "Glass", tint_hex: str = "#CFE8F3") -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(tint_hex)
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.78
    return mat


def make_asphalt(name: str = "Asphalt", wet: bool = False) -> bpy.types.Material:
    """Dark charcoal asphalt (#14161A) with puddle roughness mask (0.05 wet puddles -> 0.68 damp)."""
    mat, nt, bsdf = _new_principled(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 26.0
    grain.inputs["Detail"].default_value = 10.0
    grain.inputs["Roughness"].default_value = 0.78

    puddle = nt.nodes.new("ShaderNodeTexNoise")
    puddle.inputs["Scale"].default_value = 0.35
    puddle.inputs["Detail"].default_value = 5.0
    puddle.inputs["Roughness"].default_value = 0.55

    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.elements[0].position = 0.25
    col_ramp.color_ramp.elements[0].color = hex_to_rgba("#040507")
    col_ramp.color_ramp.elements[1].position = 0.82
    col_ramp.color_ramp.elements[1].color = hex_to_rgba("#0D1015")

    r_ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_ramp.color_ramp.elements[0].position = 0.44
    r_ramp.color_ramp.elements[0].color = (0.06, 0.06, 0.06, 1.0) if wet else (0.72, 0.72, 0.72, 1.0)
    r_ramp.color_ramp.elements[1].position = 0.60
    r_ramp.color_ramp.elements[1].color = (0.72, 0.72, 0.72, 1.0) if wet else (0.90, 0.90, 0.90, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.04

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.08
    hsv.inputs["Value"].default_value = 0.14

    nt.links.new(tex_coord.outputs["Object"], grain.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], puddle.inputs["Vector"])
    nt.links.new(grain.outputs["Fac"], col_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(puddle.outputs["Fac"], r_ramp.inputs["Fac"])
    nt.links.new(r_ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _wire_crevice_ao(nt, bsdf, hsv.outputs["Color"], ao_distance=0.9, ao_strength=0.45)
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.18 if wet else 0.10
    if wet and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.04
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    return mat


def make_soil_grass(name: str = "SoilGrass", color_a: str = "#3C6E47", color_b: str = "#224229") -> bpy.types.Material:
    return make_weathered_stone(name, color_a, color_b, bump_strength=0.30, scale=7.0, texture_keyword="sand")


def make_reflective_water(name: str = "ReflectiveWater", tint_hex: str = "#164A58") -> bpy.types.Material:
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
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["Roughness"].default_value = 0.08
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.85
    return mat


def make_fabric(name: str, base_hex: str, silk: bool = False) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    _wire_crevice_ao(nt, bsdf, _make_color_node(nt, hex_to_rgba(base_hex)), ao_distance=0.5, ao_strength=0.40)
    bsdf.inputs["Metallic"].default_value = 0.10 if silk else 0.02
    bsdf.inputs["Roughness"].default_value = 0.34 if silk else 0.72
    if silk and "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.45
    return mat


def _make_color_node(nt: bpy.types.NodeTree, rgba: tuple[float, float, float, float]) -> bpy.types.NodeSocket:
    node = nt.nodes.new("ShaderNodeRGB")
    node.outputs["Color"].default_value = rgba
    return node.outputs["Color"]


def make_varied_building_materials(
    palette: list[str] | None = None,
) -> tuple[list[bpy.types.Material], list[bpy.types.Material]]:
    """Create cohesive 60-30-10 PBR wall & roof material lists for OSM surrounding city blocks."""
    base_cols = palette or ["#B89B79", "#AE9171", "#C2A684", "#9E8264"]
    wall_mats = [
        make_plaster_wall(f"OSMWall_{i}", col, variation_seed=i)
        for i, col in enumerate(base_cols[:4])
    ]
    roof_mats = [
        make_terracotta_roof(f"OSMRoof_{i}", "#8B4E38", variation_seed=i)
        for i in range(4)
    ]
    return wall_mats, roof_mats


def make_emissive_glow(
    name: str,
    hex_color: str,
    strength: float = 4.0,
) -> bpy.types.Material:
    """Emissive PBR glow shader for sparks, fire embers, practical fixtures, and energy accents."""
    return make_simple_pbr(name, hex_color, metallic=0.0, roughness=0.25, emission_strength=strength)


def make_simple_pbr(
    name: str,
    hex_color: str,
    metallic: float = 0.0,
    roughness: float = 0.48,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat, nt, bsdf = _new_principled(name)
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(hex_color)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = hex_to_rgba(hex_color)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat
