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

## Good vs. Bad Examples

### Telugu (`te`)
- **BAD (Textbook / Granthika):** `"మధురై మీనాక్షి ఆలయం ఒక సజీవ నగర ప్రణాళిక. చారిత్రకంగా మరియు వలయాకార ప్రాకారాలతో రూపుదిద్దుకుంది. మీరు సందర్శించారా?"`
- **GOOD (Casual Spoken Telugu):** `"ఇది మామూలు గుడి కాదు. ఈ గుడి చుట్టూనే మొత్తం ఊరు కట్టారు!"`
- **GOOD (Story Hook):** `"ఆ మంటల్లోంచి ఒక చిన్న పాప బయటకు వచ్చిందట! ఇక్కడే అసలు ట్విస్ట్ మొదలైంది."`
- **GOOD (Connectors):** Replace formal `మరియు` with `ఇంకా`, `అంతేకాదు`, or simply split into two crisp sentences.

### English (`en`)
- **BAD:** `"Today we are going to delve into this architectural marvel. Furthermore, it is a testament to ancient skill."`
- **GOOD:** `"Wait until you see the trick holding all this weight up. One hidden cable changes everything."`

### Hindi (`hi`)
- **BAD:** `"आज हम जानेंगे इस स्थापत्य चमत्कार के बारे में। इसके अलावा यह अद्भुत है।"`
- **GOOD:** `"ये कोई आम मंदिर नहीं है। इसके चारों तरफ ही पूरा शहर बसाया गया था!"`

### Tamil (`ta`)
- **BAD:** `"இன்று நாம் பார்க்கப்போகிறோம் ஒரு கட்டிடக்கலை அதிசயம். மேலும் இது பழமையானது."`
- **GOOD:** `"இது சாதாரண கோவில் இல்லை. இந்த கோவிலை சுத்தி தான் முழு ஊரையே கட்டினாங்க!"`
