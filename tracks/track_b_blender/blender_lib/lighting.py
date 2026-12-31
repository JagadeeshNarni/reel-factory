"""Headless-safe lighting rigs for Track B Blender 5.3 scenes."""

from __future__ import annotations

import math

import bpy


def _add_area_light(
    name: str,
    location: tuple[float, float, float],
    rotation_deg: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    size: float = 3.0,
) -> bpy.types.Object:
    light_data = bpy.data.lights.new(name=f"{name}_Data", type="AREA")
    light_data.energy = energy
    light_data.color = color
    light_data.size = size
    obj = bpy.data.objects.new(name=name, object_data=light_data)
    obj.location = location
    obj.rotation_euler = tuple(math.radians(a) for a in rotation_deg)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def setup_studio_lighting(style: str = "explainer_3d") -> list[bpy.types.Object]:
    """Create a balanced three-point lighting rig tuned to the style preset."""
    if style == "mythology_3d":
        key = _add_area_light(
            "KeyLight", (4.5, -4.0, 5.2), (55, 0, 48), 520.0, (1.0, 0.78, 0.45), size=3.2
        )
        fill = _add_area_light(
            "FillLight", (-4.8, -3.2, 2.4), (68, 0, -52), 180.0, (0.55, 0.35, 0.25), size=4.0
        )
        rim = _add_area_light(
            "RimLight", (0.0, 5.0, 4.2), (-52, 0, 180), 420.0, (1.0, 0.85, 0.55), size=2.5
        )
        return [key, fill, rim]

    # Default: crisp studio explainer three-point rig
    key = _add_area_light(
        "KeyLight", (4.2, -4.2, 5.0), (54, 0, 45), 480.0, (0.92, 0.97, 1.0), size=3.5
    )
    fill = _add_area_light(
        "FillLight", (-4.6, -2.8, 2.6), (66, 0, -58), 220.0, (0.45, 0.78, 1.0), size=4.2
    )
    rim = _add_area_light(
        "RimLight", (0.4, 5.2, 3.8), (-48, 0, 175), 390.0, (1.0, 0.65, 0.35), size=2.4
    )
    return [key, fill, rim]
