# QA Checklist (Mandatory Dual Visual Gates — v2.0)

## Gate 1: Real-vs-3D Visual Similarity (`workspace/<id>/qa_ref_vs_3d.png`)
Before rendering any 3D beat animation, run `python -m engine.cli asset-qa --id <id>` and visually inspect `qa_ref_vs_3d.png`:
1. **Silhouette & Proportions:** Does the 3D hero asset's 4-angle turntable match the real-world reference photo's overall silhouette and proportions?
2. **Color Palette & PBR Texture:** Do materials match the extracted palette swatches using textured PBR shaders (`materials.py`)?
3. **Reject Bare Primitives:** If the hero asset looks like a lone bare cone, untextured cube, or flat plastic block, **REJECT** it — refine geometry/shaders or generate a textured `.glb` via `KAGGLE_3D_API_URL` / `assets/3d/hero_props/` before proceeding.

## Gate 2: Beat Contact Sheet (`workspace/<id>/qa_contact_sheet.png`) — v4.0 Hard Visual QA Gate
Run `python -m engine.cli qa --id <id>` and visually inspect `qa_contact_sheet.png`. **HARD FAIL** before final render if ANY of these occur:
1. **Out-of-Scale Humans:** FAIL if any human exceeds `2.2m` or exceeds `15%` of a hero temple's height (adults `1.70m`, child `1.02m`, major gopuram `35–48m`).
2. **Blown-Out White Cone Fire:** FAIL if sacred fire looks like solid white cones or opaque ovals instead of twisted organic orange/gold/crimson flames with warm bounce light (`vfx.py`).
3. **Blank Monochrome Humans / Uniform Town Blocks:** FAIL if humans are identical blank peg-dolls or surrounding city blocks are identical single-color boxes instead of costumed figures and varied South Indian town palettes.
4. **Top-of-Screen HUD Pills or Badges:** FAIL if ANY top pills, counters, or `PART 01 / 03` badges appear on the frame (v4.0 is clean cinema + bottom subtitles ONLY).
5. **Missing Story Props / Top-Down Layout Map:** FAIL if story weapons/ritual vessels (`props.py`) are missing, or if city/layout beats lack draped satellite `ground_ortho.png` + OSM layout (`osm_city.py`) or `MapRouteScene.tsx`.
6. **Subtitles & Output Contract:** Crisp bottom subtitles inside safe zone, zero em-dashes, exact target script, and `packager.py` outputs **strictly `output/<id>.mp4` + `output/<id>.txt` ONLY** (zero `.md` file).

## Remediation
Fix any failing beat and run `python -m engine.cli rebuild --id <id> --beat <num>`, then re-inspect `qa_contact_sheet.png`.
