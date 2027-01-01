import io
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import soundfile as sf
from PIL import Image

from engine import align, art_director, audio_mixer, map_builder, mesh_gen, packager, qa_inspector, script_gen, stager, tts_engine
from engine.utils import load_yaml


class VoiceSelectionTests(unittest.TestCase):
    def test_default_is_edge_without_key(self):
        cfg = load_yaml("voices.yaml")
        with patch.dict("os.environ", {"SARVAM_API_KEY": "", "DEFAULT_TTS_BACKEND": "kokoro_onnx"}):
            backend, voice, reason = tts_engine._resolve_episode_voice("te", cfg)
        self.assertEqual((backend, voice), ("edge_tts", "te-IN-MohanNeural"))
        self.assertIsNone(reason)

    def test_present_key_does_not_change_default(self):
        cfg = load_yaml("voices.yaml")
        with patch.dict("os.environ", {"SARVAM_API_KEY": "test-key"}):
            backend, voice, reason = tts_engine._resolve_episode_voice("te", cfg)
        self.assertEqual((backend, voice), ("edge_tts", "te-IN-MohanNeural"))
        self.assertIsNone(reason)

    def test_explicit_different_provider_requires_its_own_voice(self):
        cfg = load_yaml("voices.yaml")
        with self.assertRaisesRegex(ValueError, "Specify a voice"):
            tts_engine._resolve_episode_voice("te", cfg, backend_override="sarvam")
        backend, voice, _ = tts_engine._resolve_episode_voice(
            "te", cfg, backend_override="sarvam", voice_override="speaker"
        )
        self.assertEqual((backend, voice), ("sarvam", "speaker"))

    def test_edge_synthesizes_and_records_phrase_settings(self):
        from engine.schema import Beat

        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            beat = Beat(index=1, start_sec=0, end_sec=1, narration="Wait. Really? Surprise!",
                        visual_mode="test", emotion="suspense")
            calls = []

            def synth(text, out_wav, voice, language, cfg, rate, pitch):
                calls.append((text, voice, rate, pitch))
                sf.write(out_wav, np.full(2400, .1, dtype=np.float32), 24000)

            with (
                patch.object(tts_engine, "ensure_episode_workspace", return_value=ep),
                patch.object(tts_engine, "SCRIPTS_DIR", ep),
                patch.object(tts_engine, "load_story_brief", return_value=SimpleNamespace(language="te")),
                patch.object(tts_engine, "load_beats", return_value=[beat]),
                patch.object(tts_engine, "_synth_edge_tts", side_effect=synth),
                patch.object(audio_mixer, "build_soundscape", side_effect=lambda raw, *args: (raw, [])),
                patch.object(tts_engine, "probe_media_duration", return_value=1.0),
            ):
                meta = tts_engine.generate_audio("sample")
            self.assertEqual([call[0] for call in calls], ["Wait.", "Really?", "Surprise!"])
            self.assertEqual([p["style"] for p in meta["phrases"]],
                             ["suspense_slow", "curious_question", "shock_twist"])
            self.assertEqual(calls[0][2:], ("-10%", "-3Hz"))
            self.assertAlmostEqual(meta["phrases"][1]["start_sec"], .52, places=2)
            self.assertAlmostEqual(meta["phrases"][2]["start_sec"], 1.04, places=2)
            self.assertEqual(meta["phrases"][1]["pause_after_s"], .42)

    def test_reveal_pause_spans_beat_boundary_without_extra_gap(self):
        from engine.schema import Beat

        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            beats = [Beat(index=1, start_sec=0, end_sec=1, narration="First.",
                          visual_mode="test", emotion="warm_storyteller"),
                     Beat(index=2, start_sec=1, end_sec=2, narration="Reveal!",
                          visual_mode="test", emotion="dramatic_reveal")]

            def synth(text, out_wav, voice, language, cfg, rate, pitch):
                sf.write(out_wav, np.full(2400, .1, dtype=np.float32), 24000)

            with (
                patch.object(tts_engine, "ensure_episode_workspace", return_value=ep),
                patch.object(tts_engine, "SCRIPTS_DIR", ep),
                patch.object(tts_engine, "load_story_brief", return_value=SimpleNamespace(language="te")),
                patch.object(tts_engine, "load_beats", return_value=beats),
                patch.object(tts_engine, "_synth_edge_tts", side_effect=synth),
                patch.object(audio_mixer, "build_soundscape", side_effect=lambda raw, *args: (raw, [])),
                patch.object(tts_engine, "probe_media_duration", return_value=1.0),
            ):
                meta = tts_engine.generate_audio("sample")
            self.assertEqual(meta["phrases"][0]["pause_after_s"], .42)
            self.assertAlmostEqual(meta["phrases"][1]["start_sec"], .52, places=2)


