"""v5.1 Live World & Character Movement Engine for Blender 5.3.

Animates characters, foliage, fire lights, and world motion across every frame so NO 3D beat
ever looks like a static statue or frozen slideshow.
"""

from __future__ import annotations

import math

import bpy


def collect_scene_motion(scene: bpy.types.Scene, frame_start: int, frame_end: int) -> dict[str, object]:
    """Sample evaluated scene elements, excluding the camera and camera target."""
    frames = [round(frame_start + (frame_end - frame_start) * fraction) for fraction in (0.1, 0.5, 0.9)]
    samples: dict[str, dict[str, object]] = {}
    original_frame = scene.frame_current
    try:
        for frame in frames:
            scene.frame_set(frame)
            for obj in scene.objects:
                if obj.type == "CAMERA" or obj.name == "CameraTarget":
                    continue
                ancestors = []
                current = obj
                while current is not None:
                    ancestors.append(current.name.lower())
                    current = current.parent
                name = " ".join(ancestors)
                if "char_" in name or obj.type == "ARMATURE":
                    category = "character"
                elif any(token in name for token in ("tree", "foliage")):
                    category = "foliage"
                elif any(token in name for token in ("fire", "flame", "ember", "hearth", "torch", "vfx", "mappulse")):
                    category = "vfx"
                else:
                    continue
                matrix = [float(v) for row in obj.matrix_world for v in row]
                if obj.type == "LIGHT":
                    matrix.append(float(obj.data.energy))
                entry = samples.setdefault(obj.name, {"category": category, "samples": []})
                entry["samples"].append(matrix)
                if obj.type == "ARMATURE" and obj.pose:
                    for bone in obj.pose.bones:
                        key = f"{obj.name}:{bone.name}"
                        bone_entry = samples.setdefault(key, {"category": "character_bone", "samples": []})
                        bone_entry["samples"].append([float(v) for row in bone.matrix for v in row])
    finally:
        scene.frame_set(original_frame)

    animated = []
    for name, entry in samples.items():
        values = entry["samples"]
        if len(values) != len(frames):
            continue
        max_delta = max(abs(a - b) for first, second in zip(values, values[1:]) for a, b in zip(first, second))
        if max_delta > 1e-6:
            animated.append({"name": name, "category": entry["category"], "max_sample_delta": max_delta, "samples": values})
    return {"frames": frames, "animated_elements": animated}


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
        for limb in root_obj.children:
            if not limb.name.endswith("Pivot"):
                continue
            direction = -1.0 if "_0Pivot" in limb.name else 1.0
            if any(k in act for k in ("walk", "march", "run", "approach")):
                limb.rotation_euler.x = direction * math.sin(theta * 2.4) * math.radians(22.0)
                if "_Arm_" in limb.name:
                    limb.rotation_euler.x *= -1
            elif "_Arm_" in limb.name and any(k in act for k in ("gesture", "ritual", "talk", "pray")):
                limb.rotation_euler.x = math.radians(-18.0 + 12.0 * math.sin(theta * 1.4 + direction))
                limb.rotation_euler.z = direction * math.radians(10.0 + 6.0 * math.sin(theta))
            else:
                limb.rotation_euler.x = direction * math.sin(theta) * math.radians(2.0)
            limb.keyframe_insert(data_path="rotation_euler", frame=frame)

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
