"""Track router deciding between Track A (2D Remotion), Track B (3D Blender), or Hybrid."""

from __future__ import annotations

import json
from typing import Literal

from engine.schema import RoutingDecision
from engine.script_gen import load_beats
from engine.story_gen import load_story_brief
from engine.utils import SCRIPTS_DIR, ensure_episode_workspace, load_yaml


def route_episode(
    episode_id: str,
    requested_track: Literal["auto", "2d", "3d", "hybrid"] = "auto",
) -> RoutingDecision:
    """Evaluate beats & story spatial cues, assign per-beat render tracks, and save routing.json."""
    brief = load_story_brief(episode_id)
    beats = load_beats(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    routing_cfg = load_yaml("story_modes.yaml").get("routing", {})

    spatial_modes = set(routing_cfg.get("spatial_3d_modes", []))
    symbolic_modes = set(routing_cfg.get("symbolic_2d_modes", []))
    threshold_3d = float(routing_cfg.get("threshold_3d_ratio", 0.60))
    threshold_2d = float(routing_cfg.get("threshold_2d_ratio", 0.75))

    total = max(len(beats), 1)
    spatial_count = sum(
        1
        for b in beats
        if b.visual_mode in spatial_modes or b.visual_mode.endswith("_3d")
    )
    symbolic_count = sum(
        1
        for b in beats
        if b.visual_mode in symbolic_modes or b.visual_mode.endswith("_2d")
    )
    spatial_ratio = round(spatial_count / total, 3)
    symbolic_ratio = round(symbolic_count / total, 3)

    if requested_track == "2d":
        selected: Literal["track_a_2d", "track_b_3d", "hybrid"] = "track_a_2d"
        reason = "Explicitly routed via --track 2d to Track A (Remotion 2D)."
    elif requested_track == "3d":
        selected = "track_b_3d"
        reason = "Explicitly routed via --track 3d to Track B (Blender 5.3 EEVEE + Remotion overlay)."
    elif requested_track == "hybrid":
        selected = "hybrid"
        reason = "Explicitly routed via --track hybrid combining Track A 2D and Track B 3D beats."
    else:
        # auto mode
        cue_boost = 0.1 if any("3d" in c or "cutaway" in c or "orbital" in c for c in brief.spatial_cues) else 0.0
        effective_3d = min(1.0, spatial_ratio + cue_boost)
        if effective_3d >= threshold_3d:
            selected = "track_b_3d"
            reason = (
                f"Auto-routed to Track B (3D): spatial beat ratio {spatial_ratio:.0%} "
                f"(+ cues -> {effective_3d:.0%}) >= {threshold_3d:.0%} threshold."
            )
        elif symbolic_ratio >= threshold_2d:
            selected = "track_a_2d"
            reason = (
                f"Auto-routed to Track A (2D): symbolic beat ratio {symbolic_ratio:.0%} "
                f">= {threshold_2d:.0%} threshold."
            )
        else:
            selected = "hybrid"
            reason = (
                f"Auto-routed to Hybrid: mixed visual modes "
                f"(3D={spatial_ratio:.0%}, 2D={symbolic_ratio:.0%})."
            )

    composition_id: Literal["TrackA-2D", "TrackB-PostOverlay"] = (
        "TrackA-2D" if selected == "track_a_2d" else "TrackB-PostOverlay"
    )

    for b in beats:
        if selected == "track_a_2d":
            b.render_track = "track_a_2d"
            b.video_file = None
        elif selected == "track_b_3d":
            b.render_track = "track_b_3d"
            b.video_file = f"beats/beat_{b.index:02d}.mp4"
        else:
            is_beat_3d = b.visual_mode in spatial_modes or b.visual_mode.endswith("_3d")
            b.render_track = "track_b_3d" if is_beat_3d else "track_a_2d"
            b.video_file = f"beats/beat_{b.index:02d}.mp4" if is_beat_3d else None

    beats_payload = json.dumps([b.model_dump() for b in beats], indent=2)
    (SCRIPTS_DIR / f"{episode_id}_beats.json").write_text(beats_payload, encoding="utf-8")
    (ep_dir / "beats.json").write_text(beats_payload, encoding="utf-8")

    decision = RoutingDecision(
        episode_id=episode_id,
        requested_track=requested_track,
        selected_track=selected,
        spatial_3d_ratio=spatial_ratio,
        symbolic_2d_ratio=symbolic_ratio,
        routing_reason=reason,
        composition_id=composition_id,
    )
    (ep_dir / "routing.json").write_text(decision.model_dump_json(indent=2), encoding="utf-8")
    return decision


def load_routing(episode_id: str) -> RoutingDecision:
    path = ensure_episode_workspace(episode_id) / "routing.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path}. Run `python -m engine.cli route --id {episode_id}` first."
        )
    return RoutingDecision.model_validate_json(path.read_text(encoding="utf-8"))