class MeshEndpointTests(unittest.TestCase):
    def test_alias_and_precedence(self):
        with patch.dict("os.environ", {"KAGGLE_3D_URL": "https://alias.test", "KAGGLE_3D_API_URL": ""}):
            self.assertEqual(mesh_gen._kaggle_url({}), "https://alias.test")
        with patch.dict("os.environ", {"KAGGLE_3D_URL": "https://alias.test", "KAGGLE_3D_API_URL": "https://primary.test"}):
            self.assertEqual(mesh_gen._kaggle_url({}), "https://primary.test")

    def test_configured_worker_failure_is_not_hidden_by_proxy(self):
        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            ref = SimpleNamespace(prop_name="sample", local_path=str(ep / "ref.png"),
                                  subject="sample", dominant_palette=[])
            with (
                patch.dict("os.environ", {"KAGGLE_3D_URL": "https://alias.test", "KAGGLE_3D_API_URL": ""}),
                patch.object(mesh_gen, "ensure_episode_workspace", return_value=ep),
                patch.object(mesh_gen, "ASSETS_DIR", ep),
                patch.object(mesh_gen, "load_refs_manifest", return_value=SimpleNamespace(refs=[ref])),
                patch.object(mesh_gen, "_find_local_glb", return_value=None),
                patch.object(mesh_gen, "_generate_via_kaggle_http", side_effect=RuntimeError("worker unavailable")),
            ):
                with self.assertRaisesRegex(RuntimeError, "worker unavailable"):
                    mesh_gen.generate_hero_meshes("sample", backend_override="local_or_kaggle_api",
                                                   allow_proxy_landmarks=True)

    def test_local_mode_records_proxy_without_key_but_strict_mode_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            ref = SimpleNamespace(prop_name="sample", local_path=str(ep / "ref.png"),
                                  subject="sample", dominant_palette=[])
            with (
                patch.object(mesh_gen, "ensure_episode_workspace", return_value=ep),
                patch.object(mesh_gen, "ASSETS_DIR", ep),
                patch.object(mesh_gen, "load_refs_manifest", return_value=SimpleNamespace(refs=[ref])),
                patch.object(mesh_gen, "_find_local_glb", return_value=None),
            ):
                result = mesh_gen.generate_hero_meshes("sample", backend_override="local_drop")
                self.assertEqual(result["sample"]["status"], "textured_proxy")
                with self.assertRaises(mesh_gen.RealAssetRequiredError):
                    mesh_gen.generate_hero_meshes("sample", backend_override="local_drop", strict=True)


