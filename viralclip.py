#!/usr/bin/env python3
"""
ViralClip AI — Fully Automated Pipeline (Fixed v2)
Downloads video → AI finds viral moments → Cuts clips → Burns captions → Uploads to YouTube
"""

import os
import sys
import json
import re
import subprocess
import textwrap
import time
import tempfile
import httpx
from pathlib import Path

# ── CONFIG ─────────────────────────────────────────────────────────────────
GROQ_API_KEY               = "YOUR_GROQ_API_KEY"      # Free at console.groq.com
YOUTUBE_CLIENT_SECRET_FILE = "client_secret.json"     # Download from Google Console

NUM_CLIPS        = 5           # How many clips to generate
MAX_CLIP_LEN     = 45          # Max seconds per clip
NICHE            = "Auto-detect"  # Motivation, Finance, Tech, Comedy, etc.
CAPTION_STYLE    = "TikTok / Gen Z"
VIRAL_THRESHOLD  = 70          # Only keep clips scoring >= this

WORK_DIR         = Path("./viral_output")
FONT_SIZE        = 52
FONT_COLOR       = "white"
BOX_COLOR        = "black@0.6"
# ───────────────────────────────────────────────────────────────────────────


def log(msg, emoji="→"):
    print(f"\n{emoji}  {msg}")


def run(cmd, desc=""):
    if desc:
        log(desc, "⚙")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"   ERROR: {result.stderr[-600:]}")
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
    r = subprocess.run("ffmpeg -version", shell=True, capture_output=True)
    if r.returncode != 0:
        print("\n❌  FFmpeg not found! Install it:")
        print("   Windows : https://ffmpeg.org/download.html  (add bin/ to PATH)")
        print("   Mac     : brew install ffmpeg")
        print("   Linux   : sudo apt install ffmpeg")
        sys.exit(1)
    log("All dependencies ready", "✅")


def get_video_duration(path: Path) -> float:
    """Return video duration in seconds using ffprobe."""
    r = subprocess.run(
        f'ffprobe -v error -show_entries format=duration '
        f'-of default=noprint_wrappers=1:nokey=1 "{path}"',
        shell=True, capture_output=True, text=True
    )
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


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
        seen = set()
        lines = []
        for line in raw.splitlines():
            line = line.strip()
            if "-->" in line or line.startswith("WEBVTT") or line.isdigit() or not line:
                continue
            # Strip VTT inline tags like <00:00:01.000><c>
            clean = re.sub(r"<[^>]+>", "", line).strip()
            # Remove duplicate consecutive lines
            if clean and clean not in seen:
                seen.add(clean)
                lines.append(clean)
            if len(lines) > 600:
                break
        transcript = " ".join(lines)[:8000]
        log(f"Transcript extracted ({len(transcript)} chars)", "✅")
        return transcript

    log("No subtitles found — AI will analyse based on URL only", "⚠")
    return f"Video URL: {url} — no transcript available. Estimate viral moments based on typical content patterns."


