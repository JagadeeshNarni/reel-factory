# Social Metadata Rules & Validators

Every packaged video (`output/<id>.mp4`) MUST include validated platform upload details in `output/<id>.md` and `output/<id>.txt`, enforced by `SocialUploadPackage` in `engine/schema.py`.

## Instagram Reels (`InstagramDetails`)
- `hook_line`: <= 125 characters (visible before "...more").
- `caption`: <= 2,200 characters total (including hashtags).
- `hashtags`: strictly 3–5 hashtags (each starting with `#`, no spaces).
- `cover_frame_timestamp_sec` & `cover_text`: recommended cover frame and punchy overlay text.
- `topics`: 1–3 Instagram Reels topics.
- `location_suggestion`: optional.
- `first_comment_cta`: optional engagement prompt.
- `ai_disclosure_note`: clear guidance on toggling Instagram's AI Info / synthetic label.

## X / Twitter (`TwitterDetails`)
- `post_text`: <= 280 weighted characters (standard accounts):
  - URLs (`http://` or `https://`) count as 23 chars each.
  - Emojis / supplementary Unicode planes (`ord(ch) > 0xFFFF`) count as 2 chars each.
  - Includes hashtags.
- `hashtags`: 1–3 concise tags.
- `reply_thread_or_cta`: optional follow-up reply, also <= 280 weighted chars.
- `video_title` & `video_description`: for X Media Studio / web upload.
- `alt_or_caption_note` & `reply_setting` (default `Everyone`).

## YouTube Shorts (`YouTubeDetails`)
- `title`: <= 100 characters, strictly NO `<` or `>` characters, keyword-frontloaded.
- `description`: <= 5,000 UTF-8 bytes, strictly NO `<` or `>` characters, includes hook + summary + credits + 3–5 hashtags including `#Shorts`.
- `tags`: comma-separated keywords, total length <= 500 characters including commas.
- `category`: e.g., `Education`, `Entertainment`, `Film & Animation`, `Science & Technology`.
- `made_for_kids`: `No`.
- `altered_synthetic_content`: `Yes` or `No` with explicit reason.
- `thumbnail_frame_timestamp_sec` & `thumbnail_text`.
- `pinned_comment_cta`.
- `language_and_captions`: spoken language + SRT/burned-in caption note.
