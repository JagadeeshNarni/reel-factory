"""Final-video motion diagnostics and complete 10-gate production release audit."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw

from engine.art_director import contrast_ratio
from engine.qa_inspector import (
    analyze_frame_visibility,
    analyze_image_motion,
    analyze_scene_motion,
)
from engine.script_gen import lint_dialogue, load_beats
from engine.story_gen import load_story_brief
from engine.utils import (
    REPO_ROOT,
    ensure_episode_workspace,
    load_yaml,
    probe_media_duration,
    resolve_ffmpeg,
    resolve_ffprobe,
    validate_episode_id,
)


def audit_final_motion(episode_id: str, video: Path, audit_dir: Path) -> dict:
    """Inspect final-video frames and clip-bound Blender telemetry for each beat."""
    validate_episode_id(episode_id)
    episode = ensure_episode_workspace(episode_id).resolve()
    manifest_path = episode / "episode_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("episode_id") != episode_id:
        raise ValueError(f"Manifest episode does not match {episode_id}")
    if not video.is_file():
        raise FileNotFoundError(f"Final video not found: {video}")
    duration = probe_media_duration(video)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid final video duration: {video}")
    beats = manifest.get("beats")
    if not isinstance(beats, list) or not beats:
        raise ValueError("Manifest has no beats")
    fmt = manifest["format"]
    fps = float(manifest["fps"])
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Manifest frame rate must be positive")

    audit_dir.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = (320, 180) if fmt == "youtube" else (270, 480)
    header = 30
    sheet = Image.new("RGB", (tile_w * 3, (tile_h + header) * len(beats)), "#101820")
    draw = ImageDraw.Draw(sheet)
    results = []
    with tempfile.TemporaryDirectory() as temp:
        for row, beat in enumerate(beats):
            index = int(beat["index"])
            start, end = float(beat["start_sec"]), float(beat["end_sec"])
            if not all(math.isfinite(value) for value in (start, end)) or start < 0 or end <= start or end > duration + 1 / fps:
                raise ValueError(f"Beat {index} is outside the final video")
            images = []
            times = []
            for col, fraction in enumerate((0.1, 0.5, 0.9)):
                ts = min(duration - 0.5 / fps, start + (end - start) * fraction)
                frame_path = Path(temp) / f"beat_{index:02d}_{col}.png"
                subprocess.run([
                    resolve_ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{ts:.6f}",
                    "-i", str(video), "-frames:v", "1", str(frame_path),
                ], check=True)
                with Image.open(frame_path) as frame:
                    image = frame.convert("RGB")
                images.append(image)
                times.append(round(ts, 3))
                sheet.paste(image.resize((tile_w, tile_h), Image.Resampling.LANCZOS),
                            (col * tile_w, row * (tile_h + header) + header))
                draw.text((col * tile_w + 6, row * (tile_h + header) + 6),
                          f"Beat {index:02d} - {fraction:.0%} - {ts:.2f}s", fill="white")
            pixels = analyze_image_motion(images, video_format=fmt)
            scene = None
            if beat.get("render_track") == "track_b_3d":
                clip = (episode / (beat.get("video_file") or Path("beats") / f"beat_{index:02d}.mp4")).resolve()
                if not clip.is_relative_to(episode):
                    raise ValueError(f"Beat {index} clip escapes the episode workspace")
                scene = analyze_scene_motion(episode / "renders" / f"beat_{index:02d}_motion.json", clip, index)
            results.append({"beat": index, "sample_times_s": times, "pixel_motion": pixels, "scene_motion": scene})

    strips = audit_dir / "motion_strips.png"
    sheet.save(strips)
    report = {
        "episode_id": episode_id,
        "final_video": str(video.resolve()),
        "motion_strips": str(strips.resolve()),
        "scope": "motion diagnostics only; not a ten-gate production scorecard",
        "beats": results,
    }
    (audit_dir / "motion_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _probe_video_streams(video: Path) -> dict:
    cmd = [
        resolve_ffprobe(),
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,codec_name,width,height,r_frame_rate,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def _measure_lufs_and_peak(video: Path) -> tuple[float | None, float | None]:
    cmd = [
        resolve_ffmpeg(),
        "-y",
        "-i",
        str(video),
        "-af",
        "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", res.stderr, flags=re.DOTALL)
    if not matches:
        return None, None
    data = json.loads(matches[-1])
    try:
        lufs = float(data["input_i"])
    except Exception:
        lufs = None
    try:
        tp = float(data["input_tp"])
    except Exception:
        tp = None
    return lufs, tp


def _stitch_map_and_ref_check(episode_dir: Path, audit_dir: Path) -> Path | None:
    map_img = episode_dir / "qa_map_vs_layout.png"
    ref_img = episode_dir / "qa_ref_vs_3d.png"
    panels = []
    for p in (ref_img, map_img):
        if p.is_file():
            with Image.open(p) as im:
                panels.append(im.convert("RGB"))
    if not panels:
        return None
    target_w = max(im.width for im in panels)
    resized = []
    for im in panels:
        if im.width != target_w:
            nh = int(round(im.height * (target_w / float(im.width))))
            resized.append(im.resize((target_w, nh), Image.Resampling.LANCZOS))
        else:
            resized.append(im)
    gap = 16
    total_h = sum(im.height for im in resized) + gap * (len(resized) - 1)
    canvas = Image.new("RGB", (target_w, total_h), (14, 18, 24))
    y = 0
    for im in resized:
        canvas.paste(im, (0, y))
        y += im.height + gap
    out = audit_dir / "map_and_ref_check.png"
    canvas.save(out)
    return out


def run_full_production_audit(
    episode_id: str,
    video: Path,
    txt_path: Path,
    audit_dir: Path,
) -> dict:
    """Run the complete 10-gate production audit on final MP4 + companion TXT."""
    validate_episode_id(episode_id)
    episode = ensure_episode_workspace(episode_id).resolve()
    manifest = json.loads((episode / "episode_manifest.json").read_text(encoding="utf-8"))
    guardrails = load_yaml("visual_guardrails.yaml")
    fmt = manifest["format"]
    beats_raw = manifest.get("beats") or []

    motion_report = audit_final_motion(episode_id, video, audit_dir)
    map_ref_path = _stitch_map_and_ref_check(episode, audit_dir)

    # Gate 1: Real Live 3D Motion
    pixel_mads = [b["pixel_motion"]["min_mad"] for b in motion_report["beats"]]
    pixel_ok = all(b["pixel_motion"]["passed"] for b in motion_report["beats"])
    scene_ok = all(
        b["scene_motion"] is None or b["scene_motion"]["passed"]
        for b in motion_report["beats"]
    )
    sigs = [
        (b.get("camera_hint"), b.get("visual_mode"), b.get("prop_name"))
        for b in beats_raw
    ]
    dup_consecutive = sum(1 for a, b in zip(sigs, sigs[1:]) if a == b)
    g1_pass = pixel_ok and scene_ok and dup_consecutive == 0

    # Gate 2: Character & Asset Quality
    scale_audits = []
    scale_violations = []
    for b in beats_raw:
        sa_path = episode / f"scale_audit_beat_{int(b['index']):02d}.json"
        if sa_path.is_file():
            sa = json.loads(sa_path.read_text(encoding="utf-8"))
            scale_audits.append(sa)
            if not sa.get("passed", True):
                scale_violations.extend(sa.get("violations") or [f"Beat {b['index']} scale fail"])
    cast_path = episode / "cast_manifest.json"
    cast_data = json.loads(cast_path.read_text(encoding="utf-8")) if cast_path.is_file() else {}
    reused_humans = [
        role
        for role, info in (cast_data.get("humans") or {}).items()
        if info.get("source") in ("common-assets", "assets") and float(info.get("fit_score", 0.0)) >= 0.65
    ]
    g2_pass = bool(scale_audits) and len(scale_violations) == 0

    # Gate 3: Cinematography, Shot Variety & Rich Topic Colors
    vis_stats = []
    with tempfile.TemporaryDirectory() as td:
        for b in motion_report["beats"]:
            mid_ts = b["sample_times_s"][1]
            mid_png = Path(td) / f"mid_{b['beat']:02d}.png"
            subprocess.run(
                [
                    resolve_ffmpeg(),
                    "-y",
                    "-loglevel",
                    "error",
                    "-ss",
                    f"{mid_ts:.6f}",
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    str(mid_png),
                ],
                check=True,
            )
            beat_meta = next((x for x in beats_raw if int(x["index"]) == int(b["beat"])), {})
            vis = analyze_frame_visibility(
                mid_png,
                allow_dark_silhouette=bool(beat_meta.get("allow_dark_silhouette", False)),
                guardrails=guardrails,
            )
            vis["beat"] = b["beat"]
            vis_stats.append(vis)
    cam_hints = sorted({str(b.get("camera_hint") or "") for b in beats_raw if b.get("camera_hint")})
    vis_ok = all(v["passed"] for v in vis_stats)
    g3_pass = vis_ok and len(cam_hints) >= 3

    # Gate 4: Real-World Maps, 2048px Aerial Layout & Reference-Faithful Landmark
    ortho_path = episode / "maps" / "ground_ortho.png"
    ortho_meta_path = episode / "maps" / "ground_ortho_meta.json"
    ortho_size = None
    if ortho_path.is_file():
        with Image.open(ortho_path) as im:
            ortho_size = list(im.size)
    ortho_meta = json.loads(ortho_meta_path.read_text(encoding="utf-8")) if ortho_meta_path.is_file() else {}
    has_cos_lat_meta = all(k in ortho_meta for k in ("width_m", "height_m", "offset_x_m", "offset_y_m"))
    clean_cutouts = sorted((episode / "refs").glob("*_clean.png")) if (episode / "refs").is_dir() else []
    hero_glbs = list((episode / "assets").glob("*.glb")) if (episode / "assets").is_dir() else []
    landmark_mode = (
        "real_glb"
        if hero_glbs
        else ("reference_parallax_3d" if clean_cutouts else "procedural_proxy")
    )
    qa_ref_ok = (episode / "qa_ref_vs_3d.png").is_file()
    qa_map_ok = (episode / "qa_map_vs_layout.png").is_file()
    g4_pass = (
        ortho_size == [2048, 2048]
        and has_cos_lat_meta
        and qa_ref_ok
        and qa_map_ok
        and landmark_mode in ("real_glb", "reference_parallax_3d")
    )

    # Gate 5: Casual Storyteller Script
    brief = load_story_brief(episode_id)
    beats_models = load_beats(episode_id)
    lint_issues = lint_dialogue(beats_models, brief)
    sources_path = episode / "sources.json"
    sources_data = json.loads(sources_path.read_text(encoding="utf-8")) if sources_path.is_file() else {}
    if isinstance(sources_data, dict):
        source_entries = sources_data.get("sources") or sources_data.get("claims") or brief.source_notes or []
    elif isinstance(sources_data, list):
        source_entries = sources_data
    else:
        source_entries = brief.source_notes or []
    sources_count = len(source_entries)
    has_hook = bool(beats_models and beats_models[0].role == "hook")
    has_cliffhanger = bool(beats_models and beats_models[-1].role == "outro_cta")
    g5_pass = len(lint_issues) == 0 and has_hook and has_cliffhanger and (brief.mode != "real" or sources_count >= 1)

    # Gate 6: Expressive Local Storyteller Audio & Mix
    audio_meta_path = episode / "audio_meta.json"
    audio_meta = json.loads(audio_meta_path.read_text(encoding="utf-8")) if audio_meta_path.is_file() else {}
    phrases = audio_meta.get("phrases") or []
    distinct_prosody = len({(p.get("rate"), p.get("pitch")) for p in phrases})
    max_pause = max((float(p.get("pause_after_s", 0.0)) for p in phrases), default=0.0)
    music_rms = 0.0
    sfx_rms = 0.0
    if (episode / "music_stem.wav").is_file():
        m_arr, _ = sf.read(episode / "music_stem.wav", dtype="float32")
        music_rms = float(np.sqrt(np.mean(m_arr ** 2)))
    if (episode / "sfx_stem.wav").is_file():
        s_arr, _ = sf.read(episode / "sfx_stem.wav", dtype="float32")
        sfx_rms = float(np.sqrt(np.mean(s_arr ** 2)))
    lufs, true_peak = _measure_lufs_and_peak(video)
    lufs_ok = lufs is not None and -16.0 <= lufs <= -12.5
    peak_ok = true_peak is not None and true_peak <= 0.0
    g6_pass = distinct_prosody >= 2 and max_pause >= 0.25 and music_rms > 1e-4 and sfx_rms > 1e-4 and lufs_ok and peak_ok

    # Gate 7: Clean Subtitles-Only Frame
    typo = (manifest.get("art_direction") or {}).get("typography") or {}
    sub_fg = typo.get("subtitle_text_color") or "#F5F5F5"
    sub_bg = typo.get("subtitle_bg_color") or "#161C14"
    wcag_ratio = round(contrast_ratio(sub_fg, sub_bg), 2)
    min_wcag = float(guardrails["accessibility"]["min_subtitle_contrast_ratio"])
    no_top_hud = (
        not manifest.get("show_top_hud", False)
        and manifest.get("series_badge") is None
        and all(not b.get("on_screen_pill") and not b.get("counter_overlay") for b in beats_raw)
    )
    captions_path = episode / "captions.json"
    captions = json.loads(captions_path.read_text(encoding="utf-8")) if captions_path.is_file() else []
    cap_cov = (
        round((float(captions[-1].get("endMs", 0)) / 1000.0) / max(1.0, float(manifest["duration_seconds"])), 3)
        if captions
        else 0.0
    )
    g7_pass = no_top_hud and wcag_ratio >= min_wcag and len(captions) > 0 and cap_cov >= 0.80

    # Gate 8: Technical Render Spec
    probe = _probe_video_streams(video)
    v_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
    exp_w, exp_h = (1920, 1080) if fmt == "youtube" else (1080, 1920)
    act_w, act_h = int(v_stream.get("width", 0)), int(v_stream.get("height", 0))
    fps_parts = str(v_stream.get("r_frame_rate", "0/1")).split("/")
    act_fps = round(float(fps_parts[0]) / max(1.0, float(fps_parts[1])), 2) if len(fps_parts) == 2 else 0.0
    v_dur = float(v_stream.get("duration") or probe.get("format", {}).get("duration") or 0.0)
    a_dur = float(a_stream.get("duration") or v_dur)
    av_sync_ms = round(abs(v_dur - a_dur) * 1000.0, 1)
    g8_pass = (
        act_w == exp_w
        and act_h == exp_h
        and act_fps >= 24.0
        and v_stream.get("codec_name") == "h264"
        and a_stream.get("codec_name") == "aac"
        and av_sync_ms < 80.0
    )

    # Gate 9: Deliverable Hygiene
    md_sibling = txt_path.with_suffix(".md")
    txt_content = txt_path.read_text(encoding="utf-8") if txt_path.is_file() else ""
    has_ig = "INSTAGRAM" in txt_content.upper()
    has_x = "X (TWITTER)" in txt_content.upper() or "TWITTER" in txt_content.upper()
    has_yt = "YOUTUBE" in txt_content.upper()
    g9_pass = (
        video.is_file()
        and video.stat().st_size > 0
        and txt_path.is_file()
        and txt_path.stat().st_size > 0
        and not md_sibling.exists()
        and has_ig
        and has_x
        and has_yt
    )

    # Gate 10: Strict Git Hygiene
    git_res = subprocess.run(
        ["git", "--no-pager", "status", "--short"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    banned_prefixes = (
        "common-assets/",
        "assets/",
        "scripts/",
        "workspace/",
        "output/",
        "tracks/track_a_remotion/public/episodes/",
    )
    leaked = []
    for line in git_res.stdout.splitlines():
        path_part = line[3:].strip().replace("\\", "/")
        if any(path_part.startswith(bp) for bp in banned_prefixes):
            leaked.append(path_part)
    g10_pass = len(leaked) == 0

    gates = {
        "gate_1_live_3d_motion": {
            "status": "PASS" if g1_pass else "FAIL",
            "min_mad": min(pixel_mads) if pixel_mads else 0.0,
            "per_beat_mad": {b["beat"]: b["pixel_motion"]["min_mad"] for b in motion_report["beats"]},
            "scene_motion_all_passed": scene_ok,
            "duplicate_consecutive_beats": dup_consecutive,
        },
        "gate_2_character_asset_quality": {
            "status": "PASS" if g2_pass else "FAIL",
            "scale_audits_checked": len(scale_audits),
            "scale_violations": scale_violations,
            "reused_common_humans": reused_humans,
        },
        "gate_3_cinematography_colors": {
            "status": "PASS" if g3_pass else "FAIL",
            "distinct_camera_hints": cam_hints,
            "mean_luminance_range": [
                min(v["mean_luminance"] for v in vis_stats),
                max(v["mean_luminance"] for v in vis_stats),
            ] if vis_stats else [],
            "max_clipped_white_ratio": max((v["clipped_white_ratio"] for v in vis_stats), default=0.0),
            "visibility_flags": [f"Beat {v['beat']}: {fl}" for v in vis_stats for fl in v["flags"]],
        },
        "gate_4_maps_and_landmark": {
            "status": "PASS" if g4_pass else "FAIL",
            "ground_ortho_size": ortho_size,
            "has_cos_lat_meta": has_cos_lat_meta,
            "landmark_mode": landmark_mode,
            "qa_ref_vs_3d": qa_ref_ok,
            "qa_map_vs_layout": qa_map_ok,
        },
        "gate_5_casual_script": {
            "status": "PASS" if g5_pass else "FAIL",
            "language": brief.language,
            "lint_issues": lint_issues,
            "sources_count": sources_count,
            "has_hook": has_hook,
            "has_cliffhanger": has_cliffhanger,
        },
        "gate_6_expressive_audio_mix": {
            "status": "PASS" if g6_pass else "FAIL",
            "phrase_count": len(phrases),
            "distinct_prosody_profiles": distinct_prosody,
            "max_dramatic_pause_s": round(max_pause, 3),
            "music_stem_rms": round(music_rms, 5),
            "sfx_stem_rms": round(sfx_rms, 5),
            "integrated_lufs": lufs,
            "true_peak_dbfs": true_peak,
        },
        "gate_7_subtitles_only_frame": {
            "status": "PASS" if g7_pass else "FAIL",
            "no_top_hud": no_top_hud,
            "subtitle_wcag_contrast": wcag_ratio,
            "caption_tokens": len(captions),
            "caption_coverage_ratio": cap_cov,
        },
        "gate_8_technical_render_spec": {
            "status": "PASS" if g8_pass else "FAIL",
            "resolution": f"{act_w}x{act_h}",
            "fps": act_fps,
            "video_codec": v_stream.get("codec_name"),
            "audio_codec": a_stream.get("codec_name"),
            "av_sync_delta_ms": av_sync_ms,
        },
        "gate_9_deliverable_hygiene": {
            "status": "PASS" if g9_pass else "FAIL",
            "mp4_bytes": video.stat().st_size if video.is_file() else 0,
            "txt_bytes": txt_path.stat().st_size if txt_path.is_file() else 0,
            "md_exists": md_sibling.exists(),
            "sections_present": {"instagram": has_ig, "x": has_x, "youtube": has_yt},
        },
        "gate_10_git_hygiene": {
            "status": "PASS" if g10_pass else "FAIL",
            "leaked_ephemeral_paths": leaked,
        },
    }

    passed_count = sum(1 for g in gates.values() if g["status"] == "PASS")
    scorecard = {
        "episode_id": episode_id,
        "final_video": str(video.resolve()),
        "companion_txt": str(txt_path.resolve()),
        "motion_strips": motion_report["motion_strips"],
        "map_and_ref_check": str(map_ref_path.resolve()) if map_ref_path else None,
        "gates_passed": passed_count,
        "gates_total": len(gates),
        "all_passed": passed_count == len(gates),
        "gates": gates,
    }
    (audit_dir / "scorecard.json").write_text(json.dumps(scorecard, indent=2), encoding="utf-8")
    return scorecard


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", required=True, dest="episode_id")
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--txt", type=Path, default=None, help="Companion .txt path to run full 10-gate audit")
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    if args.txt is not None:
        report = run_full_production_audit(args.episode_id, args.video, args.txt, args.out_dir)
        print(json.dumps(report, indent=2))
        if not report["all_passed"]:
            raise SystemExit(1)
        return
    report = audit_final_motion(args.episode_id, args.video, args.out_dir)
    print(json.dumps(report, indent=2))
    if any(not beat["pixel_motion"]["passed"] or
           (beat["scene_motion"] is not None and not beat["scene_motion"]["passed"])
           for beat in report["beats"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