def ts_to_seconds(ts: str) -> float:
    """Convert MM:SS or HH:MM:SS to seconds. Returns 0 on failure."""
    ts = ts.strip()
    try:
        parts = [float(p) for p in ts.split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        elif len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except ValueError:
        pass
    return 0.0


def validate_clips(clips: list, video_duration: float) -> list:
    """
    FIX #3 — Validate and clamp timestamps so no clip goes out of bounds.
    Also enforce MAX_CLIP_LEN.
    """
    valid = []
    for i, c in enumerate(clips):
        start = ts_to_seconds(c.get("start", "0:00"))
        end   = ts_to_seconds(c.get("end",   "0:30"))

        # Clamp to video length
        if video_duration > 0:
            start = min(start, video_duration - 5)
            end   = min(end,   video_duration)

        # Ensure end > start
        if end <= start:
            end = start + 30

        # Enforce max clip length
        if end - start > MAX_CLIP_LEN:
            end = start + MAX_CLIP_LEN

        # Must be at least 5 seconds
        if end - start < 5:
            log(f"Clip {i+1} too short after validation — skipping", "⚠")
            continue

        c["start_sec"] = start
        c["end_sec"]   = end
        valid.append(c)

    return valid


def ai_find_clips(url: str, transcript: str) -> list:
    log("Sending to Groq AI to find viral moments…", "🤖")

    prompt = f"""You are the world's #1 viral short-form video editor. Analyse this video and find the BEST moments to clip.

Video URL: {url}
Transcript: {transcript[:4000]}

Settings:
- Generate exactly {NUM_CLIPS} clips
- Each clip max {MAX_CLIP_LEN} seconds
- Niche: {NICHE}
- Caption style: {CAPTION_STYLE}
- Only clips with viralScore >= {VIRAL_THRESHOLD}

Find moments with: shocking stats, controversial opinions, emotional peaks, plot twists, strong hooks.

IMPORTANT RULES:
1. Return ONLY a raw JSON array. No markdown, no backticks, no explanation.
2. Start your response with [ and end with ]
3. Timestamps must be realistic for the video length
4. Never put actual newlines inside string values — use \\n if needed

Each object must have exactly these fields:
{{
  "title": "5-7 word clip title",
  "start": "MM:SS",
  "end": "MM:SS",
  "duration": 35,
  "viralScore": 88,
  "hookReason": "One sentence: why this stops the scroll",
  "caption": "HOOK IN CAPS first line. Then value. Then CTA with emojis. 60-80 words total.",
  "ytTitle": "YouTube Shorts title under 60 chars",
  "ytDescription": "2 sentence description then hashtags #Shorts #viral plus 5 niche tags"
}}"""

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    body = {
        "model": "llama-3.3-70b-versatile",
        "max_tokens": 2500,
        "temperature": 0.65,
        "messages": [{"role": "user", "content": prompt}]
    }

    try:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers, json=body, timeout=90
        )
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]

        # FIX #2 — Robust JSON cleaning
        raw = re.sub(r"```json|```", "", raw).strip()
        start_idx = raw.find("[")
        end_idx   = raw.rfind("]")
        if start_idx == -1 or end_idx == -1:
            raise ValueError("AI response did not contain a JSON array")
        raw = raw[start_idx:end_idx + 1]

        # Remove control characters that break JSON parsing
        raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw)
        # Replace literal newlines inside strings with space
        raw = re.sub(r'(?<!\\)\n', ' ', raw)

        clips = json.loads(raw)
        log(f"AI found {len(clips)} viral clips", "✅")
        return clips

    except json.JSONDecodeError as e:
        print(f"❌  JSON parse error: {e}")
        print(f"   Raw response snippet: {raw[:300]}")
        sys.exit(1)
    except Exception as e:
        print(f"❌  AI error: {e}")
        sys.exit(1)


def get_system_font() -> str:
    """
    FIX #5 — Find a real font file on the system so captions look good.
    Returns a path string or empty string if none found.
    """
    candidates = [
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        # Mac
        "/Library/Fonts/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
        # Windows
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


def cut_clip(source: Path, start_sec: float, end_sec: float, out_path: Path) -> bool:
    """Cut a clip and crop to 9:16 vertical."""
    duration = end_sec - start_sec

    # Get dimensions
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

    # Crop to 9:16
    target_w = min(w, int(h * 9 / 16))
    target_h = min(h, int(w * 16 / 9))
    x_off = (w - target_w) // 2
    y_off = (h - target_h) // 2

    cmd = (
        f'ffmpeg -y -ss {start_sec:.2f} -i "{source}" -t {duration:.2f} '
        f'-vf "crop={target_w}:{target_h}:{x_off}:{y_off},scale=1080:1920:flags=lanczos" '
        f'-c:v libx264 -preset fast -crf 23 '
        f'-c:a aac -b:a 128k '
        f'"{out_path}" -loglevel error'
    )
    return run(cmd)


def burn_captions(clip_path: Path, caption: str, out_path: Path) -> bool:
    """
    FIX #1 + #5 — Burn captions using a temp file and a real system font.
    Handles special characters safely.
    """
    font_path = get_system_font()

    # Wrap to ~26 chars per line for vertical video
    wrapped = textwrap.fill(caption[:220], width=26)

    # Write caption to temp file — avoids all shell escaping issues
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    )
    tmp.write(wrapped)
    tmp.close()
    txt_file = tmp.name

    # Build font option
    if font_path:
        font_opt = f"fontfile='{font_path}':"
    else:
        font_opt = ""   # ffmpeg will use its built-in default

    # Escape the txt_file path for ffmpeg (handle Windows backslashes)
    safe_txt = txt_file.replace("\\", "/").replace("'", "\\'").replace(":", "\\:")

    cmd = (
        f'ffmpeg -y -i "{clip_path}" '
        f'-vf "drawtext=textfile=\'{safe_txt}\':'
        f'{font_opt}'
        f'fontsize={FONT_SIZE}:'
        f'fontcolor={FONT_COLOR}:'
        f'box=1:boxcolor={BOX_COLOR}:boxborderw=12:'
        f'x=(w-text_w)/2:'
        f'y=h*0.72:'
        f'line_spacing=10" '
        f'-c:v libx264 -preset fast -crf 23 '
        f'-c:a copy '
        f'"{out_path}" -loglevel error'
    )
    ok = run(cmd)
    try:
        os.unlink(txt_file)
    except OSError:
        pass
    return ok


