"""Unified CLI for reel-factory v2.0 pipeline (dual-format, reference-first 3D, dialogue lint, series gate)."""

from __future__ import annotations

import argparse
import sys

from pathlib import Path

from engine.align import align_episode
from engine.art_director import generate_art_direction
from engine.asset_indexer import index_assets, ingest_assets
from engine.asset_qa import run_asset_qa
from engine.cast_resolver import get_common_assets_inventory, resolve_episode_cast
from engine.map_builder import build_route_map, fetch_osm_layout
from engine.mesh_gen import generate_hero_meshes
from engine.packager import package_episode, render_final_video
from engine.polyhaven_fetcher import fetch_cc0_model, fetch_hdri, fetch_pbr_texture
from engine.qa_inspector import run_qa_inspection
from engine.ref_fetcher import fetch_references
from engine.router import route_episode
from engine.script_gen import DialogueLintError, generate_script, lint_dialogue, load_beats
from engine.series_planner import (
    approve_series,
    continue_series,
    load_series,
    plan_series,
    rework_series_part1,
    run_series_part1,
)
from engine.stager import stage_episode
from engine.story_gen import generate_story, load_story_brief
from engine.tts_engine import generate_audio
from engine.voice_audition import audition_voices, lock_voice


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m engine.cli",
        description="reel-factory v2.0: dual-track, dual-format automated video factory",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_story = sub.add_parser("story", help="Generate StoryBrief and scripts/<id>_story.md")
    p_story.add_argument("--id", required=True)
    p_story.add_argument("--topic", required=True)
    p_story.add_argument("--mode", choices=["auto", "real", "fiction"], default="auto")
    p_story.add_argument(
        "--style",
        "--style-hint",
        dest="style",
        default="dynamic",
        help="Freeform topic-appropriate style hint (zero fixed presets)",
    )
    p_story.add_argument("--lang", default="en")
    p_story.add_argument("--format", choices=["short", "youtube"], default="short")
    p_story.add_argument(
        "--ending",
        choices=["auto", "follow", "next_part", "youtube_cta"],
        default="auto",
    )
    p_story.add_argument("--duration", type=float, default=15.0)
    p_story.add_argument("--series-id", default=None)
    p_story.add_argument("--part-number", type=int, default=None)
    p_story.add_argument("--total-parts", type=int, default=None)
    p_story.add_argument("--series-badge", default=None)
    p_story.add_argument("--brief-json", default=None)

    p_script = sub.add_parser("script", help="Generate script, beats, and validated social JSON (with dialogue lint)")
    p_script.add_argument("--id", required=True)
    p_script.add_argument("--beats-json", default=None)
    p_script.add_argument("--social-json", default=None)
    p_script.add_argument("--skip-lint", action="store_true")

    p_lint = sub.add_parser("lint", help="Run Casual Storyteller dialogue linter on an existing episode")
    p_lint.add_argument("--id", required=True)

    p_route = sub.add_parser("route", help="Route episode to Track A (2D), Track B (3D), or Hybrid")
    p_route.add_argument("--id", required=True)
    p_route.add_argument("--track", choices=["auto", "2d", "3d", "hybrid"], default="auto")

    p_refs = sub.add_parser("refs", help="Fetch real-world Wikimedia Commons reference photos")
    p_refs.add_argument("--id", required=True)
    p_refs.add_argument("--query", action="append", default=None, help="Explicit search query (repeatable)")
    p_refs.add_argument("--max-per-subject", type=int, default=2)
    p_refs.add_argument("--series-id", default=None)

    p_mesh = sub.add_parser("mesh", help="Generate or resolve textured .glb hero meshes from reference photos")
    p_mesh.add_argument("--id", required=True)
    p_mesh.add_argument("--backend", default=None)
    p_mesh.add_argument("--series-id", default=None)
    p_mesh.add_argument("--strict", action="store_true")
    p_mesh.add_argument("--allow-proxy-landmarks", action="store_true", help="Allow a proxy when the optional local_or_kaggle_api backend has no endpoint (local_drop already permits proxies)")

    p_aqa = sub.add_parser("asset-qa", help="Render 4-angle Blender turntable side-by-side with real reference photo")
    p_aqa.add_argument("--id", required=True)
    p_aqa.add_argument("--prop", default=None)

    p_audio = sub.add_parser("audio", help="Synthesize narration and mix master_audio.wav (-14 LUFS)")
    p_audio.add_argument("--id", required=True)
    p_audio.add_argument("--backend", default=None, help="Explicitly select a TTS provider (a different provider requires --voice)")
    p_audio.add_argument("--voice", default=None, help="Voice ID for the selected provider")

    p_align = sub.add_parser("align", help="Run WhisperX alignment -> captions.json + subtitles.srt")
    p_align.add_argument("--id", required=True)
    p_align.add_argument("--proportional", action="store_true")

    p_stage = sub.add_parser("stage", help="Build manifest, render 3D beats if needed, and sync the episode")
    p_stage.add_argument("--id", required=True)
    p_stage.add_argument("--skip-3d", action="store_true")
    p_stage.add_argument("--still-only", action="store_true")

    p_qa = sub.add_parser("qa", help="Render midpoint stills and stitch qa_contact_sheet.png")
    p_qa.add_argument("--id", required=True)
    p_qa.add_argument("--beat", type=int, default=None)

    p_render = sub.add_parser("render", help="Render final H.264 MP4 via Remotion")
    p_render.add_argument("--id", required=True)

    p_art = sub.add_parser("art-dir", help="Generate or validate dynamic ArtDirectionSpec for an episode")
    p_art.add_argument("--id", required=True)
    p_art.add_argument("--style-hint", default=None)
    p_art.add_argument("--spec-json", default=None)

    p_ca = sub.add_parser("common-assets", help="Inspect reusable flat common-assets/ inventory")
    ca_sub = p_ca.add_subparsers(dest="ca_cmd", required=True)
    sp_inv = ca_sub.add_parser("inventory", help="Print live common-assets/ inventory counts and sample tags")
    sp_inv.add_argument("--limit", type=int, default=10)

    p_pkg = sub.add_parser("package", help="Export output/<id>.mp4 + output/<id>.txt ONLY")
    p_pkg.add_argument("--id", required=True)
    p_pkg.add_argument("--no-txt", action="store_true")

    p_rebuild = sub.add_parser("rebuild", help="Rebuild a single beat and re-run QA contact sheet")
    p_rebuild.add_argument("--id", required=True)
    p_rebuild.add_argument("--beat", type=int, required=True)

    p_series = sub.add_parser("series", help="Multi-part series planner and Part-1 approval gate")
    s_sub = p_series.add_subparsers(dest="series_cmd", required=True)

    sp_plan = s_sub.add_parser("plan", help="Auto-split topic into 1..5 parts and save scripts/<id>_series.json")
    sp_plan.add_argument("--series-id", required=True)
    sp_plan.add_argument("--topic", required=True)
    sp_plan.add_argument("--mode", choices=["auto", "real", "fiction"], default="auto")
    sp_plan.add_argument(
        "--style",
        "--style-hint",
        dest="style",
        default="dynamic",
    )
    sp_plan.add_argument("--lang", default="en")
    sp_plan.add_argument("--format", choices=["short", "youtube"], default="short")
    sp_plan.add_argument("--track", choices=["auto", "2d", "3d", "hybrid"], default="auto")
    sp_plan.add_argument("--parts", default="auto", help="auto | 1 | 2..5")
    sp_plan.add_argument("--voice", default=None)

    sp_p1 = s_sub.add_parser("run-part1", help="Generate & render Part 1 ONLY, then HARD STOP for user confirmation")
    sp_p1.add_argument("--series-id", required=True)
    sp_p1.add_argument("--duration", type=float, default=15.0)
    sp_p1.add_argument("--with-refs", action="store_true")
    sp_p1.add_argument("--no-render", action="store_true")

    sp_rw = s_sub.add_parser("rework-part1", help="Rework Part 1, propagate locked_continuity, and STOP again")
    sp_rw.add_argument("--series-id", required=True)
    sp_rw.add_argument(
        "--style",
        "--style-hint",
        dest="style",
        default=None,
    )
    sp_rw.add_argument("--voice", default=None)
    sp_rw.add_argument("--duration", type=float, default=15.0)
    sp_rw.add_argument("--no-render", action="store_true")

    sp_app = s_sub.add_parser("approve", help="Approve Part 1 and unlock Parts 2..N")
    sp_app.add_argument("--series-id", required=True)

    sp_cont = s_sub.add_parser("continue", help="Run Parts 2..N (blocked unless approval_status == approved_for_remaining)")
    sp_cont.add_argument("--series-id", required=True)
    sp_cont.add_argument("--duration", type=float, default=15.0)
    sp_cont.add_argument("--no-render", action="store_true")

    sp_stat = s_sub.add_parser("status", help="Show series approval status and parts breakdown")
    sp_stat.add_argument("--series-id", required=True)

    # v3.0 Map commands (OSM 3D layout + Animated Route map)
    p_map = sub.add_parser("map", help="Fetch real OSM 3D city layout or animated route basemap")
    m_sub = p_map.add_subparsers(dest="map_cmd", required=True)

    mp_osm = m_sub.add_parser("osm", help="Fetch real OpenStreetMap building/road/water 3D layout")
    mp_osm.add_argument("--id", required=True)
    mp_osm.add_argument("--place", required=True)
    mp_osm.add_argument("--lat", type=float, default=None)
    mp_osm.add_argument("--lon", type=float, default=None)
    mp_osm.add_argument("--radius", type=int, default=500)

    mp_rt = m_sub.add_parser("route", help="Build animated route basemap & projected waypoints")
    mp_rt.add_argument("--id", required=True)
    mp_rt.add_argument("--waypoint", action="append", required=True)
    mp_rt.add_argument("--title", default="Historic Journey")
    mp_rt.add_argument("--zoom", type=int, default=5)

    # v3.0 Poly Haven CC0 & Cast Resolver commands
    p_ph = sub.add_parser("polyhaven", help="Fetch and cache CC0 HDRIs, PBR textures, and 3D models into assets/env/")
    p_ph.add_argument("--hdri", default=None)
    p_ph.add_argument("--texture", default=None)
    p_ph.add_argument("--model", default=None)

    p_cast = sub.add_parser("cast", help="Resolve scene_cast (HDRIs, humans, animals, foliage, hero props) for an episode")
    p_cast.add_argument("--id", required=True)
    p_cast.add_argument("--no-download", action="store_true")

    # v3.0 Voice Audition & Permanent Single-Voice Lock
    p_voice = sub.add_parser("voice", help="Audition storytelling voices and permanently lock one voice")
    v_sub = p_voice.add_subparsers(dest="voice_cmd", required=True)

    vp_aud = v_sub.add_parser("audition", help="Generate numbered voice samples in workspace/voice_audition/")
    vp_aud.add_argument("--language", "--lang", dest="language", required=True)
    vp_aud.add_argument(
        "--provider",
        choices=["sarvam", "google_chirp3", "elevenlabs", "kokoro_onnx", "edge_tts"],
        required=True,
    )
    vp_aud.add_argument("--text", required=True)

    vp_lock = v_sub.add_parser("lock", help="Lock a voice; missing Sarvam keys use the configured logged language fallback")
    vp_lock.add_argument("--language", "--lang", dest="language", required=True)
    vp_lock.add_argument(
        "--provider",
        choices=["sarvam", "google_chirp3", "elevenlabs", "kokoro_onnx", "edge_tts"],
        required=True,
    )
    vp_lock.add_argument("--voice", required=True)
    vp_lock.add_argument("--pace", type=float, default=1.05)

    # v4.1 Reusable Asset Organizer & Catalog Indexer
    p_assets = sub.add_parser("assets", help="Ingest, normalize, rename, and index 3D/env assets")
    a_sub = p_assets.add_subparsers(dest="assets_cmd", required=True)

    ap_ing = a_sub.add_parser("ingest", help="Extract, deduplicate, convert to .glb, sort, and index assets")
    ap_ing.add_argument("--source", default="ref-assets", help="Source directory containing raw downloads/zips")
    ap_ing.add_argument("--no-convert", action="store_true", help="Skip Blender GLB conversion")
    ap_ing.add_argument("--keep-staging", action="store_true", help="Keep workspace/_asset_staging/ for debugging")

    ap_idx = a_sub.add_parser("index", help="Scan assets/3d and assets/env -> assets/asset_catalog.json")
    ap_idx.add_argument("--probe", action="store_true", help="Run optional Blender bounding-box/rig probe")
    ap_idx.add_argument("--max-probe", type=int, default=80)

    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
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
            video_format=args.format,
            ending_mode=args.ending,
            series_id=args.series_id,
            part_number=args.part_number,
            total_parts=args.total_parts,
            series_badge=args.series_badge,
            brief_json_path=args.brief_json,
        )
        print(
            f"[story] Created scripts/{args.id}_story.md "
            f"(mode={brief.mode}, style={brief.style}, format={brief.format})"
        )

    elif args.command == "script":
        try:
            spec = generate_script(
                episode_id=args.id,
                beats_json_path=args.beats_json,
                social_json_path=args.social_json,
                skip_lint=args.skip_lint,
            )
        except DialogueLintError as exc:
            print(f"[lint ERROR]\n{exc}", file=sys.stderr)
            return 2
        print(f"[script] Generated {len(spec.beats)} beats (dialogue lint passed) for {args.id}")

    elif args.command == "lint":
        from engine.script_gen import analyze_dialogue_quality

        brief = load_story_brief(args.id)
        beats = load_beats(args.id)
        report = analyze_dialogue_quality(beats, brief)
        metrics = (
            f"avg_sent={report['avg_sentence_words']}w, "
            f"max_sent={report['max_sentence_words']}w, "
            f"energy_punct={report['energy_punctuation_count']}"
        )
        if report["issues"]:
            print(
                f"[lint] FAILED ({len(report['issues'])} issue(s), {metrics}):\n"
                + "\n".join(f"  - {i}" for i in report["issues"])
            )
            return 2
        print(f"[lint] PASSED: {args.id} complies with Casual Storyteller & format rules ({metrics}).")

    elif args.command == "route":
        dec = route_episode(episode_id=args.id, requested_track=args.track)
        print(f"[route] {dec.selected_track} ({dec.composition_id}) - {dec.routing_reason}")

    elif args.command == "refs":
        rm = fetch_references(
            episode_id=args.id,
            queries=args.query,
            max_per_subject=args.max_per_subject,
            series_id=args.series_id,
        )
        print(f"[refs] Fetched {len(rm.refs)} reference photo(s) for {args.id}")

    elif args.command == "mesh":
        res = generate_hero_meshes(
            episode_id=args.id,
            backend_override=args.backend,
            series_id=args.series_id,
            strict=args.strict,
            allow_proxy_landmarks=args.allow_proxy_landmarks,
        )
        print(f"[mesh] Processed {len(res)} hero prop(s) for {args.id}")

    elif args.command == "asset-qa":
        out = run_asset_qa(episode_id=args.id, prop_name=args.prop)
        print(f"[asset-qa] Real-vs-3D comparison ready: {out}")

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
        print(
            f"[stage] Synced {manifest.episode_id} ({manifest.width}x{manifest.height}, "
            f"{manifest.duration_frames} frames) to the episode's Remotion directory"
        )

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

    elif args.command == "series":
        if args.series_cmd == "plan":
            sm = plan_series(
                series_id=args.series_id,
                topic=args.topic,
                mode=args.mode,
                style=args.style,
                language=args.lang,
                video_format=args.format,
                track=args.track,
                parts=args.parts,
                voice=args.voice,
            )
            print(
                f"[series] Planned '{sm.series_id}': {sm.total_parts} part(s) "
                f"(format={sm.format}, mode={sm.story_mode}, status={sm.approval_status})"
            )
            for p in sm.parts:
                print(f"  Part {p.part_number}/{sm.total_parts}: {p.episode_id} | ending={p.ending_mode} | {p.title}")

        elif args.series_cmd == "run-part1":
            run_series_part1(
                series_id=args.series_id,
                duration_sec=args.duration,
                run_refs_and_mesh=args.with_refs,
                render=not args.no_render,
            )

        elif args.series_cmd == "rework-part1":
            rework_series_part1(
                series_id=args.series_id,
                style=args.style,
                voice=args.voice,
                duration_sec=args.duration,
                render=not args.no_render,
            )

        elif args.series_cmd == "approve":
            approve_series(series_id=args.series_id)

        elif args.series_cmd == "continue":
            try:
                continue_series(
                    series_id=args.series_id,
                    duration_sec=args.duration,
                    render=not args.no_render,
                )
            except PermissionError as exc:
                print(f"[series GUARD] {exc}", file=sys.stderr)
                return 3

        elif args.series_cmd == "status":
            sm = load_series(args.series_id)
            print(
                f"Series '{sm.series_id}' | format={sm.format} | parts={sm.total_parts} | "
                f"approval_status={sm.approval_status}"
            )
            for p in sm.parts:
                print(f"  Part {p.part_number}: {p.episode_id} | status={p.status} | ending={p.ending_mode}")

    elif args.command == "map":
        if args.map_cmd == "osm":
            fetch_osm_layout(
                episode_id=args.id,
                place_name=args.place,
                lat=args.lat,
                lon=args.lon,
                radius_m=args.radius,
            )
        elif args.map_cmd == "route":
            build_route_map(
                episode_id=args.id,
                waypoint_names=args.waypoint,
                route_title=args.title,
                zoom=args.zoom,
            )

    elif args.command == "polyhaven":
        if args.hdri:
            fetch_hdri(args.hdri)
        if args.texture:
            fetch_pbr_texture(args.texture)
        if args.model:
            fetch_cc0_model(args.model)

    elif args.command == "art-dir":
        brief = load_story_brief(args.id)
        override = json.loads(Path(args.spec_json).read_text(encoding="utf-8")) if args.spec_json else None
        spec, report = generate_art_direction(
            episode_id=args.id,
            topic=brief.topic,
            story_mode=brief.mode,
            language=brief.language,
            style_hint=args.style_hint,
            override_spec=override,
            save=True,
        )
        print(f"[art-dir] visual_treatment={spec.visual_treatment}")
        print(f"[art-dir] contrast_report={report}")

    elif args.command == "common-assets":
        if args.ca_cmd == "inventory":
            inv = get_common_assets_inventory(limit_per_category=args.limit)
            print("\n=== COMMON-ASSETS INVENTORY ===")
            for cat, cnt in inv["counts"].items():
                samples = ", ".join(item["name"] for item in inv["categories"].get(cat, [])[:5])
                print(f"  {cat:<16} {cnt:>5}  (samples: {samples})")
            print(f"  env files: {len(inv['env_files'])} | audio files: {len(inv['audio_files'])}")

    elif args.command == "cast":
        resolve_episode_cast(episode_id=args.id, download_polyhaven=not args.no_download)

    elif args.command == "voice":
        if args.voice_cmd == "audition":
            audition_voices(language=args.language, provider=args.provider, text=args.text)
        elif args.voice_cmd == "lock":
            lock_voice(
                language=args.language,
                provider=args.provider,
                voice=args.voice,
                pace=args.pace,
            )

    elif args.command == "assets":
        if args.assets_cmd == "ingest":
            summary = ingest_assets(
                source_dir=Path(args.source),
                convert_to_glb=not args.no_convert,
                cleanup_staging=not args.keep_staging,
            )
            print("\n=== ASSET INGEST SUMMARY ===")
            for cat, cnt in summary["counts_by_category"].items():
                samples = ", ".join(summary["samples_by_category"].get(cat, [])[:5])
                print(f"  {cat:<16} {cnt:>5}  (samples: {samples})")
            print(f"  Skipped: {summary['skipped_count']} | Total in catalog: {summary['catalog_total_assets']}")
            if summary["skipped_files"]:
                print("  Skipped details:", summary["skipped_files"][:10])
        elif args.assets_cmd == "index":
            cat = index_assets(probe_blender=args.probe, max_probe=args.max_probe)
            print("\n=== ASSET CATALOG COUNTS ===")
            for k, v in cat.get("counts_by_category", {}).items():
                print(f"  {k:<16} {v:>5}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
