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
    cam_data.lens = 35.0 if video_format == "youtube" else 42.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 250.0
    # Cinematic Depth of Field focused on the hero subject target
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = 4.0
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

        if camera_hint == "low_angle_hero":
            angle = math.radians(-18.0 + angle_offset_deg + t * 36.0)
            radius = 7.4 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = -0.35 + t * 0.45
        elif camera_hint == "aerial_city_reveal":
            angle = math.radians(-26.0 + angle_offset_deg + t * 52.0)
            radius = (11.5 - t * 2.5) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 5.4 - t * 1.4
        elif camera_hint == "orbit_slow":
            angle = math.radians(-32.0 + angle_offset_deg + t * 64.0)
            radius = 6.2 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 1.9 + math.sin(t * math.pi) * 0.45
        elif camera_hint == "cutaway_reveal":
            angle = math.radians(-22.0 + angle_offset_deg + t * 44.0)
            radius = (6.4 - t * 1.1) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 1.65 + t * 0.55
        elif camera_hint == "push_in":
            angle = math.radians(angle_offset_deg)
            radius = (6.6 - t * 1.6) * dist_scale
            x = math.sin(angle) * radius + 0.35 * (1.0 - t)
            y = -math.cos(angle) * radius
            z = 1.7 - t * 0.25
        else:
            angle = math.radians(-15.0 + angle_offset_deg + t * 30.0)
            radius = 6.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 1.8

        cam.location = (x, y, z)
        cam.keyframe_insert(data_path="location", frame=frame)

    return cam
