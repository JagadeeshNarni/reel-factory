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


class DialogueLintError(ValueError):
    """Raised when narration fails Casual Storyteller dialogue or hook/outro lint checks."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = issues
        super().__init__(
            "Dialogue linter failed with "
            f"{len(issues)} issue(s):\n" + "\n".join(f"  - {m}" for m in issues)
        )


def resolve_ending_mode(brief: StoryBrief) -> str:
    if brief.ending_mode != "auto":
        return brief.ending_mode
    if brief.part_number and brief.total_parts and brief.part_number < brief.total_parts:
        return "next_part"
    return "youtube_cta" if brief.format == "youtube" else "follow"


def analyze_dialogue_quality(beats: list[Beat], brief: StoryBrief) -> dict[str, object]:
    """Return quantitative readability & spoken-storytelling metrics plus lint issues."""
    cfg = load_yaml("dialogue_style.yaml")
    lang = brief.language.split("-")[0].lower()
    banned_phrases = cfg.get("banned_textbook_phrases", {}).get(lang, [])
    replacements = cfg.get("preferred_casual_replacements", {}).get(lang, {})
    banned_artifacts = cfg.get("banned_caption_artifacts", ["—", "--"])
    banned_written = cfg.get("banned_written_punctuation", [";", "(", ")"])
    banned_openers = cfg.get("opening_banned_prefixes", {}).get(lang, [])
    max_avg_words = float(cfg.get("max_avg_sentence_words", 10.5))
    max_single_words = int(cfg.get("max_single_sentence_words", 16))
    max_commas = int(cfg.get("max_commas_per_sentence", 2))
    max_hook_words = int(cfg.get("max_hook_words", 18))
    min_energy_punct = int(cfg.get("min_energy_punctuation_count", 2))
    max_beat_words = int(
        cfg.get("max_words_per_beat_youtube", 45)
        if brief.format == "youtube"
        else cfg.get("max_words_per_beat", 26)
    )

    issues: list[str] = []
    all_sentences: list[str] = []
    beat_word_counts: dict[int, int] = {}
    energy_punct_count = 0
    prev_opener = ""

    for beat in beats:
        text = beat.narration.strip()
        lower = text.lower()
        words = text.split()
        beat_word_counts[beat.index] = len(words)

        if len(words) > max_beat_words:
            issues.append(
                f"Beat {beat.index}: has {len(words)} words (max {max_beat_words} for {brief.format}). "
                "Trim or split into punchier spoken lines."
            )

        for art in banned_artifacts:
            if art in text:
                issues.append(
                    f"Beat {beat.index}: contains banned caption artifact {art!r}. Replace with natural pause or period."
                )

        for wp in banned_written:
            if wp in text:
                issues.append(
                    f"Beat {beat.index}: contains written-only punctuation {wp!r}. Rewrite as spoken sentences."
                )

        for phrase in banned_phrases:
            if phrase.lower() in lower:
                hint = replacements.get(phrase) or replacements.get(phrase.lower())
                suffix = f" Try: {hint}." if hint else f" Rewrite in casual spoken {lang}."
                issues.append(
                    f"Beat {beat.index}: formal/textbook phrase {phrase!r} detected.{suffix}"
                )

        # Count expressive vocal punctuation (?, !, ...)
        energy_punct_count += len(re.findall(r"\?!|[?!]|\.{3}|…", text))

        # Split sentences on . ! ? … ।
        sents = [s.strip() for s in re.split(r"[.!?…।]+", text) if s.strip()]
        for sent in sents:
            sw = len(sent.split())
            if sw > max_single_words:
                issues.append(
                    f"Beat {beat.index}: sentence has {sw} words (max {max_single_words}). "
                    "Split into two short spoken punches."
                )
            comma_count = sent.count(",")
            if comma_count > max_commas:
                issues.append(
                    f"Beat {beat.index}: sentence has {comma_count} commas (max {max_commas}). "
                    "Break comma-chained clauses into separate short sentences."
                )
        all_sentences.extend(sents)

        # Flag repetitive 2-word openers across consecutive beats
        opener = " ".join(words[:2]).lower().strip(".,!?…\"'") if len(words) >= 2 else ""
        if opener and opener == prev_opener:
            issues.append(
                f"Beat {beat.index}: repeats the exact opening words {opener!r} from the previous beat. Vary the phrasing."
            )
        prev_opener = opener

    avg_words = (
        sum(len(s.split()) for s in all_sentences) / len(all_sentences)
        if all_sentences
        else 0.0
    )
    max_sent_len = max((len(s.split()) for s in all_sentences), default=0)

    if all_sentences and avg_words > max_avg_words:
        issues.append(
            f"Average sentence length is {avg_words:.1f} words (max {max_avg_words:.1f}). Break into shorter punchy sentences."
        )

    if len(beats) >= 3 and energy_punct_count < min_energy_punct:
        issues.append(
            f"Story feels flat ({energy_punct_count} expressive pause/question/exclamation marks; min {min_energy_punct}). "
            "Use natural '?', '!', or '...' to create spoken rhythm."
        )

    # Cold-open Beat 1 check
    if beats:
        b1 = beats[0]
        b1_lower = b1.narration.strip().lower()
        for opener in banned_openers:
            if b1_lower.startswith(opener.lower()):
                issues.append(
                    f"Beat 1 (hook): starts with banned textbook opener {opener!r}. Use a cold-open curiosity hook instead."
                )
        topic_clean = brief.topic.strip().lower()
        if len(topic_clean) >= 6 and b1_lower.startswith(topic_clean):
            issues.append(
                "Beat 1 (hook): opens directly with the bare topic name. Hold the reveal for Beat 2 (reveal_bridge)."
            )
        if len(b1.narration.split()) > max_hook_words:
            issues.append(
                f"Beat 1 (hook): has {len(b1.narration.split())} words (max {max_hook_words}). Keep the opening hook snappy."
            )

    # Outro CTA check on final beat
    if beats:
        ending = resolve_ending_mode(brief)
        last_lower = beats[-1].narration.strip().lower()
        req_map = cfg.get("outro_required_keywords", {}).get(ending, {})
        keywords = req_map.get(lang) or req_map.get("en", [])
        if ending == "youtube_cta":
            hits = sum(1 for kw in keywords if kw.lower() in last_lower)
            if hits < 2:
                issues.append(
                    f"Beat {beats[-1].index} (outro_cta): YouTube format requires Like, Share, Comment, and Subscribe CTA."
                )
        elif keywords and not any(kw.lower() in last_lower for kw in keywords):
            issues.append(
                f"Beat {beats[-1].index} (outro_cta): missing required '{ending}' CTA keyword ({keywords})."
            )

    # Story completeness & narrative depth checks (prevents rushed/skipped details)
    total_words = sum(beat_word_counts.values())
    if brief.target_duration_sec >= 35.0 and len(beats) < 6:
        issues.append(
            f"Narrative depth too thin: only {len(beats)} beat(s) for a {brief.target_duration_sec:.0f}s story "
            "(min 6 beats: hook, reveal_bridge, 3+ body details, outro_cta)."
        )
    if len(beats) >= 5:
        roles = [b.role for b in beats]
        if "reveal_bridge" not in roles:
            issues.append("Story arc missing 'reveal_bridge' beat after the hook.")
        if roles.count("body") < 2:
            issues.append(
                f"Story arc has only {roles.count('body')} 'body' escalation beat(s) (min 2 so key details aren't skipped)."
            )

    covered_key_beats: list[int] = []
    missing_key_beats: list[str] = []
    if brief.key_story_beats:
        explicit_covered = {
            b.covers_key_beat for b in beats if b.covers_key_beat is not None
        }
        all_narration_l = " ".join(b.narration.lower() for b in beats)
        for idx, point in enumerate(brief.key_story_beats, 1):
            tokens = [
                w for w in re.findall(r"[^\s.,!?…;:()]+", point.lower()) if len(w) >= 4
            ]
            keyword_hit = bool(tokens) and any(t in all_narration_l for t in tokens)
            if idx in explicit_covered or keyword_hit:
                covered_key_beats.append(idx)
            else:
                missing_key_beats.append(f"{idx}. {point}")
                issues.append(
                    f"Missing required story detail #{idx}: {point!r}. "
                    f"Cover it in narration (and optionally set covers_key_beat={idx})."
                )

    return {
        "passed": len(issues) == 0,
        "issue_count": len(issues),
        "avg_sentence_words": round(avg_words, 2),
        "max_sentence_words": max_sent_len,
        "total_words": total_words,
        "beat_count": len(beats),
        "beat_word_counts": beat_word_counts,
        "energy_punctuation_count": energy_punct_count,
        "covered_key_beats": covered_key_beats,
        "missing_key_beats": missing_key_beats,
        "issues": issues,
    }


def lint_dialogue(beats: list[Beat], brief: StoryBrief) -> list[str]:
    """Validate casual spoken dialogue, cold-open hook, no em-dashes, and format/series outro CTA."""
    return analyze_dialogue_quality(beats, brief)["issues"]  # type: ignore[return-value]


def _build_default_beats(brief: StoryBrief) -> list[Beat]:
    is_3d = "3d" in brief.style.lower()
    total = brief.target_duration_sec
    ending = resolve_ending_mode(brief)

    if ending == "youtube_cta":
        outro_line = (
            "If you enjoyed this story, hit Like, Share it with a friend, drop your question in the Comments, and Subscribe for more!"
        )
        outro_pill = "LIKE · SHARE · SUBSCRIBE"
    elif ending == "next_part":
        next_num = (brief.part_number or 1) + 1
        outro_line = (
            f"And the wildest twist happens next. Follow right now so you do not miss Part {next_num}!"
        )
        outro_pill = f"FOLLOW FOR PART {next_num:02d}"
    else:
        outro_line = (
            "Once you notice this trick, you cannot unsee it. Follow for more stories like this!"
        )
        outro_pill = "FOLLOW FOR MORE"

    if total <= 25.0:
        d = round(total / 3.0, 2)
        if brief.mode == "real":
            narrations = [
                "Wait until you see the hidden trick holding all this weight up!",
                f"We are looking at {brief.topic}. Every single layer shares the load in balance.",
                outro_line,
            ]
            pills = ["WAIT FOR THIS", "HOW IT WORKS", outro_pill]
            counters = ["01 / 03", "REAL MECHANIC", brief.series_badge or "FOLLOW"]
        else:
            narrations = [
                "Nobody heard the vault door unlock. Then a bright blue hum shook the floor!",
                f"Inside the chamber sits {brief.topic}. Outer plates slide open to reveal spinning starlight.",
                outro_line,
            ]
            pills = ["ACT I", "THE CUTAWAY", outro_pill]
            counters = ["CORE: 01", "SYNC: 98%", brief.series_badge or "BEACON LIVE"]

        roles = ["hook", "reveal_bridge", "outro_cta"]
        if is_3d:
            visual_modes = ["orbital_3d", "cutaway_3d", "architecture_3d"]
            cameras = ["orbit_slow", "cutaway_reveal", "push_in"]
            props = ["hero_core", "cutaway_shell", "beacon_ring"]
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
                    role=roles[idx],  # type: ignore[arg-type]
                    start_sec=start,
                    end_sec=end,
                    narration=narrations[idx],
                    visual_mode=visual_modes[idx],
                    camera_hint=cameras[idx],
                    on_screen_pill=pills[idx],
                    counter_overlay=counters[idx],
                    sfx_cue="whoosh" if idx == 1 else "chime",
                    scene_description=f"{brief.style} beat {idx + 1}: {narrations[idx]}",
                    prop_name=props[idx],
                    ref_query=brief.topic if is_3d and idx == 0 else None,
                    puppet_pose=poses[idx],
                    svg_icon=icons[idx],
                )
            )
        return beats

    # Longer Short (55-85s) or YouTube (2-6 min)
    num_beats = max(6, min(12, round(total / 7.5)))
    d = round(total / num_beats, 2)
    beats = []
    cam_cycle = ["orbit_slow", "cutaway_reveal", "push_in", "pan_left"]
    for idx in range(num_beats):
        start = round(idx * d, 2)
        end = round(total if idx == num_beats - 1 else (idx + 1) * d, 2)
        if idx == 0:
            role = "hook"
            line = "Hold on. You have probably walked past this mystery without noticing a single clue!"
            pill = "THE MYSTERY"
        elif idx == 1:
            role = "reveal_bridge"
            line = f"This is the real story behind {brief.topic}. Let us break down how it actually happened."
            pill = "THE REVEAL"
        elif idx == num_beats - 1:
            role = "outro_cta"
            line = outro_line
            pill = outro_pill
        else:
            role = "body"
            line = f"Watch what happens in step {idx}. Each piece locks together and changes the whole picture."
            pill = f"STEP {idx:02d}"

        v_mode = (
            ("cutaway_3d" if idx % 2 == 1 else "orbital_3d")
            if is_3d
            else ("diagram_2d" if idx % 2 == 1 else "puppet_2d")
        )
        beats.append(
            Beat(
                index=idx + 1,
                role=role,  # type: ignore[arg-type]
                start_sec=start,
                end_sec=end,
                narration=line,
                visual_mode=v_mode,
                camera_hint=cam_cycle[idx % len(cam_cycle)],
                on_screen_pill=pill,
                counter_overlay=f"{idx + 1:02d} / {num_beats:02d}",
                sfx_cue="whoosh",
                scene_description=f"Beat {idx + 1} visual for {brief.title}",
                prop_name=f"prop_{idx + 1:02d}" if is_3d else None,
                ref_query=brief.topic if is_3d and idx == 0 else None,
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
    skip_lint: bool = False,
) -> EpisodeSpec:
    """Validate authored beats and produce script artifacts; the English template is only a placeholder."""
    brief = load_story_brief(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    if beats_json_path:
        raw_beats = json.loads(Path(beats_json_path).read_text(encoding="utf-8"))
        beats = [Beat.model_validate(b) for b in raw_beats]
    else:
        if brief.language.split("-")[0].lower() != "en":
            raise ValueError(
                f"The built-in narration template is English, not {brief.language!r}. "
                "Provide authored, sourced narration with --beats-json."
            )
        beats = _build_default_beats(brief)

    if not skip_lint:
        issues = lint_dialogue(beats, brief)
        if issues:
            raise DialogueLintError(issues)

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
