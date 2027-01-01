"""Zero-Key Reference Photo Cutout Generator (runs in .venv with Pillow + NumPy + SciPy, or rembg)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def generate_reference_cutout(ref_image_path: Path, out_png_path: Path, force: bool = False) -> Path:
    """Create a transparent RGBA cutout removing connected sky/background pixels from a reference photo.

    Uses `rembg` when installed; otherwise falls back to a deterministic zero-key
    top-border connected sky-segmentation using Pillow + NumPy + SciPy.
    """
    out_png_path.parent.mkdir(parents=True, exist_ok=True)
    if (
        not force
        and out_png_path.is_file()
        and out_png_path.stat().st_mtime >= ref_image_path.stat().st_mtime
    ):
        return out_png_path

    try:
        import rembg  # type: ignore

        cleaned = rembg.remove(ref_image_path.read_bytes())
        out_png_path.write_bytes(cleaned)
        return out_png_path
    except Exception:
        pass

    with Image.open(ref_image_path) as im:
        rgb_img = im.convert("RGB")
        max_dim = 1600
        if max(rgb_img.size) > max_dim:
            rgb_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        arr = np.asarray(rgb_img, dtype=np.float32)

    h, w, _ = arr.shape
    top_strip = arr[: max(6, int(h * 0.05)), :, :].reshape(-1, 3)
    sky_med = np.median(top_strip, axis=0)
    sky_std = np.maximum(np.std(top_strip, axis=0), 14.0)

    max_c = np.max(arr, axis=2)
    min_c = np.min(arr, axis=2)
    sat = (max_c - min_c) / np.maximum(max_c, 1.0)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    diff = (arr - sky_med.reshape(1, 1, 3)) / (sky_std.reshape(1, 1, 3) * 2.0 + 24.0)
    dist = np.sqrt(np.mean(diff * diff, axis=2))

    # Candidate sky pixels: close to top-border sky color, bright, cool/neutral (never warm cream/stone
    # where R >> B), restricted to the upper 52% of the frame so lower architecture stays 100% solid.
    cool_or_neutral = (arr[:, :, 2] - arr[:, :, 0]) >= -10.0
    sky_cand = (dist < 1.05) & (lum > 125.0) & (sat < 0.34) & cool_or_neutral
    sky_cand[int(h * 0.52) :, :] = False

    # Keep ONLY components connected to the top edge (never punches holes inside the landmark)
    labeled, _ = ndimage.label(sky_cand)
    top_labels = set(np.unique(labeled[0, :]))
    top_labels.discard(0)
    sky_mask = np.isin(labeled, list(top_labels)) if top_labels else np.zeros((h, w), dtype=bool)

    if np.any(sky_mask):
        sky_mask = ndimage.binary_dilation(sky_mask, iterations=1)
    alpha = (~sky_mask).astype(np.float32)
    alpha = ndimage.gaussian_filter(alpha, sigma=1.1)
    alpha = np.clip((alpha - 0.12) / 0.76, 0.0, 1.0)

    rgba = np.dstack([arr.astype(np.uint8), (alpha * 255.0).astype(np.uint8)])
    Image.fromarray(rgba, mode="RGBA").save(out_png_path)
    return out_png_path


def prepare_episode_reference_cutouts(episode_dir: Path) -> list[Path]:
    """Pre-generate transparent RGBA cutouts (`workspace/<id>/refs/<prop>_clean.png`) for all episode refs."""
    manifest_path = episode_dir / "refs_manifest.json"
    if not manifest_path.is_file():
        return []
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out_paths: list[Path] = []
    seen_props: set[str] = set()
    for ref in data.get("refs") or []:
        prop_name = str(ref.get("prop_name") or "").strip() or "hero_landmark"
        if prop_name in seen_props:
            continue
        local_path = ref.get("local_path")
        if not local_path:
            continue
        src = Path(local_path)
        if not src.is_file():
            continue
        out_png = episode_dir / "refs" / f"{prop_name}_clean.png"
        generate_reference_cutout(src, out_png)
        out_paths.append(out_png)
        seen_props.add(prop_name)
    return out_paths
