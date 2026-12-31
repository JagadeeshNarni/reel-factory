---
name: reel-factory
description: Operate the dual-track automated short-form video factory (Remotion 2D + Blender 5.3 3D) from story generation to QA contact-sheet inspection and validated multi-platform packaging.
---

# reel-factory v2.0 Workflow Skill

Use this skill whenever generating, debugging, or rebuilding dual-format (`short` 9:16 | `youtube` 16:9) standalone videos or multi-part series in `reel-factory`.

## Architecture Separation
- **Fixed Core (Git-tracked):** `engine/`, `config/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`.
- **Ephemeral Content (Gitignored):** `scripts/` (including `*_series.json`), `workspace/<id>/` (including `refs/`, `assets/`, `shared_refs/`, `shared_assets/`), `assets/`, `output/`, `tracks/track_a_remotion/public/active_episode/`.

## End-to-End v2.0 Pipeline
1. **Series Plan (`series plan`):** `python -m engine.cli series plan --series-id <sid> --topic "<topic>" --format short|youtube --parts auto`
2. **Story (`story`):** `python -m engine.cli story --id <id> --topic "<topic>" --mode auto|real|fiction --style felt_2d|motion_2d|explainer_3d|mythology_3d --format short|youtube --ending auto|follow|next_part|youtube_cta --lang en|te|ta|hi`
3. **Script + Dialogue Lint (`script` / `lint`):** `python -m engine.cli script --id <id>` (enforces Casual Storyteller rules, cold-open Beat 01 hook, Beat 02 reveal_bridge, format/series outro_cta)
4. **Track Routing (`route`):** `python -m engine.cli route --id <id> --track auto|2d|3d|hybrid`
5. **Reference Photos (`refs`):** `python -m engine.cli refs --id <id>` (downloads 2–4 Wikimedia Commons real photos + palette)
6. **Hero 3D Mesh (`mesh`):** `python -m engine.cli mesh --id <id>` (`local_drop` / `local_or_kaggle_api` / `tripo_api` / `meshy_api` / palette-matched textured proxy)
7. **Real-vs-3D Similarity Gate (`asset-qa`):** `python -m engine.cli asset-qa --id <id>` -> **MUST inspect `workspace/<id>/qa_ref_vs_3d.png`** before rendering 3D beats
8. **Audio (`audio`) & Alignment (`align`):** `python -m engine.cli audio --id <id>` && `python -m engine.cli align --id <id>`
9. **Beat Visual QA Gate (`qa`):** `python -m engine.cli qa --id <id>` -> **MUST inspect `workspace/<id>/qa_contact_sheet.png`**
10. **Render (`render`) & Package (`package`):** `python -m engine.cli render --id <id>` && `python -m engine.cli package --id <id>`
11. **Multi-Part Part-1 Gate:** For `total_parts > 1`, **HARD STOP after Part 1** (`series run-part1`). Wait for explicit user approval (`series approve` -> `series continue`) or rework (`series rework-part1`).

## Reference Guides
- [Story Guidelines](./references/story_guidelines.md) — `--mode auto|real|fiction`, factual grounding, Story Bible.
- [Spoken Dialogue Rules](./references/spoken_dialogue_rules.md) — Casual Storyteller voice, Telugu/English/Hindi/Tamil Good vs. Bad examples, linter rules.
- [Series Workflow Rules](./references/series_workflow_rules.md) — Auto multi-part splitting, locked continuity, mandatory Part-1 confirmation gate.
- [Blender 5.3 Rules](./references/blender_5_3_rules.md) — `BLENDER_EEVEE`, PBR shaders, physical sky + ground, Beat Variety Rule, Image-to-3D `.glb` pipeline.
- [Remotion Design System](./references/remotion_design_system.md) — Dual-format `9:16` & `16:9` safe zones, `SeriesBadge`, `@remotion/captions`, Google Fonts.
- [QA Checklist](./references/qa_checklist.md) — Mandatory Real-vs-3D `qa_ref_vs_3d.png` + midpoint `qa_contact_sheet.png` visual gates.
- [Social Metadata Rules](./references/social_metadata_rules.md) — Validated Instagram Reels, X, YouTube Shorts & 16:9 Long-Form specs.
