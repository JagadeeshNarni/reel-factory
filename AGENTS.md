# reel-factory v3.0 — Agent Rules

Dual-track, dual-format (`short` 9:16 `1080x1920` | `youtube` 16:9 `1920x1080` @ 30fps) automated video factory.
Fixed core code stays 100% generic and Git-tracked; all episode, map, HDRI, `.glb`, voice audition, and series content is gitignored.

## Mandatory v3.0 Execution Order
Run stages strictly in sequence via `python -m engine.cli`:
`series plan` -> `story` -> `script (+ casual dialogue lint)` -> `route` -> `map (osm/route)` -> `refs` -> `mesh` -> `cast (Poly Haven HDRI/PBR/trees)` -> `asset-qa (qa_ref_vs_3d.png)` -> `audio (locked voice)` -> `align` -> `stage` -> `qa (anti-primitive gate)` -> `render` -> `package`

- **Populated Worlds & Real Maps:** Every beat MUST define `scene_cast` (humans, animals, foliage, fire/water VFX, Poly Haven HDRI sky). Use `map osm` (real OSM 3D city blocks/streets) or `map route` (`MapRouteScene.tsx`) whenever cities, villages, routes, or journeys appear.
- **Hard Anti-Primitive Visual Gate:** Reject any beat with flat brown/gray voids, lone cones/ovals/blobs, lasagna-striped blocks, missing humans/animals when mentioned, or repeated consecutive angles.
- **Single-Voice Lock:** Strictly respect `locked: true` in `config/voices.yaml` (set via `voice audition` -> `voice lock`). Never silently fall back to Edge-TTS when a voice is locked.
- **MANDATORY Part-1 Gate (Multi-Part Series):** When `total_parts > 1`, render **Part 1 ONLY**, then **HARD STOP** for explicit user `approve` (`series approve` -> `series continue`) or `rework` (`series rework-part1`).

## Format & Casual Dialogue Contracts
- **Dual Format (`--format short|youtube`):** Beat 01 MUST be a cold-open curiosity `hook`. Beat 02 is `reveal_bridge`. Final beat is `outro_cta` (`follow` / `next_part` for `short`; Like + Share + Comment + Subscribe for `youtube`).
- **Casual Storyteller Voice:** Short punchy spoken sentences (<=14 words avg), zero textbook/granthika wording, zero em-dashes (`—`) in captions.

## Hardware Constraints (4 GB VRAM GPU)
- **TTS:** `sarvam` (Bulbul v3), `google_chirp3`, `elevenlabs`, or `kokoro_onnx` on CPU.
- **Alignment:** WhisperX `--compute_type int8` (forced alignment on ground-truth text for non-English) with CPU & proportional fallback.
- **3D Rendering:** Blender 5.3 `BLENDER_EEVEE` (4.2–4.5 guard), Poly Haven HDRI sky + AgX Medium High Contrast + camera DoF + PBR shaders + real fire/water VFX.

## Strict Git Hygiene & Paired Output Contract
- **Gitignored:** `assets/`, `scripts/`, `workspace/`, `output/`, `tracks/track_a_remotion/public/active_episode/`, `models/`, `.glb`, `.hdr`, media binaries. `git status` MUST stay clean.
- Every `output/<id>.mp4` ships with validated `output/<id>.md` and `output/<id>.txt`.

## Reference Skill
Consult `.agents/skills/reel-factory/SKILL.md` and its `references/` before creating or modifying episodes.