class AlignmentTests(unittest.TestCase):
    def test_alignment_failure_does_not_make_proportional_captions(self):
        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            (ep / "master_audio.wav").touch()
            with (
                patch.object(align, "load_story_brief", return_value=SimpleNamespace(language="en")),
                patch.object(align, "ensure_episode_workspace", return_value=ep),
                patch.object(align, "_run_whisperx", side_effect=RuntimeError("alignment unavailable")),
                patch.object(align, "_proportional_fallback") as fallback,
            ):
                with self.assertRaisesRegex(RuntimeError, "alignment unavailable"):
                    align.align_episode("sample")
            fallback.assert_not_called()
            self.assertFalse((ep / "captions.json").exists())

    def test_english_aligns_script_not_transcription(self):
        beats = [SimpleNamespace(narration="Hello world.", start_sec=0.0, end_sec=1.0)]
        words = [{"word": "Hello", "start": 0.0, "end": 0.4},
                 {"word": "world.", "start": 0.4, "end": 0.9}]
        whisperx = SimpleNamespace(
            load_align_model=lambda **kwargs: (object(), {}),
            align=lambda segments, *args, **kwargs: {"segments": [{"words": words}]},
        )
        torch = SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False))
        with (
            patch.dict("sys.modules", {"torch": torch, "whisperx": whisperx}),
            patch.object(align, "load_beats", return_value=beats),
            patch.object(align, "_load_audio_16k_mono", return_value=np.zeros(10)),
        ):
            result = align._run_whisperx(Path("audio.wav"), "en", "sample")
            self.assertEqual("".join(t.text for t in result), "Hello world.")
            words.pop()
            with self.assertRaisesRegex(RuntimeError, "every script word"):
                align._run_whisperx(Path("audio.wav"), "en", "sample")


class ScriptTests(unittest.TestCase):
    def test_non_english_default_template_fails_instead_of_generating_english(self):
        with tempfile.TemporaryDirectory() as temp:
            with (
                patch.object(script_gen, "load_story_brief", return_value=SimpleNamespace(language="te")),
                patch.object(script_gen, "ensure_episode_workspace", return_value=Path(temp)),
            ):
                with self.assertRaisesRegex(ValueError, "template is English"):
                    script_gen.generate_script("sample")


class StagingTests(unittest.TestCase):
    def test_isolates_episodes_and_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "workspace"
            source.mkdir()
            (source / "episode_manifest.json").write_text("current", encoding="utf-8")
            (source / "beats" / "_seq_beat_01").mkdir(parents=True)
            (source / "beats" / "_seq_beat_01" / "frame_0001.png").touch()
            (source / "beats" / "beat_01_still.png").touch()
            episodes = root / "public" / "episodes"
            other = episodes / "other"
            other.mkdir(parents=True)
            (other / "episode_manifest.json").write_text("other", encoding="utf-8")
            current_beats = episodes / "current" / "beats"
            current_beats.mkdir(parents=True)
            (current_beats / "beat_02.mp4").touch()
            (episodes / "current" / "captions.json").touch()
            with (
                patch.object(stager, "EPISODES_DIR", episodes),
                patch.object(stager, "ensure_episode_workspace", return_value=source),
            ):
                result = stager.sync_to_active_episode("current")
                self.assertEqual((result / "episode_manifest.json").read_text(), "current")
                self.assertEqual((other / "episode_manifest.json").read_text(), "other")
                self.assertTrue((current_beats / "beat_01_still.png").is_file())
                self.assertFalse((current_beats / "beat_02.mp4").exists())
                self.assertFalse((current_beats / "_seq_beat_01").exists())
                self.assertFalse((result / "captions.json").exists())
                with self.assertRaises(ValueError):
                    stager.sync_to_active_episode("../other")

    def test_final_render_refuses_missing_or_empty_3d_beat(self):
        manifest = SimpleNamespace(beats=[SimpleNamespace(index=1, render_track="track_b_3d")])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(FileNotFoundError):
                packager._validate_3d_beat_files(manifest, root)
            (root / "beats").mkdir()
            (root / "beats" / "beat_01.mp4").touch()
            with patch.object(packager, "probe_media_duration", return_value=0):
                with self.assertRaises(ValueError):
                    packager._validate_3d_beat_files(manifest, root)


