"""Headless-safe animated camera rails (orbital, cutaway reveal, push-in) for 9:16 framing."""

from __future__ import annotations

import math

import bpy


def frame_subject_with_margin(
    cam_data: bpy.types.Camera,
    subject_height_m: float,
    subject_width_m: float,
    margin: float = 0.18,
    aspect_w_over_h: float = 9.0 / 16.0,
) -> float:
    """Compute exact camera distance from subject bounding box + lens FOV so the entire
    hero subject fits cleanly with >= 15-18% headroom and side breathing room."""
    sensor_h = float(cam_data.sensor_width) / max(0.1, aspect_w_over_h)
    vfov = 2.0 * math.atan(sensor_h / (2.0 * max(12.0, float(cam_data.lens))))
    hfov = 2.0 * math.atan(float(cam_data.sensor_width) / (2.0 * max(12.0, float(cam_data.lens))))
    eff_h = max(1.0, subject_height_m) * (1.0 + margin * 2.0)
    eff_w = max(1.0, subject_width_m) * (1.0 + margin * 2.0)
    d_v = (eff_h * 0.5) / max(0.08, math.tan(vfov * 0.5))
    d_h = (eff_w * 0.5) / max(0.08, math.tan(hfov * 0.5))
    return round(max(d_v, d_h), 2)


