"""Zero-Key 3D Depth-Layered Reference Photo-Parallax Stage for real-world landmarks.

When `story_mode == "real"` and no exact `.glb` exists in `assets/hero_props/`, this module
replaces crude procedural box towers with a 3D depth-layered parallax stage inside Blender 5.3:
  - Layer 1 (Back): Live Poly Haven HDRI / physical sky + horizon mist (via environment.py).
  - Layer 2 (Mid-Back): High-res cleaned real reference photo cutout (`<prop>_clean.png`)
    mounted on a gently curved 3D relief card at true metric scale (35-48m), casting grounded
    shadows onto the 3D courtyard while keeping authentic reference colors luminous under AgX.
  - Layer 3 (Foreground / Active 3D): Real PBR stone courtyard + steps + wind-swaying 3D foliage
    so foreground characters, fire/embers, and trees separate with true 3D parallax depth.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

from blender_lib import cast_builders, live_motion, materials, safe_bpy


def generate_reference_cutout(ref_image_path: Path, out_png_path: Path) -> Path:
    """Create a transparent RGBA cutout removing connected sky/background pixels from a reference photo.

    Uses `rembg` when installed; otherwise falls back to a deterministic zero-key
    top-border connected sky-segmentation using Pillow + NumPy + SciPy.
    """
    out_png_path.parent.mkdir(parents=True, exist_ok=True)
    if out_png_path.is_file() and out_png_path.stat().st_mtime >= ref_image_path.stat().st_mtime:
        return out_png_path

    try:
        import rembg  # type: ignore

        raw = ref_image_path.read_bytes()
        cleaned = rembg.remove(raw)
        out_png_path.write_bytes(cleaned)
        return out_png_path
    except Exception:
        pass

    import numpy as np
    from PIL import Image
    from scipy import ndimage

    with Image.open(ref_image_path) as im:
        rgb_img = im.convert("RGB")
        # Cap max dimension at 1600px for crisp EEVEE texture + fast processing
        max_dim = 1600
        if max(rgb_img.size) > max_dim:
            rgb_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        arr = np.asarray(rgb_img, dtype=np.float32)

    h, w, _ = arr.shape
    # Sample top border strip (top 5% of image) to model sky chromaticity & luminance
    top_strip = arr[: max(6, int(h * 0.05)), :, :].reshape(-1, 3)
    sky_med = np.median(top_strip, axis=0)
    sky_std = np.maximum(np.std(top_strip, axis=0), 14.0)

    # Pixel brightness and saturation
    max_c = np.max(arr, axis=2)
    min_c = np.min(arr, axis=2)
    sat = (max_c - min_c) / np.maximum(max_c, 1.0)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

    # Normalized color distance from sampled sky median
    diff = (arr - sky_med.reshape(1, 1, 3)) / (sky_std.reshape(1, 1, 3) * 2.4 + 28.0)
    dist = np.sqrt(np.mean(diff * diff, axis=2))

    # Candidate sky pixels: close to top-border sky color, bright, and relatively unsaturated,
    # restricted to the upper 72% of the frame so ground/water reflections are never removed.
    sky_cand = (dist < 1.35) & (lum > 118.0) & (sat < 0.36)
    sky_cand[int(h * 0.72) :, :] = False

    # Keep ONLY components connected to the top edge (prevents holes inside the landmark)
    labeled, num_features = ndimage.label(sky_cand)
    top_labels = set(np.unique(labeled[0, :])) | set(np.unique(labeled[: max(4, int(h * 0.04)), 0])) | set(np.unique(labeled[: max(4, int(h * 0.04)), -1]))
    top_labels.discard(0)
    sky_mask = np.isin(labeled, list(top_labels)) if top_labels else np.zeros((h, w), dtype=bool)

    # Gently dilate sky mask by 1px to remove bright halo fringe, then feather alpha
    if np.any(sky_mask):
        sky_mask = ndimage.binary_dilation(sky_mask, iterations=1)
    alpha = (~sky_mask).astype(np.float32)
    alpha = ndimage.gaussian_filter(alpha, sigma=1.1)
    alpha = np.clip((alpha - 0.12) / 0.76, 0.0, 1.0)

    # Softly fade the very bottom 2% into the 3D ground plane for seamless transition
    fade_rows = max(4, int(h * 0.02))
    alpha[-fade_rows:, :] *= np.linspace(1.0, 0.85, fade_rows, dtype=np.float32).reshape(-1, 1)

    rgba = np.dstack([arr.astype(np.uint8), (alpha * 255.0).astype(np.uint8)])
    Image.fromarray(rgba, mode="RGBA").save(out_png_path)
    return out_png_path


def resolve_reference_image(episode_dir: Path, prop_name: str | None) -> Path | None:
    """Locate the primary reference photo for `prop_name` from `refs_manifest.json`."""
    manifest_path = episode_dir / "refs_manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    refs = data.get("refs") or []
    if not refs:
        return None
    chosen = next((r for r in refs if prop_name and r.get("prop_name") == prop_name), refs[0])
    local_path = chosen.get("local_path")
    if not local_path:
        return None
    p = Path(local_path)
    return p if p.is_file() else None


def resolve_reference_cutout_or_image(episode_dir: Path, prop_name: str | None) -> Path | None:
    """Locate pre-generated `<prop>_clean.png` cutout, or fall back to the raw reference photo."""
    stem = (prop_name or "").strip()
    if stem:
        clean = episode_dir / "refs" / f"{stem}_clean.png"
        if clean.is_file():
            return clean
    refs_dir = episode_dir / "refs"
    if refs_dir.is_dir():
        for cand in sorted(refs_dir.glob("*_clean.png")):
            return cand
    return resolve_reference_image(episode_dir, prop_name)


def prepare_episode_reference_cutout(episode_dir: Path, prop_name: str | None) -> Path | None:
    """Return path to `workspace/<id>/refs/<prop>_clean.png`, generating it if possible."""
    clean = resolve_reference_cutout_or_image(episode_dir, prop_name)
    if clean is not None and clean.name.endswith("_clean.png") and clean.is_file():
        return clean
    ref_path = resolve_reference_image(episode_dir, prop_name)
    if ref_path is None:
        return None
    stem = (prop_name or ref_path.stem).strip() or "hero_landmark"
    out_path = episode_dir / "refs" / f"{stem}_clean.png"
    try:
        return generate_reference_cutout(ref_path, out_path)
    except Exception:
        return ref_path


def _build_curved_relief_card(
    name: str,
    width_m: float,
    height_m: float,
    curve_arc_deg: float = 14.0,
    segments_x: int = 24,
    segments_z: int = 16,
    depth_bulge_m: float = 1.6,
) -> bpy.types.Object:
    """Create a subtly curved 3D relief surface with clean UVs grounded at Z=0."""
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    arc_rad = math.radians(max(1.0, curve_arc_deg))
    radius = (width_m * 0.5) / math.sin(arc_rad * 0.5)

    grid: list[list[bmesh.types.BMVert]] = []
    for iz in range(segments_z + 1):
        v = iz / float(segments_z)
        z = v * height_m
        row: list[bmesh.types.BMVert] = []
        for ix in range(segments_x + 1):
            u = ix / float(segments_x)
            ang = (u - 0.5) * arc_rad
            x = math.sin(ang) * radius
            # Gentle concave wrap + subtle center volumetric forward relief
            y_curve = (math.cos(ang) - math.cos(arc_rad * 0.5)) * radius
            center_weight = math.sin(u * math.pi) * math.sin(v * math.pi)
            y = y_curve - center_weight * depth_bulge_m
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for iz in range(segments_z):
        for ix in range(segments_x):
            v00 = grid[iz][ix]
            v10 = grid[iz][ix + 1]
            v11 = grid[iz + 1][ix + 1]
            v01 = grid[iz + 1][ix]
            face = bm.faces.new((v00, v10, v11, v01))
            face.smooth = True
            u0, u1 = ix / float(segments_x), (ix + 1) / float(segments_x)
            vv0, vv1 = iz / float(segments_z), (iz + 1) / float(segments_z)
            for loop, uv in zip(face.loops, ((u0, vv0), (u1, vv0), (u1, vv1), (u0, vv1))):
                loop[uv_layer].uv = uv

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _make_parallax_material(name: str, image_path: Path) -> bpy.types.Material:
    """PBR material for the reference relief card with alpha cutout and rich AgX color retention."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    if hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "CLIP"
        except Exception:
            pass
    if hasattr(mat, "surface_render_method"):
        try:
            mat.surface_render_method = "DITHERED"
        except Exception:
            pass

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(image_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    tex.extension = "CLIP"

    # Subtle contrast/saturation polish so the real photograph looks vivid under AgX
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 1.08
    hsv.inputs["Value"].default_value = 0.92

    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])

    # Gentle self-illumination keeps shadow sides legible while still receiving scene rim/sun light
    if "Emission Color" in bsdf.inputs:
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.28
    bsdf.inputs["Roughness"].default_value = 0.72
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.22

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_courtyard_foreground(
    art_direction: dict | None,
    ground_z: float = 0.0,
) -> list[bpy.types.Object]:
    """Build a real 3D PBR stone courtyard, low steps, and flanking masonry curbs in front of the card."""
    pal = (art_direction or {}).get("palette") or {}
    env_tones = pal.get("environment_tones") or ["#7A6F5E", "#5A5245"]
    stone_hex = env_tones[0] if env_tones else "#7A6F5E"
    trim_hex = env_tones[1] if len(env_tones) > 1 else "#5A5245"

    stone_mat = materials.make_weathered_stone(
        name="ParallaxCourtyard_Stone",
        color_a_hex=stone_hex,
        color_b_hex=trim_hex,
        roughness_base=0.82,
    )
    step_mat = materials.make_weathered_stone(
        name="ParallaxCourtyard_Steps",
        color_a_hex=trim_hex,
        color_b_hex="#3A342C",
        roughness_base=0.76,
    )

    objs: list[bpy.types.Object] = []
    # Main foreground plaza apron
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -14.0, ground_z - 0.15))
    plaza = bpy.context.active_object
    plaza.name = "Parallax_Courtyard_Plaza"
    plaza.scale = (44.0, 38.0, 0.30)
    plaza.data.materials.append(stone_mat)
    objs.append(plaza)

    # Three stepped foreground risers leading toward the monument
    for s_idx in range(3):
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(0.0, -3.5 + s_idx * 1.4, ground_z + 0.08 + s_idx * 0.14),
        )
        step = bpy.context.active_object
        step.name = f"Parallax_Step_{s_idx:02d}"
        step.scale = (26.0 - s_idx * 1.8, 2.2, 0.16)
        step.data.materials.append(step_mat)
        objs.append(step)

    # Low stone boundary pedestals flanking the foreground promenade
    for side in (-1.0, 1.0):
        bpy.ops.mesh.primitive_cube_add(
            size=1.0,
            location=(side * 9.5, -13.0, ground_z + 0.65),
        )
        curb = bpy.context.active_object
        curb.name = f"Parallax_Curb_{'L' if side < 0 else 'R'}"
        curb.scale = (1.1, 14.0, 1.3)
        curb.data.materials.append(step_mat)
        objs.append(curb)

    return objs


