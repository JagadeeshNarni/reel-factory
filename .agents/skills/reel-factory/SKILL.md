---
name: reel-factory
description: Operate the dual-track automated short-form video factory (Remotion 2D + Blender 5.3 3D) from story generation to QA contact-sheet inspection and validated multi-platform packaging.
---

# reel-factory v4.1 Workflow Skill

Use this skill whenever generating, debugging, or rebuilding dual-format (`short` 9:16 | `youtube` 16:9) standalone videos or multi-part series in `reel-factory`.

## Two-Folder Asset Architecture
- **Fixed Core (Git-tracked):** `engine/`, `config/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`.
- **Reusable Common Library (Gitignored, flat layout):** `common-assets/{animals,animations,characters,foliage,hero_props,structures,weapons_props}`, `common-assets/env/`, `common-assets/audio/`.
- **Video-Specific Assets (Gitignored, safe to wipe between videos):** `assets/` (`assets/hero_props/`, `assets/audio/`, `assets/refs/`), `scripts/`, `workspace/`, `output/`, `tracks/track_a_remotion/public/episodes/<id>/`.

## End-to-End v4.1 Pipeline
1. **Voice Setup (once per language):** `voice audition` -> `voice lock` (persisted in `config/voices.yaml`).
2. **Series Plan (`series plan`):** Auto-splits broad topics into 2–5 parts.
3. **Story & Script + Lint (`story` / `script`):** Research and author or obtain episode-specific narration and beats in the requested language, including sources for real claims. Supply authored beats using `script --beats-json`; the deterministic script command validates and lints them, but does not research, translate, or fact-check them. The built-in English template is a placeholder, not a production story, and cannot be used for other languages. Include a cold-open hook and `scene_cast` on every beat. Zero fixed style presets — pass optional freeform `--style-hint`.
4. **Maps (`map osm` / `map route`):** Fetches real OSM 3D city layout + top-down satellite `ground_ortho.png`, or animated route map (`MapRouteScene.tsx`) styled by `art_direction.map_style`.
5. **References & Dynamic Art Direction (`refs` / `art-dir`):** Generates a fresh `ArtDirectionSpec` per topic (extracting authentic colors from fetched ref photos when available) with WCAG AA (`>= 4.5:1`) contrast validation against `config/visual_guardrails.yaml`.
6. **Optional `common-assets/` Reuse (`common-assets inventory` / `cast` / `mesh`):** `common-assets/` is **strictly optional** — never mandatory. Reuse only when an asset genuinely matches the exact costume, era, biome, and visual style; otherwise prioritize video-specific `assets/`, real reference photo-parallax (`ref_cutout.py` + `ref_parallax.py`), Image-to-3D `.glb`, or custom topic-costumed builders.
6. **Real-vs-3D Gate (`asset-qa`):** Inspect `workspace/<id>/qa_ref_vs_3d.png`.
7. **Audio & Alignment (`audio` / `align`):** Uses the configured language voice, defaulting to zero-key Edge-TTS (which requires internet). External providers are explicit opt-ins; provider errors must not silently switch voices. BGM/SFX checks `assets/audio/` then `common-assets/audio/`.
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
