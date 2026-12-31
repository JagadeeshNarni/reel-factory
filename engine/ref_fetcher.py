"""Reference-first real-world photo fetcher (Wikimedia Commons + optional assets/refs/)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from engine.schema import RefPhotoItem, RefsManifest
from engine.script_gen import load_beats
from engine.story_gen import load_story_brief
from engine.utils import ASSETS_DIR, WORKSPACE_DIR, ensure_episode_workspace

WIKIMEDIA_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "reel-factory/2.0 (https://github.com/JagadeeshNarni/ai-agent; educational video pipeline)"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", text.lower()).strip("_")[:48] or "subject"


def extract_dominant_palette(img_path: Path, count: int = 5) -> list[str]:
    """Extract dominant hex colors from a reference photo using Pillow median-cut quantization."""
    try:
        with Image.open(img_path) as im:
            rgb = im.convert("RGB").resize((160, 160), Image.Resampling.BILINEAR)
            quant = rgb.quantize(colors=count, method=Image.Quantize.MEDIANCUT)
            palette = quant.getpalette() or []
            colors: list[str] = []
            for i in range(count):
                if i * 3 + 2 < len(palette):
                    r, g, b = palette[i * 3 : i * 3 + 3]
                    colors.append(f"#{r:02X}{g:02X}{b:02X}")
            return colors
    except Exception:
        return []


def _search_wikimedia_images(query: str, limit: int = 4) -> list[dict[str, Any]]:
    """Query Wikimedia Commons for high-resolution JPEG/PNG photographs with relaxed fallback."""
    headers = {"User-Agent": USER_AGENT}
    words = query.split()
    candidate_queries = [query]
    if len(words) > 3:
        candidate_queries.append(" ".join(words[:3]))

    for q in candidate_queries:
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": q,
            "gsrnamespace": 6,  # File: namespace
            "gsrlimit": max(limit * 3, 10),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": 1280,
        }
        resp = requests.get(WIKIMEDIA_API, params=params, headers=headers, timeout=25)
        resp.raise_for_status()
        pages = (resp.json().get("query") or {}).get("pages") or {}
        results: list[dict[str, Any]] = []

        for page in pages.values():
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = info.get("mime", "")
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            w = int(info.get("width", 0))
            h = int(info.get("height", 0))
            if w < 500 or h < 400:
                continue
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            extmeta = info.get("extmetadata") or {}
            artist = re.sub(
                r"<[^>]+>", "", str((extmeta.get("Artist") or {}).get("value", "Wikimedia Commons"))
            ).strip()
            license_name = str(
                (extmeta.get("LicenseShortName") or {}).get("value", "CC / Public Domain")
            ).strip()
            results.append(
                {
                    "title": page.get("title", ""),
                    "url": url,
                    "source_url": info.get("descriptionurl") or url,
                    "width": w,
                    "height": h,
                    "attribution": f"{artist[:80]} ({license_name})",
                }
            )
            if len(results) >= limit:
                return results
        if results:
            return results
    return []


def _download_image(url: str, dest: Path) -> tuple[int, int]:
    headers = {"User-Agent": USER_AGENT}
    with requests.get(url, headers=headers, stream=True, timeout=30) as resp:
        resp.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    fh.write(chunk)
    with Image.open(dest) as im:
        return im.size


def fetch_references(
    episode_id: str,
    queries: list[str] | None = None,
    max_per_subject: int = 2,
    series_id: str | None = None,
) -> RefsManifest:
    """Download 2-4 real-world reference photos into gitignored workspace/<id>/refs/ (or shared_refs/)."""
    ep_dir = ensure_episode_workspace(episode_id)
    brief = None
    try:
        brief = load_story_brief(episode_id)
        if not series_id and brief.series_id:
            series_id = brief.series_id
    except FileNotFoundError:
        pass

    if series_id:
        refs_dir = WORKSPACE_DIR / series_id / "shared_refs"
    else:
        refs_dir = ep_dir / "refs"
    refs_dir.mkdir(parents=True, exist_ok=True)

    # Collect (prop_name, query) pairs
    subject_pairs: list[tuple[str, str]] = []
    if queries:
        for q in queries:
            subject_pairs.append((_slug(q), q.strip()))
    else:
        try:
            beats = load_beats(episode_id)
            seen_props: set[str] = set()
            for b in beats:
                q = (b.ref_query or "").strip()
                prop = (b.prop_name or "").strip()
                if not q and prop:
                    q = f"{brief.topic if brief else ''} {prop.replace('_', ' ')}".strip()
                if q and (prop or _slug(q)) not in seen_props:
                    key = prop or _slug(q)
                    seen_props.add(key)
                    subject_pairs.append((key, q))
        except FileNotFoundError:
            pass
        if not subject_pairs and brief:
            subject_pairs.append((_slug(brief.topic), brief.topic))

    # Cap total subjects so we fetch a crisp 2-4 high-res reference photos
    subject_pairs = subject_pairs[:4]
    items: list[RefPhotoItem] = []

    # 1. Check optional user-dropped references in assets/refs/
    user_refs_dir = ASSETS_DIR / "refs"
    if user_refs_dir.exists():
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            for src in sorted(user_refs_dir.glob(ext)):
                dest = refs_dir / src.name
                shutil.copy2(src, dest)
                with Image.open(dest) as im:
                    w, h = im.size
                items.append(
                    RefPhotoItem(
                        subject=src.stem.replace("_", " "),
                        prop_name=_slug(src.stem),
                        local_path=str(dest),
                        source_url=f"local://assets/refs/{src.name}",
                        attribution="User-provided reference in assets/refs/",
                        dominant_palette=extract_dominant_palette(dest),
                        width=w,
                        height=h,
                    )
                )

    # 2. Fetch real-world references from Wikimedia Commons
    for prop_name, query in subject_pairs:
        try:
            hits = _search_wikimedia_images(query, limit=max_per_subject)
        except Exception as exc:
            print(f"[ref_fetcher] Wikimedia search warning for {query!r}: {exc}")
            hits = []

        for idx, hit in enumerate(hits, 1):
            ext = ".png" if hit["url"].lower().endswith(".png") else ".jpg"
            dest = refs_dir / f"{_slug(prop_name)}_ref{idx:02d}{ext}"
            try:
                w, h = _download_image(hit["url"], dest)
                palette = extract_dominant_palette(dest)
                items.append(
                    RefPhotoItem(
                        subject=query,
                        prop_name=prop_name,
                        local_path=str(dest),
                        source_url=hit["source_url"],
                        attribution=hit["attribution"],
                        dominant_palette=palette,
                        width=w,
                        height=h,
                    )
                )
                print(f"[ref_fetcher] Downloaded {dest.name} ({w}x{h}) palette={palette[:3]}")
            except Exception as exc:
                print(f"[ref_fetcher] Download skipped for {hit['url']}: {exc}")

    manifest = RefsManifest(
        episode_id=episode_id,
        series_id=series_id,
        refs=items,
    )
    (refs_dir / "refs_manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    # Also mirror manifest inside episode workspace for quick lookup
    (ep_dir / "refs_manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    return manifest


def load_refs_manifest(episode_id: str) -> RefsManifest | None:
    ep_dir = ensure_episode_workspace(episode_id)
    path = ep_dir / "refs_manifest.json"
    if not path.is_file():
        return None
    return RefsManifest.model_validate_json(path.read_text(encoding="utf-8"))
