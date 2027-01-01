"""v5.1 Live World & Character Movement Engine for Blender 5.3.

Animates characters, foliage, fire lights, and world motion across every frame so NO 3D beat
ever looks like a static statue or frozen slideshow.
"""

from __future__ import annotations

import math

import bpy


def apply_live_character_motion(
    root_obj: bpy.types.Object | None,
    action: str = "idle_alive",
    frame_start: int = 1,
    frame_end: int = 72,
    variant_seed: int = 0,
) -> dict[str, object]:
    """Keyframe real continuous character motion on root_obj (works on BOTH rigged GLBs and
    procedural fallback characters)."""
    if root_obj is None:
        return {"applied": False}

    act = (action or "idle_alive").lower().strip()
    total = max(1, frame_end - frame_start)
    steps = max(4, min(total, 16))

    base_x, base_y, base_z = float(root_obj.location.x), float(root_obj.location.y), float(root_obj.location.z)
    base_rx, base_ry, base_rz = (
        float(root_obj.rotation_euler.x),
        float(root_obj.rotation_euler.y),
        float(root_obj.rotation_euler.z),
    )
    phase = variant_seed * 1.17

    for i in range(steps + 1):
        t = i / float(steps)
        frame = int(round(frame_start + t * total))
        theta = t * 2.0 * math.pi + phase

        if any(k in act for k in ("walk", "march", "run", "approach")):
            # Real forward ground stride + vertical walk bob + subtle body sway
            dist = 2.6 * t
            fx = -math.sin(base_rz) * dist
            fy = math.cos(base_rz) * dist
            bob = abs(math.sin(theta * 2.4)) * 0.055
            sway_y = math.sin(theta * 2.4) * math.radians(3.5)
            root_obj.location = (base_x + fx, base_y + fy, base_z + bob)
            root_obj.rotation_euler = (base_rx, base_ry + sway_y, base_rz)
        elif any(k in act for k in ("enter", "emerge", "reveal")):
            # Step forward/rise smoothly into frame timed to narration
            ease = 1.0 - (1.0 - t) ** 3
            dist = 1.8 * (1.0 - ease)
            fx = math.sin(base_rz) * dist
            fy = -math.cos(base_rz) * dist
            rise = -0.35 * (1.0 - ease)
            root_obj.location = (base_x + fx, base_y + fy, base_z + rise)
            root_obj.rotation_euler = (base_rx, base_ry, base_rz + math.sin(theta) * math.radians(4.0))
        elif any(k in act for k in ("gesture", "ritual", "talk", "pray")):
            # Subtle expressive leaning & turning toward the focal object/fire
            sway_x = math.sin(theta * 1.6) * math.radians(4.5)
            turn_z = math.sin(theta * 1.1) * math.radians(8.5)
            breath_z = math.sin(theta * 2.0) * 0.025
            root_obj.location = (base_x, base_y, base_z + breath_z)
            root_obj.rotation_euler = (base_rx + sway_x, base_ry, base_rz + turn_z)
        else:
            # idle_alive / observe: breathing bob + subtle weight shift + slow look turn
            breath_z = math.sin(theta * 1.8) * 0.022
            shift_x = math.sin(theta * 0.9) * 0.04
            turn_z = math.sin(theta * 1.1) * math.radians(7.0)
            tilt_y = math.sin(theta * 0.9) * math.radians(2.2)
            root_obj.location = (base_x + shift_x, base_y, base_z + breath_z)
            root_obj.rotation_euler = (base_rx, base_ry + tilt_y, base_rz + turn_z)

        root_obj.keyframe_insert(data_path="location", frame=frame)
        root_obj.keyframe_insert(data_path="rotation_euler", frame=frame)

    return {"applied": True, "action": act, "keyframes": steps + 1}


def apply_wind_sway(
    obj: bpy.types.Object | None,
    frame_start: int = 1,
    frame_end: int = 72,
    strength_deg: float = 2.8,
    seed: int = 0,
) -> bool:
    """Apply subtle organic breeze sway to any outdoor tree/foliage/banner."""
    if obj is None:
        return False
    total = max(1, frame_end - frame_start)
    steps = max(4, min(total, 12))
    bx, by, bz = float(obj.rotation_euler.x), float(obj.rotation_euler.y), float(obj.rotation_euler.z)
    phase = seed * 1.43
    amp = math.radians(strength_deg)

    for i in range(steps + 1):
        t = i / float(steps)
        frame = int(round(frame_start + t * total))
        th = t * 2.0 * math.pi + phase
        rx = bx + math.sin(th * 1.3) * amp
        ry = by + math.cos(th * 0.9 + 0.6) * (amp * 0.8)
        obj.rotation_euler = (rx, ry, bz)
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    return True


def apply_fire_flicker_motion(
    scene: bpy.types.Scene,
    frame_start: int = 1,
    frame_end: int = 72,
) -> int:
    """Ensure every fire/flame light flickers organically every few frames across the beat."""
    count = 0
    total = max(1, frame_end - frame_start)
    steps = max(6, min(total, 24))
    for obj in scene.objects:
        if obj.type != "LIGHT":
            continue
        nl = obj.name.lower()
        if not any(k in nl for k in ("fire", "flame", "hearth", "torch", "ember")):
            continue
        ld = obj.data
        base_e = float(ld.energy)
        for i in range(steps + 1):
            t = i / float(steps)
            frame = int(round(frame_start + t * total))
            flicker = 1.0 + 0.24 * math.sin(t * 22.0 + count) + 0.14 * math.sin(t * 39.0 + 1.1)
            ld.energy = max(10.0, base_e * flicker)
            ld.keyframe_insert(data_path="energy", frame=frame)
        count += 1
    return count
