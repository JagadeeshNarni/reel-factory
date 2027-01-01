"""Pluggable TTS engine (Kokoro-ONNX CPU, Sarvam API, external_cmd) + FFmpeg -14 LUFS mixer."""

from __future__ import annotations

import base64
import json
import os
import shlex
import subprocess
from pathlib import Path
from typing import Any, Callable

import numpy as np
import requests
import soundfile as sf

from engine.script_gen import load_beats
from engine.story_gen import load_story_brief
from engine.utils import (
    ASSETS_DIR,
    COMMON_ASSETS_DIR,
    MODELS_DIR,
    SCRIPTS_DIR,
    ensure_episode_workspace,
    load_yaml,
    probe_media_duration,
    resolve_ffmpeg,
    run_cmd,
)

TTSProviderFn = Callable[[str, Path, str, str, dict[str, Any]], None]
PROVIDER_REGISTRY: dict[str, TTSProviderFn] = {}


def register_provider(name: str) -> Callable[[TTSProviderFn], TTSProviderFn]:
    def decorator(fn: TTSProviderFn) -> TTSProviderFn:
        PROVIDER_REGISTRY[name] = fn
        return fn

    return decorator


def _download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=180) as resp:
        resp.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    fh.write(chunk)
    tmp.replace(dest)


def _ensure_kokoro_models(cfg: dict[str, Any]) -> tuple[Path, Path]:
    cache_dir = MODELS_DIR / "kokoro"
    model_path = cache_dir / cfg.get("model_filename", "kokoro-v1.0.onnx")
    voices_path = cache_dir / cfg.get("voices_filename", "voices-v1.0.bin")
    if not model_path.exists():
        print(f"[tts] Downloading Kokoro ONNX model to {model_path} ...")
        _download_file(cfg["model_url"], model_path)
    if not voices_path.exists():
        print(f"[tts] Downloading Kokoro voices to {voices_path} ...")
        _download_file(cfg["voices_url"], voices_path)
    return model_path, voices_path


@register_provider("kokoro_onnx")
def _synth_kokoro_onnx(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
) -> None:
    from kokoro_onnx import Kokoro

    backend_cfg = voices_cfg["backends"]["kokoro_onnx"]
    lang_cfg = voices_cfg["languages"].get(language, voices_cfg["languages"]["en"])
    kokoro_lang = lang_cfg.get("kokoro_lang", "en-us")
    speed = float(backend_cfg.get("default_speed", 1.04))

    model_path, voices_path = _ensure_kokoro_models(backend_cfg)
    # Force CPU execution provider for 4 GB VRAM safety
    os.environ.setdefault("ONNX_PROVIDER", "CPUExecutionProvider")
    kokoro = Kokoro(str(model_path), str(voices_path))
    samples, sample_rate = kokoro.create(
        text, voice=voice, speed=speed, lang=kokoro_lang
    )
    sf.write(str(out_wav), samples, sample_rate, subtype="PCM_16")


# v5.1 Phrase-Level Dynamic Prosody Map (never synthesize one flat monotone block!)
PHRASE_PROSODY: dict[str, dict[str, float]] = {
    "hook_punch": {"pace": 1.14, "temperature": 1.02, "pause_after_s": 0.20},
    "curious_question": {"pace": 1.06, "temperature": 0.96, "pause_after_s": 0.28},
    "build_up": {"pace": 1.04, "temperature": 0.82, "pause_after_s": 0.16},
    "suspense_slow": {"pace": 0.91, "temperature": 0.66, "pause_after_s": 0.42},
    "shock_twist": {"pace": 1.13, "temperature": 1.08, "pause_after_s": 0.22},
    "excited_action": {"pace": 1.15, "temperature": 1.02, "pause_after_s": 0.16},
    "warm_close": {"pace": 1.02, "temperature": 0.78, "pause_after_s": 0.18},
    "cta_punch": {"pace": 1.16, "temperature": 1.05, "pause_after_s": 0.12},
}


def split_into_expressive_phrases(text: str) -> list[tuple[str, str]]:
    """Split a beat into short punchy phrases tagged with delivery energy."""
    import re as _re

    chunks = [c.strip() for c in _re.split(r"(?<=[.!?…])\s+|\.\.\.\s*", text.strip()) if c.strip()]
    if not chunks:
        return [(text.strip(), "build_up")]
    out: list[tuple[str, str]] = []
    for i, ch in enumerate(chunks):
        if ch.endswith("?!") or ch.endswith("?"):
            tag = "curious_question"
        elif ch.endswith("!"):
            tag = "shock_twist" if i > 0 else "hook_punch"
        elif i == 0 and len(chunks) >= 2:
            tag = "suspense_slow" if "..." in text else "hook_punch"
        else:
            tag = "build_up"
        out.append((ch, tag))
    return out


