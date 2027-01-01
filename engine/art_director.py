"""Dynamic Topic-Driven Art Direction Engine (v4.1 — Zero Fixed Styles or Palettes).

- For `real` stories with fetched reference photos (`workspace/<id>/refs/`), extracts
  authentic dominant & accent colors via Pillow quantized histogram.
- For `fiction` stories (or when no refs exist), derives a fresh, topic-specific
  ArtDirectionSpec from the story brief's genre/era/biome/mood hints and optional
  user `--style-hint`.
- Validates WCAG AA (>= 4.5:1) contrast ratios for subtitles and map labels against
  `config/visual_guardrails.yaml`, auto-adjusting backing opacity or foreground tone.
- Persists locked ArtDirectionSpec into `series_manifest.json` for multi-part series
  continuity once Part 1 is approved.
"""

from __future__ import annotations

import colorsys
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from engine.schema import (
    ArtDirectionSpec,
    ArtPaletteSpec,
    BeatVisualOverride,
    MapStyleSpec,
    Render2DSpec,
    Render3DSpec,
    TypographySpec,
)
from engine.utils import ensure_episode_workspace, load_yaml


def _load_guardrails() -> dict[str, Any]:
    return load_yaml("visual_guardrails.yaml")


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return (128, 128, 128)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(round(rgb[0])))),
        max(0, min(255, int(round(rgb[1])))),
        max(0, min(255, int(round(rgb[2])))),
    )


def _hsv_to_hex(h: float, s: float, v: float) -> str:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return _rgb_to_hex((r * 255, g * 255, b * 255))


