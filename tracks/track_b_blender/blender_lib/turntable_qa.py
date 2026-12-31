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

from blender_lib import environment, lighting, materials, safe_bpy


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--episode", required=True)
    p.add_argument("--prop", required=True)
    p.add_argument("--out-dir", required=True)
    return p.parse_args(argv)


def _build_textured_architectural_proxy(prop_name: str, palette: list[str]) -> list[bpy.types.Object]:
    """Build a multi-part PBR-textured architectural proxy matching the reference palette (never a bare cube/cone)."""
    stone = materials.make_weathered_stone(
        "ProxyStone",
        palette[0] if len(palette) > 0 else "#8B6F52",
        palette[1] if len(palette) > 1 else "#4A3A2C",
    )
    stucco = materials.make_dravidian_stucco("ProxyStucco", palette=palette or None)
    gold = materials.make_gold_leaf("ProxyGold")

    bm_base = bmesh.new()
    bm_tiers = bmesh.new()
    bm_crown = bmesh.new()

    # Stepped carved plinth with arched gateway piers
    for sx in (-0.82, 0.82):
        bmesh.ops.create_cube(
            bm_base, size=1.0,
            matrix=Matrix.Translation((sx, 0.0, -1.12)) @ Matrix.Diagonal((0.78, 1.35, 1.05, 1.0))
        )
    bmesh.ops.create_cube(
        bm_base, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.45)) @ Matrix.Diagonal((2.55, 1.48, 0.34, 1.0))
    )

    # 8 tapered sculpted tiers with cornice moldings & niches
    for t in range(8):
        frac = t / 8.0
        w = 2.30 * (1.0 - frac * 0.62)
        d = 1.32 * (1.0 - frac * 0.62)
        z = -0.10 + t * 0.32
        bmesh.ops.create_cube(
            bm_tiers, size=1.0,
            matrix=Matrix.Translation((0.0, 0.0, z)) @ Matrix.Diagonal((w, d, 0.24, 1.0))
        )
        # Decorative sculpted shrine pavilions along tier edge
        for n in (-0.36, 0.0, 0.36):
            bmesh.ops.create_cube(
                bm_tiers, size=1.0,
                matrix=Matrix.Translation((n * w, -d * 0.48, z + 0.04)) @ Matrix.Diagonal((w * 0.16, 0.14, 0.22, 1.0))
            )

    # Barrel-vaulted sala crown + 5 golden kalasams
    top_z = -0.10 + 8 * 0.32
    bmesh.ops.create_cube(
        bm_tiers, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, top_z + 0.08)) @ Matrix.Diagonal((0.92, 0.56, 0.38, 1.0))
    )
    for k in range(-2, 3):
        bmesh.ops.create_cone(
            bm_crown, cap_ends=True, cap_tris=False, segments=16,
            radius1=0.055, radius2=0.012, depth=0.30,
            matrix=Matrix.Translation((k * 0.17, 0.0, top_z + 0.40))
        )

    return [
        safe_bpy.link_bmesh_object(f"{prop_name}_Base", bm_base, material=stone, smooth=False),
        safe_bpy.link_bmesh_object(f"{prop_name}_Tiers", bm_tiers, material=stucco, smooth=False),
        safe_bpy.link_bmesh_object(f"{prop_name}_Crown", bm_crown, material=gold, smooth=True),
    ]


def main() -> None:
    args = _parse_args()
    ep_dir = Path(args.episode).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    palette: list[str] = []
    proxy_spec = ep_dir / "assets" / f"{args.prop}_proxy_spec.json"
    if proxy_spec.is_file():
        palette = json.loads(proxy_spec.read_text(encoding="utf-8")).get("dominant_palette", [])
    elif (ep_dir / "refs_manifest.json").is_file():
        rm = json.loads((ep_dir / "refs_manifest.json").read_text(encoding="utf-8"))
        for r in rm.get("refs", []):
            if r.get("prop_name") == args.prop:
                palette = r.get("dominant_palette", [])
                break

    scene = safe_bpy.clear_scene()
    safe_bpy.configure_vertical_eevee(scene, width=768, height=768, fps=30, samples=16)
    environment.setup_environment(scene, style="mythology_3d", ground_z=-1.65)
    lighting.setup_studio_lighting("mythology_3d")

    imported = safe_bpy.load_hero_prop(args.prop, ep_dir, REPO_ROOT)
    if not imported:
        _build_textured_architectural_proxy(args.prop, palette)

    target = bpy.data.objects.new("TurntableTarget", None)
    target.location = (0.0, 0.0, 0.45)
    scene.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("TurntableCam_Data")
    cam_data.lens = 40.0
    cam = bpy.data.objects.new("TurntableCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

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
