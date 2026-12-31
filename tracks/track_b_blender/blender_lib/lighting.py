"""Headless-safe dynamic visibility & subject-separation lighting rigs (v4.1)."""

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
    target: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    size: float = 4.0,
) -> bpy.types.Object:
    light_data = bpy.data.lights.new(name=f"{name}_Data", type="AREA")
    light_data.energy = energy
    light_data.color = color
    light_data.size = size
    obj = bpy.data.objects.new(name=name, object_data=light_data)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    # Track precisely toward the focal subject
    tgt = bpy.data.objects.new(f"{name}_Target", None)
    tgt.location = target
    bpy.context.scene.collection.objects.link(tgt)
    con = obj.constraints.new(type="TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return obj


def setup_studio_lighting(
    style: str = "dynamic",
    art_direction: dict | None = None,
    beat_override: dict | None = None,
    exterior_scale: bool = False,
    subject_target: tuple[float, float, float] = (0.0, 0.0, 1.5),
) -> list[bpy.types.Object]:
    """Create a subject-separation Key + Soft Fill + Edge Rim rig driven by art_direction.

    Automatically places lights outside large landmarks when `exterior_scale=True`
    so night/moody scenes never crush characters or hero structures into black silhouettes.
    """
    r3d = dict((art_direction or {}).get("render_3d") or {})
    pal = dict((art_direction or {}).get("palette") or {})
    if beat_override:
        for k, v in beat_override.items():
            if v is not None:
                r3d[k] = v

    key_rgb = _hex_to_rgb01(str(r3d.get("sun_color_hex") or pal.get("primary") or "#F2F4F8"))
    fill_rgb = _hex_to_rgb01(str(r3d.get("ambient_fill_hex") or pal.get("secondary") or "#8AA0C0"))
    rim_rgb = _hex_to_rgb01(str(r3d.get("rim_light_color_hex") or pal.get("accent") or "#DCE8FF"))

    sun_int = float(r3d.get("sun_intensity", 2.8))
    fill_mult = float(r3d.get("ambient_fill_strength", 0.55))
    rim_mult = float(r3d.get("rim_light_intensity", 2.6))

    if exterior_scale:
        # Wide metric exterior placement so lights sit cleanly outside 10-38m buildings
        tgt = (subject_target[0], subject_target[1], max(6.0, subject_target[2]))
        key_energy = max(32000.0, min(95000.0, sun_int * 28000.0))
        fill_energy = max(18000.0, key_energy * max(0.50, fill_mult))
        rim_energy = max(42000.0, key_energy * max(0.90, rim_mult * 0.45))
        key = _add_area_light("KeyLight", (20.0, -34.0, 24.0), tgt, key_energy, key_rgb, size=14.0)
        fill = _add_area_light("FillLight", (-22.0, -30.0, 16.0), tgt, fill_energy, fill_rgb, size=18.0)
        rim = _add_area_light("RimLight", (0.0, 24.0, 26.0), tgt, rim_energy, rim_rgb, size=16.0)
        return [key, fill, rim]

    key_energy = max(240.0, min(780.0, sun_int * 175.0))
    fill_energy = max(140.0, key_energy * max(0.40, fill_mult))
    rim_energy = max(260.0, key_energy * max(0.65, rim_mult * 0.40))
    key = _add_area_light("KeyLight", (4.4, -4.1, 5.1), subject_target, key_energy, key_rgb, size=3.4)
    fill = _add_area_light("FillLight", (-4.7, -3.0, 2.6), subject_target, fill_energy, fill_rgb, size=4.2)
    rim = _add_area_light("RimLight", (0.2, 5.1, 4.0), subject_target, rim_energy, rim_rgb, size=2.6)
    return [key, fill, rim]
