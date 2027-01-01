"""Final Remotion renderer and paired output packager (output/<id>.mp4 + output/<id>.txt ONLY)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from engine.schema import EpisodeManifest, SocialUploadPackage, twitter_weighted_length
from engine.script_gen import load_social
from engine.stager import stage_episode
from engine.story_gen import load_story_brief
from engine.utils import OUTPUT_DIR, REMOTION_DIR, ensure_episode_workspace, probe_media_duration, run_cmd


def _npx_executable() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _validate_3d_beat_files(manifest: EpisodeManifest, ep_dir: Path) -> None:
    for beat in manifest.beats:
        if beat.render_track != "track_b_3d":
            continue
        path = ep_dir / "beats" / f"beat_{beat.index:02d}.mp4"
        if not path.is_file():
            raise FileNotFoundError(f"Missing animated 3D beat: {path}")
        if probe_media_duration(path) <= 0:
            raise ValueError(f"Empty or invalid 3D beat: {path}")


def render_final_video(episode_id: str) -> Path:
    """Ensure 3D beats (if any) and the episode are synced, then render via Remotion."""
    ep_dir = ensure_episode_workspace(episode_id)
    manifest = stage_episode(
        episode_id,
        render_3d=True,
        still_only=False,
        debug_safe_zones=False,
    )
    _validate_3d_beat_files(manifest, ep_dir)

    out_mp4 = ep_dir / f"{episode_id}.mp4"
    npx = _npx_executable()
    cmd = [
        npx,
        "remotion",
        "render",
        manifest.composition_id,
        str(out_mp4),
        f"--props={json.dumps({'episodeId': episode_id}, separators=(',', ':'))}",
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


def _render_companion_txt(
    manifest: EpisodeManifest,
    social: SocialUploadPackage,
    qa_log: dict,
    cast_manifest: dict,
) -> str:
    ig = social.instagram
    tw = social.twitter
    yt = social.youtube
    yt_header = "YOUTUBE 16:9 VIDEO" if manifest.format == "youtube" else "YOUTUBE SHORTS"
    series_str = (
        f"{manifest.series_id} (Part {manifest.part_number}/{manifest.total_parts})"
        if manifest.series_id and manifest.part_number and manifest.total_parts
        else "Standalone"
    )
    narration_full = " ".join(b.narration.strip() for b in manifest.beats)

    beat_lines: list[str] = []
    chapters: list[str] = []
    for b in manifest.beats:
        sc = b.scene_cast
        cast_note = ""
        if sc:
            h_str = ", ".join(f"{h.role}x{h.count}" for h in sc.humans) or "none"
            cast_note = f" | env={sc.environment_type}, humans=[{h_str}], vfx={sc.vfx}"
        beat_lines.append(
            f"  Beat {b.index:02d} [{b.role}] {b.start_sec:.2f}s-{b.end_sec:.2f}s "
            f"({b.visual_mode} / {b.camera_hint}){cast_note}"
        )
        chapters.append(f"{_format_chapter_ts(b.start_sec)} {b.on_screen_pill or f'Part {b.index}'}")

    asset_sources: list[str] = []
    res_log_path = ensure_episode_workspace(manifest.episode_id) / "asset_resolution_log.json"
    if res_log_path.is_file():
        try:
            res_log = json.loads(res_log_path.read_text(encoding="utf-8"))
            summary = res_log.get("summary") or {}
            asset_sources.append(
                f"  Summary: reused_common_assets={summary.get('reused_common_assets', 0)}, "
                f"video_assets_override={summary.get('video_assets_override', 0)}, "
                f"generated={summary.get('generated', 0)}, "
                f"procedural_fallback={summary.get('procedural_fallback', 0)}"
            )
            for d in res_log.get("decisions") or []:
                note = d.get("skipped_common_asset_reason") or d.get("fit_note") or ""
                asset_sources.append(
                    f"  - [{d.get('source')}] {d.get('category')}/{d.get('query')} "
                    f"(fit={d.get('fit_score', 0):.2f}) {note}"
                )
        except Exception:
            pass
    if not asset_sources:
        for group in ("humans", "animals", "foliage", "hero_props"):
            for k, info in (cast_manifest.get(group) or {}).items():
                if isinstance(info, dict):
                    asset_sources.append(f"  - {group}/{k}: {info.get('source')} ({info.get('path') or 'procedural'})")
    if not asset_sources:
        asset_sources = ["  - Procedural & common-assets/ defaults"]

    art_dir_txt = "Not set (legacy)"
    if manifest.art_direction is not None:
        ad = manifest.art_direction
        art_dir_txt = (
            f"Treatment    : {ad.visual_treatment}\n"
            f"Source       : {ad.source}\n"
            f"Palette      : primary={ad.palette.primary}, secondary={ad.palette.secondary}, accent={ad.palette.accent}\n"
            f"Typography   : display={ad.typography.display_font}, subtitle={ad.typography.subtitle_font} "
            f"(text={ad.typography.subtitle_text_color}, highlight={ad.typography.subtitle_highlight_color}, bg={ad.typography.subtitle_bg_color}@{ad.typography.subtitle_bg_opacity})\n"
            f"Render 2D/3D : texture={ad.render_2d.surface_texture}, motion={ad.render_2d.motion_feel} | "
            f"agx={ad.render_3d.agx_look}, exp={ad.render_3d.exposure}, finish={ad.render_3d.material_finish}\n"
            f"Map Style    : {ad.map_style.tile_style} (route={ad.map_style.route_line_color}, pin={ad.map_style.pin_color})"
        )

    chapters_txt = (
        "\n--- Auto-Generated Chapters ---\n" + "\n".join(chapters) + "\n"
        if manifest.format == "youtube"
        else ""
    )

    return f"""=== 1. VIDEO SUMMARY ===
