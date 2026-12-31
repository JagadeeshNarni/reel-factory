# QA Checklist (Mandatory Visual Gate)

Before running final MP4 render, `engine/qa_inspector.py` generates `workspace/<id>/qa_contact_sheet.png` containing 1 midpoint still per beat overlaid with 9:16 safe-zone guides and beat metadata.

## Mandatory Checks
1. **Framing & Safe Zones:** Primary subject sits cleanly inside `X: 80..940`, `Y: 220..1460`. No clipped heads, props, or cutaways.
2. **Caption Legibility:** Captions appear in `Y: 1380..1580` with high contrast against the background and zero overlap with bottom platform chrome (`Y > 1620`).
3. **HUD & Overlays:** `TitlePill` and `CounterOverlay` do not overlap each other or obscure the hero subject.
4. **Visual Continuity:** Palette, lighting, and character appearance stay consistent across beats (`real` mode matches style preset; `fiction` mode honors Story Bible).
5. **3D Quality (Track B / Hybrid):** No pitch-black frames, broken normals, or missing lighting; cutaway and camera angle match `camera_hint`.
6. **Audio & Timing:** `master_audio.wav` exists, is normalized around `-14 LUFS`, and `captions.json` covers the full beat timeline.

## Remediation
If any beat fails QA, adjust the beat spec or `workspace/<id>/episode_scene.py` and run:
`python -m engine.cli rebuild --id <id> --beat <num>`
Re-inspect `qa_contact_sheet.png` before approving final render.
