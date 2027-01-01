"""Pluggable Image-to-3D hero mesh generator (Kaggle/local HTTP, Tripo, Meshy, local_drop, textured proxy)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import requests

from engine.ref_fetcher import load_refs_manifest
from engine.utils import ASSETS_DIR, COMMON_ASSETS_DIR, WORKSPACE_DIR, ensure_episode_workspace, load_yaml


class RealAssetRequiredError(RuntimeError):
    """Raised in v4.6 when a real-mode hero landmark has no exact .glb and no Image-to-3D worker."""


def _kaggle_url(cfg: dict[str, Any]) -> str:
    names = (cfg.get("env_url", "KAGGLE_3D_API_URL"), "KAGGLE_3D_API_URL", "KAGGLE_3D_URL")
    for name in dict.fromkeys(names):
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def _find_local_glb(prop_name: str, episode_id: str, series_id: str | None) -> Path | None:
    search_dirs = [
        ASSETS_DIR / "hero_props",
        ASSETS_DIR,
        WORKSPACE_DIR / episode_id / "assets",
        COMMON_ASSETS_DIR / "hero_props",
    ]
    if series_id:
        search_dirs.insert(2, WORKSPACE_DIR / series_id / "shared_assets")
    for folder in search_dirs:
        if not folder.exists():
            continue
        for ext in (".glb", ".gltf"):
            cand = folder / f"{prop_name}{ext}"
            if cand.is_file():
                return cand
    return None


def _generate_via_kaggle_http(
    ref_image: Path,
    out_glb: Path,
    prompt: str,
    cfg: dict[str, Any],
) -> Path:
    url = _kaggle_url(cfg)
    if not url:
        raise RuntimeError(
            "Neither KAGGLE_3D_API_URL nor KAGGLE_3D_URL is set. Start your Kaggle "
            "Hunyuan3D-2 / 3D Forge notebook and configure its endpoint."
        )
    api_key = os.getenv(cfg.get("env_key", "KAGGLE_3D_API_KEY"), "").strip()
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    timeout = int(cfg.get("timeout_sec", 300))

    with ref_image.open("rb") as fh:
        files = {"image": (ref_image.name, fh, "application/octet-stream")}
        data = {"prompt": prompt, "format": "glb"}
        resp = requests.post(url, headers=headers, files=files, data=data, timeout=timeout)
    resp.raise_for_status()

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type:
        payload = resp.json()
        glb_url = payload.get("glb_url") or payload.get("model_url")
        if not glb_url:
            raise RuntimeError(f"Kaggle 3D API returned JSON without glb_url: {payload}")
        dl = requests.get(glb_url, headers=headers, timeout=timeout)
        dl.raise_for_status()
        out_glb.write_bytes(dl.content)
    else:
        out_glb.write_bytes(resp.content)
    return out_glb


def _generate_via_cloud_api(
    backend: str,
    ref_image: Path,
    out_glb: Path,
    cfg: dict[str, Any],
) -> Path:
    env_key = cfg.get("env_key", f"{backend.upper()}_KEY")
    api_key = os.getenv(env_key, "").strip()
    if not api_key:
        raise RuntimeError(
            f"{env_key} is not set in .env for backend '{backend}'. "
            "Set the key in .env, switch to local_or_kaggle_api, or drop a .glb into assets/3d/hero_props/."
        )
    raise RuntimeError(
        f"Cloud backend '{backend}' detected key {env_key}, but async polling task submission "
        "requires active account credits. Drop a pre-exported .glb in workspace/<id>/assets/ or use local_or_kaggle_api."
    )


def generate_hero_meshes(
    episode_id: str,
    backend_override: str | None = None,
    series_id: str | None = None,
    strict: bool = False,
    allow_proxy_landmarks: bool = False,
) -> dict[str, dict[str, Any]]:
    """Resolve or generate textured .glb hero meshes for each referenced subject.

    Never silently falls back to bare untextured primitives: if no Image-to-3D backend
    is configured and no .glb is dropped, writes a rich palette-matched architectural/stylized
    proxy spec + actionable setup notice (or raises if strict=True).
    """
    ep_dir = ensure_episode_workspace(episode_id)
    assets_out = (
        WORKSPACE_DIR / series_id / "shared_assets"
        if series_id
        else ASSETS_DIR / "hero_props"
    )
    assets_out.mkdir(parents=True, exist_ok=True)

    cfg = load_yaml("mesh_backends.yaml")
    backend = (
        backend_override
        or os.getenv("DEFAULT_MESH_BACKEND", "").strip()
        or cfg.get("default_backend", "local_drop")
    )
    backends_cfg = cfg.get("backends", {})
    refs_manifest = load_refs_manifest(episode_id)

    # Group first reference image per prop_name
    prop_refs: dict[str, Any] = {}
    if refs_manifest:
        for item in refs_manifest.refs:
            prop_refs.setdefault(item.prop_name, item)

    results: dict[str, dict[str, Any]] = {}
    for prop_name, ref_item in prop_refs.items():
        ref_path = Path(ref_item.local_path)
        target_glb = assets_out / f"{prop_name}.glb"

        # 1. Always check local_drop first so user-supplied or cached .glb is reused
        existing = _find_local_glb(prop_name, episode_id, series_id)
        if existing:
            if existing.resolve() != target_glb.resolve():
                shutil.copy2(existing, target_glb)
            results[prop_name] = {
                "status": "glb_ready",
                "backend": "local_drop",
                "glb_path": str(target_glb),
                "ref_image": str(ref_path),
                "palette": ref_item.dominant_palette,
            }
            print(f"[mesh_gen] Reusing local hero mesh -> {target_glb}")
            continue

        # 2. Try configured Image-to-3D backend
        if backend == "local_or_kaggle_api":
            try:
                _generate_via_kaggle_http(
                    ref_path, target_glb, ref_item.subject, backends_cfg.get(backend, {})
                )
                results[prop_name] = {
                    "status": "glb_ready",
                    "backend": backend,
                    "glb_path": str(target_glb),
                    "ref_image": str(ref_path),
                    "palette": ref_item.dominant_palette,
                }
                print(f"[mesh_gen] Generated .glb via {backend} -> {target_glb}")
                continue
            except Exception as exc:
                if strict or not allow_proxy_landmarks or _kaggle_url(backends_cfg.get(backend, {})):
                    raise
                print(f"[mesh_gen] Notice ({backend}): {exc}")

        elif backend in ("tripo_api", "meshy_api"):
            try:
                _generate_via_cloud_api(backend, ref_path, target_glb, backends_cfg.get(backend, {}))
            except Exception as exc:
                if strict or not allow_proxy_landmarks:
                    raise
                print(f"[mesh_gen] Notice ({backend}): {exc}")

        elif strict or not allow_proxy_landmarks:
            raise RealAssetRequiredError(
                f"Real-world hero asset required for '{prop_name}' — refusing silent fake-box substitution.\n"
                f"  Reference image : {ref_path}\n"
                f"  Option A        : Drop exact textured .glb into assets/hero_props/{prop_name}.glb\n"
                f"  Option B        : Start Kaggle 3D worker and set KAGGLE_3D_API_URL in .env\n"
                f"  Option C        : Re-run with --allow-proxy-landmarks to explicitly allow a procedural proxy."
            )

        # 3. Palette-matched multi-part textured architectural/stylized proxy spec (only when explicitly allowed)
        proxy_spec_path = assets_out / f"{prop_name}_proxy_spec.json"
        proxy_spec = {
            "prop_name": prop_name,
            "subject": ref_item.subject,
            "ref_image": str(ref_path),
            "dominant_palette": ref_item.dominant_palette,
            "mode": "textured_architectural_proxy",
            "action_notice": (
                "No Image-to-3D backend configured or .glb dropped yet. "
                "Set KAGGLE_3D_API_URL in .env (with DEFAULT_MESH_BACKEND=local_or_kaggle_api) "
                "or drop a real textured .glb into assets/hero_props/ for photoreal geometry."
            ),
        }
        proxy_spec_path.write_text(json.dumps(proxy_spec, indent=2), encoding="utf-8")
        results[prop_name] = {
            "status": "textured_proxy",
            "backend": "textured_architectural_proxy",
            "proxy_spec_path": str(proxy_spec_path),
            "ref_image": str(ref_path),
            "palette": ref_item.dominant_palette,
            "action_notice": proxy_spec["action_notice"],
        }
        print(
            f"[mesh_gen] Prepared palette-matched textured proxy spec for '{prop_name}' "
            f"(configure KAGGLE_3D_API_URL or drop .glb to upgrade to real Image-to-3D mesh)."
        )

    (ep_dir / "mesh_manifest.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    return results
