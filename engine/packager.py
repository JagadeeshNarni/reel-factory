"""Final Remotion renderer and paired output packager (output/<id>.mp4 + .md + .txt)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from engine.schema import EpisodeManifest, SocialUploadPackage, twitter_weighted_length
from engine.script_gen import load_social
from engine.stager import stage_episode
from engine.story_gen import load_story_brief
from engine.utils import OUTPUT_DIR, REMOTION_DIR, ensure_episode_workspace, run_cmd


def _npx_executable() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def render_final_video(episode_id: str) -> Path:
    """Ensure 3D beats (if any) and active_episode are synced, then render final MP4 via Remotion."""
    ep_dir = ensure_episode_workspace(episode_id)
    manifest = stage_episode(
        episode_id,
        render_3d=True,
        still_only=False,
        debug_safe_zones=False,
    )

    out_mp4 = ep_dir / f"{episode_id}.mp4"
    npx = _npx_executable()
    cmd = [
        npx,
        "remotion",
        "render",
        manifest.composition_id,
        str(out_mp4),
        "--codec=h264",
        "--audio-codec=aac",
        "--log=error",
    ]
    print(f"[render] Rendering {manifest.composition_id} -> {out_mp4} ...")
    res = run_cmd(cmd, cwd=REMOTION_DIR, check=False)
    if res.returncode != 0:
        raise RuntimeError(
            f"Remotion render failed:\nSTDOUT:\n{res.stdout[-2000:]}\nSTDERR:\n{res.stderr[-2000:]}"
        )
    print(f"[render] Rendered video -> {out_mp4}")
    return out_mp4


def _format_chapter_ts(sec: float) -> str:
    total = max(0, int(sec))
    return f"{total // 60:02d}:{total % 60:02d}"


def _render_companion_md(
    manifest: EpisodeManifest,
    social: SocialUploadPackage,
    brief_md: str,
    qa_log: dict,
) -> str:
    ig = social.instagram
    tw = social.twitter
    yt = social.youtube
    tw_weight = twitter_weighted_length(tw.post_text)
    yt_tags_str = ", ".join(yt.tags)
    yt_desc_bytes = len(yt.description.encode("utf-8"))
    series_label = f" ({manifest.series_badge})" if manifest.series_badge else ""

    beat_rows = [
        "| Beat | Role | Start (s) | End (s) | Visual Mode | Track | Camera | Pill | Counter |",
        "|---:|---|---:|---:|---|---|---|---|---|",
    ]
    chapters: list[str] = []
    for b in manifest.beats:
        beat_rows.append(
            f"| {b.index} | `{b.role}` | {b.start_sec:.2f} | {b.end_sec:.2f} | `{b.visual_mode}` | "
            f"`{b.render_track}` | `{b.camera_hint}` | {b.on_screen_pill or '-'} | {b.counter_overlay or '-'} |"
        )
        chapters.append(f"{_format_chapter_ts(b.start_sec)} {b.on_screen_pill or f'Part {b.index}'}")

    narration_full = " ".join(b.narration.strip() for b in manifest.beats)
    assets_lines = (
        "\n".join(f"- `{a}`" for a in manifest.assets_used)
        if manifest.assets_used
        else "- None (empty `assets/` — 100% procedural PBR & Google Fonts fallback)"
    )

    rebuild_cmd = (
        f"python -m engine.cli rebuild --id {manifest.episode_id} --beat 1"
    )
    yt_section_title = (
        "YouTube 16:9 Long-Form Upload Details"
        if manifest.format == "youtube"
        else "YouTube Shorts Upload Details"
    )
    ig_section_title = (
        "Instagram Teaser Promo Details"
        if manifest.format == "youtube"
        else "Instagram Reels Upload Details"
    )
    chapters_block = (
        "\n### Auto-Generated YouTube Chapters\n```text\n" + "\n".join(chapters) + "\n```\n"
        if manifest.format == "youtube"
        else ""
    )

    return f"""---
id: {manifest.episode_id}
format: {manifest.format}
ending_mode: {manifest.ending_mode}
series_id: {manifest.series_id or "standalone"}
series_badge: "{manifest.series_badge or ''}"
story_mode: {manifest.story_mode}
track_selected: {manifest.selected_track}
language: {manifest.language}
duration_seconds: {manifest.duration_seconds}
resolution: "{manifest.width}x{manifest.height}"
fps: {manifest.fps}
tts_backend: {manifest.tts_backend}
qa_status: {manifest.qa_status}
created_at: "{manifest.created_at}"
---

# {manifest.title}{series_label} (`{manifest.episode_id}`)

## {ig_section_title}
- **Hook Line ({len(ig.hook_line)}/125 chars):** {ig.hook_line}
- **Caption Length:** {len(ig.caption)}/2200 chars | **Hashtags:** {len(ig.hashtags)} (valid 3-5)
- **Cover Frame Timestamp:** `{ig.cover_frame_timestamp_sec}s` | **Cover Text:** `{ig.cover_text}`
- **Topics:** {", ".join(ig.topics)}
- **Location Suggestion:** {ig.location_suggestion or "None"}
- **First Comment CTA:** {ig.first_comment_cta or "None"}
- **AI Disclosure Note:** {ig.ai_disclosure_note}

### Copy-Paste Caption
```text
{ig.caption}
```

## X (Twitter) Upload Details
- **Weighted Character Count:** {tw_weight}/280 chars | **Hashtags:** {", ".join(tw.hashtags)}
- **Video Title:** {tw.video_title}
- **Video Description:** {tw.video_description}
- **Alt / Caption Note:** {tw.alt_or_caption_note}
- **Reply Setting:** {tw.reply_setting}

### Copy-Paste Post
```text
{tw.post_text}
```

