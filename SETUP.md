# ViralClip AI — Setup Guide

## What this script does
1. Downloads any YouTube video
2. AI (Groq / Llama 3) finds the best viral moments
3. Cuts clips to 9:16 vertical format
4. Burns captions onto the video
5. Uploads directly to your YouTube channel

---

## Step 1 — Install Python
Download from: https://python.org (version 3.9 or higher)
✅ Tick "Add Python to PATH" during install

---

## Step 2 — Install FFmpeg
**Windows:**
1. Go to https://ffmpeg.org/download.html
2. Download the Windows build
3. Extract it, copy the `bin` folder path
4. Add it to System PATH (search "Environment Variables" in Windows)

**Mac:**
```
brew install ffmpeg
```

**Linux:**
```
sudo apt install ffmpeg
```

---

## Step 3 — Get your Groq API key (FREE)
1. Go to https://console.groq.com
2. Sign up (free, no credit card)
3. Click "API Keys" → "Create API Key"
4. Copy the key (starts with `gsk_`)
5. Open `viralclip.py` and replace `YOUR_GROQ_API_KEY` on line 16

---

## Step 4 — YouTube API setup (for auto-upload)
Skip this if you just want clips saved to your PC.

1. Go to https://console.cloud.google.com
2. Create a new project (call it "ViralClip")
3. Go to "APIs & Services" → "Enable APIs"
4. Search "YouTube Data API v3" → Enable it
5. Go to "Credentials" → "Create Credentials" → "OAuth client ID"
6. Choose "Desktop app" → Download the JSON file
7. Rename it to `client_secret.json`
8. Put it in the same folder as `viralclip.py`

First run will open a browser to connect your YouTube channel.

---

## Step 5 — Run the script

Open Terminal / Command Prompt in the script folder and run:

```
python viralclip.py https://youtube.com/watch?v=YOUR_VIDEO_ID
```

**Example:**
```
python viralclip.py https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

---

## Output
All clips saved in: `./viral_output/clips/`

Each clip:
- `clip_01_final.mp4` — vertical 9:16 with captions burned in
- `clip_02_final.mp4` — and so on...
- `clips_metadata.json` — all titles, captions, descriptions

---

## Customise settings
Open `viralclip.py` and edit lines 16–26:

| Setting | Default | Description |
|---------|---------|-------------|
| GROQ_API_KEY | (your key) | Free from console.groq.com |
| NUM_CLIPS | 5 | How many clips to make |
| MAX_CLIP_LEN | 45 | Max seconds per clip |
| NICHE | Auto-detect | Motivation, Finance, Tech, Comedy… |
| CAPTION_STYLE | TikTok / Gen Z | Style of captions |
| VIRAL_THRESHOLD | 70 | Min viral score (1-100) |
| FONT_SIZE | 48 | Caption text size |

---

## Troubleshooting

**"FFmpeg not found"** → Install FFmpeg and add to PATH (Step 2)

**"No transcript found"** → Video has no subtitles. AI will still work but less accurate.

**"Upload failed"** → Check client_secret.json is in the right folder

**"Rate limit"** → Groq free tier has limits. Wait 1 minute and try again.

---

## Folder structure
```
viralclip/
├── viralclip.py          ← Main script
├── client_secret.json    ← YouTube API (optional)
├── youtube_token.pickle  ← Auto-created after first YouTube login
├── SETUP.md              ← This file
└── viral_output/
    ├── source.mp4        ← Downloaded video
    ├── transcript.vtt    ← Subtitles
    └── clips/
        ├── clip_01_raw.mp4
        ├── clip_01_final.mp4   ← Ready to upload!
        ├── clip_02_final.mp4
        └── clips_metadata.json
```
