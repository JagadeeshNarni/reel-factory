"""Headless Blender 5.3 4-angle turntable renderer for Real-vs-3D Asset QA."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix

THIS_DIR = Path(__file__).resolve().parent
TRACK_B_ROOT = THIS_DIR.parent
REPO_ROOT = TRACK_B_ROOT.parent.parent
if str(TRACK_B_ROOT) not in sys.path:
    sys.path.insert(0, str(TRACK_B_ROOT))

from blender_lib import environment, lighting, materials, ref_parallax, safe_bpy, structures


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--episode", required=True)
    p.add_argument("--prop", required=True)
    p.add_argument("--out-dir", required=True)
    return p.parse_args(argv)


def _build_textured_proxy(prop_name: str, palette: list[str], art_direction: dict, reference_profile: dict | None) -> list[bpy.types.Object]:
    """Build a multi-part PBR-textured parametric landmark proxy matching the reference palette."""
    return structures.build_parametric_landmark(
        location=(0.0, 0.0, 0.0),
        target_height_m=4.2,
        palette=palette or None,
        prefix=prop_name,
        art_direction=art_direction,
        reference_profile=reference_profile,
    )


def main() -> None:
    args = _parse_args()
    ep_dir = Path(args.episode).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    palette: list[str] = []
    proxy_spec = safe_bpy.load_proxy_spec(ep_dir, args.prop)
    if proxy_spec:
        palette = proxy_spec.get("dominant_palette", [])
    elif (ep_dir / "refs_manifest.json").is_file():
        rm = json.loads((ep_dir / "refs_manifest.json").read_text(encoding="utf-8"))
        for r in rm.get("refs", []):
            if r.get("prop_name") == args.prop:
                palette = r.get("dominant_palette", [])
                break

    scene = safe_bpy.clear_scene()
    safe_bpy.configure_vertical_eevee(scene, width=768, height=768, fps=30, samples=16)
    environment.setup_environment(scene, ground_z=0.0, repo_root=REPO_ROOT)
    lighting.setup_studio_lighting()

    imported = safe_bpy.load_hero_prop(args.prop, ep_dir, REPO_ROOT)
    parallax_info = None
    if not imported:
        art_path = ep_dir / "art_direction.json"
        art_direction = json.loads(art_path.read_text(encoding="utf-8")) if art_path.is_file() else {}
        brief_path = ep_dir / "story_brief.json"
        story_mode = (
            json.loads(brief_path.read_text(encoding="utf-8")).get("mode", "real")
            if brief_path.is_file()
            else "real"
        )
        if story_mode == "real" and ref_parallax.resolve_reference_cutout_or_image(ep_dir, args.prop):
            parallax_info = ref_parallax.build_reference_parallax_stage(
                episode_dir=ep_dir,
                prop_name=args.prop,
                target_height_m=38.0,
                art_direction=art_direction,
                add_foreground_foliage=True,
            )
        if parallax_info is None:
            _build_textured_proxy(args.prop, palette, art_direction, proxy_spec.get("reference_profile"))

    target = bpy.data.objects.new("TurntableTarget", None)
    if parallax_info is not None:
        ch = float(parallax_info["card_height_m"])
        target.location = (0.0, 5.0, ch * 0.48)
    else:
        target.location = (0.0, 0.0, 2.1)
    scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("TurntableCam_Data")
    cam_data.lens = 35.0 if parallax_info is not None else 40.0
    cam = bpy.data.objects.new("TurntableCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    if parallax_info is not None:
        views = {
            "front": (0.0, -34.0, 14.0),
            "three_quarter": (-6.0, -33.0, 13.0),
            "side": (6.0, -33.0, 13.0),
            "hero": (-3.0, -28.0, 6.5),
        }
    else:
        views = {
            "front": (0.0, -5.8, 0.9),
            "three_quarter": (4.2, -4.4, 1.4),
            "side": (5.8, 0.0, 0.9),
            "hero": (-3.6, -4.8, 0.15),
        }

    img = scene.render.image_settings
    if hasattr(img, "media_type"):
        try:
            img.media_type = "IMAGE"
        except Exception:
            pass
    img.file_format = "PNG"

    for name, loc in views.items():
        cam.location = loc
        out_path = out_dir / f"{args.prop}_{name}.png"
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print(f"[turntable_qa] Rendered {name} -> {out_path}")


if __name__ == "__main__":
    main()
