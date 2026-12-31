"""Procedural 3D cutaway shell + inner energy layers using bmesh (headless-safe)."""

from __future__ import annotations

import math

import bmesh
import bpy

from blender_lib.primitives import create_torus_ring
from blender_lib.safe_bpy import hex_to_rgba, link_bmesh_object, make_material


def build_cutaway_assembly(
    palette: dict[str, str],
    frame_start: int,
    frame_end: int,
) -> list[bpy.types.Object]:
    """Build an animated cutaway sphere revealing layered inner core rings."""
    primary = hex_to_rgba(palette.get("primary", "#00B4D8"))
    secondary = hex_to_rgba(palette.get("secondary", "#F77F00"))
    accent = hex_to_rgba(palette.get("accent", "#90E0EF"))
    shell_col = (0.12, 0.16, 0.22, 1.0)

    mat_shell = make_material("CutawayShellMat", shell_col, metallic=0.82, roughness=0.32)
    mat_inner = make_material(
        "CutawayInnerMat", secondary, metallic=0.65, roughness=0.28, emission_color=secondary, emission_strength=1.5
    )
    mat_core = make_material(
        "CutawayCoreMat", primary, metallic=0.1, roughness=0.18, emission_color=primary, emission_strength=7.5
    )
    mat_ring = make_material(
        "CutawayRingMat", accent, metallic=0.75, roughness=0.2, emission_color=accent, emission_strength=2.2
    )

    objs: list[bpy.types.Object] = []

    # Outer cutaway shell: UV sphere with front-right octant removed via bmesh
    bm_shell = bmesh.new()
    bmesh.ops.create_uvsphere(bm_shell, u_segments=40, v_segments=24, radius=1.52)
    remove_faces = [
        f
        for f in bm_shell.faces
        if f.calc_center_median().x > 0.02
        and f.calc_center_median().y < -0.02
        and f.calc_center_median().z > -0.15
    ]
    bmesh.ops.delete(bm_shell, geom=remove_faces, context="FACES")
    shell = link_bmesh_object("CutawayOuterShell", bm_shell, material=mat_shell, location=(0.0, 0.0, 0.35))
    solid = shell.modifiers.new(name="ShellThickness", type="SOLIDIFY")
    solid.thickness = 0.14
    objs.append(shell)

    # Detachable cutaway quadrant piece that smoothly slides outward during the beat
    bm_slice = bmesh.new()
    bmesh.ops.create_uvsphere(bm_slice, u_segments=40, v_segments=24, radius=1.52)
    keep_faces = [
        f
        for f in bm_slice.faces
        if not (
            f.calc_center_median().x > 0.02
            and f.calc_center_median().y < -0.02
            and f.calc_center_median().z > -0.15
        )
    ]
    bmesh.ops.delete(bm_slice, geom=keep_faces, context="FACES")
    slice_obj = link_bmesh_object(
        "CutawaySlidePanel", bm_slice, material=mat_inner, location=(0.08, -0.08, 0.39)
    )
    solid2 = slice_obj.modifiers.new(name="SliceThickness", type="SOLIDIFY")
    solid2.thickness = 0.10

    slice_obj.location = (0.08, -0.08, 0.39)
    slice_obj.keyframe_insert(data_path="location", frame=frame_start)
    slice_obj.location = (0.72, -0.72, 0.68)
    slice_obj.keyframe_insert(data_path="location", frame=frame_end)
    objs.append(slice_obj)

    # Inner glowing core + rotating equatorial energy rings
    bm_core = bmesh.new()
    bmesh.ops.create_uvsphere(bm_core, u_segments=32, v_segments=20, radius=0.58)
    core = link_bmesh_object("CutawayCore", bm_core, material=mat_core, location=(0.0, 0.0, 0.35))
    objs.append(core)

    ring = create_torus_ring("CutawayEnergyRing", 1.02, 0.07, mat_ring, location=(0.0, 0.0, 0.35))
    ring.rotation_euler = (math.radians(18), 0.0, 0.0)
    ring.keyframe_insert(data_path="rotation_euler", frame=frame_start)
    ring.rotation_euler = (math.radians(18), 0.0, math.radians(220))
    ring.keyframe_insert(data_path="rotation_euler", frame=frame_end)
    objs.append(ring)

    return objs
