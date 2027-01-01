"""v5.0 Subtle Cinema Soundscape & BGM Mixer (assets/audio/ -> common-assets/audio/ -> procedural pad)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from engine.utils import ASSETS_DIR, COMMON_ASSETS_DIR


def find_bgm_track(preferred_name: str | None = None, exclude_paths: set[Path] | None = None) -> Path | None:
    """Resolve reusable BGM from video-specific assets/audio/bgm/ first, then common-assets/audio/bgm/."""
    excluded = {p.resolve() for p in (exclude_paths or set())}
    search_dirs = [
        ASSETS_DIR / "audio" / "bgm", ASSETS_DIR / "bgm",
        COMMON_ASSETS_DIR / "audio" / "bgm", COMMON_ASSETS_DIR / "audio",
    ]
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        files = sorted(
            f for f in folder.iterdir()
            if f.is_file()
            and f.suffix.lower() in (".wav", ".mp3", ".m4a", ".ogg")
            and f.resolve() not in excluded
            and not any(tok in f.stem.lower() for tok in ("voice", "narration", "master_audio"))
        )
        if not files:
            continue
        if preferred_name:
            for f in files:
                if preferred_name.lower() in f.stem.lower():
                    return f
        return files[0]
    return None


def find_sfx(cue: str | None) -> Path | None:
    if not cue:
        return None
    for folder in (ASSETS_DIR / "audio" / "sfx", ASSETS_DIR / "audio", ASSETS_DIR / "sfx",
                   COMMON_ASSETS_DIR / "audio" / "sfx", COMMON_ASSETS_DIR / "audio"):
        for ext in (".wav", ".mp3", ".ogg"):
            candidate = folder / f"{cue}{ext}"
            if candidate.is_file():
                return candidate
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


def build_soundscape(voice_wav: Path, beats: list, out_dir: Path, cfg: dict) -> tuple[Path, list[str]]:
    """Create separate stems and master the mix; Edge synthesis itself requires internet."""
    from scipy.ndimage import uniform_filter1d
    from scipy.signal import resample_poly
    from math import gcd
    from engine.utils import resolve_ffmpeg, run_cmd

    voice_path = out_dir / "voice_stem.wav"
    run_cmd([resolve_ffmpeg(), "-y", "-loglevel", "error", "-i", str(voice_wav),
             "-af", "highpass=f=80,equalizer=f=3000:t=q:w=1.2:g=2.5,acompressor=threshold=0.1:ratio=2",
             str(voice_path)])
    voice, sr = sf.read(str(voice_path), dtype="float32")
    if voice.ndim > 1:
        voice = voice.mean(axis=1)
    if len(voice) == 0:
        raise ValueError("Narration is empty")
    bgm_path = find_bgm_track()
    music_path = out_dir / "music_stem.wav"
    used = []
    if bgm_path:
        music, music_sr = sf.read(str(bgm_path), dtype="float32")
        if music.ndim > 1:
            music = music.mean(axis=1)
        if not len(music):
            raise ValueError(f"Empty music track: {bgm_path}")
        if music_sr != sr:
            g = gcd(sr, music_sr)
            music = resample_poly(music, sr // g, music_sr // g).astype(np.float32)
        music = np.tile(music, (len(voice) + len(music) - 1) // len(music))[:len(voice)]
        used.append(str(bgm_path))
    else:
        generate_subtle_ambient_pad(len(voice) / sr, music_path, sample_rate=sr, duck_db=0)
        music, _ = sf.read(str(music_path), dtype="float32")
        used.append("procedural ambient pad")
    music_rms = float(np.sqrt(np.mean(music ** 2)))
    envelope = np.sqrt(np.maximum(0, uniform_filter1d(
        voice ** 2, size=max(1, int(sr * float(cfg["speech_envelope_ms"]) / 1000))
    )))
    speech = envelope > float(cfg["duck_threshold"])
    voice_rms = float(np.sqrt(np.mean(voice[speech] ** 2))) if speech.any() else 0.0
    if music_rms <= 0 or voice_rms <= 0:
        raise ValueError("Music or speech contains no measurable signal")
    target_gain = voice_rms * 10 ** (float(cfg.get("bgm_volume_db", -20)) / 20) / music_rms
    duck_gain = uniform_filter1d(
        np.where(speech, 1.0, 10 ** (float(cfg["pause_bgm_gain_db"]) / 20)).astype(np.float32),
        size=max(1, int(sr * float(cfg["duck_release_ms"]) / 1000)),
    )
    music = music * target_gain * duck_gain
    sf.write(str(music_path), music, sr, subtype="FLOAT")
    sfx = np.zeros_like(voice)
    if cfg.get("enable_beat_transitions", False):
        for beat in beats[1:]:
            cue = make_whoosh_sfx(sample_rate=sr)
            pos = max(0, min(len(sfx), int(beat.start_sec * sr)))
            n = min(len(cue), len(sfx) - pos)
            sfx[pos:pos+n] += cue[:n]
            if beat.emotion == "dramatic_reveal":
                riser = make_riser_sfx(sample_rate=sr)
                end = max(0, min(len(sfx), int(beat.start_sec * sr)))
                start = max(0, end - len(riser))
                sfx[start:end] += riser[len(riser) - (end - start):]
    for beat in beats:
        sfx_path = find_sfx(getattr(beat, "sfx_cue", None))
        if sfx_path is None:
            continue
        cue, cue_sr = sf.read(str(sfx_path), dtype="float32")
        if cue.ndim > 1:
            cue = cue.mean(axis=1)
        if cue_sr != sr:
            g = gcd(sr, cue_sr)
            cue = resample_poly(cue, sr // g, cue_sr // g).astype(np.float32)
        pos = max(0, min(len(sfx), int(beat.start_sec * sr)))
        n = min(len(cue), len(sfx) - pos)
        sfx[pos:pos+n] += cue[:n] * 10 ** (float(cfg.get("sfx_volume_db", -8)) / 20)
        used.append(str(sfx_path))
    sf.write(str(out_dir / "sfx_stem.wav"), sfx, sr, subtype="FLOAT")
    premix = out_dir / "premix.wav"
    sf.write(str(premix), voice + music + sfx, sr, subtype="FLOAT")
    master = out_dir / "master_audio.wav"
    run_cmd([resolve_ffmpeg(), "-y", "-loglevel", "error", "-i", str(premix),
             "-af", f"loudnorm=I={cfg['target_lufs']}:TP={cfg['true_peak_db']}:LRA={cfg['lra']}",
             "-ar", "48000", "-ac", "2", str(master)])
    return master, used
