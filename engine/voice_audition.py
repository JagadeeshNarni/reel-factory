"""Voice Audition Tool & Permanent Single-Voice Lock manager (persists to config/voices.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from engine.tts_engine import PROVIDER_REGISTRY
from engine.utils import CONFIG_DIR, WORKSPACE_DIR, load_yaml

AUDITION_DIR = WORKSPACE_DIR / "voice_audition"


def audition_voices(
    language: str,
    provider: str,
    text: str,
) -> list[dict[str, str]]:
    """Generate numbered .wav samples for every recommended storytelling voice on a provider."""
    voices_cfg = load_yaml("voices.yaml")
    if provider not in PROVIDER_REGISTRY:
        raise ValueError(f"Unknown TTS provider {provider!r}. Available: {list(PROVIDER_REGISTRY)}")

    backend_cfg = voices_cfg.get("backends", {}).get(provider, {})
    speakers: list[str] = list(backend_cfg.get("recommended_speakers") or [])
    if not speakers:
        if provider == "kokoro_onnx":
            speakers = ["am_adam", "af_heart"]
        elif provider == "edge_tts":
            speakers = ["te-IN-MohanNeural", "te-IN-ShrutiNeural"] if language == "te" else ["en-US-AndrewNeural"]

    AUDITION_DIR.mkdir(parents=True, exist_ok=True)
    fn = PROVIDER_REGISTRY[provider]
    rows: list[dict[str, str]] = []

    print(f"\n[voice audition] Provider={provider} | Language={language} | Samples={len(speakers)}")
    for idx, speaker in enumerate(speakers, 1):
        out_wav = AUDITION_DIR / f"{idx:02d}_{language}_{provider}_{speaker}.wav"
        try:
            fn(text, out_wav, speaker, language, voices_cfg)
            status = "ready"
        except Exception as exc:
            status = f"error: {exc}"
        rows.append({"index": f"{idx:02d}", "speaker": speaker, "file": str(out_wav), "status": status})
        print(f"  [{idx:02d}] {speaker:<24} -> {out_wav.name} ({status})")

    return rows


def lock_voice(
    language: str,
    provider: str,
    voice: str,
    pace: float = 1.05,
) -> dict[str, Any]:
    """Permanently lock ONE voice for a language in config/voices.yaml (blocks silent Edge-TTS fallback)."""
    if provider not in PROVIDER_REGISTRY:
        raise ValueError(f"Unknown TTS provider {provider!r}. Available: {list(PROVIDER_REGISTRY)}")

    cfg_path = CONFIG_DIR / "voices.yaml"
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    langs = data.setdefault("languages", {})
    lang_entry = langs.setdefault(language, {})
    lang_entry["backend"] = provider
    lang_entry["default_voice"] = voice
    lang_entry["locked"] = True
    lang_entry["pace"] = round(float(pace), 2)

    cfg_path.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    print(
        f"[voice lock] LOCKED '{language}' -> {provider}/{voice} (pace={pace:.2f}) in {cfg_path}"
    )
    return lang_entry
