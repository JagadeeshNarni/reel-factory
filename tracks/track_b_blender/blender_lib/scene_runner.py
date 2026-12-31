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
    architecture,
    camera_rails,
    cast_builders,
    cutaway,
    environment,
    lighting,
    materials,
    osm_city,
    primitives,
    safe_bpy,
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


def _populate_scene_cast(
    scene: bpy.types.Scene,
    beat: dict,
    episode_dir: Path,
    frame_start: int,
    frame_end: int,
) -> None:
    """Populate real OSM city blocks, humans, animals, foliage trees, and fire/water VFX from beat.scene_cast."""
    sc = beat.get("scene_cast") or {}
    ground_z = -1.65

    # 1. Real OpenStreetMap 3D city surroundings if osm_layout.json exists
    osm_path = episode_dir / "maps" / "osm_layout.json"
    map_spec = sc.get("map_spec") or {}
    if map_spec.get("osm_layout_file"):
        cand = episode_dir / map_spec["osm_layout_file"]
        if cand.is_file():
            osm_path = cand
    if osm_path.is_file() and (sc.get("environment_type", "temple_city") in ("temple_city", "city_aerial") or map_spec.get("mode") == "osm_3d"):
        osm_city.build_osm_city_surroundings(osm_path, ground_z=ground_z)

    # 2. Articulated humans in foreground / courtyard
    humans = sc.get("humans") or []
    h_idx = 0
    for h in humans:
        role = h.get("role", "villager")
        pose = h.get("pose", "standing")
        count = min(int(h.get("count", 1)), 12)
        for c in range(count):
            ang = math.radians(-55.0 + (h_idx * 26.0))
            rad = 2.4 + (h_idx % 3) * 0.65
            hx = math.sin(ang) * rad
            hy = -math.cos(ang) * rad - 0.8
            cast_builders.build_human_figure(
                name=f"Human_{role}_{h_idx:02d}",
                role=role,
                pose=pose,
                location=(hx, hy, ground_z),
                rotation_z_deg=math.degrees(-ang),
            )
            h_idx += 1

    # 3. Articulated animals
    for a_idx, animal in enumerate(sc.get("animals") or []):
        cast_builders.build_animal(
            name=f"Animal_{animal}_{a_idx:02d}",
            kind=animal,
            location=(-2.8 + a_idx * 2.2, -3.2, ground_z),
            rotation_z_deg=25.0 - a_idx * 20.0,
        )

    # 4. Foliage trees framing foreground & mid-ground
    foliage_list = sc.get("foliage") or []
    tree_spots = [(-3.4, -2.2), (3.5, -1.9), (-4.2, 1.4), (4.1, 1.8)]
    for t_idx, f_kind in enumerate(foliage_list[:4]):
        tx, ty = tree_spots[t_idx % len(tree_spots)]
        cast_builders.build_foliage_tree(
            name=f"Tree_{f_kind}_{t_idx:02d}",
            kind=f_kind,
            location=(tx, ty, ground_z),
            scale=0.95 + (t_idx % 2) * 0.18,
        )

    # 5. Real animated VFX (fire, water, divine glow)
    vfx_list = sc.get("vfx") or []
    if "sacred_fire_flames" in vfx_list or "rising_embers" in vfx_list:
        vfx.build_sacred_fire_yajnam(scene, location=(0.0, -2.1, ground_z), frame_start=frame_start, frame_end=frame_end)
    if "water_ripples" in vfx_list:
        vfx.build_lotus_water_pool(location=(2.8, -2.6, ground_z + 0.03), size_xy=(2.6, 2.0))
    if "divine_glow_aura" in vfx_list:
        vfx.build_divine_glow_aura(scene, location=(0.0, -1.2, -0.3))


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
        scene, style=style, ground_z=-1.65, hdri_preset=hdri_preset, repo_root=REPO_ROOT
    )
    lighting.setup_studio_lighting(style)

    imported = safe_bpy.load_hero_prop(beat.get("prop_name"), episode_dir, REPO_ROOT)
    if not imported:
        if style == "mythology_3d" or "temple" in str(sc.get("environment_type", "")):
            architecture.build_dravidian_gopuram(location=(0.0, 0.0, -1.65), scale=1.0)
        elif beat.get("visual_mode") == "cutaway_3d" or beat.get("camera_hint") == "cutaway_reveal":
            cutaway.build_cutaway_assembly(palette, frame_start, frame_end)
        else:
            primitives.build_orbital_hero(
                palette, frame_start, frame_end, beat_index=int(beat.get("index", 1))
            )

    _populate_scene_cast(scene, beat, episode_dir, frame_start, frame_end)

    env_type = str(sc.get("environment_type", "temple_city"))
    if env_type == "palace_yajnam":
        cam_target = (0.0, -1.8, -0.75)
    else:
        cam_target = (0.0, 0.0, 0.85)

    camera_rails.setup_camera_rail(
        scene,
        camera_hint=beat.get("camera_hint", "low_angle_hero"),
        frame_start=frame_start,
        frame_end=frame_end,
        target_location=cam_target,
        video_format=manifest.get("format", "short"),
        angle_offset_deg=angle_offset_deg,
    )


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
            environment.setup_environment(scene, style=manifest.get("style", "explainer_3d"), ground_z=-1.65)
            hook_mod.build_beat_scene(scene, beat, manifest, lib_bundle)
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