class SoundscapeTests(unittest.TestCase):
    def test_smooth_ducking_and_reveal_riser_are_written_to_stems(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sr = 24000
            voice = np.zeros(sr * 3, dtype=np.float32)
            voice[:sr] = 0.2 * np.sin(2 * np.pi * 220 * np.arange(sr) / sr)
            voice_path = root / "input.wav"
            music_path = root / "track.wav"
            sf.write(voice_path, voice, sr, subtype="FLOAT")
            sf.write(music_path, np.full(sr * 3, 0.1, dtype=np.float32), sr, subtype="FLOAT")
            beats = [SimpleNamespace(start_sec=0, emotion="warm_storyteller"),
                     SimpleNamespace(start_sec=2, emotion="dramatic_reveal")]

            def fake_run(command):
                samples, rate = sf.read(command[command.index("-i") + 1], dtype="float32")
                sf.write(command[-1], samples, rate, subtype="FLOAT")

            with (patch.object(audio_mixer, "find_bgm_track", return_value=music_path),
                  patch("engine.utils.run_cmd", side_effect=fake_run)):
                audio_mixer.build_soundscape(
                    voice_path, beats, root,
                    load_yaml("voices.yaml")["audio_mix"],
                )
            music, _ = sf.read(root / "music_stem.wav")
            sfx, _ = sf.read(root / "sfx_stem.wav")
            self.assertGreater(music[int(1.5 * sr)], music[int(.5 * sr)])
            self.assertLess(np.max(np.abs(np.diff(music))), 0.0001)
            self.assertGreater(np.max(np.abs(sfx[int(1.5 * sr):int(1.9 * sr)])), 0.001)


class CastSelectionTests(unittest.TestCase):
    def test_only_uses_recorded_resolution_and_surfaces_missing_assets(self):
        path = Path(__file__).resolve().parents[1] / "tracks" / "track_b_blender" / "blender_lib" / "cast_selection.py"
        spec = importlib.util.spec_from_file_location("cast_selection", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            asset = Path(temp) / "asset.glb"
            asset.touch()
            cast = {"humans": {
                "reused": {"source": "common-assets", "path": str(asset), "fit_score": .8},
                "skipped": {"source": "procedural", "path": None, "fit_score": .2},
            }}
            self.assertEqual(module.resolved_asset_path(cast, "humans", "reused"), asset)
            self.assertIsNone(module.resolved_asset_path(cast, "humans", "skipped"))
            self.assertIsNone(module.resolved_asset_path(cast, "humans", "unknown"))
            asset.unlink()
            with self.assertRaises(FileNotFoundError):
                module.resolved_asset_path(cast, "humans", "reused")


class ArtDirectionTests(unittest.TestCase):
    def test_extracts_shared_reference_listed_in_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ep = root / "episode"
            ep.mkdir()
            image = root / "shared.png"
            Image.new("RGB", (120, 120), (180, 90, 30)).save(image)
            from engine.schema import RefPhotoItem, RefsManifest

            ref = RefPhotoItem(subject="sample", prop_name="sample", local_path=str(image),
                               source_url="https://example.test", attribution="test",
                               width=120, height=120)
            manifest = RefsManifest(episode_id="sample", refs=[ref])
            (ep / "refs_manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            with patch.object(art_director, "ensure_episode_workspace", return_value=ep):
                self.assertTrue(art_director.extract_palette_from_refs("sample"))
                image.unlink()
                with self.assertRaises(FileNotFoundError):
                    art_director.extract_palette_from_refs("sample")


class SatelliteTests(unittest.TestCase):
    def test_eight_by_eight_and_failed_tile_is_not_silently_substituted(self):
        image = io.BytesIO()
        Image.new("RGB", (256, 256), "red").save(image, format="PNG")
        response = SimpleNamespace(content=image.getvalue(), raise_for_status=lambda: None)
        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            with (
                patch.object(map_builder, "ensure_episode_workspace", return_value=ep),
                patch.object(map_builder.requests, "get", return_value=response) as get,
            ):
                result = map_builder.fetch_ground_ortho("sample", "place", lat=1.0, lon=1.0)
                self.assertEqual(get.call_count, 64)
                with Image.open(result) as rendered:
                    self.assertEqual(rendered.size, (2048, 2048))
                meta = json.loads((ep / "maps" / "ground_ortho_meta.json").read_text())
                self.assertEqual(meta["tiles_fetched"], 64)
            result.unlink()
            with (
                patch.object(map_builder, "ensure_episode_workspace", return_value=ep),
                patch.object(map_builder.requests, "get", side_effect=map_builder.requests.ConnectionError("offline")),
            ):
                with self.assertRaises(map_builder.requests.ConnectionError):
                    map_builder.fetch_ground_ortho("sample", "place", lat=1.0, lon=1.0)
            self.assertFalse(result.exists())


class MotionTests(unittest.TestCase):
    def _motion_result(self, caption_only):
        with tempfile.TemporaryDirectory() as temp:
            video = Path(temp) / "beat.mp4"
            video.touch()
            counter = iter((0, 1, 2))

            def frame(command, **kwargs):
                index = next(counter)
                pixels = np.zeros((240, 240, 3), dtype=np.uint8)
                if caption_only:
                    pixels[173:195, 21:200] = index * 100
                else:
                    pixels[10:100, 10:100] = index * 100
                Image.fromarray(pixels).save(command[-1])
                return subprocess.CompletedProcess(command, 0)

            with (
                patch.object(qa_inspector, "probe_media_duration", return_value=2.0),
                patch("subprocess.run", side_effect=frame),
            ):
                return qa_inspector.analyze_video_motion(video)

    def test_caption_changes_do_not_count_as_motion(self):
        result = self._motion_result(caption_only=True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["min_mad"], 0.0)

    def test_scene_changes_count_as_motion(self):
        result = self._motion_result(caption_only=False)
        self.assertTrue(result["passed"])
        self.assertGreaterEqual(result["min_mad"], 2.0)


class InspectionStatusTests(unittest.TestCase):
    def test_dark_exception_still_enforces_minimum_and_white_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "frame.png"
            Image.new("RGB", (240, 240), (20, 20, 20)).save(path)
            dark = qa_inspector.analyze_frame_visibility(path, allow_dark_silhouette=True)
            self.assertTrue(any("too-dark" in flag for flag in dark["flags"]))
            pixels = np.full((240, 240, 3), 128, dtype=np.uint8)
            pixels[:12] = 255
            Image.fromarray(pixels).save(path)
            clipped = qa_inspector.analyze_frame_visibility(path)
            self.assertTrue(any("clipped white" in flag for flag in clipped["flags"]))

    def test_findings_fail_inspection_and_persist_needs_fix(self):
        with tempfile.TemporaryDirectory() as temp:
            ep = Path(temp)
            beat = SimpleNamespace(
                index=1, start_sec=0.0, end_sec=1.0, render_track="track_a_2d",
                role="hook", visual_mode="test", allow_dark_silhouette=False,
            )
            manifest = SimpleNamespace(
                beats=[beat], format="short", width=1080, height=1920, fps=30,
                duration_frames=30, composition_id="Test", qa_status="passed",
            )
            manifest.model_dump_json = lambda indent: json.dumps({"qa_status": manifest.qa_status})

            def render(command, **kwargs):
                Image.new("RGB", (108, 192), "black").save(command[4])
                return SimpleNamespace(returncode=0)

            with (
                patch.object(qa_inspector, "ensure_episode_workspace", return_value=ep),
                patch.object(qa_inspector, "build_manifest", return_value=manifest),
                patch.object(qa_inspector, "sync_to_active_episode"),
                patch.object(qa_inspector, "run_cmd", side_effect=render),
                patch.object(qa_inspector, "audit_anti_primitive_rules", return_value=["failure"]),
                patch.object(qa_inspector, "analyze_frame_visibility", return_value={"flags": [], "passed": True}),
            ):
                with self.assertRaisesRegex(RuntimeError, "QA failed"):
                    qa_inspector.run_qa_inspection("sample")
            stored = json.loads((ep / "episode_manifest.json").read_text())
            self.assertEqual(stored["qa_status"], "needs_fix")
            self.assertEqual(json.loads((ep / "qa_log.json").read_text())["status"], "needs_review")


if __name__ == "__main__":
    unittest.main()
