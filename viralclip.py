#!/usr/bin/env python3
"""
ViralClip AI — Fully Automated Pipeline
Downloads video → AI finds viral moments → Cuts clips → Burns captions → Uploads to YouTube
"""

import os
import sys
import json
import re
import subprocess
import textwrap
import time
import httpx
from pathlib import Path

# ── CONFIG ─────────────────────────────────────────────────────────────────
GROQ_API_KEY    = "YOUR_GROQ_API_KEY"       # Get free at console.groq.com
YOUTUBE_CLIENT_SECRET_FILE = "client_secret.json"  # Download from Google Console

NUM_CLIPS       = 5      # How many clips to generate
MAX_CLIP_LEN    = 45     # Max seconds per clip
NICHE           = "Auto-detect"  # e.g. Motivation, Finance, Tech, Comedy
CAPTION_STYLE   = "TikTok / Gen Z"
VIRAL_THRESHOLD = 70     # Only keep clips with score >= this

WORK_DIR        = Path("./viral_output")
FONT_SIZE       = 48
FONT_COLOR      = "white"
BOX_COLOR       = "black@0.5"
# ───────────────────────────────────────────────────────────────────────────


def log(msg, emoji="→"):
    print(f"\n{emoji}  {msg}")


def run(cmd, desc=""):
    if desc:
        log(desc, "⚙")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"   ERROR: {result.stderr[-500:]}")
        return False
    return True


def install_deps():
    log("Checking dependencies…", "📦")
    pkgs = ["yt-dlp", "httpx", "google-auth-oauthlib", "google-api-python-client"]
    for pkg in pkgs:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", pkg, "-q"],
            capture_output=True
        )
    # Check ffmpeg
    r = subprocess.run("ffmpeg -version", shell=True, capture_output=True)
    if r.returncode != 0:
        print("\n❌  FFmpeg not found! Install it:")
        print("   Windows: https://ffmpeg.org/download.html")
        print("   Mac:     brew install ffmpeg")
        print("   Linux:   sudo apt install ffmpeg")
        sys.exit(1)
    log("All dependencies ready", "✅")


def download_video(url: str) -> Path:
    log(f"Downloading video: {url}", "⬇")
    WORK_DIR.mkdir(exist_ok=True)
    out = WORK_DIR / "source.%(ext)s"
    cmd = (
        f'yt-dlp -f "bestvideo[height<=1080]+bestaudio/best[height<=1080]" '
        f'--merge-output-format mp4 '
        f'-o "{out}" '
        f'--no-playlist '
        f'"{url}"'
    )
    if not run(cmd, "Downloading video (this may take a minute)…"):
        sys.exit(1)

    files = list(WORK_DIR.glob("source.*"))
    if not files:
        print("❌  Download failed — check the URL")
        sys.exit(1)
    log(f"Downloaded: {files[0].name}", "✅")
    return files[0]


def get_transcript(url: str) -> str:
    log("Fetching transcript / subtitles…", "📝")
    out = WORK_DIR / "transcript"
    cmd = (
        f'yt-dlp --write-auto-sub --skip-download '
        f'--sub-format vtt --sub-lang en '
        f'-o "{out}" "{url}"'
    )
    run(cmd)

    vtt_files = list(WORK_DIR.glob("transcript*.vtt"))
    if vtt_files:
        raw = vtt_files[0].read_text(encoding="utf-8", errors="ignore")
        # Strip VTT tags and timestamps
        lines = []
        for line in raw.splitlines():
            if "-->" in line or line.startswith("WEBVTT") or line.strip().isdigit():
                continue
            clean = re.sub(r"<[^>]+>", "", line).strip()
            if clean and clean not in lines[-3:] if lines else True:
                lines.append(clean)
        transcript = " ".join(lines)[:8000]
        log(f"Transcript extracted ({len(transcript)} chars)", "✅")
        return transcript

    log("No subtitles found — using URL only for AI analysis", "⚠")
    return f"Video URL: {url} (no transcript available — analyze based on typical content for this type of video)"