# v5.0 Per-Beat Dynamic Emotion Prosody Map for Sarvam Bulbul API
EMOTION_PROSODY: dict[str, dict[str, float]] = {
    "curious_hook": {"pace": 1.08, "pitch": 0.06, "temperature": 0.80, "loudness": 1.15},
    "excited": {"pace": 1.14, "pitch": 0.10, "temperature": 0.85, "loudness": 1.20},
    "energetic_cta": {"pace": 1.14, "pitch": 0.10, "temperature": 0.85, "loudness": 1.20},
    "suspense": {"pace": 0.96, "pitch": -0.04, "temperature": 0.75, "loudness": 1.10},
    "dramatic_reveal": {"pace": 0.96, "pitch": -0.04, "temperature": 0.75, "loudness": 1.10},
    "urgent_cliffhanger": {"pace": 1.10, "pitch": 0.08, "temperature": 0.82, "loudness": 1.18},
    "warm_storyteller": {"pace": 1.04, "pitch": 0.02, "temperature": 0.75, "loudness": 1.10},
}


def resolve_sarvam_speaker(
    requested_voice: str,
    sarvam_lang: str,
    api_key: str,
    api_url: str,
    model: str = "bulbul:v3",
    test_text: str = "Hello.",
) -> tuple[str, str]:
    """Validate requested speaker against live Sarvam API; on HTTP 400 parse valid speakers
    and auto-pick the closest matching persona containing `requested_voice`."""
    headers = {"api-subscription-key": api_key, "Content-Type": "application/json"}
    req_l = requested_voice.lower().strip()
    models_to_try = [model] + ([m for m in ("bulbul:v4-flash", "bulbul:v3", "bulbul:v2") if m != model])

    last_detail = ""
    for mod in models_to_try:
        payload = {
            "inputs": [test_text],
            "target_language_code": sarvam_lang,
            "speaker": req_l,
            "model": mod,
            "pace": 1.05,
            "enable_preprocessing": True,
        }
        resp = requests.post(api_url, headers=headers, json=payload, timeout=30)
        if resp.status_code == 200:
            return req_l, mod
        last_detail = resp.text[:600]
        if resp.status_code == 400:
            # Parse valid speaker names from error message and prefer persona containing requested voice
            import re as _re

            found = _re.findall(r"[a-z][a-z0-9_]{2,}", resp.text.lower())
            matching = [s for s in found if req_l in s]
            for cand in matching:
                p2 = {**payload, "speaker": cand}
                r2 = requests.post(api_url, headers=headers, json=p2, timeout=30)
                if r2.status_code == 200:
                    return cand, mod
    raise RuntimeError(
        f"Sarvam speaker '{requested_voice}' ({sarvam_lang}) rejected across {models_to_try}: {last_detail}"
    )


