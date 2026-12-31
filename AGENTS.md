# reel-factory v2.0 — Agent Rules

Dual-track, dual-format (`short` 9:16 `1080x1920` | `youtube` 16:9 `1920x1080` @ 30fps) automated video factory.
Fixed core code stays 100% generic and Git-tracked; all episode & series content is gitignored.

## Mandatory v2.0 Execution Order
Run stages strictly in sequence via `python -m engine.cli`:
`series plan (auto single vs multi-part)` -> `story` -> `script (+ casual dialogue lint + hook/outro check)` -> `route` -> `refs` -> `mesh` -> `asset-qa (qa_ref_vs_3d.png)` -> `audio` -> `align` -> `stage` -> `qa (qa_contact_sheet.png)` -> `render` -> `package`

- **Visual Similarity Gate:** Visually inspect `workspace/<id>/qa_ref_vs_3d.png` before rendering 3D beats. Reject bare cones/cubes or flat void backgrounds.
- **Beat QA Gate:** Never render final MP4s before inspecting `workspace/<id>/qa_contact_sheet.png`.
- **MANDATORY Part-1 Gate (Multi-Part Series):** When `total_parts > 1`, generate & render **Part 1 ONLY**, then **HARD STOP** and ask the user to **approve** (unlocking `series approve` -> `series continue`) or **rework** Part 1 (`series rework-part1`). Never auto-generate Parts 2..N without explicit confirmation.

## Format & Casual Dialogue Contracts
- **Dual Format (`--format short|youtube`):** Beat 01 MUST be a cold-open curiosity `hook` (no bare topic dump or "Today we will talk about..."). Beat 02 is `reveal_bridge`. Final beat is `outro_cta` (`follow` / `next_part` for `short`; Like + Share + Comment + Subscribe for `youtube`).
- **Casual Storyteller Voice:** Short punchy spoken sentences (<=14 words avg), zero textbook/granthika phrasing, zero em-dashes (`—`) in captions. Must pass `engine/script_gen.py` dialogue linter before TTS.

## Hardware Constraints (4 GB VRAM GPU)
- **TTS:** `kokoro-onnx` on CPU (English); `sarvam` API or `edge_tts` fallback / `external_cmd` hook (Indic).
- **Alignment:** WhisperX `--compute_type int8` (forced alignment on ground-truth text for non-English) with CPU & proportional fallback.
- **3D Rendering:** Blender 5.3 `BLENDER_EEVEE` (4.2–4.5 `BLENDER_EEVEE_NEXT` guard), physical sky + horizon ground + PBR shaders (`environment.py`, `materials.py`), Beat Variety Rule enforced.

## Strict Git Hygiene
- **Tracked (generic core only):** `engine/`, `tracks/track_a_remotion/src/`, `tracks/track_b_blender/blender_lib/`, `config/`, `AGENTS.md`, `.agents/skills/`.
- **Gitignored (per-video & series):** `assets/`, `scripts/`, `workspace/`, `output/`, `tracks/track_a_remotion/public/active_episode/`, `models/`, `.glb`, media binaries.
- `git status` MUST remain clean after producing any video or series.

## Paired Output Contract
Every `output/<id>.mp4` MUST ship with validated `output/<id>.md` and `output/<id>.txt` (`--no-txt` optional) tailored to `--format short` (Reels/Shorts/X) or `--format youtube` (16:9 Title/Description/Chapters/Tags + X/IG teasers).

## Reference Skill
Consult `.agents/skills/reel-factory/SKILL.md` and its `references/` before creating or modifying episodes.
