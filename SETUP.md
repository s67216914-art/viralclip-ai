# ViralClip AI — Setup Guide (v2)

## What this does
1. Downloads any YouTube video
2. AI (Groq / Llama 3.3) finds the best viral moments with exact timestamps
3. Cuts clips to 9:16 vertical format with FFmpeg
4. Burns captions onto the video using a real system font
5. Uploads directly to your YouTube channel

---

## QUICK START (3 steps)

### Step 1 — Open viralclip.py and set your Groq key
Line 14:
```
GROQ_API_KEY = "gsk_your_key_here"
```
Get a FREE key at https://console.groq.com (no credit card)

### Step 2 — Install Python + FFmpeg
**Python:** https://python.org — tick "Add Python to PATH"

**FFmpeg:**
- Windows: https://ffmpeg.org/download.html → extract → add `bin/` folder to System PATH
- Mac: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg`

### Step 3 — Run it
```
python viralclip.py https://youtube.com/watch?v=VIDEO_ID
```

---

## Output
All clips saved in `./viral_output/clips/`

- `clip_01_final.mp4` — vertical 9:16 with captions burned in
- `clip_02_final.mp4` — and so on...
- `clips_metadata.json` — all titles, captions, descriptions in one file

---

## YouTube Auto-Upload (Optional)

Skip this if you just want clips saved to your PC.

1. Go to https://console.cloud.google.com
2. Create a new project (name it "ViralClip")
3. Go to "APIs & Services" → "Enable APIs"
4. Search "YouTube Data API v3" → Enable
5. Go to "Credentials" → "Create Credentials" → "OAuth client ID"
6. Choose "Desktop app" → Download the JSON
7. Rename it to `client_secret.json`
8. Put it in the same folder as `viralclip.py`

First run opens a browser — log in to your YouTube channel once.
After that, uploads happen automatically.

---

## Settings (edit lines 14–26 in viralclip.py)

| Setting          | Default        | Description                          |
|------------------|----------------|--------------------------------------|
| GROQ_API_KEY     | (your key)     | Free from console.groq.com           |
| NUM_CLIPS        | 5              | How many clips to generate           |
| MAX_CLIP_LEN     | 45             | Max seconds per clip                 |
| NICHE            | Auto-detect    | Motivation, Finance, Tech, Comedy…   |
| CAPTION_STYLE    | TikTok / Gen Z | Style of captions                    |
| VIRAL_THRESHOLD  | 70             | Min viral score to keep a clip       |
| FONT_SIZE        | 52             | Caption text size on video           |

---

## What was fixed in v2

1. **Caption burning** — now uses a temp file + auto-detects system fonts (no more broken captions on Windows)
2. **Transcript cleaning** — properly removes VTT inline tags and duplicate lines
3. **Timestamp validation** — clips are clamped to the actual video length, max length enforced
4. **YouTube upload feedback** — clear message if `client_secret.json` is missing instead of silent skip
5. **Font detection** — automatically finds DejaVu, Arial, Calibri, Helvetica depending on OS

---

## Troubleshooting

**"FFmpeg not found"**
→ Install FFmpeg and add the `bin/` folder to your system PATH

**"No transcript found"**
→ Video has no auto-subtitles. AI will still work but timestamps may be less accurate.

**"Upload failed"**
→ Check `client_secret.json` is in the same folder as `viralclip.py`

**Captions look broken**
→ Install a font: on Linux run `sudo apt install fonts-dejavu`

**"Rate limit" from Groq**
→ Free tier allows ~30 requests/min. Wait 60 seconds and try again.

---

## Folder structure
```
viralclip/
├── viralclip.py            ← Main script (run this)
├── SETUP.md                ← This file
├── client_secret.json      ← YouTube API (optional, you add this)
├── youtube_token.pickle    ← Auto-created after first YouTube login
└── viral_output/
    ├── source.mp4          ← Downloaded video
    ├── transcript.vtt      ← Subtitles
    └── clips/
        ├── clip_01_raw.mp4
        ├── clip_01_final.mp4   ← Ready to upload!
        ├── clip_02_final.mp4
        └── clips_metadata.json
```

---

## Website

The `index.html` file is a standalone web app version of the tool.
It uses the Groq API directly from the browser — no backend needed.

To host it free:
1. Push to GitHub
2. Deploy on Vercel (vercel.com) — free forever
3. Share your URL
