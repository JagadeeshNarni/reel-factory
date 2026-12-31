"""Headless Blender 5.3 single-process batch GLB converter and catalog metadata prober.

Usage:
  blender --background --factory-startup --python asset_convert_and_probe.py -- --convert-jobs jobs.json
  blender --background --factory-startup --python asset_convert_and_probe.py -- --probe-catalog assets/asset_catalog.json --max-probe 60
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--convert-jobs", default=None, help="JSON list of {src, dst} conversion jobs")
    p.add_argument("--probe-catalog", default=None, help="Path to assets/asset_catalog.json to enrich")
    p.add_argument("--max-probe", type=int, default=80, help="Max assets to probe in one pass")
    return p.parse_args(argv)


def _clear_all() -> None:
    for col in (
        bpy.data.objects,
        bpy.data.meshes,
        bpy.data.armatures,
        bpy.data.materials,
        bpy.data.images,
        bpy.data.actions,
        bpy.data.lights,
        bpy.data.cameras,
    ):
        for item in list(col):
            try:
                col.remove(item, do_unlink=True)
            except Exception:
                pass


def _import_file(src: Path) -> bool:
    ext = src.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(src))
        return True
    if ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(src))
        return True
    if ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=str(src))
        else:
            bpy.ops.import_scene.obj(filepath=str(src))
        return True
    return False


def _run_convert_jobs(jobs_path: Path) -> None:
    jobs = json.loads(jobs_path.read_text(encoding="utf-8"))
    results: list[dict] = []
    ok = 0
    failed = 0

    for idx, job in enumerate(jobs, 1):
        src = Path(job["src"])
        dst = Path(job["dst"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        _clear_all()
        try:
            if not _import_file(src):
                raise RuntimeError(f"Unsupported extension: {src.suffix}")
            bpy.ops.export_scene.gltf(
                filepath=str(dst),
                export_format="GLB",
                export_materials="EXPORT",
                export_image_format="AUTO",
            )
            ok += 1
            results.append({"src": str(src), "dst": str(dst), "status": "ok"})
        except Exception as exc:
            failed += 1
            results.append({"src": str(src), "dst": str(dst), "status": f"error: {exc}"})
        if idx % 50 == 0 or idx == len(jobs):
            print(f"[blender_convert] Progress {idx}/{len(jobs)} (ok={ok}, failed={failed})")

    out_report = jobs_path.with_name(jobs_path.stem + "_results.json")
    out_report.write_text(json.dumps(results, indent=2), encoding="utf-8")


def _probe_bounds() -> tuple[list[float], bool, bool]:
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    found_mesh = False
    has_rig = False

    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            has_rig = True
        if obj.type == "MESH":
            found_mesh = True
            for corner in obj.bound_box:
                wc = obj.matrix_world @ Vector(corner)
                min_v.x = min(min_v.x, wc.x)
                min_v.y = min(min_v.y, wc.y)
                min_v.z = min(min_v.z, wc.z)
                max_v.x = max(max_v.x, wc.x)
                max_v.y = max(max_v.y, wc.y)
                max_v.z = max(max_v.z, wc.z)

    dims = (
        [round(max_v.x - min_v.x, 3), round(max_v.y - min_v.y, 3), round(max_v.z - min_v.z, 3)]
        if found_mesh
        else [0.0, 0.0, 0.0]
    )
    has_anim = len(bpy.data.actions) > 0
    return dims, has_rig, has_anim


def _run_probe_catalog(catalog_path: Path, max_probe: int) -> None:
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    repo_root = catalog_path.parent.parent
    probed = 0

    for item in data.get("assets", []):
        if probed >= max_probe:
            break
        if item.get("format") not in ("glb", "gltf", "fbx"):
            continue
        if "dimensions_xyz" in item:
            continue
        src = repo_root / item["relative_path"]
        if not src.is_file():
            continue
        _clear_all()
        try:
            _import_file(src)
            dims, has_rig, has_anim = _probe_bounds()
            item["dimensions_xyz"] = dims
            item["has_rig"] = has_rig
            item["has_animations"] = has_anim
            probed += 1
        except Exception:
            continue

    catalog_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"[blender_probe] Probed {probed} asset(s) in {catalog_path}")


def main() -> None:
    args = _parse_args()
    if args.convert_jobs:
        _run_convert_jobs(Path(args.convert_jobs))
    if args.probe_catalog:
        _run_probe_catalog(Path(args.probe_catalog), args.max_probe)


if __name__ == "__main__":
    main()
