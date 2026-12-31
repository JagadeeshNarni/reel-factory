"""Headless-safe animated camera rails (orbital, cutaway reveal, push-in) for 9:16 framing."""

from __future__ import annotations

import math

import bpy


def setup_camera_rail(
    scene: bpy.types.Scene,
    camera_hint: str,
    frame_start: int,
    frame_end: int,
    target_location: tuple[float, float, float] = (0.0, 0.0, 0.25),
    video_format: str = "short",
    angle_offset_deg: float = 0.0,
) -> bpy.types.Object:
    """Create a format-aware (9:16 short vs 16:9 youtube) camera tracking target_location."""
    target = bpy.data.objects.new("CameraTarget", None)
    target.location = target_location
    scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("MainCamera_Data")
    cam_data.lens = 35.0 if video_format == "youtube" else 38.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1200.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = 4.5 if camera_hint in ("top_down_layout", "drone_descend") else 2.8
    cam = bpy.data.objects.new("MainCamera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    total = max(1, frame_end - frame_start)
    steps = min(total, 12)
    dist_scale = 0.88 if video_format == "youtube" else 1.0

    for i in range(steps + 1):
        t = i / max(1, steps)
        frame = int(round(frame_start + t * total))

        if camera_hint == "top_down_layout":
            # High-angle bird's-eye sweeping over satellite ortho + color-varied OSM layout + focal landmark
            angle = math.radians(-20.0 + angle_offset_deg + t * 38.0)
            radius = 78.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 86.0 - t * 12.0
        elif camera_hint == "drone_descend":
            angle = math.radians(-22.0 + angle_offset_deg + t * 40.0)
            radius = (84.0 - t * 40.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 70.0 - t * 50.0
        elif camera_hint in ("eye_level_dolly", "over_shoulder"):
            # Intimate cinematic eye-level orbit around focal characters / hearth / props
            angle = math.radians((-24.0 if camera_hint == "eye_level_dolly" else 34.0) + angle_offset_deg + t * 44.0)
            radius = (6.4 - t * 1.1) * dist_scale
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
            z = 2.15 - t * 0.20
        elif camera_hint in ("hero_low_angle", "low_angle_hero"):
            angle = math.radians(-14.0 + angle_offset_deg + t * 28.0)
            radius = 48.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 3.0 + t * 2.2
        elif camera_hint == "aerial_city_reveal":
            angle = math.radians(-26.0 + angle_offset_deg + t * 52.0)
            radius = (74.0 - t * 18.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 46.0 - t * 12.0
        elif camera_hint in ("orbital_slow", "orbit_slow"):
            angle = math.radians(-28.0 + angle_offset_deg + t * 56.0)
            radius = 52.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 16.0 + math.sin(t * math.pi) * 4.0
        elif camera_hint in ("cutaway_focus", "cutaway_reveal"):
            angle = math.radians(-22.0 + angle_offset_deg + t * 44.0)
            radius = (56.0 - t * 10.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 18.0 + t * 5.0
        elif camera_hint == "push_in":
            angle = math.radians(angle_offset_deg)
            radius = (58.0 - t * 16.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 14.0 - t * 4.0
        else:
            angle = math.radians(-15.0 + angle_offset_deg + t * 30.0)
            radius = 48.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 12.0

        cam.location = (x, y, z)
        cam.keyframe_insert(data_path="location", frame=frame)

    return cam
