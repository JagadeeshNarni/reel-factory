# QA Checklist (Mandatory Dual Visual Gates — v2.0)

## Gate 1: Real-vs-3D Visual Similarity (`workspace/<id>/qa_ref_vs_3d.png`)
Before rendering any 3D beat animation, run `python -m engine.cli asset-qa --id <id>` and visually inspect `qa_ref_vs_3d.png`:
1. **Silhouette & Proportions:** Does the 3D hero asset's 4-angle turntable match the real-world reference photo's overall silhouette and proportions?
2. **Color Palette & PBR Texture:** Do materials match the extracted palette swatches using textured PBR shaders (`materials.py`)?
3. **Reject Bare Primitives:** If the hero asset looks like a lone bare cone, untextured cube, or flat plastic block, **REJECT** it — refine geometry/shaders or generate a textured `.glb` via `KAGGLE_3D_API_URL` / `assets/3d/hero_props/` before proceeding.

## Gate 2: Beat Contact Sheet (`workspace/<id>/qa_contact_sheet.png`)
Run `python -m engine.cli qa --id <id>` and visually inspect `qa_contact_sheet.png`:
1. **No Flat Void Backgrounds:** Every 3D beat must show sky/atmosphere + horizon courtyard ground (`environment.py`), soft shadows, and warm rim lighting.
2. **Beat Variety Rule:** No consecutive beats may reuse the exact same static object and camera angle. Every 4–6s beat must show a visually distinct subject, cutaway, close-up, or camera motion.
3. **Format-Specific Safe Zones:**
   - `short` (9:16 `1080x1920`): Subject `X 80..940, Y 220..1460`; Captions `X 90..930, Y 1380..1580`.
   - `youtube` (16:9 `1920x1080`): Subject `X 140..1780, Y 120..860`; Captions `X 260..1660, Y 860..1015`; leave end-screen card clearance on the final beat.
4. **Caption Legibility & Language Accuracy:** High-contrast readable text, zero stray em-dashes (`—`), exact target script (e.g. crisp `Noto Sans Telugu` for `te`, never mis-transcribed script).
5. **Series Continuity:** `SeriesBadge` (`PART 01 / 03`) and palette stay locked across all parts.

## Remediation
Fix any failing beat and run `python -m engine.cli rebuild --id <id> --beat <num>`, then re-inspect `qa_contact_sheet.png`.
