"""Procedural bmesh hero primitives for Track B (works with empty assets/)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Matrix

from blender_lib.safe_bpy import hex_to_rgba, link_bmesh_object, make_material


def create_torus_ring(
    name: str,
    major_radius: float,
    minor_radius: float,
    material: bpy.types.Material,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    major_seg: int = 48,
    minor_seg: int = 18,
) -> bpy.types.Object:
    bm = bmesh.new()
    rings: list[list[bmesh.types.BMVert]] = []
    for i in range(major_seg):
        theta = 2.0 * math.pi * i / major_seg
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        ring: list[bmesh.types.BMVert] = []
        for j in range(minor_seg):
            phi = 2.0 * math.pi * j / minor_seg
            r = major_radius + minor_radius * math.cos(phi)
            x = r * cos_t
            y = r * sin_t
            z = minor_radius * math.sin(phi)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    for i in range(major_seg):
        next_i = (i + 1) % major_seg
        for j in range(minor_seg):
            next_j = (j + 1) % minor_seg
            bm.faces.new(
                (rings[i][j], rings[next_i][j], rings[next_i][next_j], rings[i][next_j])
            )

    return link_bmesh_object(name, bm, material=material, location=location, smooth=True)


def build_orbital_hero(
    palette: dict[str, str],
    frame_start: int,
    frame_end: int,
    beat_index: int = 1,
) -> list[bpy.types.Object]:
    """Build a crisp procedural orbital core + counter-rotating gyroscopic rings + pedestal."""
    primary = hex_to_rgba(palette.get("primary", "#00B4D8"))
    secondary = hex_to_rgba(palette.get("secondary", "#F77F00"))
    accent = hex_to_rgba(palette.get("accent", "#90E0EF"))
    dark_metal = (0.08, 0.10, 0.14, 1.0)

    mat_core = make_material(
        "CoreGlow", primary, metallic=0.1, roughness=0.2, emission_color=primary, emission_strength=6.0
    )
    mat_outer = make_material("OuterMetal", dark_metal, metallic=0.85, roughness=0.28)
    mat_ring_a = make_material(
        "RingA", secondary, metallic=0.75, roughness=0.25, emission_color=secondary, emission_strength=1.2
    )
    mat_ring_b = make_material(
        "RingB", accent, metallic=0.7, roughness=0.22, emission_color=accent, emission_strength=1.6
    )

    objs: list[bpy.types.Object] = []

    # Glowing central core sphere
    bm_core = bmesh.new()
    bmesh.ops.create_uvsphere(bm_core, u_segments=32, v_segments=20, radius=0.68)
    core = link_bmesh_object("HeroCore", bm_core, material=mat_core, location=(0.0, 0.0, 0.35))
    objs.append(core)

    # Counter-rotating rings
    ring1 = create_torus_ring("GyroRingOuter", 1.45, 0.085, mat_ring_a, location=(0.0, 0.0, 0.35))
    ring2 = create_torus_ring("GyroRingInner", 1.08, 0.065, mat_ring_b, location=(0.0, 0.0, 0.35))

    ring1.rotation_euler = (math.radians(28), math.radians(15), 0.0)
    ring1.keyframe_insert(data_path="rotation_euler", frame=frame_start)
    ring1.rotation_euler = (math.radians(28), math.radians(15), math.radians(180 + beat_index * 30))
    ring1.keyframe_insert(data_path="rotation_euler", frame=frame_end)

    ring2.rotation_euler = (math.radians(-42), math.radians(20), 0.0)
    ring2.keyframe_insert(data_path="rotation_euler", frame=frame_start)
    ring2.rotation_euler = (math.radians(-42), math.radians(20), math.radians(-240))
    ring2.keyframe_insert(data_path="rotation_euler", frame=frame_end)

    objs.extend([ring1, ring2])

    # Stepped pedestal base below subject
    bm_base = bmesh.new()
    bmesh.ops.create_cone(
        bm_base,
        cap_ends=True,
        cap_tris=False,
        segments=40,
        radius1=1.85,
        radius2=1.55,
        depth=0.35,
        matrix=Matrix.Translation((0.0, 0.0, -1.35)),
    )
    pedestal = link_bmesh_object("Pedestal", bm_base, material=mat_outer, location=(0.0, 0.0, 0.0))
    objs.append(pedestal)

    return objs
