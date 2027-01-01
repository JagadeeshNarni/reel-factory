"""v5.0 Subtle Cinema Soundscape & BGM Mixer (assets/audio/ -> common-assets/audio/ -> procedural pad)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from engine.utils import ASSETS_DIR, COMMON_ASSETS_DIR


def find_bgm_track(preferred_name: str | None = None) -> Path | None:
    """Resolve reusable BGM from video-specific assets/audio/ first, then common-assets/audio/."""
    search_dirs = [ASSETS_DIR / "audio", COMMON_ASSETS_DIR / "audio"]
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        files = sorted(
            f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in (".wav", ".mp3", ".m4a", ".ogg")
        )
        if not files:
            continue
        if preferred_name:
            for f in files:
                if preferred_name.lower() in f.stem.lower():
                    return f
        return files[0]
    return None


def generate_subtle_ambient_pad(
    duration_sec: float,
    out_wav: Path,
    sample_rate: int = 24000,
    duck_db: float = -21.0,
) -> Path:
    """Generate a clean, subtle, topic-agnostic warm ambient harmonic bed (no dead silence)."""
    n = max(1, int(duration_sec * sample_rate))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float32)

    # Gentle warm fifth chord drone with slow breathing amplitude modulation
    env = 0.72 + 0.28 * np.sin(2.0 * np.pi * 0.12 * t)
    fade_len = min(n // 6, int(sample_rate * 0.8))
    if fade_len > 1:
        env[:fade_len] *= np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
        env[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)

    pad = (
        0.55 * np.sin(2.0 * np.pi * 110.0 * t)
        + 0.30 * np.sin(2.0 * np.pi * 165.0 * t)
        + 0.15 * np.sin(2.0 * np.pi * 220.0 * t)
    ) * env
    gain = float(10.0 ** (duck_db / 20.0))
    pad = np.clip(pad * gain, -0.95, 0.95).astype(np.float32)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_wav), pad, sample_rate, subtype="PCM_16")
    return out_wav


def make_whoosh_sfx(duration_sec: float = 0.35, sample_rate: int = 24000, gain_db: float = -18.0) -> np.ndarray:
    """Soft noise-sweep transition whoosh SFX for scene cuts."""
    n = max(1, int(duration_sec * sample_rate))
    t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
    rng = np.random.default_rng(7)
    noise = rng.normal(0.0, 1.0, n).astype(np.float32)
    env = np.sin(np.pi * t) ** 1.8
    # Simple moving-average smooth sweep
    kernel = np.ones(11, dtype=np.float32) / 11.0
    smooth = np.convolve(noise, kernel, mode="same")
    return smooth * env * float(10.0 ** (gain_db / 20.0))


def make_riser_sfx(duration_sec: float = 0.75, sample_rate: int = 24000, gain_db: float = -19.0) -> np.ndarray:
    """Subtle low-frequency cinematic riser right before shock_twist reveals."""
    n = max(1, int(duration_sec * sample_rate))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float32)
    freq = np.linspace(55.0, 180.0, n, dtype=np.float32)
    phase = 2.0 * np.pi * np.cumsum(freq) / float(sample_rate)
    env = (t / max(1e-4, duration_sec)) ** 2.2
    fade_out = max(1, int(0.06 * sample_rate))
    env[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    return np.sin(phase).astype(np.float32) * env * float(10.0 ** (gain_db / 20.0))


def apply_studio_voice_eq(in_wav: Path, out_wav: Path) -> Path:
    """Apply subtle creator-mic presence EQ (80Hz highpass + 3kHz lift) via FFmpeg,
    falling back gracefully to numpy peak/RMS leveling when using Remotion's stripped ffmpeg."""
    import subprocess
    from engine.utils import resolve_ffmpeg

    cmd = [
        resolve_ffmpeg(), "-y", "-loglevel", "error",
        "-i", str(in_wav),
        "-af", "highpass=f=80,equalizer=f=3000:t=q:w=1.2:g=2.5,loudnorm=I=-14:TP=-1.5:LRA=11",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, check=False)
    if res.returncode == 0 and out_wav.is_file():
        return out_wav
    # Clean numpy RMS leveling fallback (targets ~ -16 dBFS speech RMS, peak-capped at -1 dBFS)
    data, sr = sf.read(str(in_wav), dtype="float32")
    rms = float(np.sqrt(np.mean(data ** 2))) if len(data) else 0.0
    if rms > 1e-5:
        gain = min(4.0, 0.16 / rms)
        data = np.clip(data * gain, -0.89, 0.89).astype(np.float32)
    sf.write(str(out_wav), data, sr, subtype="PCM_16")
    return out_wav


def mix_voice_with_bgm(
    voice_wav: Path,
    out_wav: Path,
    bgm_wav: Path | None = None,
    duck_db: float = -21.0,
) -> Path:
    """Mix voiceover cleanly with ducked ambient BGM pad."""
    voice, sr = sf.read(str(voice_wav), dtype="float32")
    if voice.ndim > 1:
        voice = voice.mean(axis=1)
    dur = len(voice) / float(sr)

    if bgm_wav is None or not bgm_wav.is_file():
        tmp_pad = out_wav.with_name(f"{out_wav.stem}_pad.wav")
        generate_subtle_ambient_pad(dur, tmp_pad, sample_rate=sr, duck_db=duck_db)
        bed, _ = sf.read(str(tmp_pad), dtype="float32")
    else:
        bed, bed_sr = sf.read(str(bgm_wav), dtype="float32")
        if bed.ndim > 1:
            bed = bed.mean(axis=1)
        if len(bed) < len(voice):
            reps = (len(voice) // max(1, len(bed))) + 1
            bed = np.tile(bed, reps)[: len(voice)]
        else:
            bed = bed[: len(voice)]
        bed *= float(10.0 ** (duck_db / 20.0))

    if len(bed) < len(voice):
        bed = np.pad(bed, (0, len(voice) - len(bed)))
    else:
        bed = bed[: len(voice)]

    mixed = np.clip(voice + bed, -0.98, 0.98).astype(np.float32)
    sf.write(str(out_wav), mixed, sr, subtype="PCM_16")
    return out_wav
