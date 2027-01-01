"""Episode manifest builder, Blender runner hook, and Remotion episode stager."""

from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path

from engine.art_director import derive_legacy_palette, generate_art_direction, load_art_direction
from engine.ref_cutout import prepare_episode_reference_cutouts
from engine.router import load_routing
from engine.schema import EpisodeManifest
from engine.script_gen import load_beats
from engine.story_gen import load_story_brief
from engine.utils import (
    EPISODES_DIR,
    BLENDER_LIB_DIR,
    ensure_episode_workspace,
    load_yaml,
    probe_media_duration,
    resolve_blender,
    run_cmd,
    validate_episode_id,
)


def build_manifest(
    episode_id: str,
    debug_safe_zones: bool = False,
) -> EpisodeManifest:
    """Assemble and persist workspace/<id>/episode_manifest.json."""
    brief = load_story_brief(episode_id)
    beats = load_beats(episode_id)
    routing = load_routing(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)

    styles_cfg = load_yaml("visual_guardrails.yaml")
    formats_cfg = load_yaml("formats.yaml").get("formats", {})
    fmt_cfg = formats_cfg.get(brief.format, formats_cfg.get("short", {}))
    video_cfg = styles_cfg["video"]

    art_dir = load_art_direction(episode_id)
    if art_dir is None:
        art_dir, _ = generate_art_direction(
            episode_id=episode_id,
            topic=brief.topic,
            story_mode=brief.mode,
            language=brief.language,
            style_hint=None if brief.style in ("dynamic", "") else brief.style,
            save=True,
        )
    palette = derive_legacy_palette(art_dir)

    fps = int(fmt_cfg.get("fps", video_cfg.get("fps", 30)))
    width = int(fmt_cfg.get("width", video_cfg.get("width", 1080)))
    height = int(fmt_cfg.get("height", video_cfg.get("height", 1920)))

    resolved_ending = brief.ending_mode
    if resolved_ending == "auto":
        if brief.part_number and brief.total_parts and brief.part_number < brief.total_parts:
            resolved_ending = "next_part"
        else:
            resolved_ending = fmt_cfg.get("default_ending", "follow")

    audio_meta_path = ep_dir / "audio_meta.json"
    audio_meta = (
        json.loads(audio_meta_path.read_text(encoding="utf-8"))
        if audio_meta_path.exists()
        else {}
    )

    master_wav = ep_dir / "master_audio.wav"
    if master_wav.exists():
        duration = round(probe_media_duration(master_wav), 3)
    else:
        duration = round(max((b.end_sec for b in beats), default=brief.target_duration_sec), 3)

    # Ensure final beat covers full audio duration cleanly
    if beats and beats[-1].end_sec < duration:
        beats[-1].end_sec = duration

    duration_frames = max(fps, int(math.ceil(duration * fps)))

    # Preserve existing QA status if manifest already exists
    prev_qa = "pending"
    manifest_path = ep_dir / "episode_manifest.json"
    if manifest_path.exists():
        try:
            prev_qa = json.loads(manifest_path.read_text(encoding="utf-8")).get(
                "qa_status", "pending"
            )
        except Exception:
            pass

    manifest = EpisodeManifest(
        episode_id=episode_id,
        title=brief.title,
        story_mode=brief.mode,
        style=brief.style,
        language=brief.language,
        format=brief.format,
        ending_mode=resolved_ending,  # type: ignore[arg-type]
        series_id=brief.series_id,
        part_number=brief.part_number,
        total_parts=brief.total_parts,
        series_badge=brief.series_badge,
        fps=fps,
        width=width,
        height=height,
        duration_seconds=duration,
        duration_frames=duration_frames,
        selected_track=routing.selected_track,
        composition_id=routing.composition_id,
        routing_reason=routing.routing_reason,
        tts_backend=audio_meta.get("tts_backend", "kokoro_onnx"),
        voice=audio_meta.get("voice", "am_adam"),
        palette=palette,
        art_direction=art_dir,
        use_felt_filter=False,
        show_top_hud=False,
        debug_safe_zones=debug_safe_zones,
        audio_file="master_audio.wav",
        captions_file="captions.json",
        beats=beats,
        assets_used=audio_meta.get("assets_used", []),
        qa_status=prev_qa,  # type: ignore[arg-type]
    )

    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return manifest


def run_blender_scene(
    episode_id: str,
    still_only: bool = False,
    beat_index: int | None = None,
) -> None:
    """Invoke headless Blender 5.3 scene_runner.py for 3D beats."""
    ep_dir = ensure_episode_workspace(episode_id)
    prepare_episode_reference_cutouts(ep_dir)
    blender_exe = resolve_blender()
    runner = BLENDER_LIB_DIR / "scene_runner.py"
    cmd = [
        blender_exe,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(runner),
        "--",
        "--episode",
        str(ep_dir),
    ]
    if still_only:
        cmd.append("--still-only")
    if beat_index is not None:
        cmd.extend(["--beat", str(beat_index)])

    print(f"[stager] Running Blender scene_runner ({'stills' if still_only else 'animation'}) ...")
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"Blender scene_runner failed (exit {res.returncode}):\n"
            f"STDOUT:\n{res.stdout[-2000:]}\nSTDERR:\n{res.stderr[-2000:]}"
        )


def sync_to_active_episode(episode_id: str) -> Path:
    """Sync one episode without touching other staged episodes."""
    validate_episode_id(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    destination = EPISODES_DIR / episode_id
    destination.mkdir(parents=True, exist_ok=True)

    for fname in ("episode_manifest.json", "master_audio.wav", "captions.json", "subtitles.srt"):
        src = ep_dir / fname
        staged = destination / fname
        if src.exists():
            shutil.copy2(src, staged)
        elif staged.is_file():
            staged.unlink()

    # Do not stage Blender's in-progress image sequences or retain deleted beat media.
    beats_src = ep_dir / "beats"
    beats_dest = destination / "beats"
    media_pattern = re.compile(r"beat_\d+(?:_still)?\.(?:mp4|png)")
    media = {
        path.name: path for path in beats_src.iterdir()
        if path.is_file() and media_pattern.fullmatch(path.name)
    } if beats_src.is_dir() else {}
    if beats_dest.is_dir():
        for path in beats_dest.iterdir():
            if path.is_file() and media_pattern.fullmatch(path.name) and path.name not in media:
                path.unlink()
    if media:
        beats_dest.mkdir(parents=True, exist_ok=True)
        for path in media.values():
            shutil.copy2(path, beats_dest / path.name)

    # Sync optional per-episode assets & maps (OSM/route basemaps)
    ep_assets = ep_dir / "assets"
    if ep_assets.exists() and any(ep_assets.iterdir()):
        shutil.copytree(ep_assets, destination / "assets", dirs_exist_ok=True)
    ep_maps = ep_dir / "maps"
    if ep_maps.exists() and any(ep_maps.iterdir()):
        shutil.copytree(ep_maps, destination / "maps", dirs_exist_ok=True)

    return destination


def stage_episode(
    episode_id: str,
    render_3d: bool = True,
    still_only: bool = False,
    beat_index: int | None = None,
    debug_safe_zones: bool = False,
) -> EpisodeManifest:
    """Build manifest, optionally render Blender 3D beats, and sync the isolated episode."""
    manifest = build_manifest(episode_id, debug_safe_zones=debug_safe_zones)
    has_3d = any(b.render_track == "track_b_3d" for b in manifest.beats)
    if render_3d and has_3d:
        run_blender_scene(episode_id, still_only=still_only, beat_index=beat_index)
    sync_to_active_episode(episode_id)
    return manifest
