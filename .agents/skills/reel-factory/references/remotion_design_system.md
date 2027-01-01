# Remotion Design System (Track A & Post-Overlay)

## Data-Driven Loading
- All episode data MUST load from `staticFile('episodes/<id>/episode_manifest.json')` (plus `captions.json`, `master_audio.wav`, and `beats/*.mp4` in the same episode directory). Pass `episodeId` as a Remotion input prop.
- `engine/stager.py` syncs `workspace/<id>/` into gitignored `tracks/track_a_remotion/public/episodes/<id>/` before every QA or render step.
- Zero episode-specific files or components may live in `tracks/track_a_remotion/src/`.

## 9:16 Safe Zones (1080x1920)
- **Primary Subject Zone:** `X: 80..940`, `Y: 220..1460` (leaves right-edge clearance for Reels/Shorts action buttons and top/bottom chrome).
- **Title Pill / Counter HUD:** `Y: 140..240`, centered or left-aligned inside `X: 80..940`.
- **Captions Zone:** `Y: 1380..1580`, centered within `X: 90..930` so captions never collide with bottom platform UI (`Y > 1620`).
- Toggle `<SafeZoneDebug />` during QA still rendering (`manifest.debug_safe_zones`) to verify framing.

## Captions (`@remotion/captions`)
- Use `createTikTokStyleCaptions` from `@remotion/captions`.
- Caption tokens from `engine/align.py` preserve leading spaces (`" word"`).
- Always apply `whiteSpace: 'pre'` on caption spans so spaces render accurately between highlighted tokens.

## Fonts (`@remotion/google-fonts`)
- Load fonts directly via `@remotion/google-fonts` — no local `.ttf` files required in `assets/`:
  - Latin Display: `PlusJakartaSans` / `SpaceGrotesk`
  - Latin Body: `Inter`
  - Telugu: `NotoSansTelugu`
  - Tamil: `NotoSansTamil`
  - Devanagari (Hindi): `NotoSansDevanagari`
- Select the font stack dynamically based on `manifest.language`.
