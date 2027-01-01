# QA Checklist (Mandatory Dual Visual Gates — v2.0)

## Gate 1: Real-vs-3D Visual Similarity (`workspace/<id>/qa_ref_vs_3d.png`)
Before rendering any 3D beat animation, run `python -m engine.cli asset-qa --id <id>` and visually inspect `qa_ref_vs_3d.png`:
1. **Silhouette & Proportions:** Does the 3D hero asset's 4-angle turntable match the real-world reference photo's overall silhouette and proportions?
2. **Color Palette & PBR Texture:** Do materials match the extracted palette swatches using textured PBR shaders (`materials.py`)?
3. **Reject Bare Primitives:** If the hero asset looks like a lone bare cone, untextured cube, or flat plastic block, **REJECT** it — refine geometry/shaders or generate a textured `.glb` via `KAGGLE_3D_API_URL` / `assets/hero_props/` before proceeding.

## Gate 2: Beat Contact Sheet (`workspace/<id>/qa_contact_sheet.png`) — v4.0 Hard Visual QA Gate
Run `python -m engine.cli qa --id <id>` and visually inspect `qa_contact_sheet.png`. **HARD FAIL** before final render if ANY of these occur:
1. **Out-of-Scale Characters:** FAIL if any character exceeds its declared `height_m` by >20% (or >2.2m) or exceeds `15%` of an adjacent tall landmark's height (`1 BU = 1m`).
2. **Blown-Out White Cone Fire:** FAIL if fire looks like solid white cones or opaque ovals instead of twisted organic orange/amber/crimson flames with warm bounce light (`vfx.create_fire`).
3. **Cloned Blank Characters / Single-Color Buildings:** FAIL if characters are identical blank monochrome figures or surrounding buildings are uniform single-color boxes instead of data-driven varied palettes (`cast_builders.py`, `materials.py`).
4. **Top-of-Screen HUD Pills or Badges:** FAIL if ANY top pills, counters, or part badges appear on the frame (v4.0 is clean cinema + bottom subtitles ONLY).
5. **Missing Story Props / Top-Down Layout Map:** FAIL if requested props/held items (`props.py`) are missing, or if real-world layout beats lack draped satellite `ground_ortho.png` + OSM layout (`osm_layout.py`) or `MapRouteScene.tsx`.
6. **Subtitles & Output Contract:** Crisp bottom subtitles inside safe zone (`>= 4.5:1` WCAG AA contrast), zero em-dashes, exact target script, and `packager.py` outputs **strictly `output/<id>.mp4` + `output/<id>.txt` ONLY** (zero `.md` file).
7. **0.5-Second Subject Visibility & Clarity (v4.1):** Can a viewer on a phone screen immediately distinguish EVERY human, costume/prop, and focal structure within 0.5 seconds? Do subjects clearly separate in brightness/color from the wall, ground, foliage, or sky behind them? FAIL QA if any beat fails `analyze_frame_visibility` (too dark/crushed, washed out, or muddy/low contrast), adjust rim/fill lighting, palette contrast, or camera distance, and re-verify.
8. **v4.2 Cinema Harmony & Staging Rejection Rules:**
   - **FAIL** if adjacent panels/tiles on one structure have random unrelated patchwork ("bathroom-tile") colors instead of cohesive 60-30-10 harmony.
   - **FAIL** if there is a visible hard horizon cut-off gap/black band or an empty featureless floor slab (must have foreground/midground/background dressing).
   - **FAIL** if a hero shot is a flat 0° dead-center mugshot elevation with no side shadows or depth layers (must use 15°–30° 3/4 off-axis angle + raking key light).
   - **FAIL** if a night/firelit scene shows zero warm light spill on adjacent characters/ground.
