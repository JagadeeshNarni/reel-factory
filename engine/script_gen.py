"""Script, beat timeline, and validated social upload package generator."""

from __future__ import annotations

import json
import re
from pathlib import Path

from engine.schema import (
    Beat,
    EpisodeSpec,
    InstagramDetails,
    SocialUploadPackage,
    StoryBrief,
    TwitterDetails,
    YouTubeDetails,
    twitter_weighted_length,
)
from engine.story_gen import load_story_brief
from engine.utils import SCRIPTS_DIR, ensure_episode_workspace, load_yaml


def _slug_tag(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", text.title())
    return f"#{cleaned[:24]}" if cleaned else "#ReelFactory"


def _sanitize_yt(text: str) -> str:
    return text.replace("<", "").replace(">", "").strip()


def _build_default_beats(brief: StoryBrief) -> list[Beat]:
    is_3d = brief.style in ("explainer_3d", "mythology_3d")
    total = brief.target_duration_sec

    if total <= 20.0:
        # 3 crisp 4-5s beats (~12-15s smoke-test pacing)
        d = round(total / 3.0, 2)
        if brief.mode == "real":
            narrations = [
                f"{brief.hook}",
                f"Each layer works together in a steady balance of force, timing, and energy.",
                f"Understanding this simple principle changes how you see {brief.topic} every day.",
            ]
            pills = ["THE HIDDEN MECHANISM", "HOW IT WORKS", "THE BIG TAKEAWAY"]
            counters = ["01 / 03", "100% REAL", "KEY INSIGHT"]
        else:
            sb = brief.story_bible
            narrations = [
                "Deep inside the silent observatory, a sealed core suddenly wakes with a cyan hum.",
                "As the outer shell peels away, counter-rotating rings unlock years of stored starlight.",
                "It was never a power plant at all. It is a beacon answering a signal from home.",
            ]
            pills = ["ACT I · AWAKENING", "ACT II · CUTAWAY", "ACT III · THE SIGNAL"]
            counters = ["CORE: 01", "SYNC: 98%", "BEACON LIVE"]

        if is_3d:
            visual_modes = ["orbital_3d", "cutaway_3d", "orbital_3d"]
            cameras = ["orbit_slow", "cutaway_reveal", "push_in"]
            props = ["reactor_core", "cutaway_shell", "beacon_ring"]
            icons = [None, None, None]
            poses = [None, None, None]
        else:
            visual_modes = ["puppet_2d", "diagram_2d", "infographic_2d"]
            cameras = ["push_in", "pan_left", "static_hero"]
            props = [None, None, None]
            icons = ["spark", "gears", "compass"]
            poses = [
                {"headTilt": -6, "leftArm": -28, "rightArm": 35, "bounce": 1.0},
                {"headTilt": 5, "leftArm": 18, "rightArm": -42, "bounce": 0.8},
                {"headTilt": 0, "leftArm": -45, "rightArm": 45, "bounce": 1.2},
            ]

        beats: list[Beat] = []
        for idx in range(3):
            start = round(idx * d, 2)
            end = round(total if idx == 2 else (idx + 1) * d, 2)
            beats.append(
                Beat(
                    index=idx + 1,
                    start_sec=start,
                    end_sec=end,
                    narration=narrations[idx],
                    visual_mode=visual_modes[idx],
                    camera_hint=cameras[idx],
                    on_screen_pill=pills[idx],
                    counter_overlay=counters[idx],
                    sfx_cue="whoosh" if idx == 1 else "chime",
                    scene_description=(
                        f"{brief.style} beat {idx + 1} for '{brief.title}': {narrations[idx]}"
                    ),
                    prop_name=props[idx],
                    puppet_pose=poses[idx],
                    svg_icon=icons[idx],
                )
            )
        return beats

    # Full 45-60s reel (150-230 words across 10 beats, 4.5-6s each)
    num_beats = max(6, min(12, round(total / 5.0)))
    d = round(total / num_beats, 2)
    beats = []
    for idx in range(num_beats):
        start = round(idx * d, 2)
        end = round(total if idx == num_beats - 1 else (idx + 1) * d, 2)
        v_mode = (
            ("cutaway_3d" if idx % 2 == 1 else "orbital_3d")
            if is_3d
            else ("diagram_2d" if idx % 2 == 1 else "puppet_2d")
        )
        beats.append(
            Beat(
                index=idx + 1,
                start_sec=start,
                end_sec=end,
                narration=(
                    f"Step {idx + 1} of {brief.title}: observe how each part connects cleanly "
                    "to build momentum toward the final reveal without wasted motion."
                ),
                visual_mode=v_mode,
                camera_hint="cutaway_reveal" if "cutaway" in v_mode else "orbit_slow",
                on_screen_pill=f"PART {idx + 1:02d}",
                counter_overlay=f"{idx + 1:02d} / {num_beats:02d}",
                sfx_cue="whoosh",
                scene_description=f"Beat {idx + 1} visual for {brief.title}",
                svg_icon="gears" if not is_3d else None,
            )
        )
    return beats


def _build_social_package(brief: StoryBrief, narration: str) -> SocialUploadPackage:
    mode_cfg = load_yaml("story_modes.yaml").get("modes", {}).get(brief.mode, {})
    topic_tag = _slug_tag(brief.topic.split()[0] if brief.topic.split() else "Story")
    mode_tag = "#ScienceFacts" if brief.mode == "real" else "#SciFiShorts"
    style_tag = "#3DAnimation" if "3d" in brief.style else "#2DAnimation"

    ig_hashtags = [topic_tag, mode_tag, style_tag, "#ShortFormVideo"]
    # Deduplicate preserving order and keep 3-5
    seen: set[str] = set()
    ig_hashtags = [t for t in ig_hashtags if not (t in seen or seen.add(t))][:5]
    while len(ig_hashtags) < 3:
        ig_hashtags.append(f"#Reel{len(ig_hashtags) + 1}")

    hook_line = brief.hook[:120].strip()
    ig_caption = (
        f"{hook_line}\n\n"
        f"{brief.premise}\n\n"
        f"Save this reel and share what topic we should break down next.\n\n"
        f"{' '.join(ig_hashtags)}"
    )[:2190]

    tw_hashtags = ig_hashtags[:2]
    tw_base = f"{hook_line} {' '.join(tw_hashtags)}"
    if twitter_weighted_length(tw_base) > 280:
        max_hook = 280 - twitter_weighted_length(" " + " ".join(tw_hashtags)) - 3
        tw_base = f"{hook_line[:max_hook].rstrip()}... {' '.join(tw_hashtags)}"

    tw_reply = (
        f"Full breakdown: {brief.premise[:190]} What should we explore next?"
    )
    if twitter_weighted_length(tw_reply) > 280:
        tw_reply = tw_reply[:275] + "..."

    yt_title = _sanitize_yt(f"{brief.title} | Explained" if brief.mode == "real" else f"{brief.title} | Micro-Story")[:100]
    yt_hashtags = [topic_tag, mode_tag, style_tag, "#Shorts"]
    seen_yt: set[str] = set()
    yt_hashtags = [t for t in yt_hashtags if not (t in seen_yt or seen_yt.add(t))][:5]
    if "#Shorts" not in yt_hashtags:
        yt_hashtags[-1] = "#Shorts"

    credits = (
        "Sources: " + " | ".join(brief.source_notes)
        if brief.source_notes
        else "Original micro-story generated with a locked Story Bible."
    )
    yt_desc = _sanitize_yt(
        f"{brief.hook}\n\n"
        f"{brief.premise}\n\n"
        f"{credits}\n\n"
        f"{' '.join(yt_hashtags)}"
    )

    yt_tags = [
        _sanitize_yt(brief.title)[:40],
        "shorts",
        "vertical video",
        "real facts" if brief.mode == "real" else "original fiction",
        "3d animation" if "3d" in brief.style else "2d animation",
        "explainer",
    ]
    # Ensure comma-joined tags <= 500 chars
    while len(", ".join(yt_tags)) > 500 and len(yt_tags) > 1:
        yt_tags.pop()

    is_synthetic = "Yes" if brief.mode == "fiction" else mode_cfg.get(
        "default_altered_synthetic_content", "No"
    )
    ai_reason = (
        "Uses synthetic AI voiceover (Kokoro-ONNX) and procedural animation."
        if is_synthetic == "Yes"
        else "Educational explainer using synthetic TTS voiceover; no deceptive real-person likeness."
    )

    return SocialUploadPackage(
        instagram=InstagramDetails(
            hook_line=hook_line,
            caption=ig_caption,
            hashtags=ig_hashtags,
            cover_frame_timestamp_sec=round(brief.target_duration_sec * 0.5, 2),
            cover_text=brief.title[:36].upper(),
            topics=(
                ["Science & Tech", "Education", "Animation"]
                if brief.mode == "real"
                else ["Sci-Fi & Fantasy", "Animation", "Storytelling"]
            ),
            location_suggestion=None,
            first_comment_cta="Which detail surprised you most? Drop a topic below!",
            ai_disclosure_note=(
                "Toggle Instagram 'AI info' label if platform policy requires disclosure for synthetic narration/3D renders."
            ),
        ),
        twitter=TwitterDetails(
            post_text=tw_base,
            hashtags=tw_hashtags,
            reply_thread_or_cta=tw_reply,
            video_title=yt_title[:70],
            video_description=brief.premise[:200],
            alt_or_caption_note="Burned-in word-synced captions included inside 9:16 safe zone.",
            reply_setting="Everyone",
        ),
        youtube=YouTubeDetails(
            title=yt_title,
            description=yt_desc,
            tags=yt_tags,
            category=mode_cfg.get(
                "default_youtube_category",
                "Education" if brief.mode == "real" else "Film & Animation",
            ),
            made_for_kids="No",
            altered_synthetic_content=is_synthetic,  # type: ignore[arg-type]
            altered_synthetic_reason=ai_reason,
            thumbnail_frame_timestamp_sec=round(brief.target_duration_sec * 0.5, 2),
            thumbnail_text=brief.title[:32].upper(),
            pinned_comment_cta="Want a deep-dive follow-up? Comment the next concept you want animated!",
            language_and_captions=f"Spoken: {brief.language}; burned-in captions + optional subtitles.srt.",
        ),
    )


def generate_script(
    episode_id: str,
    beats_json_path: str | None = None,
    social_json_path: str | None = None,
) -> EpisodeSpec:
    """Generate scripts/<id>_script.md, scripts/<id>_beats.json, and scripts/<id>_social.json."""
    brief = load_story_brief(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    if beats_json_path:
        raw_beats = json.loads(Path(beats_json_path).read_text(encoding="utf-8"))
        beats = [Beat.model_validate(b) for b in raw_beats]
    else:
        beats = _build_default_beats(brief)

    narration = " ".join(b.narration.strip() for b in beats)

    if social_json_path:
        social = SocialUploadPackage.model_validate_json(
            Path(social_json_path).read_text(encoding="utf-8")
        )
    else:
        social = _build_social_package(brief, narration)

    spec = EpisodeSpec(story=brief, narration_text=narration, beats=beats, social=social)

    # Write script markdown
    script_md = [
        f"# Narration Script: {brief.title}",
        "",
        f"- **Episode ID:** `{episode_id}`",
        f"- **Word Count:** {len(narration.split())}",
        f"- **Beat Count:** {len(beats)}",
        "",
        "## Full Narration",
        narration,
        "",
        "## Beat Breakdown",
    ]
    for b in beats:
        script_md.append(
            f"- **Beat {b.index}** (`{b.start_sec:.2f}s - {b.end_sec:.2f}s`, `{b.visual_mode}`, cam `{b.camera_hint}`): {b.narration}"
        )
    (SCRIPTS_DIR / f"{episode_id}_script.md").write_text(
        "\n".join(script_md) + "\n", encoding="utf-8"
    )

    beats_payload = json.dumps([b.model_dump() for b in beats], indent=2)
    (SCRIPTS_DIR / f"{episode_id}_beats.json").write_text(
        beats_payload, encoding="utf-8"
    )
    (ep_dir / "beats.json").write_text(beats_payload, encoding="utf-8")

    social_payload = social.model_dump_json(indent=2)
    (SCRIPTS_DIR / f"{episode_id}_social.json").write_text(
        social_payload, encoding="utf-8"
    )
    (ep_dir / "social.json").write_text(social_payload, encoding="utf-8")

    return spec


def load_beats(episode_id: str) -> list[Beat]:
    path = SCRIPTS_DIR / f"{episode_id}_beats.json"
    if not path.exists():
        path = ensure_episode_workspace(episode_id) / "beats.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Beat.model_validate(b) for b in raw]


def load_social(episode_id: str) -> SocialUploadPackage:
    path = SCRIPTS_DIR / f"{episode_id}_social.json"
    if not path.exists():
        path = ensure_episode_workspace(episode_id) / "social.json"
    return SocialUploadPackage.model_validate_json(path.read_text(encoding="utf-8"))