### Optional Reply / CTA ({twitter_weighted_length(tw.reply_thread_or_cta or '')}/280 weighted chars)
```text
{tw.reply_thread_or_cta or ''}
```

## {yt_section_title}
- **Title ({len(yt.title)}/100 chars):** {yt.title}
- **Description Size:** {yt_desc_bytes}/5000 UTF-8 bytes
- **Tags ({len(yt_tags_str)}/500 chars):** `{yt_tags_str}`
- **Category:** {yt.category}
- **Made for Kids:** {yt.made_for_kids}
- **Altered / Synthetic Content:** {yt.altered_synthetic_content} — {yt.altered_synthetic_reason}
- **Thumbnail Timestamp:** `{yt.thumbnail_frame_timestamp_sec}s` | **Thumbnail Text:** `{yt.thumbnail_text}`
- **Pinned Comment CTA:** {yt.pinned_comment_cta}
- **Language & Captions:** {yt.language_and_captions}
{chapters_block}
### Copy-Paste Description
```text
{yt.description}
```

---

## Story Brief & Source / Character Notes
{brief_md.strip()}

## Routing Decision
- **Selected Track:** `{manifest.selected_track}` (`{manifest.composition_id}`)
- **Reason:** {manifest.routing_reason}

## Full Narration Script
{narration_full}

## Beat Timeline
{chr(10).join(beat_rows)}

## Assets Used
{assets_lines}

## QA Log
- **Status:** `{qa_log.get('status', manifest.qa_status)}`
- **Beats Inspected:** {qa_log.get('beats_inspected', len(manifest.beats))}
- **Safe-Zone Guides:** {qa_log.get('safe_zone_guides', f'{manifest.format} subject + caption zones')}
- **Contact Sheet:** `{qa_log.get('contact_sheet', f'workspace/{manifest.episode_id}/qa_contact_sheet.png')}`

## Rebuild Command
```powershell
{rebuild_cmd}
```
"""


def _render_companion_txt(manifest: EpisodeManifest, social: SocialUploadPackage) -> str:
    ig = social.instagram
    tw = social.twitter
    yt = social.youtube
    return f"""============================================================
REEL-FACTORY UPLOAD PACK: {manifest.episode_id}
Title: {manifest.title}
Track: {manifest.selected_track} | Mode: {manifest.story_mode} | Duration: {manifest.duration_seconds}s
============================================================

[1] INSTAGRAM REELS
Hook ({len(ig.hook_line)}/125): {ig.hook_line}
Cover: {ig.cover_frame_timestamp_sec}s | Text: {ig.cover_text}
Topics: {", ".join(ig.topics)}
AI Disclosure: {ig.ai_disclosure_note}

--- Caption ---
{ig.caption}

--- First Comment ---
{ig.first_comment_cta or ''}

============================================================
[2] X (TWITTER)
Weighted Chars: {twitter_weighted_length(tw.post_text)}/280 | Reply Setting: {tw.reply_setting}
Video Title: {tw.video_title}

--- Post ---
{tw.post_text}

--- Reply / CTA ---
{tw.reply_thread_or_cta or ''}

============================================================
[3] YOUTUBE SHORTS
Title ({len(yt.title)}/100): {yt.title}
Category: {yt.category} | Made for Kids: {yt.made_for_kids}
Altered/Synthetic: {yt.altered_synthetic_content} ({yt.altered_synthetic_reason})
Thumbnail: {yt.thumbnail_frame_timestamp_sec}s | Text: {yt.thumbnail_text}

--- Description ---
{yt.description}

--- Tags ({len(', '.join(yt.tags))}/500) ---
{", ".join(yt.tags)}

--- Pinned Comment ---
{yt.pinned_comment_cta}
"""


def package_episode(episode_id: str, write_txt: bool = True) -> dict[str, Path]:
    """Export output/<id>.mp4, paired output/<id>.md, and optional output/<id>.txt."""
    ep_dir = ensure_episode_workspace(episode_id)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest_path = ep_dir / "episode_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing {manifest_path}. Run stage/render first.")
    manifest = EpisodeManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))

    # Re-validate social metadata strictly via Pydantic before packaging
    social = load_social(episode_id)
    brief = load_story_brief(episode_id)

    src_mp4 = ep_dir / f"{episode_id}.mp4"
    if not src_mp4.exists():
        raise FileNotFoundError(
            f"Missing rendered video {src_mp4}. Run `python -m engine.cli render --id {episode_id}` first."
        )

    out_mp4 = OUTPUT_DIR / f"{episode_id}.mp4"
    shutil.copy2(src_mp4, out_mp4)

    story_md_path = ep_dir.parent.parent / "scripts" / f"{episode_id}_story.md"
    brief_md = (
        story_md_path.read_text(encoding="utf-8")
        if story_md_path.exists()
        else f"**Topic:** {brief.topic}\n\n{brief.premise}"
    )
    qa_log_path = ep_dir / "qa_log.json"
    qa_log = (
        json.loads(qa_log_path.read_text(encoding="utf-8"))
        if qa_log_path.exists()
        else {}
    )

    out_md = OUTPUT_DIR / f"{episode_id}.md"
    out_md.write_text(
        _render_companion_md(manifest, social, brief_md, qa_log),
        encoding="utf-8",
    )

    outputs: dict[str, Path] = {"mp4": out_mp4, "md": out_md}
    if write_txt:
        out_txt = OUTPUT_DIR / f"{episode_id}.txt"
        out_txt.write_text(_render_companion_txt(manifest, social), encoding="utf-8")
        outputs["txt"] = out_txt

    print(f"[packager] Packaged outputs: {', '.join(str(p) for p in outputs.values())}")
    return outputs