9. **v4.3 PBR Texture & Populated Staging Rejection Rules:**
   - **FAIL** if any hero structure or ground plane renders with smooth untextured clay/plastic shading (must visibly show Object-space box-mapped Poly Haven PBR albedo/roughness/normal or high-relief masonry courses).
   - **FAIL** if an outdoor/story scene has zero human/prop/foliage life or a bare flat ground slab cutting straight into empty sky.
   - **FAIL** if an urban street/alley camera points directly into a blank dead-end wall with no sky or vanishing point.
   - **FAIL** if wet asphalt renders pale brown/tan instead of dark charcoal textured road with realistic puddle roughness reflections.
10. **v4.4 Style Coherence, Connected Anatomy & Distinct PBR Rules:**
    - **FAIL** if the same floor cobblestone texture is reused on walls, trim, or modern urban buildings.
    - **FAIL** if characters have detached/floating cylinder arms or rigid identical bowling-pin stances.
    - **FAIL** if a realistic PBR scene contains a clashing pastel cartoon tree/prop.
    - **FAIL** if doors, windows, or storefronts are flat solid glowing rectangles without frames/depth.
    - **FAIL** if one entire side of a night street is a blank unlit cliff.
11. **v4.6 Asset Adapter, Real-World Fidelity & Wet Asphalt Rules:**
    - **FAIL** if any character has T-pose arm span (`width > 0.55 * height`), missing/black head geometry, or off-era clothing for the scene.
    - **FAIL** if a `real`-mode hero landmark uses generic procedural boxes or does not match the reference, regardless of proxy settings.
    - **FAIL** if `qa_map_vs_layout.png` or `qa_ref_vs_3d.png` shows structural/layout mismatch against real internet references.
    - **FAIL** if wet night asphalt renders tan/brown/beige instead of dark charcoal with selective glossy reflections.
12. **v5.0 Camera Motion, Exposure, Mercator Maps & Expressive Voice Rules:**
    - **FAIL** if any 3D beat is a static frozen frame (zero camera delta between start and end) or crops hero rooftops/spires/heads (`< 10%` top margin).
    - **FAIL** if consecutive beats reuse the exact same camera preset/angle, or if chalky near-white exposure (`dominant_60` luminance `> 0.78` on non-snow/marble topics) bleaches the scene.
    - **FAIL** if any route map pin falls outside its exact EPSG:3857 Web Mercator pixel coordinate (`> 2px` error) or lands in the ocean.
    - **FAIL** if any character lies sideways/clips below `Z=0` or fails `width <= 0.55 * height`.
    - **FAIL** if synthesis silently switches from the episode's selected provider or voice. Edge-TTS is the default zero-key online provider; explicitly selected external providers must surface errors.
13. **v5.1 Live-Motion, Zero-Duplicate & Expressive Phrase Audio Rules:**
    - **FAIL** if any 3D beat uses a static midpoint `.png` in final output instead of an animated `beat_XX.mp4` (`<OffthreadVideo>`).
    - **FAIL** if caption-masked `analyze_video_motion` reports either sampled pair below the configured `2.0` MAD threshold, or if two beats share duplicate scene renders.
    - **FAIL** if narration is synthesized as one flat monotone block without phrase-level prosody variation, studio EQ, ducked BGM, and subtle transition SFX.
14. **v5.2 Reference Cinema Polish Rules (inspired by `video_1` / `video_2`):**
    - Use **rapid dynamic shot cuts (2.5s–4.5s per visual shot)** alternating close-ups, medium action, warm torch-lit interiors, starry twilight exteriors, wide aerial towns (terracotta roofs + palms), and reflective water/cutaways.
    - Use **clean borderless bold subtitles with a vivid rounded active-word highlight pill** (no heavy dark frosted box blocking the scene).
    - Every twilight/night exterior uses a **starry indigo-to-horizon-amber sky** + soft bloom fog-glow around practical torches/lamps.

## Remediation
Fix any failing beat and run `python -m engine.cli rebuild --id <id> --beat <num>`, then re-inspect `qa_contact_sheet.png`.
