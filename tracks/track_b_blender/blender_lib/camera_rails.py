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
            # Intimate cinematic 3/4 eye-level dolly framing focal characters / street / props
            angle = math.radians((-22.0 if camera_hint == "eye_level_dolly" else 30.0) + angle_offset_deg + t * 24.0)
            radius = (8.8 - t * 1.4) * dist_scale
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
            z = 2.4 - t * 0.25
        elif camera_hint in ("street_alley", "alley_hero"):
            # Cinematic 3/4 street-level view down the urban alley showing flanking facades, lamps, wet road & characters
            x = -2.2 + t * 1.4
            y = -11.5 + t * 3.0
            z = 2.6 + t * 0.3
        elif camera_hint in ("hero_low_angle", "low_angle_hero"):
            # BAN dead-center 0 deg mugshot: true 20-32 deg 3/4 heroic angle revealing two building faces & raking shadows
            angle = math.radians(20.0 + angle_offset_deg + t * 14.0)
            radius = 44.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 4.2 + t * 2.0
        elif camera_hint == "aerial_city_reveal":
            angle = math.radians(24.0 + angle_offset_deg + t * 32.0)
            radius = (72.0 - t * 16.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 44.0 - t * 12.0
        elif camera_hint in ("orbital_slow", "orbit_slow"):
            angle = math.radians(18.0 + angle_offset_deg + t * 34.0)
            radius = 48.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 14.0 + math.sin(t * math.pi) * 3.5
        elif camera_hint in ("cutaway_focus", "cutaway_reveal"):
            angle = math.radians(22.0 + angle_offset_deg + t * 28.0)
            radius = (52.0 - t * 10.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 16.0 + t * 4.5
        elif camera_hint == "push_in":
            angle = math.radians(22.0 + angle_offset_deg)
            radius = (54.0 - t * 14.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 12.0 - t * 3.0
        else:
            angle = math.radians(24.0 + angle_offset_deg + t * 16.0)
            radius = 46.0 * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 10.0

        cam.location = (x, y, z)
        cam.keyframe_insert(data_path="location", frame=frame)

    return cam
