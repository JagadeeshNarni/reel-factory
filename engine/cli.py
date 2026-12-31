"""Unified CLI for reel-factory pipeline."""

from __future__ import annotations

import argparse
import sys

from engine.align import align_episode
from engine.packager import package_episode, render_final_video
from engine.qa_inspector import run_qa_inspection
from engine.router import route_episode
from engine.script_gen import generate_script
from engine.stager import stage_episode
from engine.story_gen import generate_story
from engine.tts_engine import generate_audio


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m engine.cli",
        description="reel-factory: dual-track automated short-form video factory",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_story = sub.add_parser("story", help="Generate StoryBrief and scripts/<id>_story.md")
    p_story.add_argument("--id", required=True)
    p_story.add_argument("--topic", required=True)
    p_story.add_argument("--mode", choices=["auto", "real", "fiction"], default="auto")
    p_story.add_argument(
        "--style",
        choices=["felt_2d", "motion_2d", "explainer_3d", "mythology_3d"],
        default="felt_2d",
    )
    p_story.add_argument("--lang", default="en")
    p_story.add_argument("--duration", type=float, default=15.0)
    p_story.add_argument("--brief-json", default=None)

    p_script = sub.add_parser("script", help="Generate script, beats, and validated social JSON")
    p_script.add_argument("--id", required=True)
    p_script.add_argument("--beats-json", default=None)
    p_script.add_argument("--social-json", default=None)

    p_route = sub.add_parser("route", help="Route episode to Track A (2D), Track B (3D), or Hybrid")
    p_route.add_argument("--id", required=True)
    p_route.add_argument("--track", choices=["auto", "2d", "3d", "hybrid"], default="auto")

    p_audio = sub.add_parser("audio", help="Synthesize narration and mix master_audio.wav (-14 LUFS)")
    p_audio.add_argument("--id", required=True)
    p_audio.add_argument("--backend", default=None)
    p_audio.add_argument("--voice", default=None)

    p_align = sub.add_parser("align", help="Run WhisperX alignment -> captions.json + subtitles.srt")
    p_align.add_argument("--id", required=True)
    p_align.add_argument("--proportional", action="store_true")

    p_stage = sub.add_parser("stage", help="Build manifest, render 3D beats if needed, and sync active_episode/")
    p_stage.add_argument("--id", required=True)
    p_stage.add_argument("--skip-3d", action="store_true")
    p_stage.add_argument("--still-only", action="store_true")

    p_qa = sub.add_parser("qa", help="Render midpoint stills and stitch qa_contact_sheet.png")
    p_qa.add_argument("--id", required=True)
    p_qa.add_argument("--beat", type=int, default=None)

    p_render = sub.add_parser("render", help="Render final H.264 MP4 via Remotion")
    p_render.add_argument("--id", required=True)

    p_pkg = sub.add_parser("package", help="Export output/<id>.mp4 + .md + .txt")
    p_pkg.add_argument("--id", required=True)
    p_pkg.add_argument("--no-txt", action="store_true")

    p_rebuild = sub.add_parser("rebuild", help="Rebuild a single beat and re-run QA contact sheet")
    p_rebuild.add_argument("--id", required=True)
    p_rebuild.add_argument("--beat", type=int, required=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "story":
        brief = generate_story(
            episode_id=args.id,
            topic=args.topic,
            mode=args.mode,
            style=args.style,
            language=args.lang,
            target_duration_sec=args.duration,
            brief_json_path=args.brief_json,
        )
        print(f"[story] Created scripts/{args.id}_story.md (mode={brief.mode}, style={brief.style})")

    elif args.command == "script":
        spec = generate_script(
            episode_id=args.id,
            beats_json_path=args.beats_json,
            social_json_path=args.social_json,
        )
        print(f"[script] Generated {len(spec.beats)} beats and validated social package for {args.id}")

    elif args.command == "route":
        dec = route_episode(episode_id=args.id, requested_track=args.track)
        print(f"[route] {dec.selected_track} ({dec.composition_id}) — {dec.routing_reason}")

    elif args.command == "audio":
        meta = generate_audio(
            episode_id=args.id,
            backend_override=args.backend,
            voice_override=args.voice,
        )
        print(
            f"[audio] Master audio ready ({meta['duration_seconds']}s via {meta['tts_backend']}/{meta['voice']})"
        )

    elif args.command == "align":
        tokens = align_episode(episode_id=args.id, force_proportional=args.proportional)
        print(f"[align] Ready: {len(tokens)} tokens")

    elif args.command == "stage":
        manifest = stage_episode(
            episode_id=args.id,
            render_3d=not args.skip_3d,
            still_only=args.still_only,
        )
        print(f"[stage] Synced {manifest.episode_id} ({manifest.duration_frames} frames) to active_episode/")

    elif args.command == "qa":
        sheet = run_qa_inspection(episode_id=args.id, beat_index=args.beat)
        print(f"[qa] Contact sheet ready: {sheet}")

    elif args.command == "render":
        mp4 = render_final_video(episode_id=args.id)
        print(f"[render] Complete: {mp4}")

    elif args.command == "package":
        package_episode(episode_id=args.id, write_txt=not args.no_txt)

    elif args.command == "rebuild":
        stage_episode(episode_id=args.id, render_3d=True, still_only=False, beat_index=args.beat)
        sheet = run_qa_inspection(episode_id=args.id, beat_index=args.beat)
        print(f"[rebuild] Rebuilt beat {args.beat} and updated {sheet}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
