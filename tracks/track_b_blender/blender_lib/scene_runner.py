"""Headless Blender 5.3 scene runner driven by episode_manifest.json + optional workspace/<id>/episode_scene.py.

Usage:
  blender --background --factory-startup --python scene_runner.py -- --episode <workspace_dir> [--still-only] [--beat <num>]
"""

from __future__ import annotations

import argparse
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
    architecture,
    camera_rails,
    cast_builders,
    cutaway,
    environment,
    lighting,
    materials,
    osm_city,
    primitives,
    props,
    safe_bpy,
    scale_rules,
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
    query: str,
    episode_dir: Path,
    target_height_m: float,
    location: tuple[float, float, float],
    rotation_z_deg: float = 0.0,
    pose: str | None = None,
) -> bpy.types.Object | None:
    """Resolve and import a real .glb/.fbx from video-specific assets/ -> flat common-assets/<category>/,
    auto-normalizing to exact real-world metric height at Z=ground_z and optionally binding Blender 5.3 animation.
    """
    search_dirs = [
        REPO_ROOT / "assets" / category,
        REPO_ROOT / "assets",
        episode_dir / "assets",
        REPO_ROOT / "common-assets" / category,
    ]
    q_tokens = [t for t in query.lower().replace("-", "_").split("_") if len(t) >= 3]
    expanded = set(q_tokens)
    for t in q_tokens:
        if t.endswith("s") and len(t) > 3:
            expanded.add(t[:-1])

    best_path: Path | None = None
    best_score = 0
    for folder in search_dirs:
        if not folder.exists():
            continue
        for ext in ("*.glb", "*.gltf", "*.fbx"):
            for cand in sorted(folder.glob(ext)):
                stem_l = cand.stem.lower()
                score = sum(3 for t in expanded if t in stem_l.split("_")) + sum(2 for t in expanded if t in stem_l)
                if score > best_score:
                    best_score = score
                    best_path = cand
        if best_path is not None:
            break

    if best_path is None:
        return None

    before = set(bpy.data.objects)
    try:
        if best_path.suffix.lower() == ".fbx":
            bpy.ops.import_scene.fbx(filepath=str(best_path))
        else:
            bpy.ops.import_scene.gltf(filepath=str(best_path))
    except Exception:
        return None

    imported = [o for o in bpy.data.objects if o not in before]
    if not imported:
        return None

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

    return root