def build_reference_parallax_stage(
    episode_dir: Path,
    prop_name: str | None,
    target_height_m: float = 38.0,
    art_direction: dict | None = None,
    frame_start: int = 1,
    frame_end: int = 90,
    add_foreground_foliage: bool = True,
) -> dict[str, object] | None:
    """Build the 3D Depth-Layered Photo-Parallax Set for a real-world landmark.

    Returns stage metadata dict (including `card_height_m`, `card_width_m`, `cutout_path`)
    or `None` if no reference image is available.
    """
    cutout_path = prepare_episode_reference_cutout(episode_dir, prop_name)
    if cutout_path is None or not cutout_path.is_file():
        return None

    img = bpy.data.images.load(str(cutout_path), check_existing=True)
    img_w, img_h = int(img.size[0]), int(img.size[1])
    aspect = img_w / max(1.0, float(img_h)) if img_w > 0 and img_h > 0 else 0.75
    card_h = max(24.0, min(48.0, float(target_height_m)))
    card_w = card_h * aspect

    card = _build_curved_relief_card(
        name=f"HeroParallax_{prop_name or 'landmark'}",
        width_m=card_w,
        height_m=card_h,
        curve_arc_deg=14.0,
        depth_bulge_m=1.5,
    )
    # Position mid-back behind the foreground courtyard (Y = +6.5m), grounded at Z = 0
    card.location = (0.0, 6.5, 0.0)
    card_mat = _make_parallax_material(f"ParallaxMat_{prop_name or 'landmark'}", cutout_path)
    card.data.materials.append(card_mat)

    _build_courtyard_foreground(art_direction=art_direction, ground_z=0.0)

    # Flanking 3D foreground wind-swaying foliage for true parallax separation & live scene motion
    if add_foreground_foliage:
        tree_positions = [(-11.8, -9.5, 1.05), (12.2, -10.2, 1.12)]
        for t_idx, (tx, ty, sc) in enumerate(tree_positions):
            t_objs = cast_builders.build_foliage_tree(
                name=f"Tree_Parallax_{t_idx:02d}",
                kind="tropical",
                location=(tx, ty, 0.0),
                scale=sc,
            )
            if t_objs:
                live_motion.apply_wind_sway(
                    t_objs[0],
                    frame_start=frame_start,
                    frame_end=frame_end,
                    strength_deg=3.0,
                    seed=t_idx + 1,
                )

    print(
        f"[ref_parallax] Built 3D depth-layered parallax stage ({card_w:.1f}m x {card_h:.1f}m) "
        f"from {cutout_path.name}"
    )
    return {
        "mode": "reference_parallax_3d",
        "cutout_path": str(cutout_path),
        "card_width_m": round(card_w, 2),
        "card_height_m": round(card_h, 2),
    }
