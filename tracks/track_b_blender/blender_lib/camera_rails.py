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
) -> bpy.types.Object:
    """Create a 9:16 framed camera tracking target_location and keyframed across frame_start..frame_end."""
    target = bpy.data.objects.new("CameraTarget", None)
    target.location = target_location
    scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("MainCamera_Data")
    cam_data.lens = 42.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 200.0
    cam = bpy.data.objects.new("MainCamera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    total = max(1, frame_end - frame_start)
    steps = min(total, 12)

    for i in range(steps + 1):
        t = i / max(1, steps)
        frame = int(round(frame_start + t * total))

        if camera_hint == "orbit_slow":
            angle = math.radians(-32.0 + t * 64.0)
            radius = 6.2
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 1.9 + math.sin(t * math.pi) * 0.45
        elif camera_hint == "cutaway_reveal":
            angle = math.radians(-22.0 + t * 44.0)
            radius = 6.4 - t * 1.1
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 1.65 + t * 0.55
        elif camera_hint == "push_in":
            x = 0.35 * (1.0 - t)
            y = -6.6 + t * 1.6
            z = 1.7 - t * 0.25
        else:
            angle = math.radians(-15.0 + t * 30.0)
            x = math.sin(angle) * 6.0
            y = -math.cos(angle) * 6.0
            z = 1.8

        cam.location = (x, y, z)
        cam.keyframe_insert(data_path="location", frame=frame)

    return cam
