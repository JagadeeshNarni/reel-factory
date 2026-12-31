# reel-factory v4.0 — Agent Rules

Dual-track, dual-format (`short` 9:16 `1080x1920` | `youtube` 16:9 `1920x1080` @ 30fps) cinematic 3D/2D video factory.
Fixed core stays 100% generic and tracked in Git; all assets and generated outputs stay gitignored.

## Two-Folder Asset Architecture (STRICT)
- **`common-assets/` (reusable library — flat layout, NEVER nested under `3d/`):**
  `common-assets/{animals,animations,characters,foliage,hero_props,structures,weapons_props}`, plus optional `common-assets/env/` (Poly Haven HDRIs/PBR) and `common-assets/audio/`.
- **`assets/` (video-specific ONLY):** one-off hero landmarks (`assets/hero_props/`), episode overrides, custom refs/audio — safe to clear between videos without touching `common-assets/`.
- **Lookup Order:** `assets/` -> `workspace/<id>/assets/` -> `common-assets/` -> `common-assets/env/` -> Kaggle `mesh_gen` -> metric Blender builders.

## Mandatory v4.0 Execution Order
`series plan` -> `story` -> `script (+ casual dialogue lint)` -> `route` -> `map (osm + ground_ortho.png / route)` -> `refs` -> `mesh` -> `cast` -> `asset-qa` -> `audio (locked voice)` -> `align` -> `stage` -> `qa (scale + anti-primitive gate)` -> `render` -> `package`

- **Strict Topic-Agnostic Core:** ZERO story, landmark, religion, era, or location logic may ever be hardcoded in tracked core files (`engine/`, `config/`, `tracks/`, `AGENTS.md`, `.agents/skills/`). All episode specifics live strictly in gitignored `scripts/`, `assets/`, and `workspace/<id>/`.
- **Strict Metric Scale (`1 BU = 1m`):** Generic size classes (`human_adult` `1.70m`, `human_child` `1.05m`, `animal_medium` `1.55m`, `animal_large` `2.90m`, `building_small` `4.5–7.5m`, `foliage_tree` `7–14m`, `landmark_tall` `30–55m`). FAIL QA if any character exceeds declared `height_m` by >20% or exceeds `15%` of an adjacent tall landmark.
- **Cinematic 3D & Real Fire:** AgX (`AgX - Medium High Contrast`, exposure `-0.22`), HDRI sky (`common-assets/env/`), rich orange/gold/crimson twisted flames (BAN white cones), costumed humans, varied town colors, top-down ortho map on layout beats.
- **Blender 5.3 Animations:** Bind via Slotted Actions (`action` + `action_slot`, F-curves via `action.layers[0].strips[0].channelbag(slot)`).
- **Subtitles-Only Frame:** Zero top-of-screen HUD pills, badges (`PART 01/03`), or counters — clean cinema + bottom subtitles ONLY.
- **Paired Output Contract (`.txt` ONLY):** Every `output/<id>.mp4` ships with **ONLY** `output/<id>.txt` (NO `.md` file).
- **Part-1 Series Gate:** When `total_parts > 1`, render Part 1 ONLY and **HARD STOP** for user confirmation before Parts 2..N.

## Strict Git Hygiene
- **Gitignored:** `common-assets/*`, `assets/*`, `ref-assets/`, `scripts/*`, `workspace/*`, `output/*`, `tracks/track_a_remotion/public/active_episode/*`, `models/`, `.venv/`, media/3D binaries. `git status` MUST stay clean.

## Reference Skill
Consult `.agents/skills/reel-factory/SKILL.md` and its `references/` before creating or modifying episodes.
