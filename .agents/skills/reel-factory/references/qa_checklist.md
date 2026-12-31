# QA Checklist (Mandatory Dual Visual Gates — v2.0)

## Gate 1: Real-vs-3D Visual Similarity (`workspace/<id>/qa_ref_vs_3d.png`)
Before rendering any 3D beat animation, run `python -m engine.cli asset-qa --id <id>` and visually inspect `qa_ref_vs_3d.png`:
1. **Silhouette & Proportions:** Does the 3D hero asset's 4-angle turntable match the real-world reference photo's overall silhouette and proportions?
2. **Color Palette & PBR Texture:** Do materials match the extracted palette swatches using textured PBR shaders (`materials.py`)?
3. **Reject Bare Primitives:** If the hero asset looks like a lone bare cone, untextured cube, or flat plastic block, **REJECT** it — refine geometry/shaders or generate a textured `.glb` via `KAGGLE_3D_API_URL` / `assets/3d/hero_props/` before proceeding.

## Gate 2: Beat Contact Sheet (`workspace/<id>/qa_contact_sheet.png`) — Hard Anti-Primitive Rules
Run `python -m engine.cli qa --id <id>` and visually inspect `qa_contact_sheet.png`. **REJECT** before final render if ANY of these fail:
1. **Real Maps / City Layouts Required:** FAIL if narration mentions a city, village, route, or journey and no real OpenStreetMap 3D city layout (`osm_city.py`) or animated route map (`MapRouteScene.tsx`) is visible.
2. **Populated Worlds (Humans / Animals):** FAIL if narration mentions humans, kings, queens, priests, deities, armies, or animals and none are clearly visible in frame — or if they are represented as a white blob, lone cone, or oval.
3. **Real Sky & Horizon (Zero Brown/Gray Voids):** FAIL if the background shows a flat brown/gray empty void instead of a Poly Haven HDRI sky (or Nishita physical sky) + horizon + environment foliage/architecture.
4. **Real Fire / Water VFX:** FAIL if sacred fire/yajnam or water looks like opaque geometric spheres/ovals instead of flickering multi-layered flames + embers (`vfx.py`) or reflective water.
5. **Beat Variety & Anti-Lasagna Rule:** FAIL if the exact same hero angle is repeated back-to-back without visual progression, or if landmarks look like flat orange-striped stacked rectangles.
6. **Format-Specific Safe Zones & Clean Captions:**
   - `short` (9:16 `1080x1920`): Subject `X 80..940, Y 220..1460`; Captions `X 90..930, Y 1380..1580`.
   - `youtube` (16:9 `1920x1080`): Subject `X 140..1780, Y 120..860`; Captions `X 260..1660, Y 860..1015`.
   - High-contrast text, zero stray em-dashes (`—`), exact target script (`Noto Sans Telugu` for `te`).

## Remediation
Fix any failing beat and run `python -m engine.cli rebuild --id <id> --beat <num>`, then re-inspect `qa_contact_sheet.png`.
