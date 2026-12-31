# Reel Factory — Day-to-Day Prompts

## 1. Quick One-Liner (Uses Skill Defaults Automatically)
/reel-factory Create a video about "<TOPIC OR STORY>" | format: short | mode: auto | lang: te

---

## 2. Full New Video Prompt (Single or Auto Multi-Part)
/reel-factory Create a video about: "<ANY TOPIC OR STORY>"
- Format: <short (9:16) OR youtube (16:9)>
- Story Mode: <auto | real | fiction>
- Language: <te | en | hi | ta> (casual everyday speech — no textbook/formal wording)
- Parts: auto (if large, build Part 1 ONLY and STOP for confirmation before Parts 2..N)
- Track: auto
- Art Direction & Visibility: auto (derive colors, lighting, fonts, textures, and map style 100% from the topic & real references; ensure strong figure-ground contrast, rim lighting, and crisp framing so every human, prop, and structure is immediately clear on a phone screen)
- Assets: check common-assets/ first and responsibly reuse any assets that genuinely fit this topic to save time, but do NOT force mismatched assets — put any topic-specific assets in assets/ only
- Output: subtitles only (no top pills/badges), final output/<id>.mp4 + output/<id>.txt only (with Instagram, X/Twitter, and YouTube upload details)

---

## 3. Approve Part 1 -> Auto-Generate Parts 2..N
/reel-factory Part 1 (<SERIES_ID>) is approved!
Mark Part 1 as approved and automatically generate all remaining parts (Parts 2..N) using the exact same locked art direction, voice, casual dialogue tone, shared assets, and QA checks. Export all paired MP4 + .txt files into output/.

---

## 4. Rework Part 1 (Before Running Parts 2..N)
/reel-factory Rework Part 1 of <SERIES_ID> before touching Parts 2..N:
- Fixes needed:
  1. <fix 1>
  2. <fix 2>
Update the locked series continuity with these fixes, re-verify QA, re-export Part 1 MP4 + .txt to output/, and STOP again for my confirmation.

---

## 5. Surgical Edit on Any Finished Video
/reel-factory Rebuild output/<EPISODE_ID>.mp4 with these surgical edits only:
- Beat <XX>: <change camera / lighting / prop / framing>
- Keep story, audio, and captions unchanged unless noted.
Re-verify patched midpoint stills, re-render, and update output/<EPISODE_ID>.txt.