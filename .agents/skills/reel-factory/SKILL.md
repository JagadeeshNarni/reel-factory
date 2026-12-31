---
name: reel-factory
description: Operate the dual-track automated short-form video factory (Remotion 2D + Blender 5.3 3D) from story generation to QA contact-sheet inspection and validated multi-platform packaging.
---

# reel-factory v3.0 Workflow Skill

Use this skill whenever generating, debugging, or rebuilding dual-format (`short` 9:16 | `youtube` 16:9) standalone videos or multi-part series in `reel-factory`.

## Architecture Separation
- **Fixed Core (Git-tracked):** `engine/`, `config/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`.
- **Ephemeral Content (Gitignored):** `scripts/`, `workspace/` (including `maps/`, `refs/`, `voice_audition/`), `assets/` (including `env/hdri`, `env/textures`, `env/models`, `3d/`), `output/`, `tracks/track_a_remotion/public/active_episode/`.

## End-to-End v3.0 Pipeline
1. **Voice Setup (once per language):**
   - `python -m engine.cli voice audition --language te --provider sarvam --text "<casual hook>"`
   - `python -m engine.cli voice lock --language te --provider sarvam --voice advait --pace 1.05`
2. **Series Plan (`series plan`):** `python -m engine.cli series plan --series-id <sid> --topic "<topic>" --format short|youtube --parts auto`
3. **Story & Script + Lint (`story` / `script`):** Define `scene_cast` (humans, animals, foliage, VFX, HDRI, `map_spec`) on every beat and pass casual dialogue lint.
4. **Maps (`map osm` / `map route`):** Fetch real OpenStreetMap 3D city blocks/roads or animated Carto/OSM route basemap (`MapRouteScene.tsx`).
5. **References, Meshes & Cast (`refs` / `mesh` / `cast`):** Fetch Wikimedia Commons photos, resolve `.glb`s from `assets/asset_catalog.json` (populated via `python -m engine.cli assets ingest --source ref-assets` / `assets index`), and cache Poly Haven CC0 HDRI sky + PBR textures + trees into `assets/env/`.
6. **Real-vs-3D Gate (`asset-qa`):** Inspect `workspace/<id>/qa_ref_vs_3d.png`.
7. **Audio & Alignment (`audio` / `align`):** Strictly uses the locked voice from `config/voices.yaml`.
8. **Hard Anti-Primitive Beat QA (`qa`):** Inspect `workspace/<id>/qa_contact_sheet.png` (no brown voids, no lasagna stacks, no lone cones/blobs, real maps + populated cast + fire/water VFX).
9. **Render (`render`) & Package (`package`):** For multi-part series, **HARD STOP after Part 1** (`series run-part1`) for user confirmation (`series approve` -> `series continue` or `series rework-part1`).

## Reference Guides
- [Story Guidelines](./references/story_guidelines.md) — `--mode auto|real|fiction`, factual grounding, Story Bible.
- [Spoken Dialogue Rules](./references/spoken_dialogue_rules.md) — Casual Storyteller voice, Telugu/English/Hindi/Tamil Good vs. Bad examples, linter rules.
- [Series Workflow Rules](./references/series_workflow_rules.md) — Auto multi-part splitting, locked continuity, mandatory Part-1 confirmation gate.
- [Blender 5.3 Rules](./references/blender_5_3_rules.md) — `BLENDER_EEVEE`, PBR shaders, physical sky + ground, Beat Variety Rule, Image-to-3D `.glb` pipeline.
- [Remotion Design System](./references/remotion_design_system.md) — Dual-format `9:16` & `16:9` safe zones, `SeriesBadge`, `@remotion/captions`, Google Fonts.
- [QA Checklist](./references/qa_checklist.md) — Mandatory Real-vs-3D `qa_ref_vs_3d.png` + midpoint `qa_contact_sheet.png` visual gates.
- [Social Metadata Rules](./references/social_metadata_rules.md) — Validated Instagram Reels, X, YouTube Shorts & 16:9 Long-Form specs.