Episode ID   : {manifest.episode_id}
Title        : {manifest.title}
Format       : {manifest.format} ({manifest.width}x{manifest.height} @ {manifest.fps}fps)
Duration     : {manifest.duration_seconds}s
Language     : {manifest.language}
Story Mode   : {manifest.story_mode}
Track        : {manifest.selected_track} ({manifest.composition_id})
Series       : {series_str}
TTS Backend  : {manifest.tts_backend} ({manifest.voice})
QA Status    : {qa_log.get('status', manifest.qa_status)}
Created At   : {manifest.created_at}

=== 2. INSTAGRAM REELS ===
Hook ({len(ig.hook_line)}/125 chars):
{ig.hook_line}

Caption ({len(ig.caption)}/2200 chars):
{ig.caption}

Hashtags ({len(ig.hashtags)}): {" ".join(ig.hashtags)}
Cover Timestamp: {ig.cover_frame_timestamp_sec}s | Cover Text: {ig.cover_text}
Topics         : {", ".join(ig.topics)}
Location       : {ig.location_suggestion or "None"}
First Comment  : {ig.first_comment_cta or "None"}
AI Disclosure  : {ig.ai_disclosure_note}

=== 3. X (TWITTER) ===
Post ({twitter_weighted_length(tw.post_text)}/280 weighted chars):
{tw.post_text}

Hashtags       : {" ".join(tw.hashtags)}
Optional Reply ({twitter_weighted_length(tw.reply_thread_or_cta or '')}/280 weighted chars):
{tw.reply_thread_or_cta or ""}

Media Studio Title      : {tw.video_title}
Media Studio Description: {tw.video_description}
Caption / Alt Note      : {tw.alt_or_caption_note}
Reply Setting           : {tw.reply_setting}

=== 4. {yt_header} ===
Title ({len(yt.title)}/100 chars):
{yt.title}

Description ({len(yt.description.encode('utf-8'))}/5000 UTF-8 bytes):
{yt.description}
{chapters_txt}
Tags ({len(', '.join(yt.tags))}/500 chars):
{", ".join(yt.tags)}

Category            : {yt.category}
Audience            : Made for Kids = {yt.made_for_kids}
Synthetic Disclosure: {yt.altered_synthetic_content} ({yt.altered_synthetic_reason})
Thumbnail Timestamp : {yt.thumbnail_frame_timestamp_sec}s | Text: {yt.thumbnail_text}
Pinned Comment CTA  : {yt.pinned_comment_cta}
Language & Captions : {yt.language_and_captions}

=== 5. FULL SPOKEN SCRIPT, SCENE CAST, QA LOG & REBUILD ===
--- Full Spoken Script ---
{narration_full}

--- Beat & Scene Cast Timeline ---
{chr(10).join(beat_lines)}

--- Art Direction (v4.1 Dynamic) ---
{art_dir_txt}

--- Resolved Assets (assets/ vs common-assets/ Smart Reuse) ---
{chr(10).join(asset_sources)}

--- QA Log ---
Status         : {qa_log.get('status', manifest.qa_status)}
Beats Inspected: {qa_log.get('beats_inspected', len(manifest.beats))}
Contact Sheet  : {qa_log.get('contact_sheet', f'workspace/{manifest.episode_id}/qa_contact_sheet.png')}
QA Flags       : {qa_log.get('anti_primitive_flags', [])}

--- Rebuild Command ---
python -m engine.cli rebuild --id {manifest.episode_id} --beat 1
"""


def package_episode(episode_id: str, write_txt: bool = True) -> dict[str, Path]:
    """Export output/<id>.mp4 + strictly paired output/<id>.txt ONLY (v4.0: zero .md file)."""
    ep_dir = ensure_episode_workspace(episode_id)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest_path = ep_dir / "episode_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing {manifest_path}. Run stage/render first.")
    manifest = EpisodeManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))

    social = load_social(episode_id)

    src_mp4 = ep_dir / f"{episode_id}.mp4"
    if not src_mp4.exists():
        raise FileNotFoundError(
            f"Missing rendered video {src_mp4}. Run `python -m engine.cli render --id {episode_id}` first."
        )

    out_mp4 = OUTPUT_DIR / f"{episode_id}.mp4"
    shutil.copy2(src_mp4, out_mp4)

    qa_log_path = ep_dir / "qa_log.json"
    qa_log = (
        json.loads(qa_log_path.read_text(encoding="utf-8"))
        if qa_log_path.exists()
        else {}
    )
    cast_path = ep_dir / "cast_manifest.json"
    cast_manifest = (
        json.loads(cast_path.read_text(encoding="utf-8"))
        if cast_path.exists()
        else {}
    )

    # Strictly .txt ONLY — remove any stale .md file if one existed from earlier versions
    stale_md = OUTPUT_DIR / f"{episode_id}.md"
    if stale_md.exists():
        stale_md.unlink()

    out_txt = OUTPUT_DIR / f"{episode_id}.txt"
    out_txt.write_text(
        _render_companion_txt(manifest, social, qa_log, cast_manifest),
        encoding="utf-8",
    )

    outputs: dict[str, Path] = {"mp4": out_mp4, "txt": out_txt}
    print(f"[packager] Packaged v4.0 outputs (.mp4 + .txt ONLY): {', '.join(str(p) for p in outputs.values())}")
    return outputs