@register_provider("sarvam")
def _synth_sarvam(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
    emotion: str = "warm_storyteller",
) -> None:
    backend_cfg = voices_cfg["backends"]["sarvam"]
    api_key = os.getenv(backend_cfg.get("env_key", "SARVAM_API_KEY"), "").strip()
    lang_cfg = voices_cfg["languages"].get(language, {})
    if not api_key:
        raise RuntimeError(
            "SARVAM_API_KEY is required for Sarvam TTS backend. Set it in .env."
        )

    prosody = EMOTION_PROSODY.get(emotion, EMOTION_PROSODY["warm_storyteller"])
    active_model = backend_cfg.get("model", "bulbul:v4-flash")
    payload: dict[str, Any] = {
        "inputs": [text],
        "target_language_code": lang_cfg.get("sarvam_lang", "te-IN"),
        "speaker": voice,
        "model": active_model,
        "pace": prosody["pace"],
        "temperature": prosody["temperature"],
        "enable_preprocessing": True,
    }
    # Only include pitch/loudness on models that support them (bulbul:v3 drops them)
    if "v3" not in active_model:
        payload["pitch"] = prosody["pitch"]
        payload["loudness"] = prosody["loudness"]
    resp = requests.post(
        backend_cfg["api_url"],
        headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    if resp.status_code == 400:
        # Retry with auto-resolved valid speaker/model without unsupported keys
        resolved_spk, resolved_mod = resolve_sarvam_speaker(
            voice,
            lang_cfg.get("sarvam_lang", "te-IN"),
            api_key,
            backend_cfg["api_url"],
            model=backend_cfg.get("model", "bulbul:v3"),
            test_text=text[:40] or "Hello.",
        )
        payload["speaker"] = resolved_spk
        payload["model"] = resolved_mod
        resp = requests.post(
            backend_cfg["api_url"],
            headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=60,
        )
    resp.raise_for_status()
    data = resp.json()
    audio_b64 = data["audios"][0]
    out_wav.write_bytes(base64.b64decode(audio_b64))


@register_provider("google_chirp3")
def _synth_google_chirp3(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
) -> None:
    backend_cfg = voices_cfg["backends"]["google_chirp3"]
    lang_cfg = voices_cfg["languages"].get(language, {})
    creds_path = os.getenv(backend_cfg.get("env_creds", "GOOGLE_APPLICATION_CREDENTIALS"), "").strip()
    api_key = os.getenv("GOOGLE_TTS_API_KEY", "").strip()
    if not creds_path and not api_key:
        raise RuntimeError(
            f"Google Chirp 3 HD ({voice}) requires GOOGLE_APPLICATION_CREDENTIALS (or GOOGLE_TTS_API_KEY) in .env. "
            "Refusing silent fallback to Edge-TTS."
        )

    locale = lang_cfg.get("chirp_locale", "te-IN")
    full_voice = voice if voice.startswith(f"{locale}-") else f"{locale}-Chirp3-HD-{voice}"
    pace = float(lang_cfg.get("pace", 1.05))
    body = {
        "input": {"text": text},
        "voice": {"languageCode": locale, "name": full_voice},
        "audioConfig": {"audioEncoding": "LINEAR16", "speakingRate": pace, "sampleRateHertz": 24000},
    }
    url = backend_cfg["api_url"]
    headers = {"Content-Type": "application/json"}
    if api_key:
        url = f"{url}?key={api_key}"
    else:
        import google.auth
        import google.auth.transport.requests

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        creds.refresh(google.auth.transport.requests.Request())
        headers["Authorization"] = f"Bearer {creds.token}"

    resp = requests.post(url, headers=headers, json=body, timeout=60)
    resp.raise_for_status()
    out_wav.write_bytes(base64.b64decode(resp.json()["audioContent"]))


@register_provider("elevenlabs")
def _synth_elevenlabs(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
) -> None:
    backend_cfg = voices_cfg["backends"]["elevenlabs"]
    api_key = os.getenv(backend_cfg.get("env_key", "ELEVENLABS_API_KEY"), "").strip()
    if not api_key:
        raise RuntimeError(
            f"ElevenLabs ({voice}) requires ELEVENLABS_API_KEY in .env. "
            "Refusing silent fallback to Edge-TTS."
        )

    url = f"{backend_cfg['api_url']}/{voice}"
    resp = requests.post(
        url,
        headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        json={"text": text, "model_id": backend_cfg.get("model_id", "eleven_multilingual_v2")},
        timeout=60,
    )
    resp.raise_for_status()
    tmp_mp3 = out_wav.with_suffix(".mp3")
    tmp_mp3.write_bytes(resp.content)
    ffmpeg = resolve_ffmpeg()
    run_cmd([ffmpeg, "-y", "-i", str(tmp_mp3), "-ar", "24000", "-ac", "1", str(out_wav)])
    tmp_mp3.unlink(missing_ok=True)


@register_provider("edge_tts")
def _synth_edge_tts(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
) -> None:
    import asyncio
    import edge_tts

    tmp_mp3 = out_wav.with_suffix(".mp3")

    async def _run() -> None:
        comm = edge_tts.Communicate(text=text, voice=voice, rate="+4%")
        await comm.save(str(tmp_mp3))

    asyncio.run(_run())
    ffmpeg = resolve_ffmpeg()
    run_cmd([ffmpeg, "-y", "-i", str(tmp_mp3), "-ar", "24000", "-ac", "1", str(out_wav)])
    tmp_mp3.unlink(missing_ok=True)


@register_provider("external_cmd")
def _synth_external_cmd(
    text: str,
    out_wav: Path,
    voice: str,
    language: str,
    voices_cfg: dict[str, Any],
) -> None:
    env_name = voices_cfg["backends"]["external_cmd"].get(
        "env_cmd", "KAGGLE_TTS_HOOK_CMD"
    )
    template = os.getenv(env_name, "").strip()
    if not template:
        raise RuntimeError(
            f"{env_name} is not set. Configure a command template in .env to use external_cmd."
        )
    text_file = out_wav.with_suffix(".txt")
    text_file.write_text(text, encoding="utf-8")
    cmd_str = template.format(
        text_file=str(text_file),
        output_wav=str(out_wav),
        voice=voice,
        language=language,
    )
    subprocess.run(shlex.split(cmd_str, posix=False), check=True)
    if not out_wav.exists():
        raise RuntimeError(f"External TTS command did not produce {out_wav}")


def _find_optional_bgm() -> Path | None:
    """Check video-specific assets/audio/ (and assets/bgm/) first, then common-assets/audio/."""
    for bgm_dir in (
        ASSETS_DIR / "audio" / "bgm",
        ASSETS_DIR / "audio",
        ASSETS_DIR / "bgm",
        COMMON_ASSETS_DIR / "audio" / "bgm",
        COMMON_ASSETS_DIR / "audio",
    ):
        if not bgm_dir.exists():
            continue
        for ext in ("*.wav", "*.mp3", "*.m4a", "*.ogg"):
            matches = sorted(bgm_dir.glob(ext))
            if matches:
                return matches[0]
    return None


def _find_optional_sfx(cue: str | None) -> Path | None:
    """Check video-specific assets/audio/sfx/ (and assets/sfx/) first, then common-assets/audio/sfx/."""
    if not cue:
        return None
    for sfx_dir in (
        ASSETS_DIR / "audio" / "sfx",
        ASSETS_DIR / "audio",
        ASSETS_DIR / "sfx",
        COMMON_ASSETS_DIR / "audio" / "sfx",
        COMMON_ASSETS_DIR / "audio",
    ):
        if not sfx_dir.exists():
            continue
        for ext in (".wav", ".mp3", ".ogg"):
            cand = sfx_dir / f"{cue}{ext}"
            if cand.is_file():
                return cand
    return None


def _resolve_episode_voice(
    language: str,
    voices_cfg: dict[str, Any],
    backend_override: str | None = None,
    voice_override: str | None = None,
) -> tuple[str, str, str | None]:
    lang_cfg = voices_cfg["languages"].get(language, voices_cfg["languages"]["en"])
    if lang_cfg.get("locked", False):
        backend = lang_cfg["backend"]
        voice = lang_cfg["default_voice"]
    else:
        backend = (
            backend_override
            or os.getenv("DEFAULT_TTS_BACKEND", "").strip()
            or lang_cfg.get("backend")
            or voices_cfg.get("default_backend", "kokoro_onnx")
        )
        voice = voice_override or lang_cfg.get("default_voice", "am_adam")

    reason = None
    if backend == "sarvam":
        env_key = voices_cfg["backends"]["sarvam"].get("env_key", "SARVAM_API_KEY")
        if not os.getenv(env_key, "").strip():
            backend = lang_cfg.get("fallback_backend")
            voice = lang_cfg.get("fallback_voice")
            if not backend or not voice:
                raise RuntimeError(f"{env_key} is missing and no language fallback is configured for {language!r}.")
            reason = f"{env_key} is missing"
            print(f"[tts] {reason}; using configured fallback {backend}/{voice}.")
    if backend not in PROVIDER_REGISTRY:
        raise ValueError(f"Unknown TTS backend {backend!r}. Available: {list(PROVIDER_REGISTRY)}")
    return backend, voice, reason


def generate_audio(
    episode_id: str,
    backend_override: str | None = None,
    voice_override: str | None = None,
) -> dict[str, Any]:
    """Synthesize narration beat-by-beat, sync beat timings, mix optional BGM/SFX, and normalize to -14 LUFS."""
    brief = load_story_brief(episode_id)
    beats = load_beats(episode_id)
    ep_dir = ensure_episode_workspace(episode_id)
    voices_cfg = load_yaml("voices.yaml")

    backend, voice, fallback_reason = _resolve_episode_voice(
        brief.language, voices_cfg, backend_override, voice_override
    )
    print(f"[tts] Episode voice for '{brief.language}': {backend}/{voice}")

    provider = PROVIDER_REGISTRY[backend]
    beat_wavs: list[Path] = []
    pause_sec = 0.22
    cursor = 0.0
    combined_samples: list[np.ndarray] = []
    master_sr: int | None = None

    for beat in beats:
        beat_wav = ep_dir / f"tts_beat_{beat.index:02d}.wav"
        provider(beat.narration, beat_wav, voice, brief.language, voices_cfg)
        data, sr = sf.read(str(beat_wav), dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        if master_sr is None:
            master_sr = sr
        dur = len(data) / sr

        beat.start_sec = round(cursor, 3)
        beat.end_sec = round(cursor + dur + pause_sec, 3)
        cursor = beat.end_sec

        combined_samples.append(data)
        combined_samples.append(np.zeros(int(sr * pause_sec), dtype="float32"))
        beat_wavs.append(beat_wav)

    # Save raw stitched narration
    raw_voice_wav = ep_dir / "raw_narration.wav"
    assert master_sr is not None
    full_audio = np.concatenate(combined_samples)
    sf.write(str(raw_voice_wav), full_audio, master_sr, subtype="PCM_16")

    # Persist synced beat timings
    beats_payload = json.dumps([b.model_dump() for b in beats], indent=2)
    (SCRIPTS_DIR / f"{episode_id}_beats.json").write_text(beats_payload, encoding="utf-8")
    (ep_dir / "beats.json").write_text(beats_payload, encoding="utf-8")

    # Mix optional BGM/SFX from assets/ (gracefully skips if assets/ is empty)
    master_wav = ep_dir / "master_audio.wav"
    ffmpeg = resolve_ffmpeg()
    mix_cfg = voices_cfg.get("audio_mix", {})
    target_lufs = mix_cfg.get("target_lufs", -14.0)
    true_peak = mix_cfg.get("true_peak_db", -1.5)
    lra = mix_cfg.get("lra", 11.0)

    assets_used: list[str] = []
    bgm_path = _find_optional_bgm()
    sfx_events: list[tuple[float, Path]] = []
    for beat in beats:
        sfx_path = _find_optional_sfx(beat.sfx_cue)
        if sfx_path:
            sfx_events.append((beat.start_sec, sfx_path))
            assets_used.append(str(sfx_path.relative_to(ASSETS_DIR.parent)))

    if bgm_path is None and not sfx_events:
        # Clean voice-only -14 LUFS loudness normalization
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(raw_voice_wav),
            "-af",
            f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(master_wav),
        ]
        run_cmd(cmd)
    else:
        inputs = ["-i", str(raw_voice_wav)]
        filter_parts: list[str] = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[voice]"]
        mix_labels: list[str] = ["[voice]"]
        idx_counter = 1

        if bgm_path:
            assets_used.append(str(bgm_path.relative_to(ASSETS_DIR.parent)))
            inputs.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
            bgm_db = mix_cfg.get("bgm_volume_db", -18.0)
            thresh = mix_cfg.get("duck_threshold", 0.03)
            ratio = mix_cfg.get("duck_ratio", 6)
            attack = mix_cfg.get("duck_attack_ms", 25)
            release = mix_cfg.get("duck_release_ms", 250)
            filter_parts.append(
                f"[{idx_counter}:a]aresample=48000,aformat=channel_layouts=stereo,volume={bgm_db}dB[bgm_raw];"
                f"[voice]asplit=2[voice_main][voice_sc];"
                f"[bgm_raw][voice_sc]sidechaincompress=threshold={thresh}:ratio={ratio}:attack={attack}:release={release}[bgm_duck]"
            )
            mix_labels = ["[voice_main]", "[bgm_duck]"]
            idx_counter += 1

        sfx_db = mix_cfg.get("sfx_volume_db", -8.0)
        for start_sec, sfx_path in sfx_events:
            inputs.extend(["-i", str(sfx_path)])
            delay_ms = int(start_sec * 1000)
            lbl = f"[sfx{idx_counter}]"
            filter_parts.append(
                f"[{idx_counter}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={sfx_db}dB,adelay={delay_ms}|{delay_ms}{lbl}"
            )
            mix_labels.append(lbl)
            idx_counter += 1

        n_mix = len(mix_labels)
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=first:dropout_transition=0,"
            f"loudnorm=I={target_lufs}:TP={true_peak}:LRA={lra}[outa]"
        )
        cmd = [
            ffmpeg,
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[outa]",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(master_wav),
        ]
        run_cmd(cmd)

    duration = probe_media_duration(master_wav)
    meta = {
        "tts_backend": backend,
        "voice": voice,
        "fallback_reason": fallback_reason,
        "duration_seconds": round(duration, 3),
        "assets_used": sorted(set(assets_used)),
    }
    (ep_dir / "audio_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta
