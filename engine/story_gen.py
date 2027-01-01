"""Story brief generator supporting --mode auto|real|fiction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from engine.schema import StoryBible, StoryBrief
from engine.utils import SCRIPTS_DIR, ensure_episode_workspace, load_yaml


def classify_story_mode(topic: str, requested_mode: str) -> Literal["real", "fiction"]:
    if requested_mode in ("real", "fiction"):
        return requested_mode  # type: ignore[return-value]

    cfg = load_yaml("story_modes.yaml").get("modes", {}).get("auto", {})
    lower = topic.lower()
    real_hits = sum(1 for kw in cfg.get("real_keywords", []) if kw in lower)
    fiction_hits = sum(1 for kw in cfg.get("fiction_keywords", []) if kw in lower)
    if fiction_hits > real_hits:
        return "fiction"
    return "real"


def _default_spatial_cues(style: str, mode: str) -> list[str]:
    if "3d" in style.lower():
        return ["cutaway_depth", "orbital_camera", "volumetric_lighting"]
    if mode == "fiction":
        return ["character_silhouette", "layered_parallax"]
    return ["diagram_flow", "symbolic_cards"]


def validate_story_brief(brief: StoryBrief) -> list[str]:
    """Validate story brief hook strength, grounding, and arc structure (100% topic-agnostic)."""
    issues: list[str] = []
    cfg = load_yaml("dialogue_style.yaml")
    lang = brief.language.split("-")[0].lower()
    banned_openers = cfg.get("opening_banned_prefixes", {}).get(lang, [])
    max_hook_words = int(cfg.get("max_hook_words", 18))

    hook = brief.hook.strip()
    hook_l = hook.lower()
    if not hook:
        issues.append("Hook is empty. Open with a curiosity gap, question, or surprising visual claim.")
    else:
        for opener in banned_openers:
            if hook_l.startswith(opener.lower()):
                issues.append(
                    f"Hook starts with formal opener {opener!r}. Use a cold-open curiosity hook instead."
                )
        topic_l = brief.topic.strip().lower()
        if len(topic_l) >= 6 and hook_l.startswith(topic_l):
            issues.append("Hook starts with the bare topic name. Delay the reveal until Beat 2.")
        if len(hook.split()) > max_hook_words:
            issues.append(
                f"Hook has {len(hook.split())} words (max {max_hook_words}). Keep it tight and punchy."
            )

    if brief.mode == "real" and not brief.source_notes:
        issues.append("Real mode requires at least one source_note for factual/canonical grounding.")
    if brief.mode == "fiction":
        if not brief.story_bible:
            issues.append("Fiction mode requires a StoryBible (protagonist, setting, 3-act arc, payoff).")
        elif len(brief.story_bible.three_act_arc) < 3:
            issues.append("StoryBible.three_act_arc must contain all 3 acts (Hook, Turn, Payoff).")
    if brief.target_duration_sec >= 35.0 and not brief.key_story_beats:
        issues.append(
            "Story is >= 35s with empty key_story_beats. List must-cover details "
            "(who, why, inciting event, turning point, twist/payoff) so the script never skips them."
        )
    return issues


def generate_story(
    episode_id: str,
    topic: str,
    mode: str = "auto",
    style: str = "dynamic",
    language: str = "en",
    target_duration_sec: float = 15.0,
    video_format: str = "short",
    ending_mode: str = "auto",
    series_id: str | None = None,
    part_number: int | None = None,
    total_parts: int | None = None,
    series_badge: str | None = None,
    brief_json_path: str | None = None,
) -> StoryBrief:
    """Create and validate a StoryBrief, writing scripts/<id>_story.md."""
    ep_dir = ensure_episode_workspace(episode_id)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    if brief_json_path:
        raw = json.loads(Path(brief_json_path).read_text(encoding="utf-8"))
        raw.setdefault("episode_id", episode_id)
        raw.setdefault("format", video_format)
        raw.setdefault("ending_mode", ending_mode)
        if series_id:
            raw.setdefault("series_id", series_id)
        if part_number is not None:
            raw.setdefault("part_number", part_number)
        if total_parts is not None:
            raw.setdefault("total_parts", total_parts)
        if series_badge:
            raw.setdefault("series_badge", series_badge)
        brief = StoryBrief.model_validate(raw)
    else:
        resolved_mode = classify_story_mode(topic, mode)
        clean_topic = topic.strip().rstrip(".")
        title = clean_topic[:72]
        if series_badge is None and part_number and total_parts and total_parts > 1:
            series_badge = f"PART {part_number:02d} / {total_parts:02d}"

        if resolved_mode == "real":
            brief = StoryBrief(
                episode_id=episode_id,
                topic=clean_topic,
                mode="real",
                style=style,  # type: ignore[arg-type]
                language=language,
                format=video_format,  # type: ignore[arg-type]
                ending_mode=ending_mode,  # type: ignore[arg-type]
                series_id=series_id,
                part_number=part_number,
                total_parts=total_parts,
                series_badge=series_badge,
                title=title,
                hook="Wait until you see the hidden trick holding this whole thing together!",
                premise=(
                    f"A sharp, casual, factually grounded breakdown of {clean_topic}, "
                    "focusing on observable mechanics without fabricated dates or quotes."
                ),
                target_duration_sec=target_duration_sec,
                source_notes=[
                    f"General scientific/historical consensus on: {clean_topic}.",
                    "Strict real-mode rule: zero fabricated dates, statistics, or direct quotes.",
                ],
                story_bible=None,
                spatial_cues=_default_spatial_cues(style, "real"),
            )
        else:
            brief = StoryBrief(
                episode_id=episode_id,
                topic=clean_topic,
                mode="fiction",
                style=style,  # type: ignore[arg-type]
                language=language,
                format=video_format,  # type: ignore[arg-type]
                ending_mode=ending_mode,  # type: ignore[arg-type]
                series_id=series_id,
                part_number=part_number,
                total_parts=total_parts,
                series_badge=series_badge,
                title=title,
                hook="Nobody heard the vault door unlock, until a blue hum shook the floor!",
                premise=(
                    f"An original micro-story exploring {clean_topic} through a focused 3-act visual reveal."
                ),
                target_duration_sec=target_duration_sec,
                source_notes=[],
                story_bible=StoryBible(
                    protagonist="Arin, a lone orbital archivist",
                    setting="A dimly lit brass-and-glass observatory floating above a dark sea",
                    visual_motif="Glowing cyan core ring rotating inside a sectioned metallic shell",
                    three_act_arc=[
                        "Act 1 (Hook): The dormant chamber hums to life as a sealed core begins to glow.",
                        "Act 2 (Turn): A cutaway reveals counter-rotating rings storing compressed starlight.",
                        "Act 3 (Payoff): The core aligns and projects a map toward an uncharted world.",
                    ],
                    payoff_or_twist="The machine is not a power plant; it is a beacon answering a signal from home.",
                    locked_character_appearance="Deep navy coat with copper trim, compact lantern visor, steady silhouette",
                ),
                spatial_cues=_default_spatial_cues(style, "fiction"),
            )

    warnings = validate_story_brief(brief)
    if warnings:
        print(
            "[story] Quality notice:\n"
            + "\n".join(f"  - {w}" for w in warnings)
        )

    story_md_path = SCRIPTS_DIR / f"{episode_id}_story.md"
    story_md_path.write_text(_render_story_markdown(brief), encoding="utf-8")

    brief_out = ep_dir / "story_brief.json"
    brief_out.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    return brief


def _render_story_markdown(brief: StoryBrief) -> str:
    lines = [
        f"# Story Brief: {brief.title}",
        "",
        f"- **Episode ID:** `{brief.episode_id}`",
        f"- **Mode:** `{brief.mode}`",
        f"- **Style:** `{brief.style}`",
        f"- **Language:** `{brief.language}`",
        f"- **Target Duration:** `{brief.target_duration_sec:.1f}s`",
        "",
        "## Hook",
        brief.hook,
        "",
        "## Premise",
        brief.premise,
        "",
    ]
    if brief.mode == "real":
        lines.append("## Source & Tradition Notes")
        for note in brief.source_notes:
            lines.append(f"- {note}")
        lines.append("")
    elif brief.story_bible:
        sb = brief.story_bible
        lines.extend(
            [
                "## Story Bible",
                f"- **Protagonist:** {sb.protagonist}",
                f"- **Setting:** {sb.setting}",
                f"- **Visual Motif:** {sb.visual_motif}",
                f"- **Locked Character Appearance:** {sb.locked_character_appearance}",
                "- **3-Act Micro-Arc:**",
                *(f"  {i}. {act}" for i, act in enumerate(sb.three_act_arc, 1)),
                f"- **Payoff / Twist:** {sb.payoff_or_twist}",
                "",
            ]
        )

    if brief.key_story_beats:
        lines.append("## Must-Cover Story Checklist")
        for idx, pt in enumerate(brief.key_story_beats, 1):
            lines.append(f"{idx}. [ ] {pt}")
        lines.append("")

    lines.extend(
        [
            "## Spoken Storytelling Blueprint",
            "- **Voice Persona:** Casual friend telling an exciting story face-to-face (zero textbook/newsreader tone).",
            "- **Beat Flow:** Cold-open Hook (curiosity gap) -> Reveal Bridge (name the subject) -> Escalation/Turn -> Payoff/Twist -> Format-appropriate CTA.",
            "- **Rhythm:** Short 4-10 word spoken sentences; vary with `?`, `!`, and `...` pauses (no walls of periods or comma chains).",
            "- **Avoid:** Formal literary connectors, written-only punctuation (`;`, parentheses), or em-dashes (`—`).",
            "",
            "## Spatial Cues",
            ", ".join(brief.spatial_cues) if brief.spatial_cues else "none",
            "",
        ]
    )
    return "\n".join(lines)


def load_story_brief(episode_id: str) -> StoryBrief:
    path = ensure_episode_workspace(episode_id) / "story_brief.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run `python -m engine.cli story --id {episode_id} ...` first."
        )
    return StoryBrief.model_validate_json(path.read_text(encoding="utf-8"))
