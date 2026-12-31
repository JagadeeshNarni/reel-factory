"""Mandatory Real-vs-3D Visual Similarity Gate: 4-angle Blender turntable + side-by-side reference photo."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from engine.ref_fetcher import load_refs_manifest
from engine.utils import BLENDER_LIB_DIR, ensure_episode_workspace, resolve_blender, run_cmd


def _load_font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size)
    except Exception:
        return ImageFont.load_default()


def _fit_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    im = img.convert("RGB")
    iw, ih = im.size
    scale = max(target_w / max(iw, 1), target_h / max(ih, 1))
    nw, nh = int(iw * scale), int(ih * scale)
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def run_asset_qa(
    episode_id: str,
    prop_name: str | None = None,
) -> Path:
    """Render 4-angle Blender 5.3 turntable and composite side-by-side with real reference into qa_ref_vs_3d.png."""
    ep_dir = ensure_episode_workspace(episode_id)
    refs_manifest = load_refs_manifest(episode_id)
    if not refs_manifest or not refs_manifest.refs:
        raise FileNotFoundError(
            f"No references found for {episode_id}. Run `python -m engine.cli refs --id {episode_id}` first."
        )

    # Pick target reference item
    ref_item = next(
        (r for r in refs_manifest.refs if prop_name is None or r.prop_name == prop_name),
        refs_manifest.refs[0],
    )
    target_prop = ref_item.prop_name
    ref_img_path = Path(ref_item.local_path)

    turntable_dir = ep_dir / "asset_qa_renders"
    turntable_dir.mkdir(exist_ok=True)

    blender_exe = resolve_blender()
    turntable_script = BLENDER_LIB_DIR / "turntable_qa.py"
    cmd = [
        blender_exe,
        "--background",
        "--factory-startup",
        "--python",
        str(turntable_script),
        "--",
        "--episode",
        str(ep_dir),
        "--prop",
        target_prop,
        "--out-dir",
        str(turntable_dir),
    ]
    print(f"[asset_qa] Rendering 4-angle Blender turntable for '{target_prop}' ...")
    res = run_cmd(cmd, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"Blender turntable_qa failed:\nSTDOUT:\n{res.stdout[-1500:]}\nSTDERR:\n{res.stderr[-1500:]}"
        )

    # Composite side-by-side: LEFT = Real Reference Photo + Palette Swatches, RIGHT = 2x2 3D Turntable
    tile = 512
    pad = 18
    header_h = 64
    canvas_w = pad + tile * 2 + pad + tile * 2 + pad
    canvas_h = header_h + pad + tile * 2 + pad
    sheet = Image.new("RGB", (canvas_w, canvas_h), (14, 18, 28))
    draw = ImageDraw.Draw(sheet)

    title_font = _load_font(26)
    lbl_font = _load_font(20)
    draw.rectangle([0, 0, canvas_w, header_h], fill=(8, 12, 20))
    draw.text(
        (pad, 18),
        f"REAL vs 3D ASSET QA  |  {episode_id}  |  Subject: {ref_item.subject}",
        fill=(248, 250, 252),
        font=title_font,
    )

    # Left panel: Real-world reference photo
    ref_panel_w = tile * 2
    ref_panel_h = tile * 2 - 70
    if ref_img_path.is_file():
        ref_im = _fit_cover(Image.open(ref_img_path), ref_panel_w, ref_panel_h)
        sheet.paste(ref_im, (pad, header_h + pad))
    draw.rectangle(
        [pad, header_h + pad, pad + 310, header_h + pad + 38],
        fill=(10, 14, 24),
    )
    draw.text(
        (pad + 12, header_h + pad + 8),
        "REAL-WORLD REFERENCE",
        fill=(255, 215, 0),
        font=lbl_font,
    )

    # Palette swatches below reference photo
    sw_y = header_h + pad + ref_panel_h + 12
    sw_x = pad
    draw.text((sw_x, sw_y + 12), "Extracted Palette:", fill=(203, 213, 225), font=lbl_font)
    sw_x += 190
    for hx in ref_item.dominant_palette[:5]:
        try:
            rgb = tuple(int(hx.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
        except Exception:
            rgb = (128, 128, 128)
        draw.rectangle([sw_x, sw_y + 4, sw_x + 48, sw_y + 44], fill=rgb, outline=(255, 255, 255))
        draw.text((sw_x + 56, sw_y + 14), hx, fill=(226, 232, 240), font=_load_font(15))
        sw_x += 145

    # Right panel: 2x2 3D turntable angles
    angles = [
        ("front", "3D: FRONT", 0, 0),
        ("three_quarter", "3D: 3/4 VIEW", 1, 0),
        ("side", "3D: SIDE", 0, 1),
        ("hero", "3D: HERO CAM", 1, 1),
    ]
    right_x0 = pad + ref_panel_w + pad
    for key, label, col, row in angles:
        img_p = turntable_dir / f"{target_prop}_{key}.png"
        x = right_x0 + col * tile
        y = header_h + pad + row * tile
        if img_p.is_file():
            ang_im = _fit_cover(Image.open(img_p), tile - 4, tile - 4)
            sheet.paste(ang_im, (x + 2, y + 2))
        draw.rectangle([x + 6, y + 6, x + 210, y + 40], fill=(10, 14, 24))
        draw.text((x + 14, y + 12), label, fill=(56, 189, 248), font=lbl_font)

    out_path = ep_dir / "qa_ref_vs_3d.png"
    sheet.save(out_path)
    (ep_dir / "asset_qa_log.json").write_text(
        json.dumps(
            {
                "episode_id": episode_id,
                "prop_name": target_prop,
                "subject": ref_item.subject,
                "ref_image": str(ref_img_path),
                "comparison_sheet": str(out_path),
                "status": "awaiting_visual_review",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[asset_qa] Saved Real-vs-3D comparison -> {out_path}")
    return out_path
