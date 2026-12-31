---
name: reel-factory
description: Operate the dual-track automated short-form video factory (Remotion 2D + Blender 5.3 3D) from story generation to QA contact-sheet inspection and validated multi-platform packaging.
---

# reel-factory v4.0 Workflow Skill

Use this skill whenever generating, debugging, or rebuilding dual-format (`short` 9:16 | `youtube` 16:9) standalone videos or multi-part series in `reel-factory`.

## Two-Folder Asset Architecture
- **Fixed Core (Git-tracked):** `engine/`, `config/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`.
- **Reusable Common Library (Gitignored, flat layout):** `common-assets/{animals,animations,characters,foliage,hero_props,structures,weapons_props}`, `common-assets/env/`, `common-assets/audio/`.
- **Video-Specific Assets (Gitignored, safe to wipe between videos):** `assets/` (`assets/hero_props/`, `assets/audio/`, `assets/refs/`), `scripts/`, `workspace/`, `output/`, `tracks/track_a_remotion/public/active_episode/`.

## End-to-End v4.0 Pipeline
1. **Voice Setup (once per language):** `voice audition` -> `voice lock` (persisted in `config/voices.yaml`).
2. **Series Plan (`series plan`):** Auto-splits broad topics into 2–5 parts.
3. **Story & Script + Lint (`story` / `script`):** Casual storyteller speech, cold-open hook, `scene_cast` on every beat.
4. **Maps (`map osm` / `map route`):** Fetches real OSM 3D city layout + top-down satellite `ground_ortho.png`, or animated Esri relief route map (`MapRouteScene.tsx`).
5. **References, Meshes & Cast (`refs` / `mesh` / `cast`):** Strict lookup `assets/` -> `common-assets/` -> `common-assets/env/` -> Kaggle `mesh_gen` -> metric costumed builders.
6. **Real-vs-3D Gate (`asset-qa`):** Inspect `workspace/<id>/qa_ref_vs_3d.png`.
7. **Audio & Alignment (`audio` / `align`):** Uses locked voice; BGM/SFX checks `assets/audio/` then `common-assets/audio/`.
8. **Hard Scale & Anti-Primitive Beat QA (`qa`):** Inspect `qa_contact_sheet.png` — reject out-of-scale characters (`>20%` off declared height or `>15%` of tall landmark), white cone fire, cloned blank characters, single-color uniform buildings, or any top-of-screen HUD pills/badges.
9. **Render (`render`) & Package (`package`):** Exports `output/<id>.mp4` + **strictly `output/<id>.txt` ONLY** (zero `.md`). For multi-part series, **HARD STOP after Part 1**.

## Reference Guides
- [Story Guidelines](./references/story_guidelines.md) — `--mode auto|real|fiction`, factual grounding, Story Bible.
- [Spoken Dialogue Rules](./references/spoken_dialogue_rules.md) — Casual Storyteller voice, Telugu/English/Hindi/Tamil Good vs. Bad examples, linter rules.
- [Series Workflow Rules](./references/series_workflow_rules.md) — Auto multi-part splitting, locked continuity, mandatory Part-1 confirmation gate.
- [Blender 5.3 Rules](./references/blender_5_3_rules.md) — `BLENDER_EEVEE`, PBR shaders, physical sky + ground, Beat Variety Rule, Image-to-3D `.glb` pipeline.
- [Remotion Design System](./references/remotion_design_system.md) — Dual-format `9:16` & `16:9` safe zones, `SeriesBadge`, `@remotion/captions`, Google Fonts.
- [QA Checklist](./references/qa_checklist.md) — Mandatory Real-vs-3D `qa_ref_vs_3d.png` + midpoint `qa_contact_sheet.png` visual gates.
- [Social Metadata Rules](./references/social_metadata_rules.md) — Validated Instagram Reels, X, YouTube Shorts & 16:9 Long-Form specs.
