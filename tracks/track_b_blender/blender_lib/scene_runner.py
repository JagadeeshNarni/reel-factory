"""Headless Blender 5.3 scene runner driven by episode_manifest.json + optional workspace/<id>/episode_scene.py.

Usage:
  blender --background --factory-startup --python scene_runner.py -- --episode <workspace_dir> [--still-only] [--beat <num>]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType

import bpy

# Ensure blender_lib's parent (tracks/track_b_blender) is importable
THIS_DIR = Path(__file__).resolve().parent
TRACK_B_ROOT = THIS_DIR.parent
REPO_ROOT = TRACK_B_ROOT.parent.parent
if str(TRACK_B_ROOT) not in sys.path:
    sys.path.insert(0, str(TRACK_B_ROOT))

from blender_lib import (
    anim_loader,
    asset_adapter,
    camera_rails,
    cast_builders,
    cast_selection,
    cutaway,
    environment,
    lighting,
    live_motion,
    materials,
    osm_layout,
    primitives,
    props,
    ref_parallax,
    safe_bpy,
    scale_rules,
    structures,
    vfx,
)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode", required=True, help="Path to workspace/<id> directory")
    parser.add_argument("--still-only", action="store_true", help="Render midpoint QA stills only")
    parser.add_argument("--beat", type=int, default=None, help="Optional 1-based beat index")
    return parser.parse_args(argv)


def _load_optional_episode_hook(episode_dir: Path) -> ModuleType | None:
    hook_path = episode_dir / "episode_scene.py"
    if not hook_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("episode_scene", str(hook_path))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _configure_mp4_output(scene: bpy.types.Scene, output_path: Path) -> None:
    img = scene.render.image_settings
    if hasattr(img, "media_type"):
        try:
            img.media_type = "VIDEO"
        except Exception:
            pass
    img.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "GOOD"
    scene.render.filepath = str(output_path)


def _import_common_or_video_glb(
    category: str,
    asset_path: Path,
    episode_dir: Path,
    target_height_m: float,
    location: tuple[float, float, float],
    rotation_z_deg: float = 0.0,
    pose: str | None = None,
    tint_hex: str | None = None,
    variant_seed: int = 0,
) -> bpy.types.Object | None:
    """Import and adapt an asset selected by the episode's cast resolver."""
    before = set(bpy.data.objects)
    if asset_path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(asset_path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(asset_path))

    imported = asset_adapter.exclude_rig_controls([o for o in bpy.data.objects if o not in before])
    if not imported:
        raise RuntimeError(f"Imported asset contains no objects: {asset_path}")

    root = scale_rules.normalize_asset_height(
        imported,
        target_meters=target_height_m,
        ground_z=location[2],
        location_xy=(location[0], location[1]),
        rotation_z_rad=math.radians(rotation_z_deg),
    )

    if pose:
        arm = next((o for o in imported if o.type == "ARMATURE"), None)
        if arm is not None:
            anim_loader.apply_animation_to_armature(arm, pose, repo_root=REPO_ROOT, episode_dir=episode_dir)

    if root is None:
        raise RuntimeError(f"Could not normalize imported asset: {asset_path}")
    asset_adapter.adapt_imported_asset(
        imported,
        root,
        category=category,
        pose=pose,
        repo_root=REPO_ROOT,
        episode_dir=episode_dir,
        tint_hex=tint_hex,
        variant_seed=variant_seed,
        is_character=(category == "characters"),
    )

    return root


