---
name: reel-factory
description: Operate the dual-track automated short-form video factory (Remotion 2D + Blender 5.3 3D) from story generation to QA contact-sheet inspection and validated multi-platform packaging.
---

# reel-factory Workflow Skill

Use this skill whenever generating, debugging, or rebuilding short-form 9:16 vertical videos in `reel-factory`.

## Architecture Separation
- **Fixed Core (Git-tracked):** `engine/`, `config/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`.
- **Ephemeral Episode Data (Gitignored):** `scripts/`, `workspace/<id>/`, `assets/`, `output/`, `tracks/track_a_remotion/public/active_episode/`.
- Never hardcode episode text, assets, or custom React components inside `tracks/track_a_remotion/src/`.

## End-to-End Pipeline
1. **Story (`story`):** `python -m engine.cli story --id <id> --topic "<topic>" --mode auto|real|fiction --style felt_2d|motion_2d|explainer_3d|mythology_3d --lang en`
2. **Script + Beats + Social (`script`):** `python -m engine.cli script --id <id>`
3. **Track Routing (`route`):** `python -m engine.cli route --id <id> --track auto|2d|3d|hybrid`
4. **Audio + Mix (`audio`):** `python -m engine.cli audio --id <id>`
5. **Word Alignment (`align`):** `python -m engine.cli align --id <id>`
6. **Stage (`stage`):** `python -m engine.cli stage --id <id>` (syncs `active_episode/` and runs Blender if 3D/hybrid)
7. **Visual QA Gate (`qa`):** `python -m engine.cli qa --id <id>` -> inspect `workspace/<id>/qa_contact_sheet.png`
8. **Render (`render`):** `python -m engine.cli render --id <id>`
9. **Package (`package`):** `python -m engine.cli package --id <id>` -> produces `output/<id>.mp4`, `output/<id>.md`, `output/<id>.txt`
10. **Single-Beat Rebuild (`rebuild`):** `python -m engine.cli rebuild --id <id> --beat <num>`

## Reference Guides
Read the matching reference before editing or generating content:
- [Story Guidelines](./references/story_guidelines.md) — `--mode auto|real|fiction`, factual grounding, Story Bible.
- [Blender 5.3 Rules](./references/blender_5_3_rules.md) — `BLENDER_EEVEE`, headless `bpy.data`/`bmesh`, optional hero props, `episode_scene.py`.
- [Remotion Design System](./references/remotion_design_system.md) — `active_episode/` loading, 9:16 safe zones, `@remotion/captions`, Google Fonts.
- [QA Checklist](./references/qa_checklist.md) — Mandatory contact-sheet visual gate prior to final render.
- [Social Metadata Rules](./references/social_metadata_rules.md) — Platform caps and validators for Instagram Reels, X, and YouTube Shorts.
