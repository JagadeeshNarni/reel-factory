import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

from engine import align, art_director, map_builder, mesh_gen, qa_inspector, script_gen, tts_engine
from engine.utils import load_yaml


class VoiceSelectionTests(unittest.TestCase):
    def test_missing_sarvam_key_uses_language_fallback(self):
        cfg = load_yaml("voices.yaml")
        with patch.dict("os.environ", {"SARVAM_API_KEY": "", "DEFAULT_TTS_BACKEND": "kokoro_onnx"}):
            backend, voice, reason = tts_engine._resolve_episode_voice("te", cfg)
        self.assertEqual((backend, voice), ("edge_tts", "te-IN-MohanNeural"))
        self.assertIn("SARVAM_API_KEY", reason)

    def test_present_sarvam_key_never_selects_fallback(self):
        cfg = load_yaml("voices.yaml")
        with patch.dict("os.environ", {"SARVAM_API_KEY": "test-key"}):
            backend, voice, reason = tts_engine._resolve_episode_voice("te", cfg)
        self.assertEqual((backend, voice), ("sarvam", cfg["languages"]["te"]["default_voice"]))
        self.assertIsNone(reason)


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
