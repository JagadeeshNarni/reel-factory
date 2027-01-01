# Blender 5.3 Rules (Track B)

## Render Engine Version Guard
- On Blender 5.0+ (including 5.3), the EEVEE engine identifier is `BLENDER_EEVEE`.
- For Blender 4.2–4.5 compatibility, fall back to `BLENDER_EEVEE_NEXT` via `bpy.app.version`.
- Never hardcode `BLENDER_EEVEE_NEXT` on Blender 5.x (it raises an invalid enum error).

## Headless-Safe `bpy.data` / `bmesh` Construction
- Always run Blender with `--background --factory-startup --python scene_runner.py -- --episode <dir>`.
- Prefer `bpy.data.meshes.new()`, `bmesh.new()`, `bpy.data.objects.new()`, and `collection.objects.link(obj)` over fragile `bpy.ops.mesh.*` context-dependent operators.
- Clean scenes programmatically by removing objects/meshes/materials/lights/cameras via `bpy.data.*.remove(..., do_unlink=True)`.

## Output Preset (9:16 Vertical)
- Resolution: `1080 x 1920` (`resolution_percentage = 100`).
- Frame rate: `30 fps`.
- Color management: `AgX` (fallback to `Filmic` / `Standard` if unavailable).
- Keep EEVEE samples modest (16–32 for animation, 16 for QA stills) to stay comfortably within 4 GB VRAM.

## Asset Lookup & Procedural Fallback
- `safe_bpy.load_hero_prop(name, episode_dir, repo_root)` checks:
  1. `assets/hero_props/` and `assets/`
  2. `workspace/<id>/assets/`
  3. `common-assets/hero_props/`
- If no match exists, build a procedural fallback and report its proxy status.
- An episode-authored `reference_profile` may set `relief_density` to 0–3 for extra facade detail. A profiled procedural model is still a proxy and must be compared with its reference; it is not automatically a faithful match.
- Imported armature custom-shape controls are excluded from render geometry and metric bounds; adapt and fit-check character meshes before reuse.

## Dynamic Episode Scene Hook
- `scene_runner.py` reads `workspace/<id>/episode_manifest.json` and renders each 3D beat (`beat_<nn>.mp4` or `beat_<nn>_still.png` when `--still-only`).
- If `workspace/<id>/episode_scene.py` exists, `scene_runner.py` loads and invokes its `build_beat_scene(scene, beat, manifest, lib)` hook so per-episode custom 3D staging never touches tracked `blender_lib/`.