def upload_to_youtube(video_path: Path, title: str, description: str) -> str:
    """FIX #4 — Upload to YouTube, with clear error messages instead of silent skip."""
    if not Path(YOUTUBE_CLIENT_SECRET_FILE).exists():
        # FIX #4: tell user clearly
        print(f"\n   ℹ️  YouTube upload skipped — {YOUTUBE_CLIENT_SECRET_FILE} not found.")
        print("      Your clip is saved locally. See SETUP.md to enable auto-upload.")
        return ""

    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        import pickle

        SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
        token_file = Path("youtube_token.pickle")
        creds = None

        if token_file.exists():
            with open(token_file, "rb") as f:
                creds = pickle.load(f)

        if not creds or not creds.valid:
            flow = InstalledAppFlow.from_client_secrets_file(
                YOUTUBE_CLIENT_SECRET_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)
            with open(token_file, "wb") as f:
                pickle.dump(creds, f)

        youtube = build("youtube", "v3", credentials=creds)

        body = {
            "snippet": {
                "title":       title[:100],
                "description": description[:5000],
                "tags":        ["Shorts", "viral", "clips"],
                "categoryId":  "22"
            },
            "status": {
                "privacyStatus":             "public",
                "selfDeclaredMadeForKids":   False
            }
        }

        media = MediaFileUpload(
            str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4"
        )
        request = youtube.videos().insert(
            part="snippet,status", body=body, media_body=media
        )

        log(f"Uploading to YouTube: {title[:50]}…", "⬆")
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
        log(f"YouTube upload failed: {e}", "❌")
        print("   Clip is still saved locally.")
        return ""


def save_metadata(clips: list, output_dir: Path):
    meta_file = output_dir / "clips_metadata.json"
    meta_file.write_text(json.dumps(clips, indent=2, ensure_ascii=False))
    log(f"Metadata saved: {meta_file}", "💾")


def main():
    print("\n" + "=" * 56)
    print("  🔥  ViralClip AI — Fully Automated Pipeline v2")
    print("=" * 56)

    if len(sys.argv) < 2:
        print("\nUsage:  python viralclip.py <YouTube_URL>")
        print("Example: python viralclip.py https://youtube.com/watch?v=abc123")
        sys.exit(1)

    url = sys.argv[1]

    if GROQ_API_KEY == "YOUR_GROQ_API_KEY":
        print("\n❌  Set your Groq API key in viralclip.py (line 14)")
        print("   Get free key at: console.groq.com")
        sys.exit(1)

    install_deps()

    # Step 1 — Download
    source = download_video(url)
    video_duration = get_video_duration(source)
    log(f"Video duration: {video_duration:.0f}s", "🎬")

    # Step 2 — Transcript
    transcript = get_transcript(url)

    # Step 3 — AI analysis
    clips = ai_find_clips(url, transcript)

    # Step 4 — Validate timestamps (FIX #3)
    clips = validate_clips(clips, video_duration)
    if not clips:
        print("\n❌  No valid clips after timestamp validation. Try a longer video.")
        sys.exit(1)

    # Step 5 — Process clips
    output_dir = WORK_DIR / "clips"
    output_dir.mkdir(exist_ok=True)

    results = []
    for i, clip in enumerate(clips, 1):
        title = clip.get("title", f"Clip {i}")
        log(f"Processing clip {i}/{len(clips)}: {title}", "✂")

        raw_path     = output_dir / f"clip_{i:02d}_raw.mp4"
        caption_path = output_dir / f"clip_{i:02d}_final.mp4"

        ok = cut_clip(source, clip["start_sec"], clip["end_sec"], raw_path)
        if not ok or not raw_path.exists():
            log(f"Skipping clip {i} — cut failed", "⚠")
            continue

        caption_text = clip.get("caption", "")
        if caption_text:
            ok = burn_captions(raw_path, caption_text, caption_path)
            if not ok:
                log("Caption burn failed — using raw clip (check font install)", "⚠")
                caption_path = raw_path
        else:
            caption_path = raw_path

        log(f"Clip {i} ready: {caption_path.name}", "✅")

        yt_url = upload_to_youtube(
            caption_path,
            clip.get("ytTitle", title),
            clip.get("ytDescription", "")
        )

        results.append({**clip, "file": str(caption_path), "youtubeUrl": yt_url})

        if i < len(clips):
            time.sleep(2)

    save_metadata(results, output_dir)

    print("\n" + "=" * 56)
    print("  ✅  ALL DONE!")
    print("=" * 56)
    for r in results:
        yt = r.get("youtubeUrl", "")
        print(f"\n  📹  {r.get('title', '')}")
        print(f"      File     : {r.get('file', '')}")
        print(f"      Score    : {r.get('viralScore', '?')}/100")
        print(f"      Hook     : {r.get('hookReason', '')}")
        if yt:
            print(f"      YouTube  : {yt}")
    print()


if __name__ == "__main__":
    main()