def ai_find_clips(url: str, transcript: str) -> list:
    log("Sending to Groq AI to find viral moments…", "🤖")

    prompt = f"""You are the world's #1 viral short-form video editor. Find the best moments to clip.

Video URL: {url}
Transcript excerpt: {transcript[:4000]}

Settings:
- Generate: {NUM_CLIPS} clips
- Max duration: {MAX_CLIP_LEN} seconds each
- Niche: {NICHE}
- Caption style: {CAPTION_STYLE}
- Viral threshold: {VIRAL_THRESHOLD}

Find moments that STOP THE SCROLL — controversial opinions, shocking stats, emotional peaks, strong hooks.

Return ONLY a valid JSON array. No markdown. No backticks. Start with [ and end with ].

Each object must have exactly these fields:
{{
  "title": "short clip title 5-7 words",
  "start": "MM:SS",
  "end": "MM:SS",
  "duration": 35,
  "viralScore": 88,
  "hookReason": "One sentence why this stops the scroll",
  "caption": "Viral caption with emojis. HOOK IN CAPS first line. Then value. Then CTA. 60-80 words.",
  "ytTitle": "YouTube Shorts title max 60 chars",
  "ytDescription": "YouTube description 2 sentences then hashtags #Shorts #viral + 5 niche tags"
}}

Generate exactly {NUM_CLIPS} clips. Only include clips with viralScore >= {VIRAL_THRESHOLD}. Make durations realistic and under {MAX_CLIP_LEN}s."""

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    body = {
        "model": "llama-3.3-70b-versatile",
        "max_tokens": 2000,
        "temperature": 0.7,
        "messages": [{"role": "user", "content": prompt}]
    }

    try:
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions",
                       headers=headers, json=body, timeout=60)
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]

        # Clean and parse JSON
        raw = re.sub(r"```json|```", "", raw).strip()
        start = raw.find("[")
        end   = raw.rfind("]")
        if start == -1 or end == -1:
            raise ValueError("No JSON array in response")
        raw = raw[start:end+1]
        raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw)

        clips = json.loads(raw)
        log(f"AI found {len(clips)} viral clips", "✅")
        return clips

    except Exception as e:
        print(f"❌  AI error: {e}")
        sys.exit(1)


def ts_to_seconds(ts: str) -> float:
    """Convert MM:SS or HH:MM:SS to seconds."""
    parts = ts.strip().split(":")
    parts = [float(p) for p in parts]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    elif len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return 0


def cut_clip(source: Path, start_ts: str, end_ts: str, out_path: Path) -> bool:
    """Cut a clip from source video, crop to 9:16 vertical."""
    start = ts_to_seconds(start_ts)
    duration = ts_to_seconds(end_ts) - start
    if duration <= 0:
        duration = 30  # fallback

    # Get video dimensions
    probe = subprocess.run(
        f'ffprobe -v error -select_streams v:0 '
        f'-show_entries stream=width,height '
        f'-of json "{source}"',
        shell=True, capture_output=True, text=True
    )
    try:
        info = json.loads(probe.stdout)
        w = info["streams"][0]["width"]
        h = info["streams"][0]["height"]
    except Exception:
        w, h = 1920, 1080

    # Calculate 9:16 crop
    target_w = min(w, int(h * 9 / 16))
    target_h = min(h, int(w * 16 / 9))
    x_offset = (w - target_w) // 2
    y_offset = (h - target_h) // 2

    cmd = (
        f'ffmpeg -y -ss {start} -i "{source}" -t {duration} '
        f'-vf "crop={target_w}:{target_h}:{x_offset}:{y_offset},scale=1080:1920:flags=lanczos" '
        f'-c:v libx264 -preset fast -crf 23 '
        f'-c:a aac -b:a 128k '
        f'"{out_path}" -loglevel error'
    )
    return run(cmd)


def burn_captions(clip_path: Path, caption: str, out_path: Path) -> bool:
    """Burn caption text onto the video."""
    # Wrap caption to ~30 chars per line for vertical video
    wrapped = textwrap.fill(caption[:200], width=28)
    # Escape special chars for ffmpeg
    safe = wrapped.replace("'", "\\'").replace(":", "\\:").replace("\\n", "\n")
    # Write to temp file to avoid shell escaping issues
    txt_file = clip_path.parent / "caption.txt"
    txt_file.write_text(safe, encoding="utf-8")

    cmd = (
        f'ffmpeg -y -i "{clip_path}" '
        f'-vf "drawtext=textfile=\'{txt_file}\':'
        f'fontsize={FONT_SIZE}:'
        f'fontcolor={FONT_COLOR}:'
        f'box=1:boxcolor={BOX_COLOR}:boxborderw=10:'
        f'x=(w-text_w)/2:'
        f'y=h*0.75:'
        f'line_spacing=8" '
        f'-c:v libx264 -preset fast -crf 23 '
        f'-c:a copy '
        f'"{out_path}" -loglevel error'
    )
    return run(cmd)


