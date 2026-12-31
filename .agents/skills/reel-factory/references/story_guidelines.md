# Story Guidelines (`--mode auto|real|fiction`)

## Mode Selection (`auto`)
When `--mode auto` is requested:
- Classify topics involving historical events, science, engineering, biographies, canonical mythology/epics, or verifiable facts as `real`.
- Classify original characters, sci-fi/fantasy premises, allegories, "what if" narratives, or invented worlds as `fiction`.

## `real` Mode Rules
- Enforce factual or canonical grounding.
- Include explicit **Source / Tradition Notes** in `scripts/<id>_story.md`.
- **Zero fabricated dates, statistics, or quotes.** If an exact date or quote is uncertain, state the period or paraphrase clearly without quotation marks.
- Keep narration crisp (150–230 words for a 45–60s reel; scaled proportionally for short smoke tests).

## `fiction` Mode Rules
- Include a compact **Story Bible** in `scripts/<id>_story.md`:
  - **Protagonist:** name, role, locked visual appearance (palette, silhouette, distinguishing prop).
  - **Setting:** time, place, dominant atmosphere and lighting palette.
  - **Visual Motif:** recurring shape, color, or physical object tying beats together.
  - **3-Act Micro-Arc:** Hook/Inciting moment -> Escalation/Turn -> Payoff/Twist.
  - **Locked Character Appearance:** never drift costume colors or silhouette across beats.

## Beat Structure
- Each beat runs 3–6 seconds and specifies:
  - `visual_mode`: e.g. `puppet_2d`, `diagram_2d`, `infographic_2d`, `cutaway_3d`, `orbital_3d`, `terrain_3d`.
  - `camera_hint`: e.g. `push_in`, `orbit_slow`, `pan_left`, `cutaway_reveal`, `static_hero`.
  - `on_screen_pill`: concise 2–5 word top badge (optional).
  - `counter_overlay`: numeric KPI/year/altitude readout (optional).
  - `sfx_cue`: optional sound cue name (gracefully ignored if `assets/sfx/` is empty).
