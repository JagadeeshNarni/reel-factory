"""QA Inspector: renders 1 midpoint still per beat and stitches labeled contact sheet with 9:16 safe-zone guides."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from engine.stager import build_manifest, run_blender_scene, sync_to_active_episode
from engine.utils import REMOTION_DIR, ensure_episode_workspace, load_yaml, probe_media_duration, run_cmd


def _npx_executable() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _draw_safe_zone_guides(
    img: Image.Image,
    label: str,
    fmt_cfg: dict,
    base_w: int,
    base_h: int,
) -> Image.Image:
    out = img.convert("RGBA")
    overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    w, h = out.size
    sx = w / float(base_w)
    sy = h / float(base_h)
    zones = fmt_cfg["safe_zones"]

    subj = zones["subject"]
    draw.rectangle(
        [subj["x_min"] * sx, subj["y_min"] * sy, subj["x_max"] * sx, subj["y_max"] * sy],
        outline=(0, 255, 160, 200),
        width=max(2, int(3 * sx)),
    )

    cap = zones["captions"]
    draw.rectangle(
        [cap["x_min"] * sx, cap["y_min"] * sy, cap["x_max"] * sx, cap["y_max"] * sy],
        outline=(255, 215, 0, 220),
        width=max(2, int(3 * sx)),
    )

    # Top label banner
    banner_h = max(34, int(68 * sy))
    draw.rectangle([0, 0, w, banner_h], fill=(10, 14, 24, 215))
    try:
        font = ImageFont.truetype("arial.ttf", max(14, int(24 * sy)))
    except Exception:
        font = ImageFont.load_default()
    draw.text((int(16 * sx), int(12 * sy)), label, fill=(248, 250, 252, 255), font=font)

    return Image.alpha_composite(out, overlay).convert("RGB")


def audit_anti_primitive_rules(manifest) -> list[str]:
    """Check beats against universal v4.0 hard anti-primitive, map, cast, and variety QA rules."""
    flags: list[str] = []
    geo_words = ("city", "town", "village", "route", "journey", "expedition", "march", "map")
    cast_words = ("person", "people", "character", "crowd", "leader", "explorer", "army", "soldier", "animal", "horse", "child")
    prev_sig: tuple[str, str, str] | None = None

    for b in manifest.beats:
        text_l = b.narration.lower()
        sc = b.scene_cast

        if any(w in text_l for w in geo_words):
            has_map = bool(sc and sc.map_spec)
            if not has_map:
                flags.append(
                    f"Beat {b.index}: narration mentions city/journey/route but scene_cast.map_spec (OSM or route_2d) is missing."
                )

        if any(w in text_l for w in cast_words):
            has_cast = bool(sc and (sc.humans or sc.animals))
            if not has_cast:
                flags.append(
                    f"Beat {b.index}: narration mentions people/deities/animals but scene_cast.humans/animals is empty."
                )

        sig = (b.camera_hint or "", b.visual_mode or "", b.prop_name or "")
        if prev_sig == sig:
            flags.append(
                f"Beat {b.index}: repeats exact same (camera_hint, visual_mode, prop_name) as Beat {b.index - 1}."
            )
        prev_sig = sig

    return flags


def analyze_image_motion(
    images: list[Image.Image], min_mad: float | None = None, video_format: str = "short"
) -> dict[str, object]:
    """Measure frame changes outside the configured subtitle safe zone."""
    import numpy as np

    cfg = load_yaml("visual_guardrails.yaml")
    if min_mad is None:
        min_mad = float(cfg["motion"]["min_pair_mad"])
    fmt = cfg["video"]["safe_zones"][video_format]
    zone = fmt["captions"]
    mask = np.ones((240, 240), dtype=bool)
    x0 = max(0, min(240, math.floor(240 * zone["x_min"] / fmt["width"])))
    x1 = max(0, min(240, math.ceil(240 * zone["x_max"] / fmt["width"])))
    y0 = max(0, min(240, math.floor(240 * zone["y_min"] / fmt["height"])))
    y1 = max(0, min(240, math.ceil(240 * zone["y_max"] / fmt["height"])))
    mask[y0:y1, x0:x1] = False

    if len(images) != 3:
        raise ValueError("Motion analysis requires exactly three frames")
    arrays = [np.asarray(im.convert("RGB").resize((240, 240)), dtype=np.float32) for im in images]
    mad_12 = float(np.mean(np.abs(arrays[0] - arrays[1])[mask]))
    mad_23 = float(np.mean(np.abs(arrays[1] - arrays[2])[mask]))
    min_pair = min(mad_12, mad_23)
    passed = min_pair >= min_mad
    return {
        "mad_10_50": round(mad_12, 2),
        "mad_50_90": round(mad_23, 2),
        "min_mad": round(min_pair, 2),
        "passed": passed,
        "flag": None if passed else f"frozen/static beat (min_mad={min_pair:.2f} < {min_mad})",
    }


def analyze_video_motion(
    mp4_path: Path, min_mad: float | None = None, video_format: str = "short"
) -> dict[str, object]:
    """Sample a video at 10%, 50%, 90% and compute caption-masked pixel motion."""
    import subprocess
    import tempfile
    from engine.utils import resolve_ffmpeg

    if not mp4_path.is_file():
        return {"video": str(mp4_path), "passed": False, "mad_10_50": 0.0, "mad_50_90": 0.0, "flag": "missing mp4"}
    ff_exe = resolve_ffmpeg()
    dur = probe_media_duration(mp4_path)
    if dur <= 0:
        raise ValueError(f"Invalid video duration: {mp4_path}")
    images: list[Image.Image] = []
    with tempfile.TemporaryDirectory() as td:
        for idx, frac in enumerate((0.10, 0.50, 0.90)):
            out_png = Path(td) / f"f_{idx}.png"
            ts = max(0.0, min(dur - 0.05, dur * frac))
            subprocess.run(
                [ff_exe, "-y", "-loglevel", "error", "-ss", f"{ts:.3f}", "-i", str(mp4_path), "-frames:v", "1", str(out_png)],
                check=True,
            )
            if out_png.is_file():
                with Image.open(out_png) as im:
                    images.append(im.convert("RGB"))

    if len(images) < 3:
        return {"video": str(mp4_path), "passed": False, "mad_10_50": 0.0, "mad_50_90": 0.0, "flag": "insufficient frames"}
    return {"video": str(mp4_path), **analyze_image_motion(images, min_mad, video_format)}


def analyze_scene_motion(telemetry_path: Path, clip_path: Path, beat_index: int) -> dict[str, object]:
    """Verify that exported scene-element samples belong to the rendered 3D clip."""
    def failed(reason: str) -> dict[str, object]:
        return {"passed": False, "flag": reason, "animated_elements": []}

    if not telemetry_path.is_file():
        return failed(f"missing scene-motion telemetry: {telemetry_path}")
    if not clip_path.is_file():
        return failed(f"missing 3D clip: {clip_path}")
    try:
        telemetry = json.loads(telemetry_path.read_text(encoding="utf-8"))
        with clip_path.open("rb") as clip:
            clip_hash = hashlib.file_digest(clip, "sha256").hexdigest()
    except (OSError, ValueError) as exc:
        return failed(f"cannot read scene-motion evidence: {exc}")
    if not isinstance(telemetry, dict) or telemetry.get("beat") != beat_index:
        return failed("scene-motion telemetry has the wrong beat")
    if telemetry.get("clip_sha256") != clip_hash:
        return failed("scene-motion telemetry does not match the 3D clip")
    frames = telemetry.get("frames")
    start, end = telemetry.get("frame_start"), telemetry.get("frame_end")
    if not isinstance(start, int) or not isinstance(end, int) or start >= end:
        return failed("scene-motion telemetry has invalid frame bounds")
    expected_frames = [round(start + (end - start) * fraction) for fraction in (0.1, 0.5, 0.9)]
    if frames != expected_frames or len(set(expected_frames)) != 3:
        return failed("scene-motion telemetry lacks three distinct sample frames")
    elements = telemetry.get("animated_elements")
    if not isinstance(elements, list):
        return failed("scene-motion telemetry has invalid animated elements")
    animated = []
    for element in elements:
        if not isinstance(element, dict) or element.get("category") not in {"character", "character_bone", "foliage", "vfx"}:
            continue
        samples = element.get("samples")
        if not isinstance(samples, list) or len(samples) != 3:
            continue
        if not all(isinstance(sample, list) and sample and len(sample) == len(samples[0]) for sample in samples):
            continue
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for sample in samples for value in sample):
            continue
        max_delta = max(abs(a - b) for first, second in zip(samples, samples[1:]) for a, b in zip(first, second))
        if max_delta > 0:
            animated.append({"name": element.get("name"), "category": element["category"], "max_sample_delta": max_delta})
    if not animated:
        return failed("no verified scene-element motion in telemetry")
    return {"passed": True, "flag": None, "frames": frames, "animated_elements": animated}


def analyze_frame_visibility(
    image_path: Path,
    allow_dark_silhouette: bool = False,
    guardrails: dict | None = None,
) -> dict[str, object]:
    """Automated visibility metrics on a rendered still (crushed dark / washed out / muddy)."""
    cfg = (guardrails or load_yaml("visual_guardrails.yaml")).get("visibility") or {}
    min_mean = float(cfg["min_dark_frame_mean_luminance"] if allow_dark_silhouette else cfg["min_frame_mean_luminance"])
    max_mean = float(cfg["max_frame_mean_luminance"])
    max_black = float(cfg.get("max_near_black_ratio", 0.55))
    max_white = float(cfg["max_clipped_white_ratio"])
    min_std = float(cfg.get("min_luminance_spread_std", 0.08))

    with Image.open(image_path) as im:
        gray = im.convert("L").resize((240, 240))
        pixels = list(gray.getdata())

    n = max(1, len(pixels))
    lums = [p / 255.0 for p in pixels]
    mean_l = sum(lums) / n
    var_l = sum((x - mean_l) ** 2 for x in lums) / n
    std_l = math.sqrt(var_l)
    near_black_ratio = sum(1 for x in lums if x < 0.06) / n
    clipped_white_ratio = sum(1 for x in lums if x > 0.96) / n

    flags: list[str] = []
    if mean_l < min_mean:
        flags.append(f"too-dark / crushed frame (mean_luminance={mean_l:.3f} < {min_mean})")
    if not allow_dark_silhouette:
        if near_black_ratio > max_black:
            flags.append(f"crushed near-black pixels ({near_black_ratio*100:.1f}% > {max_black*100:.0f}%)")
    if mean_l > max_mean:
        flags.append(f"washed-out / overexposed frame (mean_luminance={mean_l:.3f} > {max_mean})")
    if clipped_white_ratio >= max_white:
        flags.append(f"clipped white pixels ({clipped_white_ratio*100:.1f}% >= {max_white*100:.0f}%)")
    if std_l < min_std:
        flags.append(f"low-contrast / muddy frame (luminance_std={std_l:.3f} < {min_std})")

    return {
        "image": str(image_path),
        "mean_luminance": round(mean_l, 3),
        "luminance_std": round(std_l, 3),
        "near_black_ratio": round(near_black_ratio, 3),
        "clipped_white_ratio": round(clipped_white_ratio, 3),
        "flags": flags,
        "passed": len(flags) == 0,
    }


def run_qa_inspection(
    episode_id: str,
    beat_index: int | None = None,
    use_blender_stills_if_missing: bool = True,
) -> Path:
    """Render midpoint stills for each beat and stitch workspace/<id>/qa_contact_sheet.png."""
    ep_dir = ensure_episode_workspace(episode_id)
    stills_dir = ep_dir / "qa_stills"
    stills_dir.mkdir(exist_ok=True)
    styles_cfg = load_yaml("visual_guardrails.yaml")

    manifest = build_manifest(episode_id, debug_safe_zones=True)
    manifest.qa_status = "pending"
    (ep_dir / "episode_manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    has_3d = any(b.render_track == "track_b_3d" for b in manifest.beats)

    if has_3d and use_blender_stills_if_missing:
        missing_videos = [
            b
            for b in manifest.beats
            if b.render_track == "track_b_3d"
            and not (ep_dir / (b.video_file or "")).exists()
        ]
        if missing_videos:
            # Render Blender midpoint stills quickly for QA before full 3D video render
            run_blender_scene(episode_id, still_only=True, beat_index=beat_index)

    sync_to_active_episode(episode_id)

    npx = _npx_executable()
    target_beats = (
        [b for b in manifest.beats if b.index == beat_index]
        if beat_index is not None
        else manifest.beats
    )

    for beat in target_beats:
        mid_sec = (beat.start_sec + beat.end_sec) / 2.0
        mid_frame = max(0, min(manifest.duration_frames - 1, int(round(mid_sec * manifest.fps))))
        still_path = stills_dir / f"beat_{beat.index:02d}_still.png"

        cmd = [
            npx,
            "remotion",
            "still",
            manifest.composition_id,
            str(still_path),
            f"--frame={mid_frame}",
            f"--props={json.dumps({'episodeId': episode_id}, separators=(',', ':'))}",
            "--log=error",
        ]
        print(f"[qa] Rendering midpoint still for beat {beat.index} (frame {mid_frame}) ...")
        res = run_cmd(cmd, cwd=REMOTION_DIR, check=False)
        if res.returncode != 0:
            raise RuntimeError(
                f"Remotion still failed on beat {beat.index}:\n"
                f"STDOUT:\n{res.stdout[-1500:]}\nSTDERR:\n{res.stderr[-1500:]}"
            )

    # Stitch all available beat stills into a format-aware contact sheet
    formats_cfg = load_yaml("formats.yaml").get("formats", {})
    fmt_cfg = formats_cfg.get(manifest.format, formats_cfg["short"])
    tile_w, tile_h = (960, 540) if manifest.format == "youtube" else (540, 960)
    rendered_tiles: list[Image.Image] = []
    for beat in manifest.beats:
        still_path = stills_dir / f"beat_{beat.index:02d}_still.png"
        if not still_path.exists():
            continue
        img = Image.open(still_path).resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        mid_sec = (beat.start_sec + beat.end_sec) / 2.0
        lbl = f"B{beat.index:02d} ({beat.role}) | {mid_sec:.1f}s | {beat.visual_mode}"
        rendered_tiles.append(
            _draw_safe_zone_guides(img, lbl, fmt_cfg, manifest.width, manifest.height)
        )

    if not rendered_tiles:
        raise RuntimeError("No QA stills were generated.")

    cols = min(3, len(rendered_tiles))
    rows = math.ceil(len(rendered_tiles) / cols)
    pad = 16
    sheet_w = cols * tile_w + (cols + 1) * pad
    sheet_h = rows * tile_h + (rows + 1) * pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 22, 32))

    for i, tile in enumerate(rendered_tiles):
        r, c = divmod(i, cols)
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + pad)
        sheet.paste(tile, (x, y))

    sheet_path = ep_dir / "qa_contact_sheet.png"
    sheet.save(sheet_path)

    # Restore debug_safe_zones=False before evaluating the generated evidence.
    manifest = build_manifest(episode_id, debug_safe_zones=False)

    anti_primitive_flags = audit_anti_primitive_rules(manifest)
    visibility_reports: list[dict[str, object]] = []
    motion_reports: list[dict[str, object]] = []
    for beat in target_beats:
        still_path = stills_dir / f"beat_{beat.index:02d}_still.png"
        if still_path.exists():
            vis = analyze_frame_visibility(
                still_path,
                allow_dark_silhouette=bool(getattr(beat, "allow_dark_silhouette", False)),
                guardrails=styles_cfg,
            )
            visibility_reports.append({"beat": beat.index, **vis})
            for vf in vis["flags"]:  # type: ignore[index]
                anti_primitive_flags.append(f"beat_{beat.index:02d}_visibility: {vf}")
        else:
            anti_primitive_flags.append(f"beat_{beat.index:02d}: missing QA still")
        if beat.render_track == "track_b_3d":
            video_path = ep_dir / beat.video_file if beat.video_file else ep_dir / "beats" / f"beat_{beat.index:02d}.mp4"
            motion = analyze_video_motion(video_path, video_format=manifest.format)
            telemetry_path = ep_dir / "renders" / f"beat_{beat.index:02d}_motion.json"
            scene_motion = analyze_scene_motion(telemetry_path, video_path, beat.index)
            motion_reports.append({"beat": beat.index, **motion, "scene_motion": scene_motion})
            if not motion["passed"]:
                anti_primitive_flags.append(f"beat_{beat.index:02d}_motion: {motion['flag']}")
            if not scene_motion["passed"]:
                anti_primitive_flags.append(f"beat_{beat.index:02d}_scene_motion: {scene_motion['flag']}")
    # Also incorporate Blender metric scale audits (character <= 2.2m & <= 15% tall landmark height)
    for audit_file in sorted(ep_dir.glob("scale_audit_beat_*.json")):
        a_data = json.loads(audit_file.read_text(encoding="utf-8"))
        for v in a_data.get("violations") or []:
            anti_primitive_flags.append(f"{audit_file.stem}: {v}")
    if anti_primitive_flags:
        print("[qa] Anti-Primitive & Scale Audit Warnings:")
        for fl in anti_primitive_flags:
            print(f"  - {fl}")

    qa_log = {
        "episode_id": episode_id,
        "contact_sheet": str(sheet_path),
        "beats_inspected": len(rendered_tiles),
        "safe_zone_guides": f"{manifest.format} subject + caption zones",
        "anti_primitive_flags": anti_primitive_flags,
        "visibility_reports": visibility_reports,
        "motion_reports": motion_reports,
        "status": "passed" if not anti_primitive_flags else "needs_review",
    }
    (ep_dir / "qa_log.json").write_text(json.dumps(qa_log, indent=2), encoding="utf-8")
    manifest.qa_status = "needs_fix" if anti_primitive_flags else ("pending" if beat_index is not None else "passed")
    (ep_dir / "episode_manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    sync_to_active_episode(episode_id)
    print(f"[qa] Saved contact sheet -> {sheet_path}")
    if anti_primitive_flags:
        raise RuntimeError(f"QA failed with {len(anti_primitive_flags)} finding(s); see {ep_dir / 'qa_log.json'}")
    return sheet_path
