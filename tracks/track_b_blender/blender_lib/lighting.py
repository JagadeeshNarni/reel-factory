"""Headless-safe dynamic lighting rigs driven strictly by art_direction (v4.1)."""

from __future__ import annotations

import math

import bpy


def _hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    h = (hex_color or "#808080").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (0.5, 0.5, 0.5)
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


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


def setup_studio_lighting(
    style: str = "dynamic",
    art_direction: dict | None = None,
    beat_override: dict | None = None,
) -> list[bpy.types.Object]:
    """Create a balanced three-point rig driven by art_direction.render_3d & palette."""
    r3d = dict((art_direction or {}).get("render_3d") or {})
    pal = dict((art_direction or {}).get("palette") or {})
    if beat_override:
        for k, v in beat_override.items():
            if v is not None:
                r3d[k] = v

    key_rgb = _hex_to_rgb01(str(r3d.get("sun_color_hex") or pal.get("primary") or "#F2F4F8"))
    fill_rgb = _hex_to_rgb01(str(r3d.get("ambient_fill_hex") or pal.get("secondary") or "#8094B0"))
    rim_rgb = _hex_to_rgb01(str(pal.get("accent") or r3d.get("sun_color_hex") or "#DCE4F0"))

    sun_int = float(r3d.get("sun_intensity", 2.8))
    key_energy = max(180.0, min(720.0, sun_int * 155.0))
    fill_energy = key_energy * 0.42
    rim_energy = key_energy * 0.82

    key = _add_area_light("KeyLight", (4.4, -4.1, 5.1), (54, 0, 46), key_energy, key_rgb, size=3.4)
    fill = _add_area_light("FillLight", (-4.7, -3.0, 2.5), (67, 0, -54), fill_energy, fill_rgb, size=4.1)
    rim = _add_area_light("RimLight", (0.2, 5.1, 4.0), (-50, 0, 178), rim_energy, rim_rgb, size=2.4)
    return [key, fill, rim]