def _relative_luminance(hex_color: str) -> float:
    def _chan(c: int) -> float:
        x = c / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two hex colors."""
    la = _relative_luminance(fg_hex)
    lb = _relative_luminance(bg_hex)
    lighter, darker = (la, lb) if la >= lb else (lb, la)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _blend_hex(fg_hex: str, bg_hex: str, alpha: float) -> str:
    fr, fg, fb = _hex_to_rgb(fg_hex)
    br, bg, bb = _hex_to_rgb(bg_hex)
    a = max(0.0, min(1.0, alpha))
    return _rgb_to_hex((fr * a + br * (1 - a), fg * a + bg * (1 - a), fb * a + bb * (1 - a)))


def enforce_wcag_typography(
    typo: TypographySpec,
    min_ratio: float = 4.5,
    max_opacity: float = 0.92,
) -> tuple[TypographySpec, dict[str, float]]:
    """Ensure subtitle text and highlight meet WCAG AA contrast against the backing."""
    opacity = typo.subtitle_bg_opacity
    text_color = typo.subtitle_text_color
    bg_color = typo.subtitle_bg_color

    # Check direct contrast against backing color
    ratio_text = contrast_ratio(text_color, bg_color)
    if ratio_text < min_ratio:
        bg_lum = _relative_luminance(bg_color)
        # Push foreground toward crisp light or dark extreme matching background luminance
        bh, bs, bv = colorsys.rgb_to_hsv(*[c / 255.0 for c in _hex_to_rgb(text_color)])
        text_color = _hsv_to_hex(bh, min(bs, 0.08), 0.96 if bg_lum < 0.45 else 0.08)
        ratio_text = contrast_ratio(text_color, bg_color)

    # Ensure highlight also has strong readability against backing
    hl_color = typo.subtitle_highlight_color
    ratio_hl = contrast_ratio(hl_color, bg_color)
    if ratio_hl < min_ratio:
        bg_lum = _relative_luminance(bg_color)
        hh, hs, hv = colorsys.rgb_to_hsv(*[c / 255.0 for c in _hex_to_rgb(hl_color)])
        hl_color = _hsv_to_hex(hh, min(0.85, max(0.55, hs)), 0.95 if bg_lum < 0.45 else 0.25)
        ratio_hl = contrast_ratio(hl_color, bg_color)

    # Raise backing opacity when contrast is tight over arbitrary video frames
    while opacity < max_opacity and (ratio_text < min_ratio or opacity < 0.58):
        opacity = round(min(max_opacity, opacity + 0.08), 2)
        if opacity >= max_opacity:
            break

    updated = typo.model_copy(
        update={
            "subtitle_text_color": text_color,
            "subtitle_highlight_color": hl_color,
            "subtitle_bg_opacity": opacity,
        }
    )
    return updated, {"subtitle_text_contrast": ratio_text, "subtitle_highlight_contrast": ratio_hl}


def enforce_wcag_map_labels(
    map_style: MapStyleSpec,
    min_ratio: float = 4.5,
) -> tuple[MapStyleSpec, float]:
    ratio = contrast_ratio(map_style.label_text_color, map_style.label_bg_color)
    text_color = map_style.label_text_color
    if ratio < min_ratio:
        bg_lum = _relative_luminance(map_style.label_bg_color)
        text_color = _hsv_to_hex(0.0, 0.0, 0.96 if bg_lum < 0.45 else 0.08)
        ratio = contrast_ratio(text_color, map_style.label_bg_color)
    return map_style.model_copy(update={"label_text_color": text_color}), ratio


def enforce_figure_ground_separation(
    palette: ArtPaletteSpec,
    min_delta: float = 0.25,
) -> tuple[ArtPaletteSpec, float]:
    """Ensure character_tones & hero_structure_tones separate clearly from environment_tones.

    Prevents humans, props, and structures from camouflaging into ground/walls/dark skies.
    """
    if not palette.environment_tones:
        return palette, 1.0
    env_lums = [_relative_luminance(c) for c in palette.environment_tones]
    avg_env = sum(env_lums) / len(env_lums)

    def _separate(colors: list[str], push_sat: float = 0.10) -> list[str]:
        out: list[str] = []
        for hx in colors:
            lum = _relative_luminance(hx)
            if abs(lum - avg_env) < min_delta:
                h, s, v = colorsys.rgb_to_hsv(*[c / 255.0 for c in _hex_to_rgb(hx)])
                # Lift dark subjects on dark/mid backgrounds; deepen subjects on bright backgrounds
                if avg_env < 0.45:
                    v = min(0.95, max(0.68, v + 0.34))
                    s = min(0.85, s + push_sat)
                else:
                    v = max(0.16, min(0.38, v - 0.30))
                    s = min(0.88, s + push_sat)
                out.append(_hsv_to_hex(h, s, v))
            else:
                out.append(hx)
        return out

    new_chars = _separate(palette.character_tones, push_sat=0.10)
    hero_src = palette.hero_structure_tones or [palette.primary, palette.secondary, palette.accent]
    new_hero = _separate(hero_src, push_sat=0.06)

    char_lums = [_relative_luminance(c) for c in new_chars] or [avg_env]
    best_delta = round(max(abs(l - avg_env) for l in char_lums), 3)
    return palette.model_copy(
        update={"character_tones": new_chars, "hero_structure_tones": new_hero}
    ), best_delta


def extract_palette_from_refs(episode_id: str, max_colors: int = 8) -> list[str]:
    """Extract colors from the reference manifest, including shared series references."""
    ep_dir = ensure_episode_workspace(episode_id)
    refs_dir = ep_dir / "refs"
    manifest_path = ep_dir / "refs_manifest.json"
    if manifest_path.is_file():
        from engine.schema import RefsManifest

        manifest = RefsManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        images = []
        requested_images = set()
        matched_images = set()
        for ref in manifest.refs:
            path = Path(ref.local_path)
            spec_path = ep_dir / "assets" / f"{ref.prop_name}_proxy_spec.json"
            spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.is_file() else {}
            selected = spec.get("reference_image")
            if selected:
                requested_images.add((ref.prop_name, selected))
            if selected and path.name != selected:
                continue
            if selected:
                matched_images.add((ref.prop_name, selected))
            crop = spec.get("reference_crop")
            if crop is not None and (
                not isinstance(crop, list) or len(crop) != 4
                or not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in crop)
                or crop[0] >= crop[2] or crop[1] >= crop[3]
            ):
                raise ValueError(f"Invalid normalized reference crop in {spec_path}")
            images.append((path, crop))
        if requested_images - matched_images:
            raise FileNotFoundError(f"Selected reference images not found in {manifest_path}: {requested_images - matched_images}")
        missing = [str(path) for path, _ in images if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"Reference images listed in {manifest_path} are missing: {missing}")
    else:
        images = [(p, None) for p in sorted(
            p for p in refs_dir.iterdir()
            if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        )] if refs_dir.is_dir() else []
    if not images:
        return []

    try:
        from PIL import Image
    except ImportError:
        return []

    counts: dict[tuple[int, int, int], int] = {}
    accent_bins: dict[int, list[tuple[int, int, int]]] = {}
    for img_path, crop in images[:8]:
        try:
            with Image.open(img_path) as im:
                rgb = im.convert("RGB")
                if crop:
                    rgb = rgb.crop((round(crop[0] * rgb.width), round(crop[1] * rgb.height),
                                    round(crop[2] * rgb.width), round(crop[3] * rgb.height)))
                else:
                    rgb = rgb.crop((0, round(rgb.height * 0.25), rgb.width, rgb.height))
                rgb = rgb.resize((120, 120))
                selected_pixels = []
                for r, g, b in rgb.getdata():
                    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                    if v < 0.08 or (v > 0.86 and s < 0.22):
                        continue
                    if 0.52 <= h <= 0.68 and s < 0.35 and v > 0.65:
                        continue
                    selected_pixels.append((r, g, b))
                    if s >= 0.35 and 0.22 <= v <= 0.85:
                        accent_bins.setdefault(int(h * 24) % 24, []).append((r, g, b))
                if not selected_pixels:
                    continue
                selected = Image.new("RGB", (len(selected_pixels), 1))
                selected.putdata(selected_pixels)
                quant = selected.quantize(colors=max_colors, method=Image.Quantize.MEDIANCUT)
                pal = quant.getpalette() or []
                for weight, idx in quant.getcolors(maxcolors=256) or []:
                    base = idx * 3
                    if base + 2 < len(pal):
                        r, g, b = pal[base], pal[base + 1], pal[base + 2]
                        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                        # Skip pale low-saturation sky/cloud whites and crushed near-black shadows
                        if (v > 0.86 and s < 0.22) or v < 0.08:
                            continue
                        if 0.52 <= h <= 0.68 and s < 0.35 and v > 0.65:
                            continue
                        c = (r, g, b)
                        counts[c] = counts.get(c, 0) + weight
        except OSError as exc:
            raise OSError(f"Cannot read reference image {img_path}") from exc

    if not counts:
        return []

    # Sort by frequency, keeping perceptually distinct swatches
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    picked: list[str] = []
    for rgb, _ in ranked:
        hx = _rgb_to_hex(rgb)
        if all(
            sum(abs(a - b) for a, b in zip(rgb, _hex_to_rgb(prev))) > 42
            for prev in picked
        ):
            picked.append(hx)
        if len(picked) >= max_colors:
            break
    if len(picked) >= 2 and max_colors >= 3:
        primary_hue = colorsys.rgb_to_hsv(*(v / 255 for v in _hex_to_rgb(picked[0])))[0]
        min_pixels = max(4, round(sum(counts.values()) * 0.001))
        candidates = [
            pixels for hue, pixels in accent_bins.items()
            if len(pixels) >= min_pixels
            and min(abs((hue + 0.5) / 24 - primary_hue), 1 - abs((hue + 0.5) / 24 - primary_hue)) >= 0.18
        ]
        if candidates:
            pixels = max(candidates, key=len)
            color = tuple(round(sum(pixel[channel] for pixel in pixels) / len(pixels)) for channel in range(3))
            if all(sum(abs(a - b) for a, b in zip(color, _hex_to_rgb(prev))) > 42 for prev in picked):
                if len(picked) == max_colors:
                    picked.pop()
                picked.append(_rgb_to_hex(color))
    return picked


def _select_font_pair(text_blob: str, language: str, allowed_fonts: list[str], indic_fallbacks: dict[str, str]) -> tuple[str, str]:
    """Select display & subtitle fonts dynamically from visual_guardrails.yaml registry."""
    tl = text_blob.lower()
    if any(k in tl for k in ("cyber", "sci-fi", "scifi", "neon", "future", "space", "ai", "robot", "tech", "quantum", "data")):
        display, sub = "Space Grotesk", "Inter"
    elif any(k in tl for k in ("history", "historical", "ancient", "archive", "empire", "biography", "century", "era", "heritage", "chronicle")):
        display, sub = "Cinzel", "Lora"
    elif any(k in tl for k in ("noir", "thriller", "mystery", "crime", "detective", "dark", "horror", "suspense")):
        display, sub = "Oswald", "DM Sans"
    elif any(k in tl for k in ("nature", "ocean", "forest", "mountain", "wildlife", "arctic", "desert", "climate", "earth")):
        display, sub = "Cormorant Garamond", "Manrope"
    else:
        display, sub = "Plus Jakarta Sans", "Inter"

    if display not in allowed_fonts:
        display = allowed_fonts[0]
    if sub not in allowed_fonts:
        sub = allowed_fonts[0]

    # Indic scripts always pair with their Noto fallback font at render time
    if language in indic_fallbacks:
        sub = indic_fallbacks[language]
    return display, sub


def _derive_topic_hue_and_mood(text_blob: str) -> dict[str, Any]:
    """Derive a completely fresh HSV seed, lighting mood, texture, and map style from freeform topic/hint text."""
    tl = text_blob.lower()
    digest = hashlib.sha256(tl.encode("utf-8")).digest()
    seed_hue = (digest[0] + digest[1] * 256) / 65535.0

    is_night = any(k in tl for k in ("night", "cyber", "neon", "noir", "space", "dark", "midnight", "stealth", "alley", "rain"))
    is_cold = any(k in tl for k in ("arctic", "snow", "ice", "cold", "winter", "ocean", "underwater", "cyber", "neon", "space", "quantum", "blue"))
    is_warm = any(k in tl for k in ("sunlit", "sunset", "golden", "desert", "warm", "ancient", "history", "historical", "fire", "stone", "plaza", "summer"))
    is_scifi = any(k in tl for k in ("sci-fi", "scifi", "cyber", "neon", "future", "space", "robot", "laser", "plasma", "tech"))
    is_nature = any(k in tl for k in ("forest", "jungle", "nature", "mountain", "river", "wildlife", "botanical"))
    is_editorial = any(k in tl for k in ("paper", "craft", "storybook", "cutout", "essay", "biography", "sketch"))

    if is_scifi and is_night:
        base_hue = 0.52  # cyan family
        sec_hue = 0.84   # magenta family
        accent_hue = 0.49
        bg_dark = _hsv_to_hex(0.62, 0.48, 0.08)
        bg_light = _hsv_to_hex(0.60, 0.25, 0.16)
        sun_elev, sun_az, sun_int = 12.0, 220.0, 1.4
        sun_hex = _hsv_to_hex(0.55, 0.55, 0.92)
        amb_hex = _hsv_to_hex(0.78, 0.45, 0.24)
        fog_den, fog_hex = 0.032, _hsv_to_hex(0.61, 0.46, 0.14)
        agx_look, exp, bloom = "AgX - Punchy", -0.25, 1.25
        finish = "metallic_scifi"
        hdri_q = "night city neon rain"
        tile_style = "dark_matter"
        texture = "film_grain"
        stroke = "none"
        motion = "suspenseful"
        damping = 14.0
        transition = "zoom_match"
        treatment = "cold nocturnal sci-fi cinema with wet reflective surfaces, cyan/magenta practical accents, and atmospheric haze"
    elif is_warm and not is_night:
        base_hue = 0.09 if "desert" in tl or "stone" in tl else (seed_hue * 0.12 + 0.04)
        sec_hue = (base_hue + 0.52) % 1.0
        accent_hue = (base_hue + 0.06) % 1.0
        bg_dark = _hsv_to_hex(base_hue, 0.35, 0.14)
        bg_light = _hsv_to_hex(base_hue, 0.14, 0.92)
        sun_elev, sun_az, sun_int = 34.0, 132.0, 3.6
        sun_hex = _hsv_to_hex(0.10, 0.28, 0.99)
        amb_hex = _hsv_to_hex(0.58, 0.20, 0.52)
        fog_den, fog_hex = 0.006, _hsv_to_hex(0.11, 0.18, 0.85)
        agx_look, exp, bloom = "AgX - Medium High Contrast", -0.14, 1.9
        finish = "weathered_realistic"
        hdri_q = "sunny plaza daylight clear sky"
        tile_style = "satellite"
        texture = "paper" if is_editorial else "none"
        stroke = "solid" if is_editorial else "none"
        motion = "cinematic_slow"
        damping = 18.0
        transition = "crossfade"
        treatment = "warm sunlit natural realism with weathered masonry/earth textures, crisp daylight shadows, and documentary pacing"
    elif is_cold:
        base_hue = 0.57
        sec_hue = 0.50
        accent_hue = 0.12
        bg_dark = _hsv_to_hex(0.59, 0.42, 0.10)
        bg_light = _hsv_to_hex(0.56, 0.14, 0.90)
        sun_elev, sun_az, sun_int = 22.0, 165.0, 2.4
        sun_hex = _hsv_to_hex(0.56, 0.18, 0.96)
        amb_hex = _hsv_to_hex(0.60, 0.32, 0.38)
        fog_den, fog_hex = 0.014, _hsv_to_hex(0.57, 0.22, 0.62)
        agx_look, exp, bloom = "AgX - High Contrast", -0.18, 1.8
        finish = "clean_modern"
        hdri_q = "overcast snow mountain cold sky"
        tile_style = "terrain_relief"
        texture = "film_grain"
        stroke = "none"
        motion = "cinematic_slow"
        damping = 17.0
        transition = "crossfade"
        treatment = "crisp cold atmospheric realism with diffused sky light, cool slate shadows, and subtle film grain"
    elif is_nature:
        base_hue = 0.33
        sec_hue = 0.08
        accent_hue = 0.15
        bg_dark = _hsv_to_hex(0.36, 0.38, 0.11)
        bg_light = _hsv_to_hex(0.26, 0.14, 0.90)
        sun_elev, sun_az, sun_int = 38.0, 145.0, 3.0
        sun_hex = _hsv_to_hex(0.13, 0.18, 0.98)
        amb_hex = _hsv_to_hex(0.45, 0.22, 0.48)
        fog_den, fog_hex = 0.010, _hsv_to_hex(0.40, 0.18, 0.72)
        agx_look, exp, bloom = "AgX - Medium High Contrast", -0.16, 1.9
        finish = "weathered_realistic"
        hdri_q = "overcast forest daylight meadow"
        tile_style = "terrain_relief"
        texture = "none"
        stroke = "none"
        motion = "cinematic_slow"
        damping = 18.0
        transition = "crossfade"
        treatment = "organic natural documentary look with lush foliage tones, soft sky fill, and grounded depth of field"
    elif is_night:
        base_hue = seed_hue
        sec_hue = (seed_hue + 0.45) % 1.0
        accent_hue = (seed_hue + 0.12) % 1.0
        bg_dark = _hsv_to_hex(base_hue, 0.35, 0.07)
        bg_light = _hsv_to_hex(base_hue, 0.18, 0.18)
        sun_elev, sun_az, sun_int = 10.0, 210.0, 1.2
        sun_hex = _hsv_to_hex(0.60, 0.30, 0.85)
        amb_hex = _hsv_to_hex(base_hue, 0.30, 0.20)
        fog_den, fog_hex = 0.022, _hsv_to_hex(base_hue, 0.28, 0.14)
        agx_look, exp, bloom = "AgX - High Contrast", -0.24, 1.5
        finish = "weathered_realistic"
        hdri_q = "moonlit night outdoor dark sky"
        tile_style = "dark_matter"
        texture = "film_grain"
        stroke = "none"
        motion = "suspenseful"
        damping = 15.0
        transition = "cut"
        treatment = "high-contrast nocturnal thriller cinematography with deep shadows, rim lighting, and mist"
    else:
        base_hue = seed_hue
        sec_hue = (seed_hue + 0.38) % 1.0
        accent_hue = (seed_hue + 0.14) % 1.0
        bg_dark = _hsv_to_hex(base_hue, 0.30, 0.11)
        bg_light = _hsv_to_hex(base_hue, 0.08, 0.94)
        sun_elev, sun_az, sun_int = 32.0, 140.0, 2.8
        sun_hex = _hsv_to_hex(0.11, 0.15, 0.98)
        amb_hex = _hsv_to_hex(0.58, 0.16, 0.48)
        fog_den, fog_hex = 0.008, _hsv_to_hex(base_hue, 0.10, 0.78)
        agx_look, exp, bloom = "AgX - Medium High Contrast", -0.18, 1.8
        finish = "clean_modern"
        hdri_q = "clear daylight outdoor sky"
        tile_style = "voyager"
        texture = "paper" if is_editorial else "none"
        stroke = "solid" if is_editorial else "none"
        motion = "snappy"
        damping = 16.0
        transition = "crossfade"
        treatment = "clean contemporary visual storytelling with balanced topic-seeded palette and readable motion graphics"

    # Strict 60-30-10 Cinematic Color Harmony (NEVER random unrelated patchwork hues!)
    if is_scifi and is_night:
        dom_60 = _hsv_to_hex(0.61, 0.22, 0.26)   # deep slate concrete/steel
        sec_30 = _hsv_to_hex(0.58, 0.28, 0.18)   # dark wet asphalt / trim
        acc_10 = _hsv_to_hex(0.08, 0.86, 0.96)   # warm amber/orange practicals (or cyan sign accent)
        env_tones = [
            _hsv_to_hex(0.60, 0.20, 0.24),
            _hsv_to_hex(0.60, 0.18, 0.29),
            _hsv_to_hex(0.59, 0.22, 0.19),
            _hsv_to_hex(0.61, 0.16, 0.14),
            _hsv_to_hex(0.57, 0.24, 0.27),
        ]
        building_palette = [
            _hsv_to_hex(0.61, 0.22, 0.28),
            _hsv_to_hex(0.60, 0.19, 0.25),
            _hsv_to_hex(0.62, 0.20, 0.31),
            _hsv_to_hex(0.59, 0.24, 0.22),
            _hsv_to_hex(0.61, 0.17, 0.26),
        ]
    elif is_warm and not is_night:
        dom_60 = _hsv_to_hex(0.09, 0.34, 0.72)   # warm sandstone / ochre
        sec_30 = _hsv_to_hex(0.07, 0.42, 0.46)   # deep terracotta / umber trim & plinth
        acc_10 = _hsv_to_hex(0.11, 0.78, 0.92)   # warm brass / gold finial accent
        env_tones = [
            _hsv_to_hex(0.09, 0.28, 0.62),
            _hsv_to_hex(0.09, 0.26, 0.67),
            _hsv_to_hex(0.08, 0.34, 0.50),
            _hsv_to_hex(0.08, 0.36, 0.40),
            _hsv_to_hex(0.10, 0.24, 0.69),
        ]
        building_palette = [
            _hsv_to_hex(0.09, 0.34, 0.74),
            _hsv_to_hex(0.09, 0.32, 0.70),
            _hsv_to_hex(0.08, 0.36, 0.66),
            _hsv_to_hex(0.10, 0.30, 0.76),
            _hsv_to_hex(0.08, 0.38, 0.54),
        ]
    else:
        dom_60 = _hsv_to_hex(base_hue, 0.22, 0.28 if is_night else 0.66)
        sec_30 = _hsv_to_hex((base_hue + 0.04) % 1.0, 0.26, 0.20 if is_night else 0.46)
        acc_10 = _hsv_to_hex(accent_hue, 0.76, 0.92)
        env_tones = [
            _hsv_to_hex(base_hue, 0.20, 0.24 if is_night else 0.60),
            _hsv_to_hex(base_hue, 0.18, 0.29 if is_night else 0.65),
            _hsv_to_hex((base_hue + 0.03) % 1.0, 0.22, 0.19 if is_night else 0.52),
            _hsv_to_hex(base_hue, 0.16, 0.15 if is_night else 0.42),
            _hsv_to_hex(base_hue, 0.20, 0.27 if is_night else 0.68),
        ]
        building_palette = [
            _hsv_to_hex(base_hue, 0.20, 0.28 if is_night else 0.68),
            _hsv_to_hex(base_hue, 0.18, 0.25 if is_night else 0.64),
            _hsv_to_hex((base_hue + 0.02) % 1.0, 0.22, 0.31 if is_night else 0.72),
            _hsv_to_hex((base_hue - 0.02) % 1.0, 0.24, 0.22 if is_night else 0.56),
        ]

    primary = dom_60
    secondary = sec_30
    accent = acc_10
    vfx_accent = _hsv_to_hex(0.06, 0.88, 0.98)

    char_tones = [
        _hsv_to_hex(0.02, 0.62, 0.60),   # muted terracotta / crimson
        _hsv_to_hex(0.56, 0.46, 0.54),   # muted indigo / slate blue
        _hsv_to_hex(0.11, 0.52, 0.72),   # warm ochre / linen
        _hsv_to_hex(0.36, 0.34, 0.46),   # olive / sage
        _hsv_to_hex(0.08, 0.24, 0.80),   # cream / raw cotton
    ]

    return {
        "treatment": treatment,
        "is_night": is_night,
        "primary": primary,
        "secondary": secondary,
        "accent": accent,
        "dominant_60": dom_60,
        "secondary_30": sec_30,
        "accent_10": acc_10,
        "bg_dark": bg_dark,
        "bg_light": bg_light,
        "env_tones": env_tones,
        "char_tones": char_tones,
        "vfx_accent": vfx_accent,
        "building_palette": building_palette,
        "sun_elev": sun_elev,
        "sun_az": sun_az,
        "sun_int": sun_int,
        "sun_hex": sun_hex,
        "amb_hex": amb_hex,
        "fog_den": fog_den,
        "fog_hex": fog_hex,
        "agx_look": agx_look,
        "exp": exp,
        "bloom": bloom,
        "finish": finish,
        "hdri_q": hdri_q,
        "tile_style": tile_style,
        "texture": texture,
        "stroke": stroke,
        "motion": motion,
        "damping": damping,
        "transition": transition,
    }


def generate_art_direction(
    episode_id: str,
    topic: str,
    story_mode: str = "real",
    language: str = "en",
    style_hint: str | None = None,
    override_spec: ArtDirectionSpec | dict[str, Any] | None = None,
    save: bool = True,
) -> tuple[ArtDirectionSpec, dict[str, float]]:
    """Build, contrast-validate, and optionally save `workspace/<id>/art_direction.json`."""
    guardrails = _load_guardrails()
    min_sub_c = float(guardrails["accessibility"]["min_subtitle_contrast_ratio"])
    max_op = float(guardrails["accessibility"]["max_backing_opacity"])
    min_map_c = float(guardrails["accessibility"]["min_map_label_contrast_ratio"])
    allowed_fonts = list(guardrails["typography"]["allowed_google_fonts"])
    indic_fallbacks = dict(guardrails["typography"]["indic_font_fallbacks"])
    valid_looks = list(guardrails["blender_agx"]["valid_looks"])
    exp_min = float(guardrails["blender_agx"]["exposure_bounds"]["min"])
    exp_max = float(guardrails["blender_agx"]["exposure_bounds"]["max"])

    if override_spec is not None:
        spec = (
            override_spec
            if isinstance(override_spec, ArtDirectionSpec)
            else ArtDirectionSpec.model_validate(override_spec)
        )
        # Clamp AgX/exposure to universal guardrails
        look = spec.render_3d.agx_look if spec.render_3d.agx_look in valid_looks else valid_looks[1]
        exp = max(exp_min, min(exp_max, spec.render_3d.exposure))
        spec = spec.model_copy(
            update={
                "render_3d": spec.render_3d.model_copy(update={"agx_look": look, "exposure": exp}),
            }
        )
    else:
        combined_text = f"{topic} {style_hint or ''}".strip()
        derived = _derive_topic_hue_and_mood(combined_text)
        extracted = extract_palette_from_refs(episode_id) if story_mode == "real" else []

        source = "user_directed" if style_hint else ("extracted_from_refs" if extracted else "topic_generated")

        def _reference_base(color: str) -> str:
            h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in _hex_to_rgb(color)))
            limit = float((guardrails.get("reference_architecture") or {}).get("max_base_value", 0.55))
            return _hsv_to_hex(h, s, min(v, limit))

        primary = _reference_base(extracted[0]) if len(extracted) >= 1 else derived["primary"]
        secondary = _reference_base(extracted[1]) if len(extracted) >= 2 else derived["secondary"]
        def _accent_score(color: str) -> float:
            hue, saturation, _ = colorsys.rgb_to_hsv(*(v / 255 for v in _hex_to_rgb(color)))
            base_hue = colorsys.rgb_to_hsv(*(v / 255 for v in _hex_to_rgb(primary)))[0]
            distance = abs(hue - base_hue)
            return saturation * min(distance, 1 - distance)

        accent = max(extracted[2:], key=_accent_score) if len(extracted) >= 3 else derived["accent"]
        env_tones = extracted[:5] if len(extracted) >= 4 else derived["env_tones"]
        building_pal = extracted[:6] if len(extracted) >= 4 else derived["building_palette"]

        display_font, subtitle_font = _select_font_pair(
            combined_text, language, allowed_fonts, indic_fallbacks
        )

        # High-contrast subtitle backing derived from palette dark tone
        sub_bg = derived["bg_dark"]
        sub_text = _hsv_to_hex(0.0, 0.0, 0.96)
        sub_hl = accent

        spec = ArtDirectionSpec(
            visual_treatment=(
                f"{style_hint.strip()} ({derived['treatment']})"
                if style_hint
                else derived["treatment"]
            ),
            source=source,  # type: ignore[arg-type]
            palette=ArtPaletteSpec(
                primary=primary,
                secondary=secondary,
                accent=accent,
                dominant_60=primary,
                secondary_30=secondary,
                accent_10=accent,
                background_dark=derived["bg_dark"],
                background_light=derived["bg_light"],
                environment_tones=env_tones,
                character_tones=derived["char_tones"],
                hero_structure_tones=[primary, secondary, accent],
                danger_or_vfx_accent=derived["vfx_accent"],
            ),
            typography=TypographySpec(
                display_font=display_font,
                subtitle_font=subtitle_font,
                subtitle_text_color=sub_text,
                subtitle_highlight_color=sub_hl,
                subtitle_bg_color=sub_bg,
                subtitle_bg_opacity=0.72,
                subtitle_stroke_color=derived["bg_dark"],
                subtitle_weight=700,
            ),
            render_2d=Render2DSpec(
                surface_texture=derived["texture"],
                stroke_style=derived["stroke"],
                subject_shadow_opacity=0.42 if derived["is_night"] else 0.30,
                background_dim_factor=0.18 if derived["is_night"] else 0.08,
                motion_feel=derived["motion"],
                spring_damping=derived["damping"],
                transition_style=derived["transition"],
            ),
            render_3d=Render3DSpec(
                hdri_search_query=derived["hdri_q"],
                sun_elevation_deg=derived["sun_elev"],
                sun_azimuth_deg=derived["sun_az"],
                sun_color_hex=derived["sun_hex"],
                sun_intensity=derived["sun_int"],
                ambient_fill_hex=derived["amb_hex"],
                ambient_fill_strength=0.68 if derived["is_night"] else 0.45,
                rim_light_color_hex=accent if derived["is_night"] else derived["sun_hex"],
                rim_light_intensity=3.6 if derived["is_night"] else 2.0,
                fog_density=derived["fog_den"],
                fog_start_m=28.0 if derived["is_night"] else 40.0,
                fog_color_hex=derived["fog_hex"],
                agx_look=derived["agx_look"],
                exposure=max(exp_min, min(exp_max, (
                    float((guardrails.get("reference_architecture") or {}).get("daylight_exposure", -0.35))
                    if extracted and not derived["is_night"] else derived["exp"]
                ))),
                vignette_strength=0.26 if derived["is_night"] else 0.16,
                bloom_threshold=derived["bloom"],
                camera_lens_mm=35.0,
                dof_fstop=4.0,
                material_finish=derived["finish"],
                building_palette=building_pal,
            ),
            map_style=MapStyleSpec(
                tile_style=derived["tile_style"],
                route_line_color=accent,
                route_glow_color=primary,
                pin_color=secondary,
                label_text_color=sub_text,
                label_bg_color=sub_bg,
            ),
        )

    # Enforce Mid-Tone Saturation & Albedo Guardrail: ban chalky near-white dominant_60 unless explicitly requested
    allow_white = any(k in (spec.visual_treatment or "").lower() for k in ("snow", "ice", "marble", "minimalist white", "glacier"))
    if not allow_white and spec.palette.dominant_60:
        if _relative_luminance(spec.palette.dominant_60) > 0.78:
            h, s, v = colorsys.rgb_to_hsv(*[c / 255.0 for c in _hex_to_rgb(spec.palette.dominant_60)])
            rich_dom = _hsv_to_hex(h, max(0.32, s + 0.14), min(0.66, v - 0.18))
            spec = spec.model_copy(update={"palette": spec.palette.model_copy(update={"dominant_60": rich_dom, "primary": rich_dom})})
    # Clamp bright-daylight exposure so sunlit surfaces stay richly saturated and never bleach white
    if spec.render_3d.sun_elevation_deg > 18.0:
        clamped_exp = max(-0.35, min(-0.15, spec.render_3d.exposure))
        if clamped_exp != spec.render_3d.exposure:
            spec = spec.model_copy(update={"render_3d": spec.render_3d.model_copy(update={"exposure": clamped_exp})})

    min_fg_delta = float(
        (guardrails.get("visibility") or {}).get("min_figure_ground_luminance_delta", 0.25)
    )
    pal_sep, fg_delta = enforce_figure_ground_separation(spec.palette, min_delta=min_fg_delta)
    if spec.source == "extracted_from_refs":
        pal_sep = pal_sep.model_copy(update={"hero_structure_tones": spec.palette.hero_structure_tones})
    typo, typo_report = enforce_wcag_typography(spec.typography, min_ratio=min_sub_c, max_opacity=max_op)
    map_style, map_ratio = enforce_wcag_map_labels(spec.map_style, min_ratio=min_map_c)
    spec = spec.model_copy(update={"palette": pal_sep, "typography": typo, "map_style": map_style})
    report = {**typo_report, "map_label_contrast": map_ratio, "figure_ground_delta": fg_delta}

    if save:
        ep_dir = ensure_episode_workspace(episode_id)
        out_path = ep_dir / "art_direction.json"
        out_path.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
        print(
            f"[art_director] Saved {out_path} (source={spec.source}, "
            f"contrast={report['subtitle_text_contrast']}:1 / hl={report['subtitle_highlight_contrast']}:1)"
        )
    return spec, report


def load_art_direction(episode_id: str) -> ArtDirectionSpec | None:
    ep_dir = ensure_episode_workspace(episode_id)
    path = ep_dir / "art_direction.json"
    if not path.is_file():
        return None
    return ArtDirectionSpec.model_validate_json(path.read_text(encoding="utf-8"))


def derive_legacy_palette(art: ArtDirectionSpec) -> dict[str, str]:
    """Flatten ArtDirectionSpec into the compact palette map used by legacy 2D/UI slots."""
    return {
        "background": art.palette.background_dark,
        "background_secondary": art.palette.environment_tones[0]
        if art.palette.environment_tones
        else art.palette.background_dark,
        "primary": art.palette.primary,
        "secondary": art.palette.secondary,
        "accent": art.palette.accent,
        "text": art.typography.subtitle_text_color,
        "caption_highlight": art.typography.subtitle_highlight_color,
        "pill_bg": art.map_style.label_bg_color,
        "pill_text": art.map_style.label_text_color,
    }


def apply_beat_override(
    base_3d: Render3DSpec,
    override: BeatVisualOverride | None,
) -> Render3DSpec:
    if override is None:
        return base_3d
    updates = {
        k: v
        for k, v in override.model_dump(exclude_none=True).items()
        if k in base_3d.model_fields
    }
    return base_3d.model_copy(update=updates)