def _populate_scene_cast(
    scene: bpy.types.Scene,
    beat: dict,
    episode_dir: Path,
    frame_start: int,
    frame_end: int,
) -> None:
    """Populate metric 1:1 OSM city + ortho terrain, costumed 1.7m humans, animals, common-assets trees,
    ritual props/lamps, and realistic orange/gold Yajnam fire VFX.
    """
    sc = beat.get("scene_cast") or {}
    env_type = str(sc.get("environment_type", "temple_city"))
    ground_z = 0.0

    # 1. Real OpenStreetMap 3D city + draped ground_ortho.png
    osm_path = episode_dir / "maps" / "osm_layout.json"
    map_spec = sc.get("map_spec") or {}
    if map_spec.get("osm_layout_file"):
        cand = episode_dir / map_spec["osm_layout_file"]
        if cand.is_file():
            osm_path = cand
    if osm_path.is_file() and (env_type in ("temple_city", "city_aerial") or map_spec.get("mode") == "osm_3d"):
        osm_city.build_osm_city_surroundings(osm_path, ground_z=ground_z)

    # 2. Metric costumed humans (1.70m adults / 1.02m child) seated cleanly at Z=0
    humans = sc.get("humans") or []
    h_idx = 0
    is_yajnam = env_type == "palace_yajnam"
    yajna_center = (0.0, -14.0)  # In courtyard in front of 42m temple

    for h in humans:
        role = h.get("role", "villager")
        pose = h.get("pose", "standing")
        count = min(int(h.get("count", 1)), 12)
        for _ in range(count):
            if is_yajnam:
                ang = math.radians(-115.0 + h_idx * 55.0)
                rad = 2.15 if "child" not in role.lower() else 1.25
                hx = yajna_center[0] + math.sin(ang) * rad
                hy = yajna_center[1] - math.cos(ang) * rad
                rot_deg = math.degrees(math.atan2(yajna_center[0] - hx, yajna_center[1] - hy))
            else:
                ang = math.radians(-50.0 + h_idx * 22.0)
                rad = 14.5 + (h_idx % 3) * 2.2
                hx = math.sin(ang) * rad
                hy = -math.cos(ang) * rad
                rot_deg = math.degrees(-ang)

            cast_builders.build_human_figure(
                name=f"Human_{role}_{h_idx:02d}",
                role=role,
                pose=pose,
                location=(hx, hy, ground_z),
                rotation_z_deg=rot_deg,
                variant_seed=h_idx,
            )
            h_idx += 1

    # 3. Metric animals (prefers common-assets/animals/ .glb, fallback metric builder)
    for a_idx, animal in enumerate(sc.get("animals") or []):
        target_h = 2.90 if "elephant" in animal.lower() else 1.55
        loc = (-11.0 + a_idx * 8.0, -16.5, ground_z)
        imported = _import_common_or_video_glb("animals", animal, episode_dir, target_h, loc, 20.0 - a_idx * 18.0)
        if imported is None:
            cast_builders.build_animal(
                name=f"Animal_{animal}_{a_idx:02d}",
                kind=animal,
                location=loc,
                rotation_z_deg=20.0 - a_idx * 18.0,
            )

    # 4. Metric foliage trees (9m-12m, prefers real .glb from common-assets/foliage/)
    foliage_list = sc.get("foliage") or []
    tree_spots = [(-18.5, -14.0), (19.0, -13.5), (-22.0, 6.0), (22.0, 7.5), (-14.0, -24.0), (14.5, -24.0)]
    for t_idx, f_kind in enumerate(foliage_list[:6]):
        tx, ty = tree_spots[t_idx % len(tree_spots)]
        target_h = 10.5 + (t_idx % 3) * 1.2
        imported = _import_common_or_video_glb("foliage", f_kind, episode_dir, target_h, (tx, ty, ground_z), t_idx * 47.0)
        if imported is None:
            cast_builders.build_foliage_tree(
                name=f"Tree_{f_kind}_{t_idx:02d}",
                kind=f_kind,
                location=(tx, ty, ground_z),
                scale=1.0 + (t_idx % 2) * 0.14,
            )

    # 5. Real animated VFX + mandatory ritual brass lamps & kalashams
    vfx_list = sc.get("vfx") or []
    if "sacred_fire_flames" in vfx_list or "rising_embers" in vfx_list or is_yajnam:
        vfx.build_sacred_fire_yajnam(
            scene, location=(yajna_center[0], yajna_center[1], ground_z), frame_start=frame_start, frame_end=frame_end
        )
        # Surround Yajna Kund with brass oil lamps & ritual kalashams
        for lx, ly in ((-1.8, -1.6), (1.8, -1.6), (-1.9, 1.5), (1.9, 1.5)):
            props.spawn_story_prop("brass_oil_lamps", (yajna_center[0] + lx, yajna_center[1] + ly, ground_z), repo_root=REPO_ROOT, episode_dir=episode_dir)
        props.spawn_story_prop("yajna_kalasham", (yajna_center[0] + 1.25, yajna_center[1] - 0.9, ground_z), repo_root=REPO_ROOT, episode_dir=episode_dir)
        props.spawn_story_prop("yajna_kalasham", (yajna_center[0] - 1.25, yajna_center[1] - 0.9, ground_z), repo_root=REPO_ROOT, episode_dir=episode_dir)

    if "water_ripples" in vfx_list:
        vfx.build_lotus_water_pool(location=(16.5, -18.0, ground_z + 0.04), size_xy=(12.0, 9.0))
    if "divine_glow_aura" in vfx_list:
        vfx.build_divine_glow_aura(scene, location=(yajna_center[0], yajna_center[1], 1.8))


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
    style = manifest.get("style", "explainer_3d")
    sc = beat.get("scene_cast") or {}
    hdri_preset = sc.get("hdri_preset", "golden_hour")

    environment.setup_environment(
        scene, style=style, ground_z=0.0, hdri_preset=hdri_preset, repo_root=REPO_ROOT
    )
    lighting.setup_studio_lighting(style)

    imported = safe_bpy.load_hero_prop(beat.get("prop_name"), episode_dir, REPO_ROOT)
    if not imported:
        if style == "mythology_3d" or "temple" in str(sc.get("environment_type", "")) or "yajnam" in str(sc.get("environment_type", "")):
            architecture.build_dravidian_gopuram(location=(0.0, 0.0, 0.0), target_height_m=42.0)
        elif beat.get("visual_mode") == "cutaway_3d" or beat.get("camera_hint") == "cutaway_reveal":
            cutaway.build_cutaway_assembly(palette, frame_start, frame_end)
        else:
            primitives.build_orbital_hero(
                palette, frame_start, frame_end, beat_index=int(beat.get("index", 1))
            )

    _populate_scene_cast(scene, beat, episode_dir, frame_start, frame_end)

    env_type = str(sc.get("environment_type", "temple_city"))
    cam_hint = beat.get("camera_hint", "low_angle_hero")
    if env_type == "palace_yajnam":
        cam_target = (0.0, -14.0, 1.15)
        if cam_hint not in ("yajnam_closeup",):
            cam_hint = "yajnam_closeup"
    elif cam_hint in ("top_down_layout", "drone_descend"):
        cam_target = (0.0, -4.0, 8.0)
    else:
        cam_target = (0.0, 0.0, 16.0)

    camera_rails.setup_camera_rail(
        scene,
        camera_hint=cam_hint,
        frame_start=frame_start,
        frame_end=frame_end,
        target_location=cam_target,
        video_format=manifest.get("format", "short"),
        angle_offset_deg=angle_offset_deg,
    )

    # Run strict metric bounding-box sanity check
    audit = scale_rules.validate_scene_scales(scene)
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
        "architecture": architecture,
        "cast_builders": cast_builders,
        "osm_city": osm_city,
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
        world_rgb = (0.07, 0.03, 0.02) if manifest.get("style") == "mythology_3d" else (0.03, 0.05, 0.09)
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
            environment.setup_environment(scene, style=manifest.get("style", "explainer_3d"), ground_z=0.0, repo_root=REPO_ROOT)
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
            mp4_path = beats_out_dir / f"beat_{b_idx:02d}.mp4"
            _configure_mp4_output(scene, mp4_path)
            bpy.ops.render.render(animation=True)
            print(f"[blender] Rendered animation -> {mp4_path}")


if __name__ == "__main__":
    main()
