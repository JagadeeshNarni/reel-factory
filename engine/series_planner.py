"""Automatic multi-part series planner and mandatory Part-1 confirmation gate."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from engine.align import align_episode
from engine.asset_qa import run_asset_qa
from engine.mesh_gen import generate_hero_meshes
from engine.packager import package_episode, render_final_video
from engine.qa_inspector import run_qa_inspection
from engine.ref_fetcher import fetch_references
from engine.art_director import derive_legacy_palette, generate_art_direction
from engine.router import route_episode
from engine.schema import (
    SeriesContinuity,
    SeriesManifest,
    SeriesPart,
    VideoFormat,
)
from engine.script_gen import generate_script
from engine.story_gen import classify_story_mode, generate_story
from engine.tts_engine import generate_audio
from engine.utils import SCRIPTS_DIR, WORKSPACE_DIR, load_yaml


def _series_path(series_id: str) -> Path:
    return SCRIPTS_DIR / f"{series_id}_series.json"


def save_series(manifest: SeriesManifest) -> Path:
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    manifest.updated_at = datetime.now(timezone.utc).isoformat()
    path = _series_path(manifest.series_id)
    path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_series(series_id: str) -> SeriesManifest:
    path = _series_path(series_id)
    if not path.is_file():
        raise FileNotFoundError(
            f"Series manifest not found: {path}. Run `python -m engine.cli series plan --series-id {series_id} ...` first."
        )
    return SeriesManifest.model_validate_json(path.read_text(encoding="utf-8"))


def estimate_optimal_parts(topic: str, video_format: VideoFormat) -> int:
    """Evaluate topic complexity and narrative density against format to decide 1..5 parts."""
    lower = topic.lower()
    words = re.findall(r"\S+", lower)
    density_score = 0

    broad_signals = [
        "complete",
        "full history",
        "evolution",
        "empire",
        "dynasty",
        "war",
        "secret",
        "mysteries",
        "story behind",
        "how it was built",
        "built",
        "architecture",
        "mythology",
        "origin",
        "rise and fall",
        "timeline",
        "biography",
        "journey",
    ]
    for sig in broad_signals:
        if sig in lower:
            density_score += 2

    # Multi-question / multi-clause topics need separate parts
    if lower.count("?") >= 2 or " and " in lower or "&" in lower or "," in lower:
        density_score += 2
    if len(words) >= 9:
        density_score += 1
    if len(words) >= 15:
        density_score += 2

    if video_format == "youtube":
        # Long-form YouTube holds more per episode; split only for very broad epics
        if density_score >= 6:
            return 3
        if density_score >= 4:
            return 2
        return 1

    # Short-form (55-85s): split multi-arc topics so nothing feels rushed
    if density_score >= 7:
        return 4
    if density_score >= 4:
        return 3
    if density_score >= 2:
        return 2
    return 1


def plan_series(
    series_id: str,
    topic: str,
    mode: str = "auto",
    style: str = "dynamic",
    language: str = "en",
    video_format: VideoFormat = "short",
    track: Literal["auto", "2d", "3d", "hybrid"] = "auto",
    parts: str = "auto",
    voice: str | None = None,
) -> SeriesManifest:
    """Plan a standalone or multi-part series and save scripts/<series_id>_series.json."""
    resolved_mode = classify_story_mode(topic, mode)
    if parts == "auto":
        total_parts = estimate_optimal_parts(topic, video_format)
    else:
        total_parts = max(1, min(5, int(parts)))

    voices_cfg = load_yaml("voices.yaml")
    lang_cfg = voices_cfg["languages"].get(language, voices_cfg["languages"]["en"])
    resolved_voice = voice or lang_cfg.get("default_voice", "am_adam")
    art_dir, _ = generate_art_direction(
        f"{series_id}_part01",
        topic=topic,
        story_mode=resolved_mode,
        language=language,
        style_hint=None if style == "dynamic" else style,
        save=False,
    )
    palette = derive_legacy_palette(art_dir)

    shared_refs_dir = WORKSPACE_DIR / series_id / "shared_refs"
    shared_assets_dir = WORKSPACE_DIR / series_id / "shared_assets"
    shared_refs_dir.mkdir(parents=True, exist_ok=True)
    shared_assets_dir.mkdir(parents=True, exist_ok=True)

    arc_templates = [
        ("The Hidden Spark & Origin", "How it all started and the first shocking clue."),
        ("The Build & Engineering Secret", "Inside the mechanism, construction, or turning point."),
        ("The Hidden Detail Nobody Notices", "Deep-dive cutaway into the most surprising feature."),
        ("The Climax & Legacy", "How the final pieces locked together and changed history."),
        ("The Aftermath & Untold Epilogue", "What remains standing today and the final reveal."),
    ]

    final_ending: Literal["follow", "youtube_cta"] = (
        "youtube_cta" if video_format == "youtube" else "follow"
    )

    series_parts: list[SeriesPart] = []
    for p in range(1, total_parts + 1):
        ep_id = f"{series_id}_part{p:02d}" if total_parts > 1 else series_id
        arc_label, arc_desc = arc_templates[(p - 1) % len(arc_templates)]
        is_final = p == total_parts
        part_ending: Literal["follow", "next_part", "youtube_cta"] = (
            final_ending if is_final else "next_part"
        )
        callback = (
            None
            if p == 1
            else f"Remember the cliffhanger at the end of Part {p - 1}? Here is what happened next!"
        )
        cliffhanger = (
            None
            if is_final
            else f"Wait until Part {p + 1}, where the biggest secret behind {topic} finally comes out!"
        )
        series_parts.append(
            SeriesPart(
                part_number=p,
                episode_id=ep_id,
                title=f"{topic[:52]} — {arc_label}" if total_parts > 1 else topic[:72],
                story_arc_summary=f"{arc_label}: {arc_desc} (Focus: {topic})",
                opening_callback=callback,
                ending_mode=part_ending,
                cliffhanger_hook=cliffhanger,
                status="pending",
            )
        )

    manifest = SeriesManifest(
        series_id=series_id,
        series_title=topic[:72],
        topic=topic,
        story_mode=resolved_mode,
        format=video_format,
        language=language,
        track=track,
        style_preset=style,
        voice=resolved_voice,
        total_parts=total_parts,
        approval_status="planned",
        locked_continuity=SeriesContinuity(
            style_preset=style,
            palette=palette,
            badge_format="PART {part:02d} / {total:02d}",
            voice=resolved_voice,
            shared_refs_dir=str(shared_refs_dir),
            shared_assets_dir=str(shared_assets_dir),
            hero_glb_paths={},
        ),
        parts=series_parts,
    )
    save_series(manifest)
    return manifest


def _execute_single_part(
    manifest: SeriesManifest,
    part: SeriesPart,
    duration_sec: float = 15.0,
    run_refs_and_mesh: bool = False,
    render: bool = True,
) -> dict[str, Path]:
    badge = (
        manifest.locked_continuity.badge_format.format(
            part=part.part_number, total=manifest.total_parts
        )
        if manifest.total_parts > 1
        else None
    )

    generate_story(
        episode_id=part.episode_id,
        topic=manifest.topic,
        mode=manifest.story_mode,
        style=manifest.locked_continuity.style_preset,
        language=manifest.language,
        target_duration_sec=duration_sec,
        video_format=manifest.format,
        ending_mode=part.ending_mode,
        series_id=manifest.series_id,
        part_number=part.part_number,
        total_parts=manifest.total_parts,
        series_badge=badge,
    )
    generate_script(episode_id=part.episode_id)
    route_episode(episode_id=part.episode_id, requested_track=manifest.track)

    if run_refs_and_mesh:
        fetch_references(episode_id=part.episode_id, series_id=manifest.series_id)
        mesh_res = generate_hero_meshes(episode_id=part.episode_id, series_id=manifest.series_id)
        for prop, info in mesh_res.items():
            if info.get("glb_path"):
                manifest.locked_continuity.hero_glb_paths[prop] = info["glb_path"]
        try:
            run_asset_qa(episode_id=part.episode_id)
        except Exception as exc:
            print(f"[series] Asset QA note: {exc}")

    generate_audio(
        episode_id=part.episode_id,
        voice_override=manifest.locked_continuity.voice,
    )
    align_episode(episode_id=part.episode_id)
    run_qa_inspection(episode_id=part.episode_id)

    if render:
        render_final_video(episode_id=part.episode_id)
        return package_episode(episode_id=part.episode_id)
    return {}


def run_series_part1(
    series_id: str,
    duration_sec: float = 15.0,
    run_refs_and_mesh: bool = False,
    render: bool = True,
) -> SeriesManifest:
    """Execute ONLY Part 1, set approval_status='part1_awaiting_confirmation', and HARD STOP."""
    manifest = load_series(series_id)
    part1 = manifest.parts[0]
    outputs = _execute_single_part(
        manifest,
        part1,
        duration_sec=duration_sec,
        run_refs_and_mesh=run_refs_and_mesh,
        render=render,
    )
    part1.status = "rendered"
    manifest.approval_status = (
        "completed" if manifest.total_parts == 1 else "part1_awaiting_confirmation"
    )
    save_series(manifest)

    if manifest.total_parts > 1:
        print("\n" + "=" * 72)
        print(f"HARD STOP — PART 1 COMPLETE ({part1.episode_id})")
        print("=" * 72)
        for k, p in outputs.items():
            print(f"  Part 1 {k.upper()}: {p}")
        print(f"  QA Contact Sheet: workspace/{part1.episode_id}/qa_contact_sheet.png")
        print(f"  Planned Remaining Parts ({manifest.total_parts - 1}):")
        for p in manifest.parts[1:]:
            print(f"    - Part {p.part_number} ({p.episode_id}): {p.title} [ending={p.ending_mode}]")
        print(
            "\nIs Part 1 good to go? Reply 'approve' (run `series approve` + `series continue`) "
            "to auto-generate Parts 2..N with this exact locked style, or tell me what to 'rework' on Part 1."
        )
        print("=" * 72 + "\n")
    return manifest


def rework_series_part1(
    series_id: str,
    style: str | None = None,
    voice: str | None = None,
    duration_sec: float = 15.0,
    render: bool = True,
) -> SeriesManifest:
    """Rework Part 1, propagate style/voice changes into locked_continuity, and STOP again for confirmation."""
    manifest = load_series(series_id)
    manifest.approval_status = "part1_rework_requested"
    if style:
        manifest.style_preset = style
        manifest.locked_continuity.style_preset = style
        new_art, _ = generate_art_direction(
            f"{series_id}_part01",
            topic=manifest.topic,
            story_mode=manifest.story_mode,
            language=manifest.language,
            style_hint=style,
            save=False,
        )
        manifest.locked_continuity.art_direction = new_art
        manifest.locked_continuity.palette = derive_legacy_palette(new_art)
    if voice:
        manifest.voice = voice
        manifest.locked_continuity.voice = voice
    save_series(manifest)

    return run_series_part1(series_id, duration_sec=duration_sec, render=render)


def approve_series(series_id: str) -> SeriesManifest:
    """Explicitly approve Part 1 and unlock Parts 2..N."""
    manifest = load_series(series_id)
    if manifest.total_parts <= 1:
        manifest.approval_status = "completed"
        manifest.parts[0].status = "approved"
    else:
        manifest.approval_status = "approved_for_remaining"
        manifest.parts[0].status = "approved"
    save_series(manifest)
    print(f"[series] Approved Part 1 for '{series_id}'. Status is now '{manifest.approval_status}'.")
    return manifest


def continue_series(
    series_id: str,
    duration_sec: float = 15.0,
    render: bool = True,
) -> SeriesManifest:
    """Generate Parts 2..N sequentially. HARD GUARD refuses to run unless approval_status == 'approved_for_remaining'."""
    manifest = load_series(series_id)
    if manifest.approval_status != "approved_for_remaining":
        raise PermissionError(
            f"BLOCKED: Cannot run Parts 2..N for series '{series_id}' because approval_status is "
            f"'{manifest.approval_status}' (required: 'approved_for_remaining'). "
            f"Inspect Part 1 first and run `python -m engine.cli series approve --series-id {series_id}`."
        )

    for part in manifest.parts[1:]:
        if part.status == "approved":
            continue
        _execute_single_part(
            manifest,
            part,
            duration_sec=duration_sec,
            run_refs_and_mesh=False,  # Reuses Part 1's locked shared refs & hero assets
            render=render,
        )
        part.status = "rendered"
        save_series(manifest)

    manifest.approval_status = "completed"
    save_series(manifest)
    print(f"[series] Completed all {manifest.total_parts} parts for '{series_id}'.")
    return manifest
