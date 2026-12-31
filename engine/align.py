"""Word-level alignment via WhisperX (int8, CPU fallback, proportional fallback) -> captions.json + subtitles.srt."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from engine.schema import CaptionToken
from engine.script_gen import load_beats
from engine.story_gen import load_story_brief
from engine.utils import ensure_episode_workspace, load_yaml, resolve_ffmpeg


def _format_srt_ts(ms: int) -> str:
    hrs = ms // 3_600_000
    rem = ms % 3_600_000
    mins = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    millis = rem % 1000
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _write_srt(tokens: list[CaptionToken], srt_path: Path, words_per_cue: int = 5) -> None:
    lines: list[str] = []
    cue_idx = 1
    for i in range(0, len(tokens), words_per_cue):
        chunk = tokens[i : i + words_per_cue]
        if not chunk:
            continue
        start = _format_srt_ts(chunk[0].startMs)
        end = _format_srt_ts(max(chunk[-1].endMs, chunk[0].startMs + 200))
        text = "".join(t.text for t in chunk).strip()
        lines.extend([str(cue_idx), f"{start} --> {end}", text, ""])
        cue_idx += 1
    srt_path.write_text("\n".join(lines), encoding="utf-8")


def _sanitize_caption_text(text: str) -> str:
    """Remove stray em-dashes and double hyphens so captions read cleanly word-by-word."""
    cleaned = text.replace("—", " ").replace("--", " ").replace("–", " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _proportional_fallback(episode_id: str) -> list[CaptionToken]:
    """Distribute words proportionally across each beat's actual audio span."""
    beats = load_beats(episode_id)
    tokens: list[CaptionToken] = []
    first_token = True

    for beat in beats:
        words = re.findall(r"\S+", _sanitize_caption_text(beat.narration))
        if not words:
            continue
        span_ms = max(300, int((beat.end_sec - beat.start_sec - 0.12) * 1000))
        base_ms = int(beat.start_sec * 1000)
        weights = [max(2, len(w)) for w in words]
        total_w = sum(weights)
        cursor = base_ms

        for idx, (word, w) in enumerate(zip(words, weights)):
            dur = max(80, int(span_ms * (w / total_w)))
            end = min(int(beat.end_sec * 1000), cursor + dur)
            if idx == len(words) - 1:
                end = max(end, base_ms + span_ms)
            prefix = "" if first_token else " "
            tokens.append(
                CaptionToken(
                    text=f"{prefix}{word}",
                    startMs=cursor,
                    endMs=max(end, cursor + 60),
                    timestampMs=(cursor + max(end, cursor + 60)) // 2,
                    confidence=0.85,
                )
            )
            first_token = False
            cursor = end
    return tokens


def _load_audio_16k_mono(audio_path: Path):
    """Load WAV into 16 kHz mono float32 numpy array without relying on ffmpeg s16le muxer."""
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly

    data, sr = sf.read(str(audio_path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != 16000:
        from math import gcd

        g = gcd(sr, 16000)
        data = resample_poly(data, 16000 // g, sr // g).astype(np.float32)
    return data


def _run_whisperx(
    audio_path: Path,
    language: str,
    episode_id: str,
) -> list[CaptionToken]:
    """Run WhisperX with compute_type=int8, explicit language, and automatic CPU fallback.

    For non-English languages (e.g. Telugu/Tamil/Hindi), runs forced alignment directly
    against ground-truth beat narration so Whisper never drifts into the wrong script.
    """
    import torch
    import whisperx

    device = "cuda" if torch.cuda.is_available() else "cpu"
    compute_type = "int8"
    audio = _load_audio_16k_mono(audio_path)

    if language != "en":
        beats = load_beats(episode_id)
        aligned_segments: list[dict[str, Any]] = [
            {
                "text": b.narration.strip(),
                "start": float(b.start_sec),
                "end": float(b.end_sec),
            }
            for b in beats
            if b.narration.strip()
        ]
    else:
        try:
            model = whisperx.load_model(
                "base",
                device=device,
                compute_type=compute_type,
                language=language,
            )
        except Exception as exc:
            if device != "cpu":
                print(f"[align] CUDA load failed ({exc}); falling back to CPU int8.")
                device = "cpu"
                model = whisperx.load_model(
                    "base",
                    device="cpu",
                    compute_type="int8",
                    language=language,
                )
            else:
                raise
        result: dict[str, Any] = model.transcribe(audio, batch_size=4, language=language)
        aligned_segments = result.get("segments", [])

    try:
        align_model, metadata = whisperx.load_align_model(
            language_code=language, device=device
        )
        aligned = whisperx.align(
            aligned_segments,
            align_model,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
        aligned_segments = aligned.get("segments", aligned_segments)
    except Exception as exc:
        print(
            f"[align] Regional alignment model unavailable for '{language}' ({exc}); "
            "falling back to segment-level proportional timing."
        )
        return []

    tokens: list[CaptionToken] = []
    first = True
    for seg in aligned_segments:
        words = seg.get("words") or []
        for w in words:
            word_text = _sanitize_caption_text(str(w.get("word", "")))
            if not word_text:
                continue
            start_s = w.get("start")
            end_s = w.get("end")
            if start_s is None or end_s is None:
                continue
            start_ms = max(0, int(round(float(start_s) * 1000)))
            end_ms = max(start_ms + 50, int(round(float(end_s) * 1000)))
            prefix = "" if first else " "
            tokens.append(
                CaptionToken(
                    text=f"{prefix}{word_text}",
                    startMs=start_ms,
                    endMs=end_ms,
                    timestampMs=(start_ms + end_ms) // 2,
                    confidence=float(w["score"]) if "score" in w else None,
                )
            )
            first = False

    return tokens


def align_episode(episode_id: str, force_proportional: bool = False) -> list[CaptionToken]:
    """Generate @remotion/captions-compatible captions.json and subtitles.srt."""
    brief = load_story_brief(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    audio_path = ep_dir / "master_audio.wav"
    if not audio_path.exists():
        raise FileNotFoundError(
            f"Missing {audio_path}. Run `python -m engine.cli audio --id {episode_id}` first."
        )

    voices_cfg = load_yaml("voices.yaml")
    lang_cfg = voices_cfg["languages"].get(brief.language, voices_cfg["languages"]["en"])
    wx_lang = lang_cfg.get("whisperx_lang", "en")

    tokens: list[CaptionToken] = []
    method = "proportional"

    if not force_proportional:
        try:
            tokens = _run_whisperx(audio_path, wx_lang, episode_id)
            if tokens:
                method = "whisperx"
        except Exception as exc:
            print(f"[align] WhisperX alignment fallback triggered: {exc}")

    if not tokens:
        tokens = _proportional_fallback(episode_id)
        method = "proportional"

    captions_path = ep_dir / "captions.json"
    captions_path.write_text(
        json.dumps([t.model_dump() for t in tokens], indent=2),
        encoding="utf-8",
    )

    srt_path = ep_dir / "subtitles.srt"
    _write_srt(tokens, srt_path)

    (ep_dir / "align_meta.json").write_text(
        json.dumps(
            {"method": method, "language": wx_lang, "token_count": len(tokens)},
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[align] Generated {len(tokens)} caption tokens via {method} -> {captions_path}")
    return tokens