def _spawn_map_pulse_vfx(
    scene: bpy.types.Scene,
    radius_m: float,
    frame_start: int,
    frame_end: int,
    accent_hex: str = "#FA6D1E",
    ground_z: float = 0.0,
) -> None:
    """Spawn a clean animated glowing ring pulsing around the central OSM layout focal zone."""
    s = accent_hex.strip().lstrip("#")
    rgb = (
        (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0)
        if len(s) == 6
        else (0.98, 0.43, 0.12)
    )
    ring_r = max(25.0, min(140.0, radius_m * 0.24))
    bpy.ops.mesh.primitive_torus_add(
        major_radius=ring_r,
        minor_radius=max(1.8, ring_r * 0.03),
        major_segments=48,
        minor_segments=12,
        location=(0.0, 0.0, ground_z + 18.0),
    )
    ring = bpy.context.active_object
    ring.name = "VFX_MapPulse_Ring"
    mat = bpy.data.materials.new("VFX_MapPulse_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*rgb, 1.0)
    emit.inputs["Strength"].default_value = 3.2
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    ring.data.materials.append(mat)

    total = max(1, frame_end - frame_start)
    steps = min(total, 12)
    for i in range(steps + 1):
        t = i / float(max(1, steps))
        frame = int(round(frame_start + t * total))
        scale_xy = 0.85 + 0.35 * t
        ring.scale = (scale_xy, scale_xy, 1.0)
        ring.rotation_euler = (0.0, 0.0, t * math.radians(30.0))
        ring.keyframe_insert(data_path="scale", frame=frame)
        ring.keyframe_insert(data_path="rotation_euler", frame=frame)


def _populate_scene_cast(
    scene: bpy.types.Scene,
    beat: dict,
    episode_dir: Path,
    frame_start: int,
    frame_end: int,
    art_direction: dict | None = None,
) -> dict[str, float]:
    """100% Topic-Agnostic Scene Assembler driven purely by beat.scene_cast in episode_manifest.json.
    Returns expected_heights dict for strict metric scale validation.
    """
    sc = beat.get("scene_cast") or {}
    cast_path = episode_dir / "cast_manifest.json"
    cast = json.loads(cast_path.read_text(encoding="utf-8")) if cast_path.is_file() else {}
    if not cast_path.is_file():
        print("[scene_runner] No cast manifest; using procedural cast. Run cast to resolve assets.")
    env_type = str(sc.get("environment_type", "outdoor_plaza"))
    ground_z = 0.0
    expected_heights: dict[str, float] = {}

    is_indoor = "indoor" in env_type.lower() or "interior" in env_type.lower()
    is_urban = any(k in env_type.lower() for k in ("street", "alley", "urban", "cyber", "neon"))
    focal_xy = (0.0, 0.0) if is_indoor else ((0.0, 2.0) if is_urban else (0.0, -12.0))

    # 1. Optional real-world OSM + draped ground_ortho.png (only when requested or present for outdoor maps)
    map_spec = sc.get("map_spec") or {}
    if map_spec.get("mode") == "osm_3d":
        osm_path = episode_dir / (map_spec.get("osm_layout_file") or "maps/osm_layout.json")
        if osm_path.is_file():
            osm_layout.build_osm_layout(
                osm_path,
                building_palette=sc.get("building_palette") or None,
                hero_clearing_radius_bu=0.0,
                ground_z=ground_z,
            )
            accent_hex = ((art_direction or {}).get("palette") or {}).get("danger_or_vfx_accent") or "#FA6D1E"
            _spawn_map_pulse_vfx(
                scene,
                radius_m=float(map_spec.get("radius_m", 500)),
                frame_start=frame_start,
                frame_end=frame_end,
                accent_hex=accent_hex,
                ground_z=ground_z,
            )

    char_tones = ((art_direction or {}).get("palette") or {}).get("character_tones") or []

    # 2. Data-driven metric characters (reading palette, silhouette_style, headgear_type, held_item, pose)
    humans = sc.get("humans") or []
    h_idx = 0
    for h in humans:
        role = h.get("role", "character")
        pose = h.get("pose", "standing")
        action = h.get("action") or pose
        count = min(int(h.get("count", 1)), 12)
        size_class = h.get("size_class", "human_adult")
        declared_h = h.get("height_m")
        silhouette = h.get("silhouette_style", "casual")
        headgear = h.get("headgear_type", "none")
        held = h.get("held_item")
        pal = h.get("palette")

        for _ in range(count):
            if is_indoor:
                ang = math.radians(-110.0 + h_idx * 72.0)
                rad = 2.05
                hx = focal_xy[0] + math.sin(ang) * rad
                hy = focal_xy[1] - math.cos(ang) * rad
                rot_deg = math.degrees(math.atan2(focal_xy[0] - hx, focal_xy[1] - hy))
            elif is_urban:
                # Place characters clearly inside the street corridor directly under streetlamp pools
                hx = -1.6 + (h_idx % 2) * 3.1
                hy = -1.8 + h_idx * 2.6
                rot_deg = 165.0 if h_idx % 2 == 0 else -155.0
            else:
                # Place characters right in front of the plaza stairs inside the 3/4 vertical frame
                hx = -2.4 + h_idx * 3.2
                hy = -12.5 - (h_idx % 2) * 1.4
                rot_deg = 18.0 - h_idx * 22.0

            char_name = f"Char_{role}_{h_idx:02d}"
            target_h = float(declared_h) if declared_h is not None else scale_rules.SIZE_CLASSES_M.get(size_class, 1.70)
            asset_path = cast_selection.resolved_asset_path(cast, "humans", role)
            imported_char = None
            char_tint = (pal[0] if isinstance(pal, list) and pal else None) or (
                char_tones[h_idx % len(char_tones)] if char_tones else None
            )
            if asset_path:
                imported_char = _import_common_or_video_glb(
                    "characters",
                    asset_path,
                    episode_dir,
                    target_h,
                    (hx, hy, ground_z),
                    rot_deg,
                    pose=action,
                    tint_hex=char_tint,
                    variant_seed=h_idx,
                )
            if imported_char is not None:
                imported_char.name = char_name
                live_motion.apply_live_character_motion(imported_char, action=action, frame_start=frame_start, frame_end=frame_end, variant_seed=h_idx)
                print(f"[scene_runner] Loaded & adapted character GLB: {char_name}")
            else:
                char_objs = cast_builders.build_human_figure(
                    name=char_name,
                    role=role,
                    pose=pose,
                    location=(hx, hy, ground_z),
                    rotation_z_deg=rot_deg,
                    variant_seed=h_idx,
                    size_class=size_class,
                    height_m=declared_h,
                    silhouette_style=silhouette,
                    headgear_type=headgear,
                    held_item=held,
                    palette=pal,
                )
                if char_objs:
                    live_motion.apply_live_character_motion(char_objs[0], action=action, frame_start=frame_start, frame_end=frame_end, variant_seed=h_idx)
            if declared_h is not None:
                expected_heights[char_name] = float(declared_h)
            h_idx += 1

    # 3. Metric animals (prefers assets/ -> common-assets/animals/ .glb)
    for a_idx, animal in enumerate(sc.get("animals") or []):
        target_h = (
            scale_rules.SIZE_CLASSES_M["animal_large"]
            if any(k in animal.lower() for k in ("elephant", "rhino", "mammoth"))
            else scale_rules.SIZE_CLASSES_M["animal_medium"]
        )
        loc = (-11.0 + a_idx * 8.0, -16.5, ground_z)
        asset_path = cast_selection.resolved_asset_path(cast, "animals", animal)
        imported = _import_common_or_video_glb("animals", asset_path, episode_dir, target_h, loc, 20.0 - a_idx * 18.0) if asset_path else None
        if imported is None:
            cast_builders.build_animal(
                name=f"Animal_{animal}_{a_idx:02d}",
                kind=animal,
                location=loc,
                rotation_z_deg=20.0 - a_idx * 18.0,
            )

    # 4. Metric foliage trees (prefer real non-apple 3D GLB trees from common-assets/foliage/)
    foliage_list = sc.get("foliage") or []
    tree_spots = [(-11.5, -10.5), (12.0, -10.0), (-16.5, 4.0), (17.0, 5.5), (-14.0, -21.0), (14.5, -21.0)]
    for t_idx, f_kind in enumerate(foliage_list[:6]):
        tx, ty = tree_spots[t_idx % len(tree_spots)]
        target_h = scale_rules.SIZE_CLASSES_M["foliage_tree"] + (t_idx % 3) * 1.1
        asset_path = cast_selection.resolved_asset_path(cast, "foliage", f_kind)
        imported_tree = _import_common_or_video_glb(
            "foliage", asset_path, episode_dir, target_h, (tx, ty, ground_z), t_idx * 47.0
        ) if asset_path else None
        if imported_tree is not None:
            live_motion.apply_wind_sway(imported_tree, frame_start=frame_start, frame_end=frame_end, strength_deg=2.6, seed=t_idx)
            print(f"[scene_runner] Loaded resolved foliage: {asset_path}")
        else:
            t_objs = cast_builders.build_foliage_tree(
                name=f"Tree_{f_kind}_{t_idx:02d}",
                kind=f_kind,
                location=(tx, ty, ground_z),
                scale=1.05 + (t_idx % 2) * 0.16,
            )
            if t_objs:
                live_motion.apply_wind_sway(t_objs[0], frame_start=frame_start, frame_end=frame_end, strength_deg=2.8, seed=t_idx)

    # 5. Data-driven story props (from beat.scene_cast.props)
    for p_idx, prop_key in enumerate(sc.get("props") or []):
        ang = math.radians(-145.0 + p_idx * 65.0)
        pr = 1.9 if is_indoor else 3.2
        px = focal_xy[0] + math.sin(ang) * pr
        py = focal_xy[1] - math.cos(ang) * pr
        props.spawn_story_prop(prop_key, (px, py, ground_z), repo_root=REPO_ROOT, episode_dir=episode_dir)

    # 6. Physically grounded VFX & configurable ambient particles
    vfx_list = [v.lower() for v in (sc.get("vfx") or [])]
    if any("fire" in v or "flame" in v for v in vfx_list):
        vfx.create_fire(
            scene,
            location=(focal_xy[0], focal_xy[1], ground_z),
            scale=1.0,
            with_stone_hearth=True,
            frame_start=frame_start,
            frame_end=frame_end,
        )
        live_motion.apply_fire_flicker_motion(scene, frame_start=frame_start, frame_end=frame_end)
    if any("water" in v for v in vfx_list):
        vfx.create_water(location=(16.5, -18.0, ground_z + 0.04), size_xy=(12.0, 9.0))
    if any("glow" in v or "aura" in v for v in vfx_list):
        vfx.create_point_glow(scene, location=(focal_xy[0], focal_xy[1], 1.8))

    for p_kind in sc.get("particles") or []:
        vfx.create_particles(
            kind=p_kind,
            location=(focal_xy[0], focal_xy[1], 1.4),
            frame_start=frame_start,
            frame_end=frame_end,
        )

    return expected_heights


def _build_default_beat_scene(
    scene: bpy.types.Scene,
    beat: dict,
    manifest: dict,
    episode_dir: Path,
    frame_start: int,
    frame_end: int,
    angle_offset_deg: float = 0.0,
) -> None:
    palette = manifest.get("palette", {})
    art_dir = manifest.get("art_direction") or {}
    beat_override = beat.get("visual_override") or (art_dir.get("beat_overrides") or {}).get(str(beat.get("index")))
    r3d = art_dir.get("render_3d") or {}
    sc = beat.get("scene_cast") or {}
    env_type = str(sc.get("environment_type", "outdoor_plaza"))
    mood = sc.get("lighting_mood") or sc.get("hdri_preset") or "golden_hour"
    is_indoor = "indoor" in env_type.lower() or "interior" in env_type.lower()

    environment.setup_environment(
        scene,
        ground_z=0.0,
        hdri_preset=mood,
        repo_root=REPO_ROOT,
        art_direction=art_dir,
        beat_override=beat_override,
    )
    env_type_l = env_type.lower()
    is_urban = any(k in env_type_l for k in ("street", "alley", "urban", "cyber", "neon"))
    if is_urban:
        # Subtle cool moonlight rim ONLY — never blast 60kW warm floodlight onto dark wet charcoal asphalt!
        moon_art = {
            "render_3d": {
                "sun_color_hex": "#7EA2D4",
                "sun_intensity": 0.45,
                "ambient_fill_hex": "#30425C",
                "ambient_fill_strength": 0.28,
                "rim_light_color_hex": "#6FA8DC",
                "rim_light_intensity": 1.2,
            }
        }
        lighting.setup_studio_lighting(
            art_direction=moon_art,
            exterior_scale=False,
            subject_target=(0.0, 2.0, 2.5),
        )
    elif not is_indoor and float(r3d.get("sun_elevation_deg", 32.0)) > 16.0:
        lighting.setup_studio_lighting(
            art_direction=art_dir,
            beat_override=beat_override,
            exterior_scale=not is_indoor,
            subject_target=(0.0, 0.0, 9.0),
        )
    else:
        # Mandatory subject-separation rim/fill rig even in night/moody/firelit scenes
        lighting.setup_studio_lighting(
            art_direction=art_dir,
            beat_override=beat_override,
            exterior_scale=not is_indoor,
            subject_target=(0.0, 0.0, 1.5 if is_indoor else 8.0),
        )
    is_map = (sc.get("map_spec") or {}).get("mode") == "osm_3d"
    imported = None if is_map else safe_bpy.load_hero_prop(beat.get("prop_name"), episode_dir, REPO_ROOT)
    parallax_info: dict[str, object] | None = None
    if not imported and not is_map:
        if is_indoor:
            structures.build_interior_room(location=(0.0, 0.0, 0.0))
        elif is_urban:
            structures.build_urban_street_alley(
                location=(0.0, 0.0, 0.0),
                art_direction=art_dir,
                wet_road=True,
            )
            structures.build_background_dressing(art_direction=art_dir, is_urban=True)
        elif beat.get("visual_mode") == "cutaway_3d" or beat.get("camera_hint") in ("cutaway_reveal", "cutaway_focus"):
            cutaway.build_cutaway_assembly(palette, frame_start, frame_end)
        elif sc.get("map_spec") or "plaza" in env_type_l or "city" in env_type_l or "landmark" in env_type_l:
            hero_h = float(sc.get("hero_height_m") or 38.0)
            if manifest.get("story_mode") == "real" and ref_parallax.resolve_reference_cutout_or_image(episode_dir, beat.get("prop_name")):
                parallax_info = ref_parallax.build_reference_parallax_stage(
                    episode_dir=episode_dir,
                    prop_name=beat.get("prop_name"),
                    target_height_m=hero_h,
                    art_direction=art_dir,
                    frame_start=frame_start,
                    frame_end=frame_end,
                    add_foreground_foliage=not bool(sc.get("foliage")),
                )
            if parallax_info is None:
                bld_pal = sc.get("building_palette") or r3d.get("building_palette") or None
                structures.build_parametric_landmark(
                    location=(0.0, 0.0, 0.0),
                    target_height_m=hero_h,
                    palette=bld_pal,
                    art_direction=art_dir,
                    reference_profile=safe_bpy.load_proxy_spec(episode_dir, beat.get("prop_name")).get("reference_profile"),
                )
                structures.build_background_dressing(art_direction=art_dir, is_urban=False)
        else:
            primitives.build_orbital_hero(
                palette, frame_start, frame_end, beat_index=int(beat.get("index", 1))
            )

    expected_heights = _populate_scene_cast(
        scene, beat, episode_dir, frame_start, frame_end, art_direction=art_dir
    )

    cam_hint = beat.get("camera_hint", "hero_low_angle")
    parallax_mode = parallax_info is not None
    subject_h = float(parallax_info["card_height_m"]) if parallax_info else 28.0
    subject_w = float(parallax_info["card_width_m"]) if parallax_info else 20.0
    if is_indoor:
        cam_target = (0.0, 0.0, 1.15)
        if cam_hint not in ("eye_level_dolly", "over_shoulder"):
            cam_hint = "eye_level_dolly"
    elif is_urban:
        cam_target = (0.0, 6.0, 3.2)
        cam_hint = "street_alley"
    elif cam_hint == "overhead":
        cam_target = (0.0, 0.0, 0.0)
    elif cam_hint in ("top_down_layout", "drone_descend"):
        cam_target = (0.0, -4.0, 8.0)
    elif parallax_mode:
        has_humans = bool(sc.get("humans"))
        cam_target = (0.0, 2.5, subject_h * (0.33 if has_humans else 0.42))
    else:
        cam_target = (0.0, 0.0, 14.0)

    camera_rails.setup_camera_rail(
        scene,
        camera_hint=cam_hint,
        frame_start=frame_start,
        frame_end=frame_end,
        target_location=cam_target,
        video_format=manifest.get("format", "short"),
        angle_offset_deg=angle_offset_deg,
        subject_height_m=subject_h,
        subject_width_m=subject_w,
        map_radius_m=float((sc.get("map_spec") or {}).get("radius_m", 500)) if is_map and cam_hint == "overhead" else None,
        parallax_mode=parallax_mode,
    )

    audit = scale_rules.validate_scene_scales(scene, expected_heights=expected_heights)
    audit_path = episode_dir / f"scale_audit_beat_{int(beat.get('index', 1)):02d}.json"
    audit_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")


def main() -> None:
    args = _parse_args()
    episode_dir = Path(args.episode).resolve()
    manifest_path = episode_dir / "episode_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fps = int(manifest.get("fps", 30))
    width = int(manifest.get("width", 1080))
    height = int(manifest.get("height", 1920))
    samples = 16 if args.still_only else 20

    beats_out_dir = episode_dir / "beats"
    beats_out_dir.mkdir(parents=True, exist_ok=True)
    hook_mod = _load_optional_episode_hook(episode_dir)

    lib_bundle = {
        "safe_bpy": safe_bpy,
        "scale_rules": scale_rules,
        "anim_loader": anim_loader,
        "props": props,
        "environment": environment,
        "materials": materials,
        "lighting": lighting,
        "camera_rails": camera_rails,
        "structures": structures,
        "cast_builders": cast_builders,
        "osm_layout": osm_layout,
        "vfx": vfx,
        "primitives": primitives,
        "cutaway": cutaway,
    }

    target_beats = [
        b
        for b in manifest.get("beats", [])
        if b.get("render_track") == "track_b_3d"
        and (args.beat is None or int(b.get("index", -1)) == args.beat)
    ]

    prev_signature: tuple[str, str, str] | None = None
    for beat in target_beats:
        b_idx = int(beat["index"])
        dur_sec = max(0.5, float(beat["end_sec"]) - float(beat["start_sec"]))
        n_frames = max(2, int(round(dur_sec * fps)))
        frame_start = 1
        frame_end = n_frames

        # Beat Variety Rule: never reuse identical camera + visual_mode + prop across consecutive beats
        sig = (
            str(beat.get("camera_hint", "")),
            str(beat.get("visual_mode", "")),
            str(beat.get("prop_name", "")),
        )
        angle_offset = 0.0
        if prev_signature == sig:
            angle_offset = 42.0 if (b_idx % 2 == 0) else -42.0
            print(f"[blender] Beat Variety Rule: shifting beat {b_idx} camera angle by {angle_offset:+.0f} deg")
        prev_signature = sig

        scene = safe_bpy.clear_scene()
        art_dir = manifest.get("art_direction") or {}
        bg_hex = (art_dir.get("palette") or {}).get("background_dark") or "#141820"
        world_rgb = environment._hex_to_rgb01(bg_hex)
        safe_bpy.configure_vertical_eevee(
            scene,
            width=width,
            height=height,
            fps=fps,
            samples=samples,
            world_rgb=world_rgb,
        )
        scene.frame_start = frame_start
        scene.frame_end = frame_end

        if hook_mod is not None and hasattr(hook_mod, "build_beat_scene"):
            environment.setup_environment(
                scene,
                ground_z=0.0,
                repo_root=REPO_ROOT,
                art_direction=art_dir,
                beat_override=beat.get("visual_override"),
            )
            hook_mod.build_beat_scene(scene, beat, manifest, lib_bundle)
            audit = scale_rules.validate_scene_scales(scene)
            (episode_dir / f"scale_audit_beat_{b_idx:02d}.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
        else:
            _build_default_beat_scene(
                scene, beat, manifest, episode_dir, frame_start, frame_end, angle_offset_deg=angle_offset
            )

        if args.still_only:
            mid_frame = max(frame_start, (frame_start + frame_end) // 2)
            scene.frame_set(mid_frame)
            img = scene.render.image_settings
            if hasattr(img, "media_type"):
                try:
                    img.media_type = "IMAGE"
                except Exception:
                    pass
            img.file_format = "PNG"
            still_path = beats_out_dir / f"beat_{b_idx:02d}_still.png"
            scene.render.filepath = str(still_path)
            bpy.ops.render.render(write_still=True)
            print(f"[blender] Rendered still -> {still_path}")
        else:
            # v5.1 Crash-Proof PNG Sequence -> FFmpeg H.264 MP4 (never crashes Blender's internal FFmpeg writer!)
            import shutil as _shutil
            import subprocess as _subprocess

            motion_telemetry = live_motion.collect_scene_motion(scene, frame_start, frame_end)
            seq_dir = beats_out_dir / f"_seq_beat_{b_idx:02d}"
            if seq_dir.exists():
                _shutil.rmtree(seq_dir, ignore_errors=True)
            seq_dir.mkdir(parents=True, exist_ok=True)
            img = scene.render.image_settings
            if hasattr(img, "media_type"):
                try:
                    img.media_type = "IMAGE"
                except Exception:
                    pass
            img.file_format = "PNG"
            scene.render.filepath = str(seq_dir / "frame_")
            bpy.ops.render.render(animation=True)

            mp4_path = beats_out_dir / f"beat_{b_idx:02d}.mp4"
            ff_exe = _shutil.which("ffmpeg")
            if not ff_exe:
                for cand in (
                    REPO_ROOT / ".venv" / "Scripts" / "ffmpeg.exe",
                    REPO_ROOT / "tracks" / "track_a_remotion" / "node_modules" / "@remotion" / "compositor-win32-x64-msvc" / "ffmpeg.exe",
                ):
                    if cand.is_file():
                        ff_exe = str(cand)
                        break
            if not ff_exe:
                try:
                    import imageio_ffmpeg
                    ff_exe = imageio_ffmpeg.get_ffmpeg_exe()
                except Exception:
                    ff_exe = "ffmpeg"
            ff_cmd = [
                ff_exe, "-y", "-loglevel", "error",
                "-framerate", str(fps),
                "-i", str(seq_dir / "frame_%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
                str(mp4_path),
            ]
            _subprocess.run(ff_cmd, check=True)
            telemetry_dir = episode_dir / "renders"
            telemetry_dir.mkdir(parents=True, exist_ok=True)
            telemetry_path = telemetry_dir / f"beat_{b_idx:02d}_motion.json"
            with mp4_path.open("rb") as clip:
                clip_hash = hashlib.file_digest(clip, "sha256").hexdigest()
            motion_telemetry.update({
                "beat": b_idx, "fps": fps, "frame_start": frame_start, "frame_end": frame_end,
                "clip_sha256": clip_hash,
            })
            telemetry_path.write_text(json.dumps(motion_telemetry, indent=2), encoding="utf-8")
            _shutil.rmtree(seq_dir, ignore_errors=True)
            print(f"[blender] Encoded animated MP4 ({frame_end - frame_start + 1} frames @ {fps}fps) -> {mp4_path}")


if __name__ == "__main__":
    main()
