"""Shared path, config, FFmpeg, and Blender resolution helpers."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"
SCRIPTS_DIR = REPO_ROOT / "scripts"
WORKSPACE_DIR = REPO_ROOT / "workspace"
ASSETS_DIR = REPO_ROOT / "assets"
COMMON_ASSETS_DIR = REPO_ROOT / "common-assets"
OUTPUT_DIR = REPO_ROOT / "output"
MODELS_DIR = REPO_ROOT / "models"
REMOTION_DIR = REPO_ROOT / "tracks" / "track_a_remotion"
ACTIVE_EPISODE_DIR = REMOTION_DIR / "public" / "active_episode"
EPISODES_DIR = REMOTION_DIR / "public" / "episodes"
BLENDER_LIB_DIR = REPO_ROOT / "tracks" / "track_b_blender" / "blender_lib"

load_dotenv(REPO_ROOT / ".env")


def load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def validate_episode_id(episode_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", episode_id):
        raise ValueError(f"Invalid episode ID: {episode_id!r}")


def ensure_episode_workspace(episode_id: str) -> Path:
    ep_dir = WORKSPACE_DIR / episode_id
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "beats").mkdir(exist_ok=True)
    (ep_dir / "qa_stills").mkdir(exist_ok=True)
    return ep_dir


def resolve_ffmpeg() -> str:
    """Resolve ffmpeg binary from env, PATH, or Remotion's bundled compositor."""
    env_path = os.getenv("FFMPEG_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path

    found = shutil.which("ffmpeg")
    if found:
        return found

    remotion_compositor = (
        REMOTION_DIR / "node_modules" / "@remotion"
    )
    if remotion_compositor.exists():
        for candidate in remotion_compositor.rglob("ffmpeg.exe"):
            return str(candidate)
        for candidate in remotion_compositor.rglob("ffmpeg"):
            if candidate.is_file():
                return str(candidate)

    raise FileNotFoundError(
        "FFmpeg not found. Install FFmpeg on PATH, set FFMPEG_PATH in .env, "
        "or ensure tracks/track_a_remotion/node_modules is installed."
    )


def resolve_ffprobe() -> str:
    """Resolve ffprobe binary from PATH or alongside resolved ffmpeg."""
    found = shutil.which("ffprobe")
    if found:
        return found

    ffmpeg_path = Path(resolve_ffmpeg())
    sibling = ffmpeg_path.with_name(
        "ffprobe.exe" if ffmpeg_path.suffix.lower() == ".exe" else "ffprobe"
    )
    if sibling.is_file():
        return str(sibling)

    raise FileNotFoundError("ffprobe not found alongside ffmpeg or on PATH.")


def resolve_blender() -> str:
    """Resolve Blender 5.3+ executable from BLENDER_PATH, PATH, or Program Files."""
    env_path = os.getenv("BLENDER_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path

    found = shutil.which("blender")
    if found:
        return found

    win_base = Path(r"C:\Program Files\Blender Foundation")
    if win_base.exists():
        candidates = sorted(win_base.glob("Blender */blender.exe"), reverse=True)
        if candidates:
            return str(candidates[0])

    raise FileNotFoundError(
        "Blender executable not found. Set BLENDER_PATH in .env or add blender to PATH."
    )


def probe_media_duration(media_path: Path) -> float:
    """Return media duration in seconds using ffprobe."""
    ffprobe = resolve_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def run_cmd(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=merged_env,
        capture_output=True,
        text=True,
        check=check,
    )