def upload_to_youtube(video_path: Path, title: str, description: str) -> str:
    """Upload clip to YouTube using the Data API v3."""
    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        import pickle

        SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
        creds = None
        token_file = Path("youtube_token.pickle")

        if token_file.exists():
            with open(token_file, "rb") as f:
                creds = pickle.load(f)

        if not creds or not creds.valid:
            if not Path(YOUTUBE_CLIENT_SECRET_FILE).exists():
                log("⚠  No client_secret.json found — skipping YouTube upload", "⚠")
                log("   See SETUP.md for YouTube API setup instructions", "📖")
                return ""
            flow = InstalledAppFlow.from_client_secrets_file(
                YOUTUBE_CLIENT_SECRET_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)
            with open(token_file, "wb") as f:
                pickle.dump(creds, f)

        youtube = build("youtube", "v3", credentials=creds)

        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "tags": ["Shorts", "viral", "clips"],
                "categoryId": "22"
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False
            }
        }

        media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True,
                                mimetype="video/mp4")
        request = youtube.videos().insert(part="snippet,status",
                                          body=body, media_body=media)

        log(f"Uploading: {title[:50]}…", "⬆")
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"   Upload progress: {pct}%", end="\r")

        video_id = response["id"]
        url = f"https://youtube.com/shorts/{video_id}"
        log(f"Uploaded! {url}", "🎉")
        return url

    except Exception as e:
        log(f"Upload error: {e}", "❌")
        return ""


def save_metadata(clips: list, output_dir: Path):
    """Save all clip metadata to a JSON file."""
    meta_file = output_dir / "clips_metadata.json"
    meta_file.write_text(json.dumps(clips, indent=2, ensure_ascii=False))
    log(f"Metadata saved to {meta_file}", "💾")


def main():
    print("\n" + "="*55)
    print("  🔥  ViralClip AI — Fully Automated Pipeline")
    print("="*55)

    if len(sys.argv) < 2:
        print("\nUsage:  python viralclip.py <YouTube_URL>")
        print("Example: python viralclip.py https://youtube.com/watch?v=abc123")
        sys.exit(1)

    url = sys.argv[1]

    # Check API key
    if GROQ_API_KEY == "YOUR_GROQ_API_KEY":
        print("\n❌  Set your Groq API key in viralclip.py (line 16)")
        print("   Get free key at: console.groq.com")
        sys.exit(1)

    install_deps()

    # Step 1: Download
    source = download_video(url)

    # Step 2: Get transcript
    transcript = get_transcript(url)

    # Step 3: AI analysis
    clips = ai_find_clips(url, transcript)

    # Step 4: Process each clip
    output_dir = WORK_DIR / "clips"
    output_dir.mkdir(exist_ok=True)

    results = []
    for i, clip in enumerate(clips, 1):
        title = clip.get("title", f"Clip {i}")
        log(f"Processing clip {i}/{len(clips)}: {title}", "✂")

        raw_path     = output_dir / f"clip_{i:02d}_raw.mp4"
        caption_path = output_dir / f"clip_{i:02d}_final.mp4"

        # Cut
        ok = cut_clip(source, clip["start"], clip["end"], raw_path)
        if not ok:
            log(f"Skipping clip {i} — cut failed", "⚠")
            continue

        # Burn captions
        caption_text = clip.get("caption", "")
        ok = burn_captions(raw_path, caption_text, caption_path)
        if not ok:
            log("Caption burn failed — using raw clip", "⚠")
            caption_path = raw_path

        log(f"Clip {i} ready: {caption_path.name}", "✅")

        # Upload to YouTube
        yt_url = upload_to_youtube(
            caption_path,
            clip.get("ytTitle", title),
            clip.get("ytDescription", "")
        )

        results.append({**clip, "file": str(caption_path), "youtubeUrl": yt_url})

        # Small delay between uploads
        if i < len(clips):
            time.sleep(2)

    # Step 5: Save metadata
    save_metadata(results, output_dir)

    # Summary
    print("\n" + "="*55)
    print("  ✅  ALL DONE!")
    print("="*55)
    for r in results:
        yt = r.get("youtubeUrl", "")
        print(f"\n  📹 {r.get('title','')}")
        print(f"     File:    {r.get('file','')}")
        print(f"     Score:   {r.get('viralScore','?')}/100")
        if yt:
            print(f"     YouTube: {yt}")
    print()


if __name__ == "__main__":
    main()
