# Multi-Part Series Workflow & Mandatory Part-1 Approval Gate

## Auto-Splitting (`series plan --parts auto`)
When a topic has multiple major eras, engineering secrets, or story arcs that would feel rushed in a single `short` (55–85s) or `youtube` (2–6 min) episode, `engine/series_planner.py` automatically splits it into `2–5` parts and writes gitignored `scripts/<series_id>_series.json`.

## Locked Continuity (`locked_continuity`)
Every series locks:
- `style_preset` & color `palette`
- `badge_format` (e.g., `PART 01 / 03`)
- `voice` & optional `bgm_asset`
- `shared_refs_dir` (`workspace/<series_id>/shared_refs/`) and `shared_assets_dir` (`workspace/<series_id>/shared_assets/`) so Parts 2..N reuse Part 1's approved 3D `.glb` models and look 100% consistent.

## MANDATORY Part-1 Hard Stop Rule
Whenever `total_parts > 1`:
1. Run `python -m engine.cli series run-part1 --series-id <sid>`.
2. This renders & packages **ONLY Part 1** (`output/<sid>_part01.mp4` + `.md` + `.txt`), sets `approval_status = "part1_awaiting_confirmation"`, and **STOPS immediately**.
3. Present the user with:
   - Part 1 output file paths
   - QA contact sheet (`qa_contact_sheet.png`) & Real-vs-3D comparison (`qa_ref_vs_3d.png`) summary
   - Planned episode breakdown for Parts 2..N
   - Explicit question: *"Is Part 1 good to go? Reply **approve** to auto-generate Parts 2..N with this exact locked style, or tell me what to **rework** on Part 1."*
4. **If user requests rework:** Run `series rework-part1 --series-id <sid>`, propagate any style/voice/asset fixes into `locked_continuity`, re-run QA & export Part 1, and **STOP again** for confirmation.
5. **If user approves:** Run `series approve --series-id <sid>` then `series continue --series-id <sid>`.

## Code-Level Guard
`engine/series_planner.py` enforces a hard `PermissionError` inside `continue_series()` if `approval_status != "approved_for_remaining"`. Parts 2..N can NEVER be generated accidentally before explicit user approval.