def setup_camera_rail(
    scene: bpy.types.Scene,
    camera_hint: str,
    frame_start: int,
    frame_end: int,
    target_location: tuple[float, float, float] = (0.0, 0.0, 0.25),
    video_format: str = "short",
    angle_offset_deg: float = 0.0,
    subject_height_m: float = 28.0,
    subject_width_m: float = 20.0,
    map_radius_m: float | None = None,
    parallax_mode: bool = False,
) -> bpy.types.Object:
    """Create a format-aware (9:16 short vs 16:9 youtube) animated camera rail with
    auto-framing bounds calculator & shot-scale rotation."""
    target = bpy.data.objects.new("CameraTarget", None)
    target.location = target_location
    scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("MainCamera_Data")
    lens_map = {
        "wide_establishing": 30.0 if video_format == "short" else 28.0,
        "aerial_top_down": 32.0,
        "top_down_layout": 32.0,
        "medium_action": 44.0,
        "eye_level_dolly": 42.0,
        "over_shoulder": 45.0,
        "close_detail": 62.0,
    }
    cam_data.lens = lens_map.get(camera_hint, 35.0 if video_format == "youtube" else 34.0)
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1600.0
    if camera_hint == "overhead":
        cam_data.type = "ORTHO"
    cam_data.dof.use_dof = camera_hint != "overhead"
    cam_data.dof.focus_object = target
    cam_data.dof.aperture_fstop = 4.5 if camera_hint in ("top_down_layout", "aerial_top_down", "drone_descend") else 3.2
    cam = bpy.data.objects.new("MainCamera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    aspect = (16.0 / 9.0) if video_format == "youtube" else (9.0 / 16.0)
    if map_radius_m is not None and map_radius_m <= 0:
        raise ValueError("Map radius must be positive")
    fit_dist = frame_subject_with_margin(cam_data, subject_height_m, subject_width_m, margin=0.20, aspect_w_over_h=aspect)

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

        if parallax_mode:
            # Constrained cinematic parallax (<= 10 deg horizontal arc) so foreground 3D trees/characters
            # separate cleanly from the mid-back reference relief card without exposing card edges.
            base_off = max(-4.0, min(4.0, angle_offset_deg * 0.1))
            base_r = max(36.0, fit_dist * 0.78) * dist_scale
            if camera_hint == "push_in":
                ang_deg = base_off - 4.0 + t * 8.0
                radius = base_r * (1.06 - t * 0.18)
                z = 4.2 + t * 3.0
            elif camera_hint == "pan_left":
                ang_deg = 8.5 - t * 16.0
                radius = base_r * (0.98 - t * 0.06)
                z = 3.4 + t * 2.0
            elif camera_hint == "pan_right":
                ang_deg = -8.5 + t * 16.0
                radius = base_r * (0.98 - t * 0.06)
                z = 3.6 + t * 2.0
            elif camera_hint in ("orbital_slow", "orbit_slow"):
                ang_deg = base_off - 9.0 + t * 18.0
                radius = base_r * (1.0 - t * 0.10)
                z = 3.2 + math.sin(t * math.pi) * 2.4
            else:
                ang_deg = base_off - 6.0 + t * 12.0
                radius = base_r * (1.02 - t * 0.12)
                z = 3.4 + t * 2.2
            ang_deg = max(-10.5, min(10.5, ang_deg))
            angle = math.radians(ang_deg)
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
        elif camera_hint == "overhead":
            x, y = target_location[0], target_location[1]
            z = target_location[2] + 400.0 - t * 80.0
            if map_radius_m is None:
                cam_data.ortho_scale = 560.0 - t * 100.0
            else:
                cam_data.ortho_scale = (2.0 * map_radius_m / min(1.0, aspect)) * (1.10 - t * 0.10)
            cam_data.keyframe_insert(data_path="ortho_scale", frame=frame)
        elif camera_hint in ("top_down_layout", "aerial_top_down"):
            # High-angle bird's-eye descending reveal over high-res ortho + PBR OSM layout
            angle = math.radians(-18.0 + angle_offset_deg + t * 32.0)
            radius = (86.0 - t * 18.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 92.0 - t * 20.0
        elif camera_hint == "wide_establishing":
            # Auto-framed full subject + sky + surrounding world with >= 18% headroom
            angle = math.radians(18.0 + angle_offset_deg + t * 20.0)
            radius = max(42.0, fit_dist) * (1.04 - t * 0.08)
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = max(5.0, subject_height_m * 0.16) + t * 2.5
        elif camera_hint == "medium_action":
            angle = math.radians(-20.0 + angle_offset_deg + t * 26.0)
            radius = (9.0 - t * 1.4) * dist_scale
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
            z = 2.2 - t * 0.2
        elif camera_hint == "close_detail":
            angle = math.radians(14.0 + angle_offset_deg + t * 18.0)
            radius = (5.2 - t * 0.9) * dist_scale
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
            z = target_location[2] + 0.35 - t * 0.15
        elif camera_hint == "drone_descend":
            angle = math.radians(-22.0 + angle_offset_deg + t * 40.0)
            radius = (84.0 - t * 40.0) * dist_scale
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = 70.0 - t * 50.0
        elif camera_hint in ("eye_level_dolly", "over_shoulder"):
            # Intimate cinematic 3/4 eye-level dolly framing focal characters / street / props
            angle = math.radians((-22.0 if camera_hint == "eye_level_dolly" else 30.0) + angle_offset_deg + t * 24.0)
            radius = ((11.5 if camera_hint == "eye_level_dolly" else 8.8) - t * 1.4) * dist_scale
            x = target_location[0] + math.sin(angle) * radius
            y = target_location[1] - math.cos(angle) * radius
            z = 2.4 - t * 0.25
        elif camera_hint in ("street_alley", "alley_hero"):
            # Centered slight 3/4 street canyon view showing BOTH left & right lit facades + dark wet road
            x = -0.35 + t * 0.70
            y = -11.5 + t * 2.8
            z = 2.55 + t * 0.25
        elif camera_hint in ("hero_low_angle", "low_angle_hero"):
            # Auto-framed 20-32 deg 3/4 heroic low angle so spires/rooftops NEVER crop!
            angle = math.radians(20.0 + angle_offset_deg + t * 18.0)
            radius = max(44.0, fit_dist) * (1.03 - t * 0.08)
            x = math.sin(angle) * radius
            y = -math.cos(angle) * radius
            z = max(4.2, subject_height_m * 0.14) + t * 2.2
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
