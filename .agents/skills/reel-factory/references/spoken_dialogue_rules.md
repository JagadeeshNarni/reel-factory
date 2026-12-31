# Casual Spoken Storyteller Dialogue Rules

Write narration the way a sharp friend tells a gripping story in everyday conversation — NEVER like a Wikipedia article, school textbook, or formal news broadcast.

## Core Rules (Enforced by `engine/script_gen.py` Dialogue Linter)
1. **Short Punchy Sentences:** Keep average sentence length `<= 14 words` (ideal 8–12 words).
2. **Cold-Open Hook (Beat 01, `role: "hook"`):** Never open with the bare topic name, textbook definition, or `"Today we will talk about..."` / `"ఈరోజు మనం..."`. Open with a mystery, visual shock, or relatable question; reveal the topic in Beat 02 (`role: "reveal_bridge"`).
3. **Zero Em-Dashes in Spoken Captions:** Never put `—` or `--` in narration text; use short sentences and natural periods.
4. **Format-Specific Outro (`role: "outro_cta"`):**
   - `short` standalone / final part -> punchy **Follow** CTA.
   - Non-final series part -> **Part N+1 cliffhanger + Follow for next part** CTA.
   - `youtube` 16:9 -> **Like, Share, Comment question, and Subscribe** CTA.

## Good vs. Bad Examples (Universal — Any Genre)

### Telugu (`te`)
- **BAD (Textbook / Granthika):** `"ఇది ఒక అరుదైన శిఖరం. చారిత్రకంగా మరియు ప్రణాళికతో రూపుదిద్దుకుంది. మీరు సందర్శించారా?"`
- **GOOD (Casual Spoken Telugu):** `"ఇది మామూలు కట్టడం కాదు. దీని చుట్టూనే మొత్తం ఊరు కట్టారు!"`
- **GOOD (Story Hook):** `"ఒక చిన్న క్లూతో అసలు ట్విస్ట్ మొదలైంది!"`
- **GOOD (Connectors):** Replace formal `మరియు` with `ఇంకా`, `అంతేకాదు`, or split into two crisp sentences.

### English (`en`)
- **BAD:** `"Today we are going to delve into this architectural marvel. Furthermore, it is a testament to skill."`
- **GOOD:** `"Wait until you see the trick holding all this weight up. One hidden detail changes everything."`

### Hindi (`hi`)
- **BAD:** `"आज हम जानेंगे इसके बारे में। इसके अलावा, निष्कर्ष के तौर पर यह अद्भुत है।"`
- **GOOD:** `"ये कोई आम जगह नहीं है। यहीं से पूरी कहानी पलट गई!"`

### Tamil (`ta`)
- **BAD:** `"இன்று நாம் பார்க்கப்போகிறோம். மேலும் முடிவாக இது பழமையானது."`
- **GOOD:** `"இது சாதாரண இடம் இல்லை. இங்க தான் பெரிய ட்விஸ்ட் நடந்தது!"`
