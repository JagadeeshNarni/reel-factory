"""QA Inspector: renders 1 midpoint still per beat and stitches labeled contact sheet with 9:16 safe-zone guides."""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from engine.stager import build_manifest, run_blender_scene, sync_to_active_episode
from engine.utils import REMOTION_DIR, ensure_episode_workspace, load_yaml, run_cmd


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
    """Check beats against v3.0 hard anti-primitive, map, cast, and variety QA rules."""
    flags: list[str] = []
    geo_words = ("city", "village", "route", "journey", "march", "ஊர்", "ఊరు", "యాత్ర", "నగరం", "రాజ్య")
    cast_words = ("king", "queen", "priest", "army", "soldier", "horse", "elephant", "child", "shiva", "రాజు", "రాణి", "పాప", "శివు", "సైన్యం", "గుర్రం")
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


def run_qa_inspection(
    episode_id: str,
    beat_index: int | None = None,
    use_blender_stills_if_missing: bool = True,
) -> Path:
    """Render midpoint stills for each beat and stitch workspace/<id>/qa_contact_sheet.png."""
    ep_dir = ensure_episode_workspace(episode_id)
    stills_dir = ep_dir / "qa_stills"
    stills_dir.mkdir(exist_ok=True)
    styles_cfg = load_yaml("styles.yaml")

    manifest = build_manifest(episode_id, debug_safe_zones=True)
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

    # Restore debug_safe_zones=False and mark QA passed in manifest
    manifest = build_manifest(episode_id, debug_safe_zones=False)
    manifest.qa_status = "passed"
    (ep_dir / "episode_manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    sync_to_active_episode(episode_id)

    anti_primitive_flags = audit_anti_primitive_rules(manifest)
    # Also incorporate Blender metric scale audits (human <= 2.2m & <= 15% temple height)
    for audit_file in sorted(ep_dir.glob("scale_audit_beat_*.json")):
        try:
            a_data = json.loads(audit_file.read_text(encoding="utf-8"))
            for v in a_data.get("violations") or []:
                anti_primitive_flags.append(f"{audit_file.stem}: {v}")
        except Exception:
            pass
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
        "status": "passed" if not anti_primitive_flags else "needs_review",
    }
    (ep_dir / "qa_log.json").write_text(json.dumps(qa_log, indent=2), encoding="utf-8")
    print(f"[qa] Saved contact sheet -> {sheet_path}")
    return sheet_path
