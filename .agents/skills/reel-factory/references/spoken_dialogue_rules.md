# Casual Spoken Storyteller Dialogue Rules

Write narration the way a sharp friend tells a gripping story in everyday conversation — NEVER like a Wikipedia article, school textbook, or formal news broadcast.

## Core Rules (Enforced by `engine/script_gen.py` + `config/dialogue_style.yaml`)
1. **Short Spoken Punches (No Paragraph Sentences):**
   - Average sentence length: `<= 10.5 words` (sweet spot: 5–9 words).
   - Single sentence max: `16 words`.
   - Per-beat word budget: `<= 26 words` for `short` (`<= 45` for `youtube`).
   - Max `2` commas per sentence (break comma-chained clauses into separate spoken sentences!).
2. **Cold-Open Hook (Beat 01, `role: "hook"`):**
   - Never open with the bare topic name, textbook definition, or `"Today we will talk about..."` / `"ఈరోజు మనం..."`.
   - Keep Beat 1 snappy (`<= 18 words`), opening with a curiosity gap, visual shock, or question.
   - Reveal the topic in Beat 02 (`role: "reveal_bridge"`).
3. **Spoken Rhythm & Energy:**
   - Mix declarative lines with natural questions (`?`, `?!`), exclamations (`!`), and suspense beats (`...`).
   - Never write walls of flat periods or repeat the same 2-word opener across back-to-back beats.
   - Zero em-dashes (`—`, `--`), semicolons (`;`), or parentheses (`(...)`) in spoken captions.
4. **Everyday Speech Only (Zero Formal/Granthika):**
   - The linter flags formal/literary phrases per language (`te`, `en`, `hi`, `ta`) and prints exact everyday replacements from `preferred_casual_replacements`.
5. **Format-Specific Outro (`role: "outro_cta"`):**
   - `short` standalone / final part -> punchy **Follow** CTA.
   - Non-final series part -> **Part N+1 cliffhanger + Follow for next part** CTA.
   - `youtube` 16:9 -> **Like, Share, Comment question, and Subscribe** CTA.

## Good vs. Bad Examples (Universal — Any Genre)

### Telugu (`te`)
- **BAD (Textbook / Granthika):** `"ఇది ఒక అరుదైన శిఖరం. చారిత్రకంగా మరియు ప్రణాళికతో రూపుదిద్దుకుంది. దీనివలన ప్రజలు ఆశ్చర్యపోయారు."`
- **GOOD (Casual Spoken Telugu):** `"ఇది మామూలు కట్టడం కాదు! దీని చుట్టూనే మొత్తం ఊరు కట్టారు... చూసిన వాళ్లంతా షాక్ అయ్యారు!"`
- **GOOD (Connectors):** Drop `మరియు` / `కావున` / `అనంతరం` / `ఉండటంతో`. Use `ఇంకా`, `అందుకే`, `ఆ తర్వాత`, or split into two short punches.

### English (`en`)
- **BAD:** `"Today we are going to delve into this architectural marvel. Furthermore, it is a testament to skill."`
- **GOOD:** `"Wait until you see the trick holding all this weight up! One hidden detail changes everything."`

### Hindi (`hi`)
- **BAD:** `"आज हम जानेंगे इसके बारे में। इसके अलावा, निष्कर्ष के तौर पर यह अद्भुत है।"`
- **GOOD:** `"ये कोई आम जगह नहीं है! यहीं से पूरी कहानी पलट गई!"`

### Tamil (`ta`)
- **BAD:** `"இன்று நாம் பார்க்கப்போகிறோம். மேலும் முடிவாக இது பழமையானது."`
- **GOOD:** `"இது சாதாரண இடம் இல்லை! இங்க தான் பெரிய ட்விஸ்ட் நடந்தது!"`
