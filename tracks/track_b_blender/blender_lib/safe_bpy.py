"""Headless-safe Blender 5.3 helpers using bpy.data & bmesh (version-guarded EEVEE)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import bmesh
import bpy


def load_proxy_spec(episode_dir: Path, prop_name: str | None) -> dict:
    if not prop_name:
        return {}
    if Path(prop_name).name != prop_name or prop_name in (".", ".."):
        raise ValueError(f"Invalid prop name: {prop_name}")
    path = episode_dir / "assets" / f"{prop_name}_proxy_spec.json"
    if not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Invalid proxy specification: {path}")
    return value


def get_eevee_engine_name() -> str:
    """Return BLENDER_EEVEE on Blender 5.0+, falling back to BLENDER_EEVEE_NEXT on 4.2-4.5."""
    major, minor, _ = bpy.app.version
    if major >= 5:
        return "BLENDER_EEVEE"
    if major == 4 and minor >= 2:
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_EEVEE"


def clear_scene() -> bpy.types.Scene:
    """Remove all objects, meshes, materials, lights, and cameras cleanly via bpy.data."""
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)
    for light in list(bpy.data.lights):
        bpy.data.lights.remove(light, do_unlink=True)
    for cam in list(bpy.data.cameras):
        bpy.data.cameras.remove(cam, do_unlink=True)
    return scene


def configure_vertical_eevee(
    scene: bpy.types.Scene,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    samples: int = 24,
    world_rgb: tuple[float, float, float] = (0.03, 0.05, 0.09),
) -> None:
    """Apply 9:16 vertical EEVEE render preset optimized for 4 GB VRAM."""
    scene.render.engine = get_eevee_engine_name()
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.fps_base = 1.0

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True

    # Color management: AgX preferred, fallback cleanly
    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.15

    # World background
    if scene.world is None:
        scene.world = bpy.data.worlds.new("ReelWorld")
    scene.world.use_nodes = True
    nt = scene.world.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    if bg is not None:
        bg.inputs[0].default_value = (world_rgb[0], world_rgb[1], world_rgb[2], 1.0)
        bg.inputs[1].default_value = 0.8


def hex_to_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (0.5, 0.6, 0.7, alpha)
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    # sRGB to linear approximation for Principled BSDF
    return (r ** 2.2, g ** 2.2, b ** 2.2, alpha)


def make_material(
    name: str,
    base_color: tuple[float, float, float, float],
    metallic: float = 0.2,
    roughness: float = 0.35,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = next(
        (n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None
    )
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission_color is not None and emission_strength > 0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission_color
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def link_bmesh_object(
    name: str,
    bm: bmesh.types.BMesh,
    material: bpy.types.Material | None = None,
    location: Iterable[float] = (0.0, 0.0, 0.0),
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    if smooth and len(mesh.polygons) > 0:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    obj = bpy.data.objects.new(name, mesh)
    obj.location = tuple(location)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def load_hero_prop(
    prop_name: str | None,
    episode_dir: Path,
    repo_root: Path,
) -> list[bpy.types.Object] | None:
    """Optionally import .glb/.fbx from episode-specific or common hero-prop folders.
    Returns None cleanly when assets/ is empty so caller builds procedural fallback.
    """
    if not prop_name:
        return None
    search_dirs = [
        repo_root / "assets" / "hero_props",
        repo_root / "assets",
        episode_dir / "assets",
        repo_root / "common-assets" / "hero_props",
    ]
    for folder in search_dirs:
        if not folder.exists():
            continue
        for ext in (".glb", ".gltf", ".fbx"):
            candidate = folder / f"{prop_name}{ext}"
            if candidate.is_file():
                before = set(bpy.data.objects)
                if ext in (".glb", ".gltf"):
                    bpy.ops.import_scene.gltf(filepath=str(candidate))
                else:
                    bpy.ops.import_scene.fbx(filepath=str(candidate))
                imported = [o for o in bpy.data.objects if o not in before]
                if imported:
                    return imported
    return None
