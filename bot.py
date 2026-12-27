import os
import re
import sys
import glob
import json
import time
import math
import base64
import shutil
import socket
import asyncio
import tempfile
import subprocess
from datetime import datetime, timedelta, timezone
import xml.etree.ElementTree as ET
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

# Ensure live unbuffered logs on GitHub Actions
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

# Optional third-party imports with safe fallbacks
try:
    import yt_dlp
    HAS_YTDLP = True
except ImportError:
    yt_dlp = None
    HAS_YTDLP = False

try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    edge_tts = None
    HAS_EDGE_TTS = False

try:
    from gtts import gTTS
    HAS_GTTS = True
except ImportError:
    gTTS = None
    HAS_GTTS = False

try:
    from youtube_transcript_api import YouTubeTranscriptApi
    HAS_YT_TRANSCRIPT = True
except ImportError:
    YouTubeTranscriptApi = None
    HAS_YT_TRANSCRIPT = False

try:
    from curl_cffi import requests as cffi_requests
    HAS_CFFI = True
except ImportError:
    cffi_requests = None
    HAS_CFFI = False

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    HAS_TELETHON = True
except ImportError:
    TelegramClient = None
    StringSession = None
    HAS_TELETHON = False

try:
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request as GoogleAuthRequest
    from googleapiclient.discovery import build as google_build
    from googleapiclient.http import MediaFileUpload
    HAS_YOUTUBE_API = True
except ImportError:
    Credentials = None
    GoogleAuthRequest = None
    google_build = None
    MediaFileUpload = None
    HAS_YOUTUBE_API = False

# ==================================================================
# Configuration (ALL Secrets Loaded Strictly from Environment / GitHub Secrets)
# Safe for Public GitHub Repositories — NEVER hardcode keys or tokens here!
# ==================================================================
YOUTUBE_CHANNEL_URL = os.getenv("YOUTUBE_CHANNEL_URL", "https://www.youtube.com/@Dr_Bob").strip()
CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
CUSTOM_VIDEO_URL = os.getenv("CUSTOM_VIDEO_URL", "").strip()
MIN_VIDEO_DURATION = int(os.getenv("MIN_VIDEO_DURATION", "120"))   # Skip Shorts (< 2 min)
MAX_VIDEO_DURATION = int(os.getenv("MAX_VIDEO_DURATION", "900"))   # Strictly under 15 min (< 900s)

# TikTok 9:16 Vertical Companion Video Settings (Sent to Telegram alongside YouTube video)
ENABLE_TIKTOK_VERSION = os.getenv("ENABLE_TIKTOK_VERSION", "true").lower() == "true"
TIKTOK_MAX_DURATION = int(os.getenv("TIKTOK_MAX_DURATION", "0"))   # 0 = full video, or set e.g. 180 / 600 sec cap
CHANNEL_SCAN_LIMIT = int(os.getenv("CHANNEL_SCAN_LIMIT", "200"))

# Time-Frame Splitting & Natural Speed-Sync Settings (<= 15 frames, 0.80x - 2.00x)
MAX_TIME_FRAMES = max(1, min(15, int(os.getenv("MAX_TIME_FRAMES", "15"))))
TARGET_FRAME_SEC = float(os.getenv("TARGET_FRAME_SEC", "85.0"))  # ~60-90s per frame, capped at <= 15 frames
MIN_VIDEO_SPEED = float(os.getenv("MIN_VIDEO_SPEED", "0.80"))    # Natural slowdown floor
MAX_VIDEO_SPEED = float(os.getenv("MAX_VIDEO_SPEED", "2.00"))    # Natural speedup ceiling

GEMINI_API_KEYS = [
    k.strip()
    for k in (os.getenv("GEMINI_API_KEYS") or os.getenv("GEMINI_API_KEY") or "").split(",")
    if k.strip()
]

# Text script models (strongest Sinhala first)
GEMINI_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_MODELS",
        "gemini-2.5-flash,gemini-2.5-flash-lite,gemini-3.6-flash,gemini-3.8-flash,gemini-2.0-flash",
    ).split(",")
    if m.strip()
]

# Full-Story Coherence Fix Models (High-Output 64K models: Neon -> Hydrogen -> Flash fallback)
ENABLE_FULL_STORY_FIX = os.getenv("ENABLE_FULL_STORY_FIX", "true").lower() == "true"
GEMINI_FULL_FIX_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_FULL_FIX_MODELS",
        "gemini-4-neon,gemini-4-hydrogen,gemini-3.8-flash",
    ).split(",")
    if m.strip()
]

# Native AI Voice models (Google AI Studio Free Tier — uses same GEMINI_API_KEY!)
GEMINI_TTS_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_TTS_MODELS",
        "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts",
    ).split(",")
    if m.strip()
]
GEMINI_TTS_VOICE = os.getenv("GEMINI_TTS_VOICE", "Charon").strip()  # Deep male narrator voice
GEMINI_TTS_STYLE = os.getenv(
    "GEMINI_TTS_STYLE",
    "Clear, deep, calm, suspenseful Sinhala male horror storyteller with crystal-clear pronunciation and smooth natural human pacing",
).strip()
TTS_ENGINE = os.getenv("TTS_ENGINE", "gemini").strip().lower()  # "gemini" (primary + edge fallback) or "edge"

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "").strip()
RAPIDAPI_HOST = os.getenv("RAPIDAPI_HOST", "youtube-v2.p.rapidapi.com").strip()

# Telegram Settings (Supports up to 2 GB video uploads via Telethon MTProto)
TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", "0") or "0")
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_SESSION_STRING = os.getenv("TELEGRAM_SESSION_STRING", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# Interactive Telegram Script Review & Pre-YouTube Upload Approval Settings
TELEGRAM_SCRIPT_REVIEW = os.getenv("TELEGRAM_SCRIPT_REVIEW", "true").lower() == "true"
TELEGRAM_REVIEW_TIMEOUT_SEC = int(os.getenv("TELEGRAM_REVIEW_TIMEOUT_SEC", "1200"))  # 1200s = 20 min auto-proceed if no reply
TELEGRAM_REVIEW_POLL_SEC = max(2, int(os.getenv("TELEGRAM_REVIEW_POLL_SEC", "5")))
TELEGRAM_REVIEW_ON_TIMEOUT = os.getenv("TELEGRAM_REVIEW_ON_TIMEOUT", "proceed").strip().lower()  # "proceed" or "abort"
TELEGRAM_UPLOAD_APPROVAL = os.getenv("TELEGRAM_UPLOAD_APPROVAL", "false").lower() == "true"
TELEGRAM_UPLOAD_TIMEOUT_SEC = int(os.getenv("TELEGRAM_UPLOAD_TIMEOUT_SEC", "1200"))
TELEGRAM_UPLOAD_ON_TIMEOUT = os.getenv("TELEGRAM_UPLOAD_ON_TIMEOUT", "proceed").strip().lower()  # "proceed" or "skip"

# Exact Multi-Day Auto-Posting Interval (Default: 1 video every 3 days)
POST_INTERVAL_DAYS = max(0, int(os.getenv("POST_INTERVAL_DAYS", "3")))
FORCE_RUN = os.getenv("FORCE_RUN", "false").lower() == "true"
LAST_POST_FILE = os.getenv("LAST_POST_FILE", "last_post.txt").strip() or "last_post.txt"

# YouTube Data API v3 Settings (Direct Long Video Upload)
YT_CLIENT_ID = os.getenv("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.getenv("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.getenv("YT_REFRESH_TOKEN", "").strip()
YOUTUBE_CATEGORY_ID = os.getenv("YOUTUBE_CATEGORY_ID", "24").strip()
YOUTUBE_PRIVACY = os.getenv("YOUTUBE_PRIVACY", "public").strip()

# PublishQ API Settings (Auto-Schedule Video + Thumbnail + Title + Description + Tags to YouTube!)
# Store your key safely in GitHub Secrets as PUBLISHQ_API_KEY (NEVER hardcode pq_live_... here!)
PUBLISHQ_API_KEY = os.getenv("PUBLISHQ_API_KEY", "").strip()
PUBLISHQ_ACCOUNT_ID = os.getenv("PUBLISHQ_ACCOUNT_ID", "").strip()  # Optional: auto-detects connected YouTube channel if empty
PUBLISHQ_SCHEDULE_TIME = os.getenv("PUBLISHQ_SCHEDULE_TIME", "18:30").strip()  # 18:30 = 6:30 PM Sri Lanka time
PUBLISHQ_TZ_OFFSET = float(os.getenv("PUBLISHQ_TZ_OFFSET", "5.5"))             # Sri Lanka UTC+05:30

# Cloudflare Workers AI Thumbnail Settings (100% Free Daily Neurons)
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
CF_IMAGE_MODEL = os.getenv("CF_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell").strip()

# Realistic Cinematic Dark Horror Thumbnail Engine (Photorealistic Red/Cyan Lighting + Clean White/Yellow Sinhala Text, ZERO SCP Stamps)
# "auto" = tries Gemini Image API first, then falls back to Cloudflare FLUX photorealistic art + upgraded Pillow compositor
THUMB_ENGINE = os.getenv("THUMB_ENGINE", "auto").strip().lower()
GEMINI_IMAGE_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_IMAGE_MODELS",
        "gemini-3.1-flash-image,gemini-3-pro-image,gemini-nano-banana-3,gemini-3.1-flash-lite-image",
    ).split(",")
    if m.strip()
]

YT_COOKIES_B64 = os.getenv("YT_COOKIES_B64", "").strip()
YT_COOKIES = os.getenv("YT_COOKIES", "").strip()

PER_RUN = int(os.getenv("PER_RUN", "1"))
MAX_TRIES = int(os.getenv("MAX_TRIES", "3"))
VIDEO_MODE = os.getenv("VIDEO_MODE", "landscape").strip().lower()
SPEED = float(os.getenv("VIDEO_SPEED", "1.02"))

# Edge-TTS Fallback Settings (si-LK-SameeraNeural — tuned for clear, smooth Sinhala)
VOICE = os.getenv("TTS_VOICE", "si-LK-SameeraNeural").strip()
VOICE_PITCH = os.getenv("TTS_PITCH", "-1Hz").strip()
VOICE_RATE = os.getenv("TTS_RATE", "-3%").strip()
SPOOKY_AUDIO_FX = os.getenv("SPOOKY_AUDIO_FX", "true").lower() == "true"
ADD_DARK_AMBIENCE = os.getenv("ADD_DARK_AMBIENCE", "true").lower() == "true"
BGM_FILE = os.getenv("BGM_FILE", "bgm (11).mp3").strip()   # Auto-detects bgm.mp3, bgm (11).mp3, or any bgm*.mp3 in repo root!
BGM_YOUTUBE_URL = os.getenv("BGM_YOUTUBE_URL", "https://www.youtube.com/watch?v=MzqTs315WAM").strip()  # Fallback No-Copyright Horror BGM from YouTube
BGM_URL = os.getenv("BGM_URL", "").strip()                 # Optional direct MP3/WAV download URL for background music
BGM_VOLUME = float(os.getenv("BGM_VOLUME", "0.26"))        # Clearly audible horror BGM under narration (0.18 - 0.35 recommended)
BGM_DUCKING = os.getenv("BGM_DUCKING", "true").lower() == "true"  # Auto-duck music slightly while narrator speaks
WORDS_PER_SECOND = float(os.getenv("WORDS_PER_SECOND", "2.25"))

INTRO_TEXT = os.getenv("INTRO_TEXT", "").strip()  # Empty by default: Frame 1 opens directly with a custom high-retention hook (no cliché intros!)
OUTRO_TEXT = os.getenv(
    "OUTRO_TEXT",
    "ඉතින් මේ අභිරහස් කතාව ගැන ඔයාලට මොකද හිතෙන්නේ? පහළින් කමෙන්ට් එකක් දාලා, තවත් මේ වගේ භයානක කතා අහන්න අපිව සබ්ස්ක්‍රයිබ් කරන්න.",
)
BRAND_WATERMARK = os.getenv("BRAND_WATERMARK", "").strip()
ENABLE_WARP_PROXY = os.getenv("ENABLE_WARP_PROXY", "false").lower() == "true"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansSinhala-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
FONT_PATH = next((p for p in FONT_CANDIDATES if os.path.exists(p)), FONT_CANDIDATES[-1])

WARP_PROXY = None
_CLOUD_ENV_READY = False
_TEMP_COOKIE_PATH = None
_GEMINI_KEY_IDX = 0
_GEMINI_TTS_DISABLED = False


# ==================================================================
# Cookie Helper (Temporary File Only — Never Committed to Public Repo)
# ==================================================================
def prepare_cookies_file(wd=None):
    global _TEMP_COOKIE_PATH
    raw_data = ""
    if YT_COOKIES_B64:
        try:
            raw_data = base64.b64decode(YT_COOKIES_B64).decode("utf-8", errors="ignore")
        except Exception as e:
            print(f"Warning: Could not decode YT_COOKIES_B64: {e}")
    elif YT_COOKIES:
        raw_data = YT_COOKIES

    if not raw_data.strip():
        return None

    lines = ["# Netscape HTTP Cookie File", "# https://curl.haxx.se/rfc/cookie_spec.html", ""]
    for raw_line in raw_data.strip().splitlines():
        s = raw_line.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split(None, 6)
        if len(parts) == 7:
            lines.append("\t".join(parts))

    if len(lines) <= 3:
        return None

    base_dir = wd or tempfile.gettempdir()
    cookie_path = os.path.join(base_dir, "yt_cookies_runtime.txt")
    with open(cookie_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    _TEMP_COOKIE_PATH = cookie_path
    return cookie_path


# ==================================================================
# Helpers & Verified Proxy Setup
# ==================================================================
def _is_port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except Exception:
        return False


def _verify_proxy_works(proxy_url):
    try:
        r = requests.get(
            "https://www.youtube.com/generate_204",
            proxies={"http": proxy_url, "https": proxy_url},
            timeout=6,
        )
        return r.status_code in (200, 204)
    except Exception:
        return False


def ensure_cloud_bypass_env():
    global WARP_PROXY, _CLOUD_ENV_READY
    if _CLOUD_ENV_READY:
        return
    _CLOUD_ENV_READY = True
    if not ENABLE_WARP_PROXY:
        WARP_PROXY = None
        return

    candidate = "socks5h://127.0.0.1:1080"
    if _is_port_open("127.0.0.1", 1080) and _verify_proxy_works(candidate):
        WARP_PROXY = candidate
        return

    print("Setting up Cloudflare WARP proxy...")
    try:
        warp_dir = os.path.join(tempfile.gettempdir(), "warp_proxy")
        os.makedirs(warp_dir, exist_ok=True)
        wgcf_bin = os.path.join(warp_dir, "wgcf")
        wp_bin = os.path.join(warp_dir, "wireproxy")

        if not os.path.exists(wgcf_bin):
            subprocess.run(
                [
                    "curl", "-fsSL", "-o", wgcf_bin,
                    "https://github.com/ViRb3/wgcf/releases/download/v2.2.22/wgcf_2.2.22_linux_amd64",
                ],
                check=True,
                timeout=30,
            )
            os.chmod(wgcf_bin, 0o755)

        if not os.path.exists(wp_bin):
            wp_tar = os.path.join(warp_dir, "wireproxy.tar.gz")
            subprocess.run(
                [
                    "curl", "-fsSL", "-o", wp_tar,
                    "https://github.com/pufferffish/wireproxy/releases/download/v1.0.9/wireproxy_linux_amd64.tar.gz",
                ],
                check=True,
                timeout=30,
            )
            subprocess.run(["tar", "-xzf", wp_tar, "-C", warp_dir], check=True, timeout=15)
            os.chmod(wp_bin, 0o755)

        acct_toml = os.path.join(warp_dir, "wgcf-account.toml")
        prof_conf = os.path.join(warp_dir, "wgcf-profile.conf")
        if not os.path.exists(acct_toml):
            subprocess.run(
                [wgcf_bin, "register", "--accept-tos"],
                cwd=warp_dir,
                check=True,
                timeout=25,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        subprocess.run(
            [wgcf_bin, "generate"],
            cwd=warp_dir,
            check=True,
            timeout=20,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with open(prof_conf, "r", encoding="utf-8") as f:
            conf_text = f.read()
        if "[Socks5]" not in conf_text:
            with open(prof_conf, "a", encoding="utf-8") as f:
                f.write("\n[Socks5]\nBindAddress = 127.0.0.1:1080\n")

        subprocess.Popen(
            [wp_bin, "-c", prof_conf],
            cwd=warp_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(10):
            time.sleep(0.5)
            if _is_port_open("127.0.0.1", 1080):
                if _verify_proxy_works(candidate):
                    WARP_PROXY = candidate
                    print("Cloudflare WARP proxy verified and active!")
                else:
                    WARP_PROXY = None
                break
    except Exception as e:
        print(f"WARP proxy skipped: {str(e)[:120]}")
        WARP_PROXY = None


def http_get(url, params=None, headers=None, timeout=25, use_proxy=False):
    proxies = {"http": WARP_PROXY, "https": WARP_PROXY} if (use_proxy and WARP_PROXY) else None
    if HAS_CFFI:
        try:
            return cffi_requests.get(
                url,
                params=params,
                headers=headers,
                proxies=proxies,
                impersonate="chrome120",
                timeout=timeout,
            )
        except Exception:
            pass
    return requests.get(url, params=params, headers=headers, proxies=proxies, timeout=timeout)


def run(cmd, timeout=1800):
    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except subprocess.CalledProcessError as e:
        err = (e.stderr or b"").decode("utf-8", "ignore")[-1000:]
        raise Exception(f"Command failed: {cmd[0]} -> {err}")
    except subprocess.TimeoutExpired:
        raise Exception(f"Command timed out after {timeout}s: {cmd[0]}")


def media_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout
        return float(json.loads(out)["format"]["duration"])
    except Exception:
        return 0.0


def silent_audio(path, seconds=0.4):
    sec = max(float(seconds), 0.1)
    run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={sec:.2f}",
            "-c:a", "libmp3lame", "-b:a", "128k", path,
        ],
        timeout=60,
    )


def extract_video_id(url_or_id):
    s = (url_or_id or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    m = re.search(r"(?:v=|/videos/|/embed/|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", s)
    return m.group(1) if m else None


def _normalize_channel_videos_url(raw_url):
    u = raw_url.split("?")[0].rstrip("/")
    for suffix in ("/shorts", "/streams", "/playlists", "/featured", "/videos"):
        if u.endswith(suffix):
            u = u[: -len(suffix)]
    return f"{u}/videos"


def resolve_channel_id(channel_url):
    if CHANNEL_ID:
        return CHANNEL_ID
    m = re.search(r"/channel/(UC[A-Za-z0-9_-]{22})", channel_url)
    if m:
        return m.group(1)
    try:
        r = http_get(
            channel_url.split("?")[0],
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
            timeout=20,
        )
        if r.status_code == 200:
            for pat in (
                r'"externalId":"(UC[A-Za-z0-9_-]{22})"',
                r'"channelId":"(UC[A-Za-z0-9_-]{22})"',
                r"channel_id=(UC[A-Za-z0-9_-]{22})",
            ):
                found = re.search(pat, r.text)
                if found:
                    return found.group(1)
    except Exception as e:
        print(f"Channel ID resolution note: {e}")
    return ""


# ==================================================================
# Fetch POPULAR Long Videos Under 30 Minutes from YouTube Channel
# ==================================================================
def _parse_duration_text(text):
    parts = [p for p in re.findall(r"\d+", text or "")]
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    return 0


def get_popular_long_videos_from_channel():
    if CUSTOM_VIDEO_URL:
        vid = extract_video_id(CUSTOM_VIDEO_URL)
        if vid:
            print(f"Using custom video override: {vid}")
            return [vid]

    videos_url = _normalize_channel_videos_url(YOUTUBE_CHANNEL_URL)
    print(f"Fetching POPULAR videos (< {MAX_VIDEO_DURATION // 60} min) from {videos_url}...")
    candidates = []

    if HAS_YTDLP:
        try:
            ydl_opts = {
                "extract_flat": True,
                "playlistend": CHANNEL_SCAN_LIMIT,
                "quiet": True,
                "no_warnings": True,
                "socket_timeout": 15,
            }
            if _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
                ydl_opts["cookiefile"] = _TEMP_COOKIE_PATH
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(videos_url, download=False)
            for entry in (info or {}).get("entries") or []:
                if not entry:
                    continue
                vid = entry.get("id")
                dur = entry.get("duration")
                views = int(entry.get("view_count") or 0)
                title = entry.get("title") or ""
                if not vid or len(vid) != 11 or dur is None:
                    continue
                if dur < MIN_VIDEO_DURATION or dur >= MAX_VIDEO_DURATION:
                    continue
                candidates.append({"id": vid, "views": views, "duration": dur, "title": title})

            if candidates:
                candidates.sort(key=lambda x: x["views"], reverse=True)
                print(f"Found {len(candidates)} popular videos under {MAX_VIDEO_DURATION // 60} min. Top 5:")
                for top in candidates[:5]:
                    mins = int(top["duration"] // 60)
                    secs = int(top["duration"] % 60)
                    print(f" - {top['id']} | {top['views']:,} views | {mins}:{secs:02d} | {top['title'][:55]}")
                return list(dict.fromkeys(c["id"] for c in candidates))
        except Exception as e:
            print(f"yt-dlp popular video fetch warning: {e}")

    cid = resolve_channel_id(YOUTUBE_CHANNEL_URL)
    if cid and RAPIDAPI_KEY:
        try:
            url = f"https://{RAPIDAPI_HOST}/channel/videos"
            headers = {"x-rapidapi-key": RAPIDAPI_KEY, "x-rapidapi-host": RAPIDAPI_HOST}
            r = requests.get(
                url,
                headers=headers,
                params={"channel_id": cid, "sort_by": "popular"},
                timeout=30,
            )
            if r.status_code == 200:
                vids = []
                for item in r.json().get("videos", []):
                    vid = item.get("video_id") or item.get("videoId")
                    dur_sec = _parse_duration_text(str(item.get("video_length") or ""))
                    if dur_sec and (dur_sec < MIN_VIDEO_DURATION or dur_sec >= MAX_VIDEO_DURATION):
                        continue
                    if vid and len(vid) == 11:
                        vids.append(vid)
                if vids:
                    return list(dict.fromkeys(vids))
        except Exception as e:
            print(f"RapidAPI popular fetch warning: {e}")

    if cid:
        try:
            rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
            r = requests.get(rss_url, timeout=20)
            if r.status_code == 200:
                root = ET.fromstring(r.text)
                vids = [
                    elem.text.strip()
                    for elem in root.iter()
                    if elem.tag.endswith("videoId") and elem.text
                ]
                return list(dict.fromkeys(vids))
        except Exception as e:
            print(f"RSS feed fallback warning: {e}")

    return []


def get_video_title_oembed(vid):
    try:
        r = requests.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json",
            timeout=10,
        )
        if r.status_code == 200:
            return r.json().get("title", "Horror Mystery Story")
    except Exception:
        pass
    return "Horror Mystery Story"


def _cleanup_partial(dest):
    for f in glob.glob(dest + "*"):
        try:
            os.remove(f)
        except Exception:
            pass


def is_valid_video(path):
    if not os.path.exists(path) or os.path.getsize(path) < 50000:
        return False
    return media_duration(path) > 2.0


def stream_download(url, dest, headers=None):
    if not headers:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            )
        }
    _cleanup_partial(dest)
    curl_cmd = [
        "curl", "-L", "-sS", "--max-time", "300",
        "-A", headers.get("User-Agent", "Mozilla/5.0"),
    ]
    if headers.get("Referer"):
        curl_cmd += ["-e", headers["Referer"]]
    curl_cmd += ["-o", dest, url]
    run(curl_cmd, timeout=320)


# ==================================================================
# Video Download (Direct yt-dlp -> Web API -> pytubefix -> RapidAPI)
# ==================================================================
def download_via_web_api(vid, dest):
    print(f"Trying Web API fallback (OceanSaver / SaveNow) for {vid}...")
    yt_url = f"https://www.youtube.com/watch?v={vid}"
    title = get_video_title_oembed(vid)
    host_configs = [
        ("https://p.oceansaver.in", "https://y2down.cc", "https://p.oceansaver.in/ajax/progress.php"),
        ("https://p.savenow.to", "https://y2down.cc", "https://p.savenow.to/ajax/progress.php"),
    ]
    for host, ref_origin, default_prog_ep in host_configs:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Referer": f"{ref_origin}/",
            "Origin": ref_origin,
        }
        for fmt in ["720", "480", "360"]:
            try:
                r = http_get(
                    f"{host}/ajax/download.php",
                    params={
                        "copyright": "0",
                        "format": fmt,
                        "url": yt_url,
                        "api": "dfcb6d76f2f6a9894gjkege8a4ab232222",
                    },
                    headers=headers,
                    timeout=20,
                )
                if r.status_code != 200:
                    continue
                data = r.json()
                if not data.get("success") or not data.get("id"):
                    continue
                job_id = data["id"]
                title = data.get("title") or (data.get("info") or {}).get("title") or title
                prog_url = data.get("progress_url") or f"{default_prog_ep}?id={job_id}"
                download_url = None
                for _ in range(40):
                    time.sleep(2.5)
                    try:
                        pr = http_get(prog_url, headers=headers, timeout=15).json()
                    except Exception:
                        continue
                    if pr.get("download_url") and (
                        pr.get("progress") == 1000 or pr.get("success") in (1, True)
                    ):
                        download_url = pr["download_url"]
                        break
                    if str(pr.get("text", "")).lower() in ("error", "failed"):
                        break
                if not download_url:
                    continue
                if download_url.startswith("http://"):
                    download_url = "https://" + download_url[7:]
                stream_download(download_url, dest, headers=headers)
                if is_valid_video(dest):
                    print(f"Web API success ({host} {fmt}p)!")
                    return title
            except Exception as e:
                print(f"{host} ({fmt}p) warning: {str(e)[:100]}")
    raise Exception("Web API fallback failed.")


def download_via_rapidapi(vid, dest):
    if not RAPIDAPI_KEY:
        raise Exception("RAPIDAPI_KEY not set.")
    print(f"Trying RapidAPI stream fallback for {vid}...")
    headers = {"x-rapidapi-key": RAPIDAPI_KEY, "x-rapidapi-host": RAPIDAPI_HOST}
    title = get_video_title_oembed(vid)
    for ep in ("/video/data", "/video/details"):
        try:
            r = requests.get(
                f"https://{RAPIDAPI_HOST}{ep}",
                headers=headers,
                params={"video_id": vid},
                timeout=20,
            )
            if r.status_code != 200:
                continue
            data = r.json()
            title = data.get("title") or title
            urls = []

            def _find(obj):
                if isinstance(obj, dict):
                    u = obj.get("url")
                    mime = str(obj.get("mimeType") or obj.get("type") or "").lower()
                    has_audio = obj.get("audioQuality") or ("mp4a" in mime)
                    if u and isinstance(u, str) and u.startswith("http") and "video" in mime:
                        urls.append((1 if has_audio else 0, u))
                    for v in obj.values():
                        _find(v)
                elif isinstance(obj, list):
                    for item in obj:
                        _find(item)

            _find(data)
            urls.sort(key=lambda x: x[0], reverse=True)
            for _, stream_url in urls[:3]:
                try:
                    stream_download(stream_url, dest)
                    if is_valid_video(dest):
                        print("RapidAPI direct stream success!")
                        return title
                except Exception:
                    continue
        except Exception as e:
            print(f"RapidAPI ({ep}) warning: {str(e)[:100]}")
    raise Exception("RapidAPI did not return a downloadable stream.")


def download_video(vid, dest):
    ensure_cloud_bypass_env()
    print(f"Downloading video {vid}...")
    url = f"https://www.youtube.com/watch?v={vid}"
    title = get_video_title_oembed(vid)

    if HAS_YTDLP:
        proxy_list = [None, WARP_PROXY] if WARP_PROXY else [None]
        client_strategies = [
            (["tv_downgraded", "web_embedded"], False, True),
            (["android_vr", "tv_downgraded"], False, True),
            (["mweb", "tv_downgraded"], True, False),
            (["ios"], False, True),
        ]
        for proxy_url in proxy_list:
            for client, use_cookies, skip_webpage in client_strategies:
                _cleanup_partial(dest)
                ext_args = {"player_client": client}
                if skip_webpage:
                    ext_args["player_skip"] = ["webpage"]
                opts = {
                    "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b",
                    "merge_output_format": "mp4",
                    "outtmpl": dest,
                    "quiet": True,
                    "no_warnings": True,
                    "noplaylist": True,
                    "nocheckcertificate": True,
                    "geo_bypass": True,
                    "force_ipv4": True,
                    "retries": 2,
                    "fragment_retries": 2,
                    "extractor_retries": 2,
                    "socket_timeout": 15,
                    "extractor_args": {"youtube": ext_args},
                }
                if proxy_url:
                    opts["proxy"] = proxy_url
                if use_cookies and _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
                    opts["cookiefile"] = _TEMP_COOKIE_PATH
                try:
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=True)
                    if not os.path.exists(dest):
                        for f in glob.glob(dest + "*"):
                            if f.endswith((".part", ".ytdl")):
                                continue
                            shutil.move(f, dest)
                            break
                    if is_valid_video(dest):
                        dur = media_duration(dest)
                        if dur >= MAX_VIDEO_DURATION:
                            raise Exception(
                                f"Video duration ({dur:.0f}s) exceeds limit ({MAX_VIDEO_DURATION}s)."
                            )
                        print(f"yt-dlp success (client={client}, dur={dur:.0f}s)")
                        return (info or {}).get("title") or title
                except Exception as e:
                    print(f"yt-dlp ({client}) failed: {str(e)[:140]}")

    try:
        _cleanup_partial(dest)
        return download_via_web_api(vid, dest)
    except Exception as e:
        print(f"Web API fallback note: {e}")

    try:
        from pytubefix import YouTube
        for client in ["WEB", "ANDROID_VR", "MWEB", "IOS"]:
            try:
                _cleanup_partial(dest)
                yt = YouTube(url, client=client)
                stream = (
                    yt.streams.filter(progressive=True, file_extension="mp4")
                    .order_by("resolution")
                    .desc()
                    .first()
                )
                if stream:
                    stream.download(
                        output_path=os.path.dirname(os.path.abspath(dest)),
                        filename=os.path.basename(dest),
                    )
                if is_valid_video(dest):
                    print(f"pytubefix success ({client})!")
                    return yt.title or title
            except Exception as e:
                print(f"pytubefix ({client}) failed: {str(e)[:120]}")
    except ImportError:
        pass

    try:
        _cleanup_partial(dest)
        return download_via_rapidapi(vid, dest)
    except Exception as e:
        print(f"RapidAPI fallback note: {e}")

    raise Exception(f"Failed to download video {vid}.")


# ==================================================================
# Transcript / Voice Extraction (YouTube Captions -> Chunked Groq Whisper)
# ==================================================================
def _parse_vtt_or_srt_segments(sub_path):
    segments = []
    try:
        with open(sub_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        return []

    time_re = re.compile(
        r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})"
    )

    def _to_sec(h, m, s, ms):
        return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    blocks = re.split(r"\r?\n\r?\n", content)
    last_text = ""
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        t_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if t_idx is None:
            continue
        m = time_re.search(lines[t_idx])
        if not m:
            continue
        start = _to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
        raw_text = " ".join(lines[t_idx + 1 :])
        clean = re.sub(r"<[^>]+>", "", raw_text)
        clean = re.sub(r"\s+", " ", clean).strip()
        if clean and clean != last_text:
            segments.append({"start": start, "end": end, "text": clean})
            last_text = clean
    return segments


def fetch_youtube_transcript(vid, wd):
    if HAS_YT_TRANSCRIPT:
        try:
            api = YouTubeTranscriptApi()
            if hasattr(api, "fetch"):
                fetched = api.fetch(vid, languages=["en", "en-US", "en-GB"])
                segs = [
                    {
                        "start": float(item.start),
                        "end": float(item.start + item.duration),
                        "text": str(item.text).replace("\n", " ").strip(),
                    }
                    for item in fetched
                    if str(item.text).strip()
                ]
            else:
                raw = YouTubeTranscriptApi.get_transcript(vid, languages=["en", "en-US", "en-GB"])
                segs = [
                    {
                        "start": float(item["start"]),
                        "end": float(item["start"] + item.get("duration", 2.0)),
                        "text": str(item["text"]).replace("\n", " ").strip(),
                    }
                    for item in raw
                    if str(item.get("text", "")).strip()
                ]
            if segs:
                print(f"Fetched {len(segs)} caption lines via youtube-transcript-api.")
                return segs
        except Exception as e:
            print(f"youtube-transcript-api note: {str(e)[:120]}")

    if HAS_YTDLP:
        try:
            sub_tmpl = os.path.join(wd, "subs")
            opts = {
                "skip_download": True,
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": ["en"],
                "subtitlesformat": "vtt/srt/best",
                "outtmpl": sub_tmpl,
                "quiet": True,
                "no_warnings": True,
                "socket_timeout": 15,
            }
            if _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
                opts["cookiefile"] = _TEMP_COOKIE_PATH
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([f"https://www.youtube.com/watch?v={vid}"])
            for sp in glob.glob(sub_tmpl + "*.vtt") + glob.glob(sub_tmpl + "*.srt"):
                segs = _parse_vtt_or_srt_segments(sp)
                if segs:
                    print(f"Fetched {len(segs)} caption lines via yt-dlp subtitles.")
                    return segs
        except Exception as e:
            print(f"yt-dlp subtitle note: {str(e)[:120]}")

    return []


def transcribe_long_audio_groq(video_path, wd):
    if not GROQ_API_KEY:
        return []
    print("Transcribing audio in chunks via Groq Whisper...")
    total_dur = media_duration(video_path)
    if total_dur <= 0:
        return []

    chunk_sec = 540
    all_segments = []
    num_chunks = max(1, math.ceil(total_dur / chunk_sec))
    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}

    for idx in range(num_chunks):
        offset = idx * chunk_sec
        part_mp3 = os.path.join(wd, f"whisper_part_{idx}.mp3")
        try:
            run(
                [
                    "ffmpeg", "-y", "-ss", f"{offset:.2f}", "-t", f"{chunk_sec:.2f}",
                    "-i", video_path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                    "-b:a", "48k", part_mp3,
                ],
                timeout=180,
            )
            if not os.path.exists(part_mp3) or os.path.getsize(part_mp3) < 500:
                continue
            with open(part_mp3, "rb") as f:
                res = requests.post(
                    url,
                    headers=headers,
                    files={"file": f},
                    data={
                        "model": "whisper-large-v3-turbo",
                        "response_format": "verbose_json",
                    },
                    timeout=180,
                )
            res.raise_for_status()
            for seg in res.json().get("segments", []):
                txt = (seg.get("text") or "").strip()
                if txt:
                    all_segments.append(
                        {
                            "start": float(seg.get("start", 0.0)) + offset,
                            "end": float(seg.get("end", 0.0)) + offset,
                            "text": txt,
                        }
                    )
        except Exception as e:
            print(f"Groq Whisper chunk {idx + 1}/{num_chunks} warning: {str(e)[:140]}")

    return all_segments


# ==================================================================
# AI Storyteller: Gemini API (Primary — Best Sinhala) -> Groq Fallback
# ==================================================================
def gemini_generate(system_prompt, user_prompt, max_tokens=4096, temperature=None, models=None, timeout=55):
    global _GEMINI_KEY_IDX
    if not GEMINI_API_KEYS:
        raise Exception("GEMINI_API_KEY is not set.")
    last_err = None
    num_keys = len(GEMINI_API_KEYS)
    safe_max_tokens = max(int(max_tokens or 1024), 768)
    model_list = models if models else GEMINI_MODELS

    for model in model_list:
        for attempt in range(num_keys):
            key = GEMINI_API_KEYS[(_GEMINI_KEY_IDX + attempt) % num_keys]
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            gen_cfg = {"maxOutputTokens": safe_max_tokens}
            if temperature is not None:
                gen_cfg["temperature"] = float(temperature)
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": gen_cfg,
            }
            try:
                r = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
                if r.status_code == 429:
                    last_err = f"{model} rate-limited (429)"
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(2.5)
                    continue
                if r.status_code != 200:
                    last_err = f"{model} HTTP {r.status_code}: {r.text[:180]}"
                    continue
                data = r.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    non_thought = [p.get("text", "") for p in parts if not p.get("thought") and p.get("text")]
                    text = "".join(non_thought if non_thought else [p.get("text", "") for p in parts]).strip()
                    if text:
                        _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                        print(f" [AI Engine: Gemini {model}]")
                        return text
            except Exception as e:
                last_err = str(e)
    raise Exception(f"All Gemini models/keys failed: {last_err}")


def groq_chat(system_prompt, user_prompt, max_tokens=3000):
    if not GROQ_API_KEY:
        raise Exception("GROQ_API_KEY is not set.")
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    models = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
    last_err = None
    for model_name in models:
        try:
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
                "max_tokens": max_tokens,
            }
            r = requests.post(url, headers=headers, json=payload, timeout=90)
            if r.status_code != 200:
                last_err = f"{model_name} HTTP {r.status_code}: {r.text[:160]}"
                continue
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            if content:
                print(f" [AI Fallback: Groq {model_name} — check GEMINI_API_KEY for best Sinhala!]")
                return content
        except Exception as e:
            last_err = str(e)
    raise Exception(f"All Groq models failed: {last_err}")


def ai_generate(system_prompt, user_prompt, max_tokens=4096):
    if GEMINI_API_KEYS:
        try:
            return gemini_generate(system_prompt, user_prompt, max_tokens=max_tokens)
        except Exception as e:
            print(f"Gemini warning ({str(e)[:140]}), trying Groq fallback...")
    if GROQ_API_KEY:
        return groq_chat(system_prompt, user_prompt, max_tokens=min(max_tokens, 3200))
    raise Exception("Neither GEMINI_API_KEY nor GROQ_API_KEY is configured.")


# ==================================================================
# Phonetic Sinhala Pronunciation Cleaner (Zero Mangled English!)
# ==================================================================
_SINHALA_DIGIT_MAP = {
    "0": "බිංදුව", "1": "එක", "2": "දෙක", "3": "තුන", "4": "හතර",
    "5": "පහ", "6": "හය", "7": "හත", "8": "අට", "9": "නවය",
}

_COMMON_PHONETIC_TERMS = [
    (r"\bSCP\s*Foundation\b", "එස් සී පී ෆවුන්ඩේෂන්"),
    (r"\bDr\.?\s*Bob\b", "ඩොක්ටර් බොබ්"),
    (r"\bD[\-\s]?Class\b", "ඩී ක්ලාස්"),
    (r"\bO5\s*Council\b", "ඕ ෆයිව් කවුන්සිල්"),
    (r"\bKeter\b", "කීටර්"),
    (r"\bEuclid\b", "යුක්ලිඩ්"),
    (r"\bThaumiel\b", "තෝමියෙල්"),
    (r"\bApollyon\b", "ඇපොලියොන්"),
    (r"\bSafe\s*Class\b", "සේෆ් ක්ලාස්"),
    (r"\bSite[\-\s]?(\d+)\b", lambda m: "සයිට් " + " ".join(_SINHALA_DIGIT_MAP[d] for d in m.group(1))),
    (r"\bSCP[\-\s]?(\d+)\b", lambda m: "එස් සී පී " + " ".join(_SINHALA_DIGIT_MAP[d] for d in m.group(1))),
    (r"\bSCP\b", "එස් සී පී"),
    (r"\bMTF\b", "එම් ටී එෆ්"),
    (r"\bCCTV\b", "සී සී ටී වී"),
    (r"\bDNA\b", "ඩී එන් ඒ"),
    (r"\bFBI\b", "එෆ් බී අයි"),
    (r"\bCIA\b", "සී අයි ඒ"),
    (r"\bAI\b", "ඒ අයි"),
    (r"\bVIP\b", "වී අයි පී"),
    (r"\bUSA\b", "ඇමරිකාව"),
    (r"\bFoundation\b", "ෆවුන්ඩේෂන්"),
    (r"\bContainment\b", "කන්ටේන්මන්ට්"),
    (r"\bAnomaly\b", "අනොමලි"),
    (r"\bResearcher\b", "පර්යේෂකයා"),
    (r"\bAgent\b", "ඒජන්ට්"),
    (r"\bDoctor\b", "ඩොක්ටර්"),
    (r"\bDr\.", "ඩොක්ටර්"),
]


def sinhala_phonetic_cleanup(text):
    t = re.sub(r"\[[^\]]*\]", "", text or "")
    t = re.sub(r"\([^)]*\)", "", t)
    t = re.sub(r"[*_#`~<>|\"“”‘’]", "", t)
    t = re.sub(r"^(?:Part|Chapter|Frame|Scene|කොටස)\s*\d+[:.\-\s]*", "", t, flags=re.IGNORECASE | re.MULTILINE)
    for pattern, repl in _COMMON_PHONETIC_TERMS:
        t = re.sub(pattern, repl, t, flags=re.IGNORECASE)
    # Strip stray foreign-script glitches (Arabic, Hebrew, Devanagari, Tamil, Malayalam, Telugu, Cyrillic, CJK)
    t = re.sub(r"[\u0400-\u04FF\u0590-\u06FF\u0900-\u0D7F\u3000-\u9FFF\uAC00-\uD7AF]+", " ", t)
    t = re.sub(r"\s*[—–\-]+\s*", ", ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ==================================================================
# Continuous Natural Sinhala Storytelling + Proofreading Engine
# ==================================================================
def group_segments_into_chapters(segments, total_video_sec, max_frames=None, target_frame_sec=None):
    """
    Split the FULL video [0, total_video_sec] into N <= MAX_TIME_FRAMES contiguous,
    non-overlapping time frames so BOTH the Sinhala voice narration AND the full video
    are cut into the exact same number of parts, with zero skipped footage.
    """
    total_dur = max(float(total_video_sec), 1.0)
    max_f = max(1, min(15, int(max_frames if max_frames is not None else MAX_TIME_FRAMES)))
    t_sec = max(30.0, float(target_frame_sec if target_frame_sec is not None else TARGET_FRAME_SEC))
    num_frames = max(1, min(max_f, int(math.ceil(total_dur / t_sec))))
    span = total_dur / num_frames

    chapters = []
    for i in range(num_frames):
        start_t = i * span
        end_t = total_dur if i == num_frames - 1 else (i + 1) * span
        chapters.append(
            {
                "index": i,
                "start": start_t,
                "end": end_t,
                "duration": max(end_t - start_t, 1.0),
                "texts": [],
            }
        )

    for seg in segments or []:
        s_start = float(seg.get("start", 0.0))
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        idx = min(num_frames - 1, max(0, int(s_start // span)))
        chapters[idx]["texts"].append(txt)

    return [
        {
            "index": ch["index"],
            "start": ch["start"],
            "end": ch["end"],
            "duration": ch["duration"],
            "text": " ".join(ch["texts"]).strip(),
        }
        for ch in chapters
    ]


def polish_sinhala_for_tts(raw_script, target_words=0, is_first=False):
    """
    Dedicated Sinhala Voiceover & Retention Proofreader:
    - Fixes spelling, grammar, awkward literal translations, and cut-off sentences.
    - Strips any cliché channel intros in Frame 1.
    - Converts ALL remaining English letters, digits, codes, and abbreviations into clean phonetic Sinhala.
    - Removes foreign-script glitches and adds natural breathing punctuation for smooth TTS delivery.
    """
    if not GEMINI_API_KEYS or not raw_script.strip():
        return sinhala_phonetic_cleanup(raw_script)

    first_rule = (
        "5. මෙය පළමු කොටස (Frame 1) බැවින් 'අද අපි කතා කරන්න යන්නේ', 'ආයුබෝවන්', 'මේ වීඩියෝ එකෙන්' වැනි "
        "සාමාන්‍ය හැඳින්වීම් තිබේ නම් ඒවා ඉවත් කර කෙලින්ම කුතුහලය අවුස්සන ආරම්භයකින් පටන් ගන්න.\n"
        if is_first
        else ""
    )
    len_hint = (
        f"වචන ගණන ~{target_words} ක් ආසන්නව තබාගන්න (වචන ගණන ගොඩක් අඩු කරන්න එපා)."
        if target_words > 0
        else "කතාවේ සම්පූර්ණ දිග එලෙසම තබාගන්න."
    )

    editor_system = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ප්‍රවීණ සිංහල YouTube Horror/Mystery පිටපත් සංස්කාරකවරයෙක් සහ Voiceover Proofreader කෙනෙකි.\n"
        "පහත සිංහල කතා කොටස AI කටහඬකට (TTS) කිසිම වැරැද්දක් නැතුව, ස්වභාවිකව, ප්‍රේක්ෂකයා skip නොකර අහගෙන ඉන්න විදියට සංස්කරණය කරන්න:\n"
        "1. සියලුම සිංහල අක්ෂර වින්‍යාස (spelling), ව්‍යාකරණ වැරදි, බාගෙට කැඩුණු වාක්‍ය සහ යාන්ත්‍රික පරිවර්තන 100% ස්වභාවික ශ්‍රී ලාංකික කථන සිංහලට හරවන්න.\n"
        "2. ඉංග්‍රීසි අකුරු (A-Z), ඉලක්කම් (0-9), ඉරි (-), හෝ වෙනත් විදේශීය අකුරු (අරාබි, දෙමළ, මලයාලම් ආදිය) එකක්වත් තියන්න එපා! "
        "සෑම ඉංග්‍රීසි නමක්ම, තාක්ෂණික වචනයක්ම, SCP අංකයක්ම සහ ඉලක්කමක්ම සිංහල උච්චාරණයෙන්ම ලියන්න "
        "(උදා: SCP-096 -> එස් සී පී බිංදුවයි නවයයි හය, Foundation -> ෆවුන්ඩේෂන්, Keter -> කීටර්, "
        "Lab -> ලැබ් එක, Security -> සිකියුරිටි, 1995 -> එක්දාස් නවසිය අනූ පහ, 20 -> විස්ස).\n"
        f"3. {len_hint}\n"
        "4. සෑම වාක්‍යයක්ම සම්පූර්ණ කරන්න (බාගෙට කැඩුණු අවසාන එපා). හුස්ම ගන්න තැන්වලට කොමා (,) සහ තිත් (.) නිවැරදිව යොදන්න.\n"
        f"{first_rule}"
        "අමතර සටහන්, මාතෘකා හෝ ඉමෝජි කිසිවක් නොදා සංස්කරණය කළ සිංහල පෙළ පමණක් දෙන්න."
    )
    try:
        polished = gemini_generate(editor_system, raw_script, max_tokens=3200, temperature=0.35)
        if polished and len(polished.split()) >= int(len(raw_script.split()) * 0.72):
            return sinhala_phonetic_cleanup(polished)
    except Exception as e:
        print(f"Sinhala proofread pass note: {str(e)[:100]}")
    return sinhala_phonetic_cleanup(raw_script)


def _extract_story_fact_sheet(chapters, title):
    """
    Build a concise cross-frame fact sheet (main characters, anomaly/object name,
    key numbers/locations) from the full transcript so names and facts NEVER drift
    between frames.
    """
    if not GEMINI_API_KEYS:
        return ""
    combined = " ".join(ch.get("text", "") for ch in chapters if ch.get("text"))[:9000]
    if len(combined) < 120:
        return ""
    sys_p = (
        "Extract a ultra-concise Fact Sheet (max 6 short bullet points) from this horror/mystery transcript "
        "so a Sinhala narrator keeps all character names, anomaly names, locations, and key numbers 100% consistent across frames. "
        "Include phonetic Sinhala spellings for main names/terms. Plain text only."
    )
    try:
        sheet = gemini_generate(
            sys_p,
            f"Title: {title}\n\nTranscript excerpt:\n{combined}",
            max_tokens=768,
            temperature=0.2,
        )
        if sheet:
            print("Built cross-frame Story Fact Sheet for zero fact-drift.")
            return sheet.strip()[:1200]
    except Exception as e:
        print(f"Fact sheet note: {str(e)[:100]}")
    return ""


def write_continuous_sinhala_story(chapters, title):
    """
    High-Retention, Anti-Skip Sinhala Storytelling Engine:
    - Frame 1 opens directly with a gripping 2-3 sentence curiosity hook (ZERO generic greetings/intros).
    - Every frame matches its exact [start - end] visual window with zero filler, tight escalating pacing,
      and subtle curiosity bridges (open loops) into the next frame.
    - Uses a global Story Fact Sheet to prevent name/number contradictions across frames.
    - Runs a dedicated Sinhala TTS proofreading pass on every frame for zero errors, zero English/digits,
      and natural Sri Lankan spoken Sinhala flow.
    """
    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය යූටියුබ් භයානක හා අභිරහස් කතා (Horror / Mystery Storytelling) "
        "රචනා කරන ප්‍රවීණ පිටපත් රචකයෙකි (High-Retention YouTube Storyteller).\n\n"
        "දැඩිව පිළිපැදිය යුතු නීති:\n"
        "1. ආරම්භක කොටස (Frame 1) — කිසිම විටෙක 'අද අපි කතා කරන්න යන්නේ...', 'ආයුබෝවන්...', "
        "'මේ වීඩියෝ එකෙන් අපි බලමු...' වැනි කම්මැලි හැඳින්වීම් දාන්න එපා! "
        "පළමු වාක්‍යයෙන්ම ප්‍රේක්ෂකයා කතාවේ භයානකම අභිරහසට හෝ ගැටුමට ඇදලා ගන්නා, කුතුහලය අවුස්සන "
        "(අවසාන රහස spoil නොකරන) තියුණු වාක්‍ය 2-3ක Hook එකකින් කෙලින්ම කතාව පටන් ගන්න.\n"
        "2. Anti-Skip පාලනය සහ Curiosity Bridges (Open Loops):\n"
        "   - මන්දගාමී විස්තර, එකම දේ නැවත කීම සහ අනවශ්‍ය filler සම්පූර්ණයෙන්ම ඉවත් කරන්න.\n"
        "   - කෙටි තියුණු වාක්‍ය සහ සුමට විස්තර මාරු කරමින් කුතුහලය ක්‍රමයෙන් ඉහළට ගෙනයන්න.\n"
        "   - සෑම මැද frame එකක්ම අවසන් කරද්දී, ඊළඟට වෙන දේ ගැන සියුම් කුතුහලයක් (open loop / forward-pull) "
        "ඉතිරි කරමින් සම්පූර්ණ වාක්‍යයකින් අවසන් කරන්න (වාක්‍ය බාගෙට කඩන්න එපා).\n"
        "3. දර්ශන සමඟ 100% ගැළපීම සහ සත්‍යතාව:\n"
        "   - මෙම frame එකේ ලබා දී ඇති ඉංග්‍රීසි පිටපතේ සිදුවීම් පමණක් අනුපිළිවෙළට විස්තර කරන්න. "
        "ඉදිරි දර්ශන කලින්ම කියන්න හෝ අලුත් නම්/ඉලක්කම් හදාගන්න එපා.\n"
        "   - ලබා දී ඇති Story Fact Sheet එකේ නම් සහ කරුණු සෑම frame එකේම එකම විදියට භාවිතා කරන්න.\n"
        "4. 100% ස්වභාවික ශ්‍රී ලාංකික කථන සිංහල (TTS-Ready):\n"
        "   - පොත් භාෂාව හෝ යාන්ත්‍රික පරිවර්තන එපා — 'වුණා', 'කළා', 'තිබුණා', 'හැබැයි ඊට පස්සේ...', "
        "'ඇත්තටම එතන සිද්ධ වුණේ...' ලෙස මිනිසෙක් කතාවක් කියන රටාවෙන් ලියන්න.\n"
        "   - ඉංග්‍රීසි අකුරු (A-Z), ඉලක්කම් (0-9), ඉරි (-), හෝ වෙනත් විදේශීය අකුරු කිසිසේත්ම භාවිතා කරන්න එපා! "
        "සෑම ඉංග්‍රීසි නමක්ම, SCP කේතයක්ම, තාක්ෂණික වචනයක්ම සහ ඉලක්කමක්ම සිංහල උච්චාරණයෙන්ම ලියන්න.\n"
        "5. ඉල්ලා ඇති වචන ගණනට (target words) ඉතා ආසන්නව ලියන්න — ඕනෑවට වඩා කෙටි හෝ දිග කරන්න එපා.\n"
        "6. Patreon, Sponsor, Merch, Dr. Bob subscribe වැනි ප්‍රචාරණ කොටස් සම්පූර්ණයෙන්ම ඉවත් කරන්න.\n"
        "7. ඉමෝජි, තරු ලකුණු (*), මාතෘකා, හෝ වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා."
    )

    fact_sheet = _extract_story_fact_sheet(chapters, title)
    total_chapters = len(chapters)
    prev_tail = ""
    story_chapters = []

    for idx, ch in enumerate(chapters):
        target_words = max(25, int(ch["duration"] * WORDS_PER_SECOND))
        min_words = int(target_words * 0.84)
        part_num = idx + 1
        next_preview = ""
        if idx + 1 < total_chapters:
            next_preview = (chapters[idx + 1].get("text") or "")[:240].strip()

        if part_num == 1:
            flow_note = (
                "මෙය Frame 1 (ආරම්භක දර්ශනය) යි. කිසිම සාමාන්‍ය හැඳින්වීමක් ('අද අපි කතා කරන්න යන්නේ...') නැතුව, "
                "කතාවේ භයානකම අභිරහස හෝ ගැටුම මැද්දටම ප්‍රේක්ෂකයා ඇදලා ගන්නා වාක්‍ය 2-3ක තියුණු Hook එකකින් "
                "කෙලින්ම පටන් ගෙන, මේ දර්ශනයේ සිදුවීම්වලට සුමටව ගලාගෙන යන්න."
            )
        elif part_num == total_chapters:
            flow_note = (
                f'පෙර දර්ශනය අවසන් වූයේ මෙසේය: "{prev_tail}"\n'
                "නැවත හැඳින්වීමක් නැතුව එතැනින්ම කතාව උච්චතම අවස්ථාවට (climax) ගෙනගොස්, "
                "අවසාන දර්ශනයට ගැළපෙන තියුණු, සිත් ඇදගන්නා අවසානයක් දෙන්න."
            )
        else:
            flow_note = (
                f'පෙර දර්ශනය අවසන් වූයේ මෙසේය: "{prev_tail}"\n'
                "නැවත හැඳින්වීමක් නැතුව එතැනින්ම මේ දර්ශනයේ සිදුවීම් ස්වභාවිකව ඉදිරියට ගෙනයන්න. "
                "අවසාන වාක්‍යයෙන් ඊළඟ දර්ශනයට ප්‍රේක්ෂකයා ඇද බැඳ තබන සියුම් කුතුහලයක් (curiosity bridge) ඉතිරි කරන්න."
            )

        src_text = ch["text"][:5000] if ch["text"] else f"Describe the eerie visual moment in: {title}"
        user_prompt = (
            f"Video Title: {title}\n"
            f"Frame {part_num} of {total_chapters} (Video window: {int(ch['start'])}s to {int(ch['end'])}s)\n"
            f"Target Length: {min_words} to {target_words} Sinhala words.\n"
        )
        if fact_sheet:
            user_prompt += f"\nConsistent Story Fact Sheet (keep all names/numbers consistent):\n{fact_sheet}\n"
        user_prompt += f"\n{flow_note}\n\nExact English Transcript for THIS frame ONLY:\n{src_text}\n"
        if next_preview:
            user_prompt += f"\n(Next frame preview — DO NOT narrate this yet, only use it to build a subtle cliffhanger bridge at the end): {next_preview}\n"
        user_prompt += (
            "\nWrite ONLY pure, high-retention spoken Sinhala narration for THIS frame "
            "(ZERO English letters, ZERO digits, ZERO cliché greetings, complete sentences):"
        )

        try:
            script = sinhala_phonetic_cleanup(ai_generate(system_prompt, user_prompt, max_tokens=2600))
        except Exception as e:
            print(f"Frame {part_num} script warning: {str(e)[:120]}")
            script = ""

        word_count = len(script.split())
        if script and word_count < int(target_words * 0.74) and target_words >= 55:
            try:
                expand_prompt = (
                    f"පහත සිංහල දර්ශන විස්තරය දැනට වචන {word_count} ක් පමණයි. කිසිම අනවශ්‍ය filler එකක් නොදා, "
                    f"මෙම දර්ශනයේ සිදුවීම් තව ටිකක් සජීවීව සහ කුතුහලය වැඩි වෙන විදියට විස්තර කර "
                    f"වචන {target_words} ක් පමණ වෙනකම් ස්වභාවික කථන සිංහලෙන් සම්පූර්ණ කරන්න (ඉංග්‍රීසි අකුරු/ඉලක්කම් එපා).\n\n"
                    f"Frame transcript:\n{src_text[:3500]}\n\nCurrent draft:\n{script}"
                )
                expanded = sinhala_phonetic_cleanup(ai_generate(system_prompt, expand_prompt, max_tokens=2600))
                if len(expanded.split()) > word_count:
                    script = expanded
            except Exception:
                pass

        if script:
            # Always run the Sinhala TTS & Retention Proofreader pass so every frame is error-free!
            script = polish_sinhala_for_tts(script, target_words=target_words, is_first=(part_num == 1))
        else:
            script = "මේ මොහොතේදී අවට පරිසරය තවත් අඳුරු වෙමින්, කිසිවෙකුත් බලාපොරොත්තු නොවුණු බිහිසුණු දෙයක් සිද්ධ වෙන්න පටන් ගත්තා."

        print(
            f" - Frame {part_num}/{total_chapters} [{int(ch['start'])}s-{int(ch['end'])}s]: "
            f"{len(script.split())} Sinhala words (target ~{target_words})."
        )
        story_chapters.append(script)
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
        prev_tail = " ".join(sents[-2:])[-300:] if sents else script[-220:]
        time.sleep(0.8)

    return story_chapters


def fix_full_sinhala_story(chapters, story_chapters, title):
    """
    Post-Generation Full-Story Coherence & Error-Fix Pass (Gemini 4 Neon / Hydrogen -> 3.8 Flash):
    After all frames are written, sends the ENTIRE multi-frame script in ONE high-output (64K) call
    to fix cross-frame inconsistencies, plot holes, repeated details, awkward transitions,
    cut-off sentences, and any leftover English/digits while preserving exact === FRAME N === structure
    and per-frame word counts.
    """
    if not ENABLE_FULL_STORY_FIX or not GEMINI_API_KEYS or len(story_chapters) <= 1:
        return story_chapters

    packed_lines = []
    for idx, (ch, text) in enumerate(zip(chapters, story_chapters), start=1):
        cur_w = len((text or "").split())
        target_w = max(25, int(ch["duration"] * WORDS_PER_SECOND))
        packed_lines.append(
            f"=== FRAME {idx} [{int(ch['start'])}s - {int(ch['end'])}s] (current {cur_w} words, target ~{target_w} words) ==="
        )
        packed_lines.append((text or "").strip())
        packed_lines.append("")
    full_script_text = "\n".join(packed_lines).strip()

    fix_system = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ප්‍රවීණ සිංහල YouTube Horror/Mystery ප්‍රධාන පිටපත් සංස්කාරකවරයෙකි.\n"
        "පහත ලබා දී ඇත්තේ එකම වීඩියෝවක සම්පූර්ණ සිංහල පිටපතයි (FRAME 1 සිට අවසාන FRAME එක දක්වා).\n"
        "මුළු කතාවම එකට කියවා, පහත නොගැලපීම් සහ දෝෂ සියල්ල නිවැරදි කර සම්පූර්ණ පිටපතම නැවත ලබා දෙන්න:\n"
        "1. කතාවේ නොගැලපෙන තැන් (plot holes / contradictions), frame අතර මාරු වූ චරිත නම්, ස්ථාන නම් හෝ ඉලක්කම් "
        "සහ එකම සිදුවීම නැවත නැවත කියවෙන තැන් සම්පූර්ණයෙන්ම නිවැරදි කරන්න.\n"
        "2. සෑම frame එකකම අවසානය සහ ඊළඟ frame එකේ ආරම්භය එකම කතාවක් ලෙස සුමටව ගලාගෙන යන ලෙස සකස් කරන්න "
        "(බාගෙට කැඩුණු වාක්‍ය සහ හදිසි පැනීම් හදන්න).\n"
        "3. Frame 1 හි සාමාන්‍ය හැඳින්වීම් ('ආයුබෝවන්', 'අද අපි කතා කරන්නේ') ඇත්නම් ඉවත් කර කෙලින්ම කුතුහලය අවුස්සන Hook එකකින් පටන් ගන්න.\n"
        "4. ඉංග්‍රීසි අකුරු (A-Z), ඉලක්කම් (0-9), ඉරි (-), හෝ වෙනත් විදේශීය අකුරු කිසිවක් තියන්න එපා — සියල්ල සිංහල උච්චාරණයෙන්ම ලියන්න.\n"
        "5. ඉතා වැදගත්: සෑම `=== FRAME N ===` ශීර්ෂයම (1 සිට අවසානය දක්වා) ඒ අනුපිළිවෙළටම තබාගන්න. "
        "එක් එක් frame එකේ දිග (word count) ගොඩක් අඩු හෝ වැඩි නොකර target ගණනට ආසන්නව තබාගන්න (video sync කැඩෙන්න දෙන්න එපා).\n"
        "අමතර සටහන්, විස්තර හෝ ඉමෝජි කිසිවක් නොදා `=== FRAME 1 ===` සිට සංස්කරණය කළ සම්පූර්ණ පිටපත පමණක් දෙන්න."
    )

    fix_user = (
        f"Video Title: {title}\n"
        f"Total Frames: {len(story_chapters)}\n\n"
        f"{full_script_text}\n\n"
        "Return ONLY the fixed full Sinhala script with exact === FRAME 1 === ... === FRAME N === headers:"
    )

    orig_total_words = sum(len((s or "").split()) for s in story_chapters)
    print(
        f"Running Full-Story Fix Pass ({len(story_chapters)} frames, ~{orig_total_words} words) "
        f"via {GEMINI_FULL_FIX_MODELS}..."
    )
    try:
        fixed_raw = gemini_generate(
            fix_system,
            fix_user,
            max_tokens=32768,
            temperature=0.35,
            models=GEMINI_FULL_FIX_MODELS,
            timeout=180,
        )
        updated, changed = _parse_reviewed_script(fixed_raw, story_chapters)
        new_total_words = sum(len((s or "").split()) for s in updated)

        # Safety check: accept only if all (or almost all) frames parsed cleanly and total length wasn't truncated
        if changed >= len(story_chapters) and new_total_words >= int(orig_total_words * 0.72):
            print(
                f"Full-Story Fix Pass complete! Updated all {changed}/{len(story_chapters)} frames "
                f"({orig_total_words} -> {new_total_words} Sinhala words)."
            )
            return updated

        print(
            f"Full-Story Fix Pass partial/short output ({changed}/{len(story_chapters)} frames, "
            f"{new_total_words} words vs {orig_total_words}); keeping original script safely."
        )
    except Exception as e:
        print(f"Full-Story Fix Pass warning ({str(e)[:160]}), keeping original script safely.")

    return story_chapters


# ==================================================================
# Interactive Telegram Script Review & Edit (Send -> Edit -> Resume)
# ==================================================================
def _tg_api_url(method):
    return f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"


def _tg_chat_matches(msg_chat, target_chat_str):
    if not isinstance(msg_chat, dict) or not target_chat_str:
        return False
    target = target_chat_str.strip()
    cid = str(msg_chat.get("id", "")).strip()
    if cid and cid == target:
        return True
    uname = (msg_chat.get("username") or "").strip().lower()
    if uname and target.lstrip("@").lower() == uname:
        return True
    return False


def _tg_get_latest_update_id():
    try:
        r = requests.get(_tg_api_url("getUpdates"), params={"timeout": 0}, timeout=15)
        if r.status_code == 200:
            results = r.json().get("result") or []
            if results:
                return max(int(u.get("update_id", 0)) for u in results)
    except Exception as e:
        print(f"Telegram getUpdates init warning: {str(e)[:120]}")
    return 0


def _tg_send_text(text):
    try:
        r = requests.post(
            _tg_api_url("sendMessage"),
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text[:4096]},
            timeout=25,
        )
        return r.status_code == 200
    except Exception as e:
        print(f"Telegram sendMessage warning: {str(e)[:120]}")
        return False


def _tg_send_document(file_path, caption=""):
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                _tg_api_url("sendDocument"),
                data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024]},
                files={"document": (os.path.basename(file_path), f, "text/plain; charset=utf-8")},
                timeout=60,
            )
        return r.status_code == 200
    except Exception as e:
        print(f"Telegram sendDocument warning: {str(e)[:120]}")
        return False


def _tg_download_file_text(file_id):
    r = requests.get(_tg_api_url("getFile"), params={"file_id": file_id}, timeout=20)
    r.raise_for_status()
    file_path = (r.json().get("result") or {}).get("file_path")
    if not file_path:
        raise Exception("Telegram getFile returned empty file_path.")
    dl_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_path}"
    dl = requests.get(dl_url, timeout=45)
    dl.raise_for_status()
    return dl.content.decode("utf-8-sig", errors="replace").strip()


def _format_script_for_review(chapters, story_chapters, vid, title):
    lines = [
        f"# Video: {title}",
        f"# ID: {vid} | Frames: {len(story_chapters)}",
        "# උපදෙස්: පහත === FRAME N === කොටස් ඔබට කැමති විදිහට edit කරලා මේ .txt file එකම ආපහු Telegram එකට එවන්න.",
        "# (එක frame එකක් විතරක් වෙනස් කරන්න ඕන නම් ඒ === FRAME N === කොටස විතරක් message එකක් විදිහට එවන්නත් පුළුවන්.)",
        "",
    ]
    for idx, (ch, text) in enumerate(zip(chapters, story_chapters), start=1):
        lines.append(f"=== FRAME {idx} [{int(ch['start'])}s - {int(ch['end'])}s] ===")
        lines.append(text.strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _split_plain_text_across_frames(full_text, num_frames):
    cleaned = re.sub(r"\s+", " ", (full_text or "").strip())
    if num_frames <= 1 or not cleaned:
        return [cleaned] * max(1, num_frames)
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    if len(sents) < num_frames:
        words = cleaned.split()
        step = max(1, math.ceil(len(words) / num_frames))
        parts = [" ".join(words[i * step : (i + 1) * step]).strip() for i in range(num_frames)]
        return [p or cleaned for p in parts]

    total_chars = sum(len(s) for s in sents)
    target_per_frame = total_chars / num_frames
    frames = []
    cur = []
    cur_len = 0
    for s_idx, sent in enumerate(sents):
        remaining_sents = len(sents) - s_idx
        remaining_frames = num_frames - len(frames)
        cur.append(sent)
        cur_len += len(sent)
        if remaining_frames > 1 and (cur_len >= target_per_frame or remaining_sents == remaining_frames):
            frames.append(" ".join(cur).strip())
            cur = []
            cur_len = 0
    if cur:
        if len(frames) < num_frames:
            frames.append(" ".join(cur).strip())
        else:
            frames[-1] = (frames[-1] + " " + " ".join(cur)).strip()
    while len(frames) < num_frames:
        frames.append(frames[-1])
    return frames[:num_frames]


def _parse_reviewed_script(raw_text, original_chapters):
    """
    Parse user's edited Sinhala script returned via Telegram (.txt file or message):
    - If === FRAME N === markers are present: updates ONLY those exact frame numbers
      (supports both full-script edits AND quick single-frame partial edits!).
    - If no markers are present: cleanly splits the edited script across all frames.
    Returns (updated_chapters_list, changed_frame_count).
    """
    num_frames = len(original_chapters)
    body_lines = [ln for ln in (raw_text or "").splitlines() if not ln.strip().startswith("#")]
    body = "\n".join(body_lines).strip()
    if not body:
        return list(original_chapters), 0

    marker_re = re.compile(r"^\s*=*\s*FRAME\s*(\d+)[^\n]*=*\s*$", flags=re.IGNORECASE | re.MULTILINE)
    matches = list(marker_re.finditer(body))
    if matches:
        updated = list(original_chapters)
        changed = 0
        for i, m in enumerate(matches):
            frame_num = int(m.group(1))
            if not (1 <= frame_num <= num_frames):
                continue
            start_pos = m.end()
            end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(body)
            frame_text = sinhala_phonetic_cleanup(body[start_pos:end_pos].strip())
            if frame_text:
                updated[frame_num - 1] = frame_text
                changed += 1
        return updated, changed

    split_parts = _split_plain_text_across_frames(body, num_frames)
    updated = [sinhala_phonetic_cleanup(p) or orig for p, orig in zip(split_parts, original_chapters)]
    return updated, num_frames


def review_script_via_telegram(vid, title, chapters, story_chapters, wd):
    """
    Send the generated Sinhala script to Telegram as an editable .txt file,
    wait for the user to approve (/ok) or send back an edited script (.txt or message),
    and return the final approved script list before TTS & video rendering begin.
    """
    if not TELEGRAM_SCRIPT_REVIEW:
        return story_chapters
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("Telegram script review skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing).")
        return story_chapters

    print(f"Sending Sinhala script for {vid} to Telegram for manual review...")
    offset = _tg_get_latest_update_id() + 1
    script_file = os.path.join(wd, f"script_{vid}.txt")
    formatted = _format_script_for_review(chapters, story_chapters, vid, title)
    with open(script_file, "w", encoding="utf-8") as f:
        f.write(formatted)

    total_words = sum(len(s.split()) for s in story_chapters)
    caption = f"📝 Sinhala Script Review — {title[:80]}\nFrames: {len(story_chapters)} | Words: ~{total_words}"
    sent_doc = _tg_send_document(script_file, caption=caption)
    if not sent_doc:
        print("Warning: Could not send script file to Telegram. Continuing with original script.")
        return story_chapters

    if TELEGRAM_REVIEW_TIMEOUT_SEC > 0:
        wait_mins = max(1, TELEGRAM_REVIEW_TIMEOUT_SEC // 60)
        wait_header = f"👀 පිටපත පරීක්ෂා කරන්න (විනාඩි {wait_mins}ක් බලාගෙන ඉන්නවා):"
        deadline = time.time() + TELEGRAM_REVIEW_TIMEOUT_SEC
        wait_log = f"Waiting up to {TELEGRAM_REVIEW_TIMEOUT_SEC}s for your Telegram reply..."
    else:
        wait_header = "👀 පිටපත පරීක්ෂා කරන්න (ඔයා reply කරනකම්ම මම බලාගෙන ඉන්නවා):"
        deadline = None
        wait_log = "Waiting indefinitely for your Telegram reply (/ok, edited .txt, edited text, or /cancel)..."

    instructions = (
        f"{wait_header}\n\n"
        "✅ අඩුපාඩු නැත්නම්: /ok කියලා එවන්න (එවෙලෙම වීඩියෝ එක හැදෙනවා).\n\n"
        "✏️ වෙනස් කරන්න ඕන නම්:\n"
        "1) උඩ තියෙන script_*.txt file එක edit කරලා ආපහු මෙතනටම file එකක් විදිහට එවන්න.\n"
        "2) නැත්නම් වෙනස් කරපු කොටස (උදා: === FRAME 3 === කියලා ඒ කොටස විතරක් හෝ මුළු පිටපතම) message එකක් විදිහට එවන්න.\n\n"
        "❌ මේ වීඩියෝ එක නවත්තන්න: /cancel"
    )
    _tg_send_text(instructions)
    print(wait_log)

    while deadline is None or time.time() < deadline:
        try:
            r = requests.get(
                _tg_api_url("getUpdates"),
                params={"offset": offset, "timeout": 15},
                timeout=25,
            )
            if r.status_code == 200:
                for upd in r.json().get("result") or []:
                    upd_id = int(upd.get("update_id", 0))
                    if upd_id >= offset:
                        offset = upd_id + 1
                    msg = upd.get("message") or upd.get("edited_message") or upd.get("channel_post")
                    if not isinstance(msg, dict):
                        continue
                    if not _tg_chat_matches(msg.get("chat"), TELEGRAM_CHAT_ID):
                        continue
                    if (msg.get("from") or {}).get("is_bot"):
                        continue

                    # 1. Check if user uploaded an edited .txt document
                    doc = msg.get("document")
                    if isinstance(doc, dict) and doc.get("file_id"):
                        fname = (doc.get("file_name") or "").lower()
                        mime = (doc.get("mime_type") or "").lower()
                        if fname.endswith(".txt") or "text" in mime:
                            try:
                                edited_raw = _tg_download_file_text(doc["file_id"])
                                updated, changed = _parse_reviewed_script(edited_raw, story_chapters)
                                if changed > 0:
                                    _tg_send_text(
                                        f"✅ සංස්කරණය කළ .txt පිටපත ලැබුණා (Frames {changed}/{len(story_chapters)} යාවත්කාලීන කළා)! "
                                        "දැන් Voiceover සහ Video Render ආරම්භ කරනවා..."
                                    )
                                    print(f"Applied edited .txt script from Telegram ({changed} frames updated).")
                                    return updated
                                _tg_send_text("⚠️ එවපු .txt file එක හිස්. කරුණාකර ආපහු පරීක්ෂා කරලා එවන්න හෝ /ok දාන්න.")
                            except Exception as de:
                                _tg_send_text(f"⚠️ File එක කියවන්න බැරි වුණා: {str(de)[:120]}")
                            continue

                    # 2. Check text reply commands or edited script text
                    txt = (msg.get("text") or "").strip()
                    if not txt:
                        continue
                    low = txt.lower()
                    if low in ("/ok", "ok", "okay", "yes", "approve", "හරි", "ඕකේ"):
                        _tg_send_text("✅ පිටපත අනුමතයි! දැන් Voiceover සහ Video Render ආරම්භ කරනවා...")
                        print("Original script approved via Telegram.")
                        return story_chapters
                    if low in ("/cancel", "cancel", "/skip", "skip", "/stop", "stop"):
                        _tg_send_text("❌ මේ වීඩියෝ එක cancel කළා. (done.txt එකට add වෙන්නේ නැහැ)")
                        raise Exception("Script review cancelled by user via Telegram.")

                    # Treat longer text messages or FRAME-marked messages as edited script
                    if len(txt) >= 25 or re.search(r"FRAME\s*\d+", txt, flags=re.IGNORECASE):
                        updated, changed = _parse_reviewed_script(txt, story_chapters)
                        if changed > 0:
                            _tg_send_text(
                                f"✅ සංස්කරණය කළ පිටපත ලැබුණා (Frames {changed}/{len(story_chapters)} යාවත්කාලීන කළා)! "
                                "දැන් Voiceover සහ Video Render ආරම්භ කරනවා..."
                            )
                            print(f"Applied edited text script from Telegram ({changed} frames updated).")
                            return updated
        except Exception as e:
            if "cancelled by user" in str(e).lower():
                raise
            print(f"Telegram review poll warning: {str(e)[:120]}")
        time.sleep(TELEGRAM_REVIEW_POLL_SEC)

    if TELEGRAM_REVIEW_ON_TIMEOUT == "abort":
        _tg_send_text("⏱️ පිටපත පරීක්ෂා කිරීමේ කාලය අවසන්. වීඩියෝ එක නතර කළා.")
        raise Exception("Telegram script review timed out (TELEGRAM_REVIEW_ON_TIMEOUT=abort).")
    _tg_send_text("⏱️ පරීක්ෂා කිරීමේ කාලය අවසන් — මුල් පිටපතෙන්ම Voiceover සහ Video Render ආරම්භ කරනවා...")
    print("Telegram review timed out; proceeding automatically with original script.")
    return story_chapters


def confirm_youtube_upload_via_telegram(vid, yt_title, scheduled_str=""):
    """
    Ask the user for explicit /ok permission on Telegram BEFORE uploading/scheduling
    the finished video & thumbnail to YouTube (PublishQ / YouTube Data API v3).
    Returns True if user replies /ok, False if cancelled or timed out.
    """
    if not TELEGRAM_UPLOAD_APPROVAL:
        return True
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("Telegram upload approval skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing).")
        return True

    offset = _tg_get_latest_update_id() + 1
    wait_mins = max(1, TELEGRAM_UPLOAD_TIMEOUT_SEC // 60) if TELEGRAM_UPLOAD_TIMEOUT_SEC > 0 else 0
    sched_line = f"⏰ Schedule වෙලාව: {scheduled_str}\n" if scheduled_str else ""
    wait_line = (
        f"⏳ විනාඩි {wait_mins}ක් ඇතුළත reply කරන්න (reply නැත්නම් YouTube upload නතර වෙනවා)."
        if wait_mins > 0
        else "⏳ ඔයා reply කරනකම් බලාගෙන ඉන්නවා."
    )

    prompt_msg = (
        "🚀 YouTube Upload අනුමැතිය (Permission)\n\n"
        f"🎬 Title: {yt_title[:95]}\n"
        f"{sched_line}"
        "උඩ එවපු වීඩියෝව සහ Thumbnail එක පරීක්ෂා කරලා බලන්න.\n\n"
        "✅ YouTube එකට Upload / Schedule කරන්න: /ok (හෝ ok / හරි)\n"
        "❌ YouTube upload එපා නම්: /cancel (හෝ no / එපා)\n\n"
        f"{wait_line}"
    )
    if not _tg_send_text(prompt_msg):
        print("Warning: Could not send YouTube upload approval prompt to Telegram. Skipping YouTube upload safely.")
        return False

    print(f"Waiting for user /ok permission on Telegram before YouTube upload (timeout={TELEGRAM_UPLOAD_TIMEOUT_SEC}s)...")
    deadline = (time.time() + TELEGRAM_UPLOAD_TIMEOUT_SEC) if TELEGRAM_UPLOAD_TIMEOUT_SEC > 0 else None

    while deadline is None or time.time() < deadline:
        try:
            r = requests.get(
                _tg_api_url("getUpdates"),
                params={"offset": offset, "timeout": 15},
                timeout=25,
            )
            if r.status_code == 200:
                for upd in r.json().get("result") or []:
                    upd_id = int(upd.get("update_id", 0))
                    if upd_id >= offset:
                        offset = upd_id + 1
                    msg = upd.get("message") or upd.get("edited_message") or upd.get("channel_post")
                    if not isinstance(msg, dict):
                        continue
                    if not _tg_chat_matches(msg.get("chat"), TELEGRAM_CHAT_ID):
                        continue
                    if (msg.get("from") or {}).get("is_bot"):
                        continue

                    txt = (msg.get("text") or "").strip().lower()
                    if not txt:
                        continue
                    if txt in ("/ok", "ok", "okay", "yes", "y", "approve", "upload", "හරි", "ඕකේ", "ඔව්"):
                        _tg_send_text("✅ අනුමැතිය ලැබුණා! දැන් YouTube එකට Upload / Schedule කරනවා...")
                        print("User approved YouTube upload via Telegram!")
                        return True
                    if txt in ("/cancel", "cancel", "/no", "no", "n", "/skip", "skip", "/stop", "stop", "එපා", "නෑ"):
                        _tg_send_text("❌ YouTube upload එක අවලංගු කළා. (වීඩියෝව සහ Thumbnail එක Telegram එකේ ආරක්ෂිතව තියෙනවා.)")
                        print("User declined YouTube upload via Telegram.")
                        return False
        except Exception as e:
            print(f"Telegram upload approval poll warning: {str(e)[:120]}")
        time.sleep(TELEGRAM_REVIEW_POLL_SEC)

    if TELEGRAM_UPLOAD_ON_TIMEOUT == "proceed":
        _tg_send_text(
            f"⏱️ විනාඩි {wait_mins}ක් ඇතුළත reply නොලැබුණු නිසා ස්වයංක්‍රීයවම YouTube Upload / Schedule කරනවා..."
        )
        print("Telegram YouTube upload approval timed out; proceeding automatically (TELEGRAM_UPLOAD_ON_TIMEOUT=proceed).")
        return True
    _tg_send_text(
        f"⏱️ විනාඩි {wait_mins}ක් ඇතුළත අනුමැතිය නොලැබුණු නිසා YouTube upload එක නතර කළා. "
        "(වීඩියෝව සහ Thumbnail එක Telegram එකේ තියෙනවා.)"
    )
    print("Telegram YouTube upload approval timed out; skipping YouTube upload.")
    return False


def _split_into_tts_paragraphs(text, max_chars=2200):
    """
    Keep each time frame in 1 smooth continuous TTS request whenever possible
    (splitting only at clean sentence boundaries if a frame exceeds max_chars).
    """
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    chunks = []
    buf = ""
    for s in sents:
        if buf and (len(buf) + len(s) + 1) > max_chars:
            chunks.append(buf.strip())
            buf = s
        else:
            buf = (buf + " " + s).strip() if buf else s
    if buf:
        chunks.append(buf.strip())
    return chunks


# ==================================================================
# Primary AI Voice: Gemini 3.8 Flash TTS (Free Tier) -> Edge-TTS Fallback
# ==================================================================
def synthesize_gemini_38_tts(clean_text, raw_out_mp3):
    global _GEMINI_KEY_IDX, _GEMINI_TTS_DISABLED
    if _GEMINI_TTS_DISABLED or not GEMINI_API_KEYS:
        return False

    num_keys = len(GEMINI_API_KEYS)
    last_err = None
    for model in GEMINI_TTS_MODELS:
        for attempt in range(num_keys):
            key = GEMINI_API_KEYS[(_GEMINI_KEY_IDX + attempt) % num_keys]
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": clean_text,
                                "speechMetadata": {"style": GEMINI_TTS_STYLE},
                            }
                        ],
                    }
                ],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {
                            "prebuiltVoiceConfig": {"voiceName": GEMINI_TTS_VOICE}
                        }
                    },
                },
            }
            try:
                r = requests.post(endpoint, headers=headers, json=payload, timeout=110)
                if r.status_code == 429:
                    last_err = f"{model} rate-limited (429)"
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(3.0)
                    continue
                if r.status_code != 200:
                    last_err = f"{model} HTTP {r.status_code}: {r.text[:180]}"
                    continue

                data = r.json()
                candidates = data.get("candidates") or []
                audio_b64 = None
                mime_type = "audio/wav"
                for cand in candidates:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            audio_b64 = inline["data"]
                            mime_type = str(
                                inline.get("mimeType") or inline.get("mime_type") or "audio/wav"
                            ).lower()
                            break
                    if audio_b64:
                        break
                if not audio_b64:
                    last_err = f"{model} returned no audio bytes"
                    continue

                raw_bytes = base64.b64decode(audio_b64)
                if len(raw_bytes) < 500:
                    last_err = f"{model} returned tiny audio ({len(raw_bytes)}B)"
                    continue

                is_pcm = ("l16" in mime_type or "pcm" in mime_type) and not raw_bytes.startswith(b"RIFF")
                tmp_in = raw_out_mp3 + (".pcm" if is_pcm else ".wav")
                with open(tmp_in, "wb") as af:
                    af.write(raw_bytes)
                try:
                    if is_pcm:
                        run(
                            [
                                "ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                                "-i", tmp_in, "-ar", "44100", "-ac", "2",
                                "-c:a", "libmp3lame", "-b:a", "192k", raw_out_mp3,
                            ],
                            timeout=120,
                        )
                    else:
                        run(
                            [
                                "ffmpeg", "-y", "-i", tmp_in, "-ar", "44100", "-ac", "2",
                                "-c:a", "libmp3lame", "-b:a", "192k", raw_out_mp3,
                            ],
                            timeout=120,
                        )
                finally:
                    if os.path.exists(tmp_in):
                        os.remove(tmp_in)

                if os.path.exists(raw_out_mp3) and media_duration(raw_out_mp3) > 0.3:
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(1.2)
                    return True
            except Exception as e:
                last_err = str(e)

    print(f"Gemini 3.8 TTS warning ({str(last_err)[:140]}), falling back to Edge-TTS...")
    return False


def make_natural_sinhala_tts(text, out_path):
    """
    Synthesize crystal-clear, smooth Sinhala voiceover with gentle broadcast clarity EQ,
    soft compression, and trimmed edge silence so there are no awkward robotic gaps or muddy bass.
    """
    clean_text = sinhala_phonetic_cleanup(text)
    if not clean_text:
        silent_audio(out_path, 0.35)
        return

    raw_tts = out_path + "_raw.mp3"
    generated = False
    used_gemini_tts = False

    if TTS_ENGINE == "gemini" and GEMINI_API_KEYS:
        if synthesize_gemini_38_tts(clean_text, raw_tts):
            generated = True
            used_gemini_tts = True

    if not generated and HAS_EDGE_TTS:
        for retry in range(3):
            try:
                async def _go():
                    await asyncio.wait_for(
                        edge_tts.Communicate(
                            clean_text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH
                        ).save(raw_tts),
                        timeout=95,
                    )
                asyncio.run(_go())
                if os.path.exists(raw_tts) and os.path.getsize(raw_tts) > 200:
                    generated = True
                    break
            except Exception as e:
                print(f"Edge-TTS attempt {retry + 1} warning: {str(e)[:100]}")
                time.sleep(1.5)

    if not generated and HAS_GTTS:
        try:
            gtts_raw = out_path + "_gtts.mp3"
            gTTS(text=clean_text, lang="si", slow=False).save(gtts_raw)
            run(
                [
                    "ffmpeg", "-y", "-i", gtts_raw,
                    "-filter:a", "asetrate=24000*0.95,atempo=1.04,aresample=44100",
                    "-ac", "2", raw_tts,
                ],
                timeout=120,
            )
            if os.path.exists(gtts_raw):
                os.remove(gtts_raw)
            generated = os.path.exists(raw_tts) and os.path.getsize(raw_tts) > 200
        except Exception as e:
            print(f"gTTS Sinhala fallback warning: {e}")

    if not generated:
        silent_audio(out_path, 0.5)
        return

    if SPOOKY_AUDIO_FX and not used_gemini_tts:
        afilter = (
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=80,lowshelf=g=1.2:f=140,"
            "equalizer=f=3000:t=q:w=1.4:g=2.2,"
            "acompressor=threshold=-18dB:ratio=2.4:attack=15:release=160:makeup=1.4,"
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-46dB:"
            "stop_periods=-1:stop_duration=0.55:stop_threshold=-46dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-46dB,"
            "areverse,"
            "alimiter=limit=0.95"
        )
    else:
        afilter = (
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=70,equalizer=f=3000:t=q:w=1.4:g=1.6,"
            "acompressor=threshold=-18dB:ratio=2.2:attack=15:release=160:makeup=1.2,"
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-46dB:"
            "stop_periods=-1:stop_duration=0.55:stop_threshold=-46dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-46dB,"
            "areverse,"
            "alimiter=limit=0.95"
        )

    try:
        try:
            run(
                ["ffmpeg", "-y", "-i", raw_tts, "-filter:a", afilter, "-c:a", "libmp3lame", "-b:a", "192k", out_path],
                timeout=180,
            )
        except Exception as fe:
            print(f"TTS filter fallback triggered ({str(fe)[:120]}), retrying with safe audio filter...")
            safe_filter = "aresample=44100,aformat=channel_layouts=stereo,highpass=f=70,alimiter=limit=0.95"
            run(
                ["ffmpeg", "-y", "-i", raw_tts, "-filter:a", safe_filter, "-c:a", "libmp3lame", "-b:a", "192k", out_path],
                timeout=180,
            )
    finally:
        if os.path.exists(raw_tts):
            os.remove(raw_tts)


def synthesize_chapter_audio(ch_text, out_mp3, wd, prefix):
    """
    Voice a single time frame as ONE continuous TTS clip whenever possible
    (joining any overflow chunk with a smooth 60ms crossfade — zero choppy pauses).
    """
    paras = _split_into_tts_paragraphs(ch_text, max_chars=2200)
    files = []
    for p_idx, p_text in enumerate(paras):
        part_p = os.path.join(wd, f"{prefix}_p{p_idx:02d}.mp3")
        make_natural_sinhala_tts(p_text, part_p)
        if os.path.exists(part_p) and media_duration(part_p) > 0.15:
            files.append(part_p)

    if not files:
        silent_audio(out_mp3, 2.0)
        return
    if len(files) == 1:
        shutil.copy2(files[0], out_mp3)
        return

    cur = files[0]
    for idx, nxt in enumerate(files[1:], start=1):
        merged = out_mp3 if idx == len(files) - 1 else os.path.join(wd, f"{prefix}_xf{idx:02d}.mp3")
        run(
            [
                "ffmpeg", "-y", "-i", cur, "-i", nxt,
                "-filter_complex", "[0:a][1:a]acrossfade=d=0.06:c1=tri:c2=tri[aout]",
                "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "192k", merged,
            ],
            timeout=240,
        )
        cur = merged


def _sanitize_youtube_text(text, max_len):
    cleaned = (text or "").replace("<", "").replace(">", "").strip()
    return cleaned[:max_len].strip()


def _has_sinhala(text):
    return bool(re.search(r"[\u0D80-\u0DFF]", text or ""))


def _clean_thumb_caption(text):
    t = re.sub(r'["`*#_~<>|\[\]()]', "", text or "")
    t = re.sub(r"^(?:caption|hook|title|thumbnail|top|accent|main|line\d*)\s*[:\-]\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[^\u0D80-\u0DFFA-Za-z0-9]+", "", t).strip()
    return t


_BANNED_GENERIC_HOOKS = (
    "මේ භයානක සත්‍යය දැනගත්තොත් පුදුම වෙයි",
    "මේ භයානක අභිරහස ඇහුවොත් ඇඟ හිරිවැටෙනවා",
    "භයානක අභිරහස් කතාව",
    "ඇඟ හිරිවැටෙනවා",
    "පුදුම වෙයි",
)


def _is_generic_hook(text):
    t = (text or "").strip()
    if not t or not _has_sinhala(t):
        return True
    return any(b in t for b in _BANNED_GENERIC_HOOKS)


def _strip_scp_words(text):
    t = re.sub(r"\bSCP[\s\-]*\d*\b", "", text or "", flags=re.IGNORECASE)
    t = re.sub(r"එස්\s*සී\s*පී[\s\u0D80-\u0DFF0-9\-]*", "", t)
    return re.sub(r"\s+", " ", t).strip(" |-:,.")


def generate_viral_thumbnail_caption(orig_title, story_context=""):
    """
    Craft ultra-punchy, mobile-legible 2-part Sinhala thumbnail copy matching the clean
    cinematic horror poster layout (White top lines + Glowing Yellow bottom punchline):
    - TOP_TEXT: 2 to 4 short Sinhala setup words rendered in bold WHITE with thick black outline
      (e.g. 'මරණය කලින්ම කියන', 'මිනිස් සිරුරු හොරකම් කරන', 'රෑට පණ එන භයානක')
    - ACCENT_TEXT: 1 to 2 short explosive Sinhala subject/punchline words rendered in glowing NEON YELLOW
      (e.g. 'පිළිමය!', 'බිහිසුණු සතා!', 'අභිරහස!')
    - STRICTLY ZERO 'SCP' text, ZERO codes, ZERO English letters, ZERO generic filler.
    """
    context_snip = (story_context or "").strip()[:2600]
    sys_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය Horror / Mystery YouTube නාලිකාවක (Dark Files LK) "
        "ප්‍රධාන Thumbnail Copywriter කෙනෙකි.\n"
        "ලබා දී ඇති කතාව හොඳින් කියවා, අවසාන රහස spoil නොකර, ජංගම දුරකථනයෙන් පවා එක බැල්මෙන්ම "
        "click කරන්න හිතෙන කොටස් 2ක කෙටි සිංහල Thumbnail Text එකක් සාදන්න (උදා: 'මරණය කලින්ම කියන || පිළිමය!'):\n"
        "  1) TOP: උඩ පේළි 1-2ක සුදු පාට ලොකු අකුරින් දාන වචන 2-4ක කුතුහලය අවුස්සන කොටස "
        "(උදා: 'මරණය කලින්ම කියන', 'ඇහැ ගැටුණොත් මරන', 'මිනිස්සු ගිලින අභිරහස්')\n"
        "  2) ACCENT: යටම පේළියේ දීප්තිමත් කහ පාටින් ලොකුවට දාන වචන 1-2ක ප්‍රධාන වස්තුව හෝ කම්පන වචනය "
        "(උදා: 'පිළිමය!', 'අමනුෂ්‍යයා!', 'බිහිසුණු රහස!')\n\n"
        "දැඩි නීති:\n"
        "1. කිසිම තැනක 'SCP', 'එස් සී පී', කේත අංක, ඉංග්‍රීසි අකුරු හෝ ඉලක්කම් දාන්න එපා!\n"
        "2. සිංහල අක්ෂර වින්‍යාස (හල් කිරීම් ්, ඉස්පිලි ි/ී, කොම්බු ෙ) 100% නිවැරදිව ලියන්න.\n"
        "3. TOP සහ ACCENT එකට කියවද්දී තේරුම් ඇති එකම ප්‍රබල වාක්‍ය ඛණ්ඩයක් විය යුතුයි (මුළු වචන 3-6 අතර).\n"
        "4. 'මේ භයානක සත්‍යය දැනගත්තොත් පුදුම වෙයි', 'ඇඟ හිරිවැටෙනවා' වගේ පොදු වාක්‍ය තහනම්!\n"
        "5. ප්‍රතිදානය හරියටම මේ ආකෘතියෙන් එක පේළියකින් පමණක් දෙන්න:\n"
        "   TOP_TEXT || ACCENT_TEXT"
    )
    user_prompt = f"Original Video Title: {orig_title}\n"
    if context_snip:
        user_prompt += f"\nVideo Story Summary:\n{context_snip}\n"
    user_prompt += "\nOutput ONLY one line in exact format: TOP_TEXT || ACCENT_TEXT (short pure Sinhala, ZERO 'SCP'):"

    for attempt in range(3):
        try:
            if attempt == 0 and GEMINI_API_KEYS:
                raw = gemini_generate(sys_prompt, user_prompt, max_tokens=1024, temperature=0.82)
            elif attempt == 1 and GEMINI_API_KEYS:
                raw = gemini_generate(sys_prompt, user_prompt, max_tokens=1024, temperature=0.92)
            else:
                raw = ai_generate(sys_prompt, user_prompt, max_tokens=1024)

            for ln in (raw or "").splitlines():
                s = re.sub(r"^\s*[\d\-\*\•\)\.]+\s*", "", ln).strip()
                if "||" in s:
                    p1, p2 = s.split("||", 1)
                    p1 = _strip_scp_words(_clean_thumb_caption(re.sub(r"^(?:TOP|MAIN)\s*[:\-]\s*", "", p1, flags=re.I)))
                    p2 = _strip_scp_words(_clean_thumb_caption(re.sub(r"^(?:ACCENT|BOTTOM|TAPE)\s*[:\-]\s*", "", p2, flags=re.I)))
                    if not _is_generic_hook(p1) and 2 <= len(p1.split()) <= 5:
                        if len(p1.split()) > 4 or len(p1) > 32:
                            p1 = " ".join(p1.split()[:4]).rstrip(",.;:-!")
                        if _is_generic_hook(p2) or not (1 <= len(p2.split()) <= 3):
                            p2 = "භයානක අභිරහස!"
                        else:
                            if len(p2.split()) > 2 or len(p2) > 22:
                                p2 = " ".join(p2.split()[:2]).rstrip(",.;:-")
                            if not p2.endswith("!"):
                                p2 += "!"
                        combined = f"{p1} || {p2}"
                        print(f"Generated Realistic Horror Thumbnail Texts: {combined}")
                        return combined
        except Exception as e:
            print(f"Thumbnail caption AI attempt {attempt + 1} note: {str(e)[:140]}")

    if context_snip:
        sents = [s.strip() for s in re.split(r"[.!?\n]+", context_snip) if _has_sinhala(s)]
        for s in sents:
            if any(skip in s for skip in ("අද අපි කතා කරන්න", "සබ්ස්ක්‍රයිබ්")):
                continue
            words = _strip_scp_words(_clean_thumb_caption(s)).split()
            if len(words) >= 4:
                top_w = " ".join(words[:3]).rstrip(",.;:-!")
                acc_w = words[3].rstrip(",.;:-") + "!"
                if not _is_generic_hook(top_w):
                    combined = f"{top_w} || {acc_w}"
                    print(f"Extracted Dynamic Story Thumbnail Texts: {combined}")
                    return combined
    return ""


def generate_youtube_metadata(orig_title, story_context=""):
    dedicated_hook = generate_viral_thumbnail_caption(orig_title, story_context=story_context)
    full_phrase = (
        dedicated_hook.replace("||", " ").strip()
        if "||" in dedicated_hook
        else dedicated_hook
    )
    full_phrase = re.sub(r"\s+", " ", full_phrase).strip()
    fallback_hook = dedicated_hook or "මරණය කලින්ම කියන || භයානක අභිරහස!"
    fallback_title = _sanitize_youtube_text(f"{full_phrase or 'මාරාන්තික අභිරහස් රහස!'} | සිංහල භයානක අභිරහස් කතාව", 95)
    fallback_desc = _sanitize_youtube_text(
        f"{full_phrase or 'මාරාන්තික අභිරහස් රහස!'}\n\n"
        "සාමාන්‍ය දෙයක් වගේ පෙනුණු මේ සිදුවීම පිටුපස තිබුණේ හිතාගන්නවත් බැරි බිහිසුණු රහසක්...\n"
        "අවසානය තෙක්ම බලලා ඔයාගේ අදහස පහළින් Comment කරන්න!\n\n"
        "තවත් මෙවැනි භයානක හා අභිරහස් කතා සඳහා Dark Files LK Subscribe කරලා Bell icon එක click කරන්න.\n\n"
        "#DarkFilesLK #SinhalaHorror #SinhalaMystery #HorrorStory #MysteryLK #SriLanka",
        4800,
    )
    fallback_tags = ["Dark Files LK", "Sinhala Horror", "Sinhala Mystery", "Horror Story", "Sri Lanka"]

    sys_prompt = (
        "You are a viral Sri Lankan Sinhala Horror & Mystery YouTube strategist for Dark Files LK.\n"
        "Given an English horror/mystery video title and its story summary, create a high-CTR, curiosity-gap SINHALA title, "
        "2-part thumbnail hook, suspenseful description, and tags tailored to general Sinhala viewers.\n"
        "STRICT RULES:\n"
        "1. 'title' MUST be an irresistible, curiosity-driven SINHALA (or Sinhala-led) title under 85 characters. "
        "OMIT 'SCP' codes completely! Never start with emojis.\n"
        "2. 'thumb_hook' MUST be in exact format 'TOP_TEXT || ACCENT_WORD' (TOP: 2-4 short Sinhala setup words, ACCENT: 1-2 short Sinhala punchline words ending with '!'; "
        "STRICTLY NO 'SCP', NO English letters, NO digits, NO emojis).\n"
        "3. 'description' MUST follow this exact structure in Sinhala: "
        "(a) Punchy 1-line opening hook, (b) 2-3 suspenseful teaser paragraphs summarizing the mystery WITHOUT spoiling the ending twist, "
        "(c) Subscribe/Bell/Comment CTA for Dark Files LK, (d) 6-8 relevant Sinhala & English horror/mystery hashtags (#DarkFilesLK #SinhalaHorror ...).\n"
        '4. Return ONLY valid JSON: {"title": "...", "thumb_hook": "...", "description": "...", "tags": [...]}'
    )
    user_msg = f"Original English title: {orig_title}"
    if story_context:
        user_msg += f"\n\nVideo Story Summary:\n{story_context[:2200]}"

    try:
        raw = ai_generate(sys_prompt, user_msg, max_tokens=1600)
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)
        raw_title = _strip_scp_words(re.sub(r"^[\W_]+", "", _sanitize_youtube_text(parsed.get("title") or "", 95))).strip()
        raw_hook = _sanitize_youtube_text(parsed.get("thumb_hook") or "", 90)
        yt_desc = _sanitize_youtube_text(parsed.get("description") or fallback_desc, 4800)
        yt_tags = [str(t)[:30] for t in (parsed.get("tags") or fallback_tags)[:10] if str(t).strip()]
        yt_title = raw_title if _has_sinhala(raw_title) else fallback_title
        if dedicated_hook and not _is_generic_hook(dedicated_hook.split("||")[0]):
            thumb_hook = dedicated_hook
        elif raw_hook and "||" in raw_hook and not _is_generic_hook(raw_hook.split("||")[0]):
            p1, p2 = raw_hook.split("||", 1)
            thumb_hook = f"{_strip_scp_words(_clean_thumb_caption(p1))} || {_strip_scp_words(_clean_thumb_caption(p2))}"
        else:
            title_words = _strip_scp_words(_clean_thumb_caption(yt_title.split("|")[0].strip())).split()
            if len(title_words) >= 3 and _has_sinhala(" ".join(title_words)):
                t_top = " ".join(title_words[:3])
                t_acc = title_words[3].rstrip("!.") + "!" if len(title_words) > 3 else "අභිරහස!"
                thumb_hook = f"{t_top} || {t_acc}"
            else:
                thumb_hook = "මාරාන්තික අභිරහස් || බිහිසුණු සත්‍යය!"
        print(f"Generated Sinhala Title: {yt_title}")
        print(f"Final Thumbnail Hook: {thumb_hook}")
        return yt_title, yt_desc, (yt_tags or fallback_tags), thumb_hook
    except Exception as e:
        print(f"Metadata AI fallback note: {str(e)[:120]}")
        return fallback_title, fallback_desc, fallback_tags, fallback_hook


# ==================================================================
# Main Video Editor (16:9 Landscape Dark Horror Look OR 9:16 Vertical)
# ==================================================================
def make_watermark_overlay(path, w, h):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if BRAND_WATERMARK:
        d = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype(FONT_PATH, 28)
        except Exception:
            font = ImageFont.load_default()
        box = d.textbbox((0, 0), BRAND_WATERMARK, font=font, stroke_width=3)
        tw = box[2] - box[0]
        d.text(
            (w - tw - 28, 22),
            BRAND_WATERMARK,
            font=font,
            fill=(255, 255, 255, 195),
            stroke_width=3,
            stroke_fill=(0, 0, 0, 220),
        )
    img.save(path)


def _render_speed_balanced_video_part(
    video, v_start, v_end, target_dur, out_mp4, wm_path, wd, scene_idx, is_first=False, is_last=False
):
    v_dur = max(v_end - v_start, 0.5)
    t_dur = max(float(target_dur), 0.35)
    if VIDEO_MODE == "vertical":
        w, h = 720, 1280
        grade = (
            f"hflip,split=2[vbg][vfg];"
            f"[vbg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=25:25,eq=brightness=-0.18:contrast=1.1[bg];"
            f"[vfg]scale={w}:-2:force_original_aspect_ratio=decrease,"
            f"eq=brightness=-0.04:contrast=1.08:saturation=0.92[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        w, h = 1280, 720
        grade = (
            f"hflip,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"eq=brightness=-0.04:contrast=1.08:saturation=0.90,vignette=PI/4.5"
        )

    needed_speed = v_dur / t_dur
    vfade_in = "fade=t=in:st=0:d=0.4," if is_first else ""
    vfade_out = f",fade=t=out:st={max(t_dur - 0.7, 0.1):.2f}:d=0.7" if is_last else ""

    if needed_speed <= MAX_VIDEO_SPEED:
        eff_speed = max(MIN_VIDEO_SPEED, min(MAX_VIDEO_SPEED, needed_speed))
        rendered_v_dur = v_dur / eff_speed
        tpad_fx = ""
        if rendered_v_dur < t_dur - 0.04:
            extra_pad = max(0.08, t_dur - rendered_v_dur + 0.1)
            tpad_fx = f",tpad=stop_mode=clone:stop_duration={extra_pad:.2f}"
        v_inputs = ["-ss", f"{v_start:.3f}", "-t", f"{v_dur:.3f}", "-i", video]
        wm_idx = 1
        fc = (
            f"[0:v]setpts=(PTS-STARTPTS)/{eff_speed:.6f},fps=30,"
            f"{vfade_in}{grade}{tpad_fx}{vfade_out}[vbase];"
            f"[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
        )
        mode_note = f"{eff_speed:.2f}x full-part"
    else:
        eff_speed = min(1.50, MAX_VIDEO_SPEED)
        sub_n = max(2, min(3, int(round(t_dur / 12.0)) or 2))
        out_each = t_dur / sub_n
        src_each = min(v_dur / sub_n, out_each * eff_speed)
        win_each = v_dur / sub_n
        v_inputs = []
        prep = []
        lbls = []
        for k in range(sub_n):
            if k == sub_n - 1:
                s_pos = max(v_start, v_end - src_each)
            else:
                s_pos = min(v_start + k * win_each, max(v_start, v_end - src_each))
            v_inputs += ["-ss", f"{s_pos:.3f}", "-t", f"{src_each:.3f}", "-i", video]
            prep.append(
                f"[{k}:v]setpts=(PTS-STARTPTS)/{eff_speed:.6f},fps=30,"
                f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}[c{k}]"
            )
            lbls.append(f"[c{k}]")
        wm_idx = sub_n
        fc = (
            ";".join(prep) + ";"
            + "".join(lbls)
            + f"concat=n={sub_n}:v=1:a=0,{vfade_in}{grade}{vfade_out}[vbase];"
            + f"[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
        )
        mode_note = f"{eff_speed:.2f}x capped ({sub_n} sub-clips)"

    fc_f = os.path.join(wd, f"scene_v_{scene_idx:02d}.filter")
    with open(fc_f, "w", encoding="utf-8") as f:
        f.write(fc)

    run(
        [
            "ffmpeg", "-y", *v_inputs, "-i", wm_path,
            "-filter_complex_script", fc_f,
            "-map", "[vout]", "-an", "-t", f"{t_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-r", "30",
            out_mp4,
        ],
        timeout=900,
    )
    print(
        f" -> Frame {scene_idx + 1} balanced: orig [{v_start:.1f}s-{v_end:.1f}s] ({v_dur:.1f}s) "
        f"[{mode_note}] -> exact voice window {t_dur:.2f}s (ZERO silence)."
    )


def _download_youtube_bgm(yt_url, out_mp3, wd):
    """
    Download audio-only No-Copyright BGM from a YouTube URL (e.g. SCP-x7x Horror)
    using yt-dlp + FFmpeg so the user never has to manually upload bgm.mp3.
    """
    if not yt_url:
        return None
    vid = extract_video_id(yt_url)
    target_url = f"https://www.youtube.com/watch?v={vid}" if vid else yt_url
    if not HAS_YTDLP:
        return None

    ensure_cloud_bypass_env()
    print(f"Downloading YouTube background music ({vid or target_url})...")
    raw_base = os.path.join(wd, "yt_bgm_raw")
    client_strategies = [
        (["tv_downgraded", "web_embedded"], False, True),
        (["android_vr", "tv_downgraded"], False, True),
        (["mweb", "tv_downgraded"], True, False),
        (["ios"], False, True),
    ]
    for client, use_cookies, skip_webpage in client_strategies:
        for old_f in glob.glob(raw_base + "*"):
            try:
                os.remove(old_f)
            except Exception:
                pass
        ext_args = {"player_client": client}
        if skip_webpage:
            ext_args["player_skip"] = ["webpage"]
        opts = {
            "format": "ba[ext=m4a]/ba/b[height<=360]/b",
            "outtmpl": raw_base + ".%(ext)s",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "nocheckcertificate": True,
            "geo_bypass": True,
            "force_ipv4": True,
            "retries": 2,
            "socket_timeout": 15,
            "extractor_args": {"youtube": ext_args},
        }
        if WARP_PROXY:
            opts["proxy"] = WARP_PROXY
        if use_cookies and _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
            opts["cookiefile"] = _TEMP_COOKIE_PATH
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.extract_info(target_url, download=True)
            dl_files = [f for f in glob.glob(raw_base + ".*") if not f.endswith((".part", ".ytdl"))]
            if dl_files:
                run(
                    [
                        "ffmpeg", "-y", "-i", dl_files[0], "-vn",
                        "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
                        out_mp3,
                    ],
                    timeout=180,
                )
                if os.path.exists(out_mp3) and media_duration(out_mp3) > 5.0:
                    print(f"YouTube BGM ready ({media_duration(out_mp3):.1f}s)!")
                    return out_mp3
        except Exception as e:
            print(f"YouTube BGM download ({client}) note: {str(e)[:120]}")
    return None


def _resolve_bgm_file(wd):
    """
    Locate background music in priority order:
    1. Local bgm.mp3 / bgm.wav in repo (or BGM_FILE)
    2. Direct MP3/WAV from BGM_URL (if set)
    3. Auto-download from BGM_YOUTUBE_URL (defaults to SCP-x7x Horror No-Copyright)
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if BGM_FILE:
        candidates.append(BGM_FILE)
        candidates.append(os.path.join(base_dir, BGM_FILE))
    for name in ("bgm.mp3", "bgm (11).mp3", "bgm.wav", "bgm.m4a", "bgm.ogg", "background.mp3"):
        candidates.append(name)
        candidates.append(os.path.join(base_dir, name))
        candidates.append(os.path.join("assets", name))
    # Auto-detect any bgm*.mp3 / bgm*.wav / *.mp3 file placed in repo root (handles spaces/numbers like 'bgm (11).mp3')
    for search_dir in (".", base_dir, "assets"):
        if os.path.isdir(search_dir):
            for pat in ("bgm*.mp3", "bgm*.wav", "bgm*.m4a", "BGM*.mp3", "*.mp3"):
                for match in sorted(glob.glob(os.path.join(search_dir, pat))):
                    if os.path.basename(match).lower().startswith(("yt_bgm", "output_", "test_")):
                        continue
                    candidates.append(match)
    for c in candidates:
        if c and os.path.isfile(c) and os.path.getsize(c) > 4096:
            print(f"Found local BGM file: {os.path.basename(c)}")
            return os.path.abspath(c)

    if BGM_URL:
        dl_path = os.path.join(wd, "custom_bgm_dl.audio")
        try:
            r = requests.get(BGM_URL, timeout=45, stream=True)
            if r.status_code == 200:
                with open(dl_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                if os.path.getsize(dl_path) > 4096 and media_duration(dl_path) > 1.0:
                    print("Downloaded custom BGM from BGM_URL!")
                    return dl_path
        except Exception as e:
            print(f"BGM_URL download warning: {str(e)[:120]}")

    if BGM_YOUTUBE_URL:
        yt_bgm_mp3 = os.path.join(wd, "yt_bgm.mp3")
        got = _download_youtube_bgm(BGM_YOUTUBE_URL, yt_bgm_mp3, wd)
        if got:
            return got

    return None


def _build_continuous_master_audio(audio_clips, out_aac, wd, xfade_sec=0.04):
    valid = [p for p in audio_clips if os.path.exists(p) and media_duration(p) > 0.1]
    if not valid:
        silent_audio(out_aac, 2.0)
        return 2.0

    if len(valid) == 1:
        master_voice = valid[0]
    else:
        cur = valid[0]
        for idx, nxt in enumerate(valid[1:], start=1):
            merged = os.path.join(wd, f"voice_chain_{idx:02d}.wav")
            d_cur = media_duration(cur)
            d_nxt = media_duration(nxt)
            xf = min(xfade_sec, max(0.01, min(d_cur, d_nxt) * 0.25))
            run(
                [
                    "ffmpeg", "-y", "-i", cur, "-i", nxt,
                    "-filter_complex", f"[0:a][1:a]acrossfade=d={xf:.3f}:c1=tri:c2=tri[aout]",
                    "-map", "[aout]", "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", merged,
                ],
                timeout=300,
            )
            cur = merged
        master_voice = cur

    total_voice_dur = media_duration(master_voice)
    fade_out_st = max(total_voice_dur - 1.2, 0.1)
    bgm_path = _resolve_bgm_file(wd)

    if bgm_path:
        bgm_vol = max(0.03, min(0.45, float(BGM_VOLUME)))
        print(f"Mixing background music ({os.path.basename(bgm_path)}) at volume={bgm_vol:.2f} (ducking={BGM_DUCKING})...")
        if BGM_DUCKING:
            afilter = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22,asplit=2[v_main][v_sc];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"highpass=f=40,lowpass=f=13000,equalizer=f=2000:t=q:w=1.2:g=-2.0,"
                f"volume={bgm_vol:.3f},atrim=0:{total_voice_dur:.3f},asetpts=PTS-STARTPTS[bgm_pre];"
                f"[bgm_pre][v_sc]sidechaincompress=threshold=0.045:ratio=2.0:attack=30:release=420:makeup=1.0[bgm_duck];"
                f"[v_main][bgm_duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_out_st:.3f}:d=1.2,"
                f"alimiter=limit=0.95[aout]"
            )
        else:
            afilter = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22[v_main];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"highpass=f=45,lowpass=f=12000,equalizer=f=1800:t=q:w=1.2:g=-3.5,"
                f"volume={bgm_vol:.3f},atrim=0:{total_voice_dur:.3f},asetpts=PTS-STARTPTS[bgm_clean];"
                f"[v_main][bgm_clean]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_out_st:.3f}:d=1.2,"
                f"alimiter=limit=0.95[aout]"
            )
        af_script = os.path.join(wd, "master_audio_bgm.filter")
        with open(af_script, "w", encoding="utf-8") as f:
            f.write(afilter)
        try:
            run(
                [
                    "ffmpeg", "-y", "-i", master_voice,
                    "-stream_loop", "-1", "-i", bgm_path,
                    "-filter_complex_script", af_script,
                    "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", out_aac,
                ],
                timeout=600,
            )
            return media_duration(out_aac)
        except Exception as be:
            print(f"BGM ducking filter fallback ({str(be)[:120]}), retrying simple BGM mix...")
            simple_af = (
                f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22[v_main];"
                f"[1:a]aresample=44100,aformat=channel_layouts=stereo,volume={bgm_vol:.3f},"
                f"atrim=0:{total_voice_dur:.3f},asetpts=PTS-STARTPTS[bgm_s];"
                f"[v_main][bgm_s]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                f"afade=t=in:st=0:d=0.06,afade=t=out:st={fade_out_st:.3f}:d=1.2,alimiter=limit=0.95[aout]"
            )
            with open(af_script, "w", encoding="utf-8") as f:
                f.write(simple_af)
            run(
                [
                    "ffmpeg", "-y", "-i", master_voice,
                    "-stream_loop", "-1", "-i", bgm_path,
                    "-filter_complex_script", af_script,
                    "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", out_aac,
                ],
                timeout=600,
            )
            return media_duration(out_aac)

    if ADD_DARK_AMBIENCE:
        afilter = (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22[voice];"
            f"sine=frequency=55:sample_rate=44100:duration={total_voice_dur:.3f}[d1];"
            f"sine=frequency=58.2:sample_rate=44100:duration={total_voice_dur:.3f}[d2];"
            f"[d1][d2]amix=inputs=2:normalize=0,lowpass=f=150,volume=0.018,"
            f"aformat=channel_layouts=stereo[drone];"
            f"[voice][drone]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            f"afade=t=in:st=0:d=0.04,afade=t=out:st={fade_out_st:.3f}:d=0.65,"
            f"alimiter=limit=0.95[aout]"
        )
    else:
        afilter = (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22,"
            f"afade=t=in:st=0:d=0.04,afade=t=out:st={fade_out_st:.3f}:d=0.65,"
            f"alimiter=limit=0.95[aout]"
        )

    af_script = os.path.join(wd, "master_audio.filter")
    with open(af_script, "w", encoding="utf-8") as f:
        f.write(afilter)

    run(
        [
            "ffmpeg", "-y", "-i", master_voice,
            "-filter_complex_script", af_script,
            "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", out_aac,
        ],
        timeout=600,
    )
    return media_duration(out_aac)


def final_edit(vid, video, out, wd, title="Horror Mystery Story", enable_review=True):
    """
    Zero-Silence Continuous-Voice & Speed-Balanced Full-Video Engine:
    1. Splits the full video into N <= MAX_TIME_FRAMES contiguous time frames.
    2. Generates continuous Sinhala narration for those exact N frames.
    3. Sends the FULL script to Gemini 4 Neon / Hydrogen to fix cross-frame inconsistencies.
    4. Sends the Sinhala script to Telegram for optional user review & editing!
    5. Voices each approved/edited frame cleanly at 1.0x speed.
    6. Speeds up or slows down each FULL video frame to match its exact voice window.
    """
    print(f"Editing video ({VIDEO_MODE} mode, <= {MAX_TIME_FRAMES} Frames Zero-Silence Speed Sync)...")
    dur = media_duration(video)
    if dur <= 0:
        raise Exception("Could not read video duration.")

    w, h = (720, 1280) if VIDEO_MODE == "vertical" else (1280, 720)
    wm_path = os.path.join(wd, "watermark.png")
    make_watermark_overlay(wm_path, w, h)

    segments = fetch_youtube_transcript(vid, wd)
    if not segments:
        segments = transcribe_long_audio_groq(video, wd)

    chapters = group_segments_into_chapters(
        segments, dur, max_frames=MAX_TIME_FRAMES, target_frame_sec=TARGET_FRAME_SEC
    )
    print(f"Full video ({dur:.1f}s) split into {len(chapters)} time frames (max {MAX_TIME_FRAMES}). Writing continuous Sinhala story...")
    story_chapters = write_continuous_sinhala_story(chapters, title)

    # Full-Story Coherence Fix Pass (sends ALL frames together to Gemini 4 Neon / Hydrogen)
    if story_chapters:
        story_chapters = fix_full_sinhala_story(chapters, story_chapters, title)

    if story_chapters:
        if INTRO_TEXT.strip():
            story_chapters[0] = f"{INTRO_TEXT.strip()} {story_chapters[0]}"
        if dur > 12.0 and OUTRO_TEXT.strip():
            story_chapters[-1] = f"{story_chapters[-1]} {OUTRO_TEXT.strip()}"

    # Interactive Telegram Script Review & Edit step
    if enable_review and story_chapters:
        story_chapters = review_script_via_telegram(vid, title, chapters, story_chapters, wd)

    engine_label = (
        f"Gemini 3.8 Flash TTS ({GEMINI_TTS_VOICE})"
        if (TTS_ENGINE == "gemini" and GEMINI_API_KEYS)
        else f"Edge-TTS ({VOICE})"
    )
    print(f"Voicing & speed-balancing {len(chapters)} frames via {engine_label}...")
    xfade_sec = 0.04
    voice_clips = []
    voice_durs = []
    for idx, ch_script in enumerate(story_chapters):
        ch_mp3 = os.path.join(wd, f"scene_audio_{idx:02d}.mp3")
        synthesize_chapter_audio(ch_script, ch_mp3, wd, prefix=f"sc{idx:02d}")
        a_dur = max(media_duration(ch_mp3), 0.5)
        voice_clips.append(ch_mp3)
        voice_durs.append(a_dur)

    master_aac = os.path.join(wd, "master_audio.m4a")
    master_audio_dur = _build_continuous_master_audio(voice_clips, master_aac, wd, xfade_sec=xfade_sec)

    scene_video_mp4s = []
    num_frames = len(chapters)
    for idx, (ch, a_dur) in enumerate(zip(chapters, voice_durs)):
        v_target = max(0.35, a_dur - (xfade_sec if idx < num_frames - 1 else 0.0))
        scene_v_mp4 = os.path.join(wd, f"scene_video_{idx:02d}.mp4")
        _render_speed_balanced_video_part(
            video,
            ch["start"],
            ch["end"],
            v_target,
            scene_v_mp4,
            wm_path,
            wd,
            scene_idx=idx,
            is_first=(idx == 0),
            is_last=(idx == num_frames - 1),
        )
        scene_video_mp4s.append(scene_v_mp4)

    joined_video = os.path.join(wd, "joined_video_only.mp4")
    if len(scene_video_mp4s) == 1:
        shutil.copy2(scene_video_mp4s[0], joined_video)
    else:
        join_list = os.path.join(wd, "join_scenes.txt")
        with open(join_list, "w", encoding="utf-8") as jf:
            for sp in scene_video_mp4s:
                safe_sp = sp.replace("'", "'\\''")
                jf.write(f"file '{safe_sp}'\n")
        run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", join_list, "-c", "copy", joined_video],
            timeout=600,
        )

    run(
        [
            "ffmpeg", "-y", "-i", joined_video, "-i", master_aac,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy", "-shortest", "-movflags", "+faststart",
            out,
        ],
        timeout=600,
    )

    if not os.path.exists(out) or os.path.getsize(out) < 20000:
        raise Exception("Final video was not created correctly.")

    final_dur = media_duration(out)
    print(
        f"All {len(scene_video_mp4s)} frames speed-balanced & muxed with continuous voice! "
        f"Video: {final_dur:.2f}s | Audio: {master_audio_dur:.2f}s (ZERO silence gaps)."
    )
    return " ".join(story_chapters)[:2400]


# ==================================================================
# Realistic Cinematic Dark Horror Thumbnail Engine (Photorealistic 8K
# Red/Cyan Dual-Tone Lighting + Clean White & Glowing Yellow Sinhala Text
# — ZERO Cartoon/Comic Outlines, ZERO SCP Stamps, ZERO Caution Tape)
# ==================================================================
def _build_realistic_horror_scene_prompt(orig_title, story_context="", thumb_hook=""):
    """
    Use Gemini to craft a 100% story-specific, PHOTOREALISTIC cinematic dark horror movie-still
    scene description matching the reference thumbnail's live-action / hyper-real 3D aesthetic
    (gritty textures, dramatic crimson-red emergency backlight + icy cyan-teal rim light).
    """
    clean_title = _strip_scp_words(re.sub(r"\s+", " ", (orig_title or "Dark Horror Mystery")).strip()) or "Dark Horror Mystery"
    story_snip = (story_context or "").strip()[:2200]

    fallback_scene = (
        f"On the RIGHT 55% of the frame, a hyper-realistic, terrifying horror entity or cursed artifact inspired by '{clean_title}', "
        f"weathered gritty real-world textures, standing inside a dark rusted underground industrial chamber, "
        f"lit by an intense glowing crimson-red emergency alarm light from behind-left and sharp cold cyan-teal rim light from the right, "
        f"swirling volumetric mist, shallow depth of field, 8K live-action horror movie still photography"
    )

    art_director_sys = (
        "You are a Hollywood Horror Movie Poster & YouTube Thumbnail Director creating a PHOTOREALISTIC live-action film still.\n"
        "Read the story summary below and describe ONLY the visual scene on the RIGHT 55% of the frame in 45-65 vivid English words:\n"
        "1. Depict THIS story's exact main eerie entity, cursed object, creature, or terrifying figure positioned prominently on the RIGHT 50-55% of the frame, "
        "captured as a hyper-detailed close-up / medium-shot movie still (realistic weathered skin, cracked stone, rusted metal, grime, lifelike eyes, cinematic texture).\n"
        "2. Visual Style: ULTRA-REALISTIC photorealistic dark horror cinema photography, Unreal Engine 5 / ARRI Alexa film look, "
        "shallow depth of field, gritty atmospheric fog. STRICTLY NO cartoon, NO comic-book, NO graphic novel, NO anime, NO ink outlines, NO illustration.\n"
        "3. Signature Dual-Tone Lighting: A glowing crimson-red emergency alarm light behind/left of the subject casting dramatic red volumetric haze and red rim highlights, "
        "contrasted with cold icy cyan-teal rim lighting from the far right edge inside a dark rusted industrial/underground room.\n"
        "4. Keep the LEFT 45% as deep dark shadowed rusted-wall negative space so large white and yellow Sinhala text pops cleanly.\n"
        "5. YouTube-safe intense suspense (no excessive graphic gore). STRICTLY NO 'SCP' mentions, NO red stamps, NO text, NO logos, NO caution tape.\n"
        "6. Output ONLY the English scene description."
    )
    art_user = f"Story Theme: {clean_title}\n"
    if thumb_hook:
        art_user += f"Thumbnail Hook Theme: {thumb_hook}\n"
    if story_snip:
        art_user += f"Story Summary:\n{story_snip}\n"
    art_user += "\nWrite ONLY the 45-65 word English photorealistic horror movie-still scene description:"

    try:
        if GEMINI_API_KEYS:
            ai_p = gemini_generate(art_director_sys, art_user, max_tokens=1024, temperature=0.72)
        else:
            ai_p = ai_generate(art_director_sys, art_user, max_tokens=1024)
        ai_p = (ai_p or "").strip().strip("\"'`")
        ai_p = re.sub(r"\bSCP[\s\-]*\d*\b", "sinister horror anomaly", ai_p, flags=re.IGNORECASE)
        if ai_p and len(ai_p) > 30:
            return ai_p
    except Exception as e:
        print(f"Scene art-director note ({str(e)[:120]}), using theme-based realistic scene.")
    return fallback_scene


def _extract_scp_badge_text(orig_title, yt_title=""):
    for t in (orig_title or "", yt_title or ""):
        m = re.search(r"SCP[\s\-]*(\d{2,5})", t, flags=re.IGNORECASE)
        if m:
            return f"SCP-{m.group(1)}"
    return ""


def _ensure_sinhala_font():
    """
    Guarantee a real bold Sinhala TrueType font on Linux / GitHub Actions.
    1. Checks standard system paths and fc-list :lang=si.
    2. If missing on minimal runners, auto-downloads NotoSansSinhala-Bold.ttf into /tmp/bot_fonts/.
    """
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansSinhala-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansSinhala-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSinhala-ExtraBold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerifSinhala-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSinhala-Regular.ttf",
        os.path.join(tempfile.gettempdir(), "bot_fonts", "NotoSansSinhala-Bold.ttf"),
    ]
    for p in candidates:
        if p and os.path.isfile(p) and os.path.getsize(p) > 20000:
            return p

    try:
        out = subprocess.run(
            ["fc-list", ":lang=si", "file"],
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
        found = [ln.split(":")[0].strip() for ln in out.splitlines() if ".ttf" in ln.lower() or ".otf" in ln.lower()]
        bold_first = sorted(found, key=lambda x: (0 if "bold" in x.lower() else 1, 0 if "sans" in x.lower() else 1))
        for fp in bold_first:
            if os.path.isfile(fp) and os.path.getsize(fp) > 20000:
                return fp
    except Exception:
        pass

    font_dir = os.path.join(tempfile.gettempdir(), "bot_fonts")
    os.makedirs(font_dir, exist_ok=True)
    dest = os.path.join(font_dir, "NotoSansSinhala-Bold.ttf")
    urls = [
        "https://github.com/notofonts/sinhala/raw/main/fonts/NotoSansSinhala/hinted/ttf/NotoSansSinhala-Bold.ttf",
        "https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansSinhala/NotoSansSinhala-Bold.ttf",
        "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssinhala/NotoSansSinhala%5Bwdth%2Cwght%5D.ttf",
    ]
    for u in urls:
        try:
            r = requests.get(u, timeout=30)
            if r.status_code == 200 and len(r.content) > 25000:
                with open(dest, "wb") as f:
                    f.write(r.content)
                print(f"Downloaded Sinhala bold font: {dest}")
                return dest
        except Exception as e:
            print(f"Sinhala font download note ({u[:50]}): {str(e)[:80]}")
    return FONT_PATH


def _ensure_english_bold_font(fallback_path):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
        os.path.join(tempfile.gettempdir(), "bot_fonts", "Oswald-Bold.ttf"),
    ]
    for p in candidates:
        if p and os.path.isfile(p) and os.path.getsize(p) > 15000:
            return p
    font_dir = os.path.join(tempfile.gettempdir(), "bot_fonts")
    os.makedirs(font_dir, exist_ok=True)
    dest = os.path.join(font_dir, "Oswald-Bold.ttf")
    try:
        r = requests.get(
            "https://raw.githubusercontent.com/google/fonts/main/ofl/oswald/static/Oswald-Bold.ttf",
            timeout=25,
        )
        if r.status_code == 200 and len(r.content) > 15000:
            with open(dest, "wb") as f:
                f.write(r.content)
            return dest
    except Exception:
        pass
    return fallback_path


def _load_ttf(font_path, size):
    try:
        from PIL import features
        if features.check("raqm"):
            return ImageFont.truetype(font_path, size, layout_engine=ImageFont.Layout.RAQM)
    except Exception:
        pass
    return ImageFont.truetype(font_path, size)


def generate_gemini_reference_thumbnail(orig_title, out_path, top_si, accent_si, story_context="", scp_badge=""):
    """
    Generate the complete 16:9 photorealistic cinematic Sinhala Horror Thumbnail in ONE pass
    via Gemini Image API, matching the exact realistic dark horror movie-still aesthetic:
    - Photorealistic live-action / hyper-detailed 8K horror photography (strictly NOT cartoon/comic)
    - Dramatic crimson-red emergency alarm backlight + cold icy cyan-teal right rim light
    - Deep dark gritty background on the left 45%
    - Optional tilted weathered crimson-red 'SCP-XXX' rubber stamp above the title (when present)
    - Clean ultra-bold stacked straight horizontal Sinhala typography on the left:
      * Upper line(s): pure solid WHITE with thick solid black outline & drop shadow
      * Bottom impact line: vibrant glowing NEON YELLOW (#FFF000) with warm yellow outer glow
    """
    global _GEMINI_KEY_IDX
    if not GEMINI_API_KEYS or not GEMINI_IMAGE_MODELS:
        return False

    scene_desc = _build_realistic_horror_scene_prompt(
        orig_title, story_context=story_context, thumb_hook=f"{top_si} {accent_si}"
    )
    stamp_block = (
        f"1. RED STAMP BADGE (just above the Sinhala headline, slightly tilted upward-right at +8 degrees): "
        f"A weathered, distressed crimson-red rectangular rubber stamp border containing bold distressed red text \"{scp_badge}\".\n"
        if scp_badge
        else ""
    )
    step_u = "2" if scp_badge else "1"
    step_b = "3" if scp_badge else "2"

    full_prompt = (
        "Create a 16:9 widescreen PHOTOREALISTIC live-action dark horror movie-still YouTube thumbnail shot on an ARRI Alexa cinema camera "
        "with hyper-detailed realistic textures, gritty rusted industrial shadows, atmospheric fog, and dramatic dual-tone lighting "
        "(glowing crimson-red emergency alarm light from the center-back + sharp cold cyan-teal rim light from the right edge). "
        "STRICTLY photorealistic cinema photography — NOT cartoon, NOT comic book, NOT graphic novel, NOT anime, NOT cel-shaded, NO black ink outlines.\n\n"
        f"RIGHT SIDE SCENE (right 52% of frame): {scene_desc}\n\n"
        "LEFT SIDE TYPOGRAPHY (left 46% of frame, vertically centered over deep dark shadowed industrial background, straight horizontal 0-degree alignment):\n"
        f"{stamp_block}"
        f"{step_u}. UPPER LINES (pure solid WHITE): Render the exact Sinhala text \"{top_si}\" stacked cleanly in 1 to 2 massive, ultra-bold, heavy display lines. "
        "Style the letters in crisp pure solid WHITE with a thick solid pitch-black outline and deep soft black drop shadow for maximum contrast.\n"
        f"{step_b}. BOTTOM IMPACT LINE (directly underneath, glowing NEON YELLOW): Render the exact Sinhala text \"{accent_si}\" "
        "in massive ultra-bold vibrant glowing NEON YELLOW (#FFF000) letters with a bright warm golden-yellow outer glow and subtle dark shadow.\n\n"
        "STRICT RULES: Spell both Sinhala texts with 100% accuracy (exact Sinhala glyphs and vowel signs). "
        "STRICTLY NO caution tape, NO cartoon fire/flames on text, NO watermarks, NO extra random text. Clean high-contrast cinematic horror YouTube thumbnail."
    )

    num_keys = len(GEMINI_API_KEYS)
    for model in GEMINI_IMAGE_MODELS:
        for attempt in range(num_keys):
            key = GEMINI_API_KEYS[(_GEMINI_KEY_IDX + attempt) % num_keys]
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "contents": [{"role": "user", "parts": [{"text": full_prompt}]}],
                "generationConfig": {
                    "responseModalities": ["IMAGE"],
                    "imageConfig": {"aspectRatio": "16:9"},
                },
            }
            try:
                print(f"Generating photorealistic horror thumbnail via Gemini Image API ({model})...")
                r = requests.post(endpoint, headers=headers, json=payload, timeout=110)
                if r.status_code == 429:
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(2.5)
                    continue
                if r.status_code != 200:
                    print(f"Gemini Image ({model}) HTTP {r.status_code}: {r.text[:160]}")
                    break

                data = r.json()
                img_b64 = None
                for cand in data.get("candidates") or []:
                    for part in (cand.get("content") or {}).get("parts") or []:
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            img_b64 = inline["data"]
                            break
                    if img_b64:
                        break
                if not img_b64:
                    continue

                tmp_raw = out_path + "_gem.png"
                with open(tmp_raw, "wb") as f:
                    f.write(base64.b64decode(img_b64))
                try:
                    im = Image.open(tmp_raw).convert("RGB")
                    tw, th = 1280, 720
                    scale = max(tw / im.width, th / im.height)
                    nw, nh = int(round(im.width * scale)), int(round(im.height * scale))
                    im = im.resize((nw, nh), Image.LANCZOS)
                    left = (nw - tw) // 2
                    top = (nh - th) // 2
                    im = im.crop((left, top, left + tw, top + th))
                    im.save(out_path, "JPEG", quality=95)
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    print(f"Gemini Image API ({model}) photorealistic thumbnail generated ({tw}x{th})!")
                    return True
                finally:
                    if os.path.exists(tmp_raw):
                        os.remove(tmp_raw)
            except Exception as e:
                print(f"Gemini Image ({model}) warning: {str(e)[:140]}")
    return False


def generate_cf_horror_bg(orig_title, out_path, story_context="", thumb_hook=""):
    """
    Generate a 100% VIDEO-SPECIFIC, PHOTOREALISTIC 16:9 dark horror cinema still
    via Cloudflare Workers AI (FLUX) for the Pillow compositor fallback.
    """
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False

    scene_desc = _build_realistic_horror_scene_prompt(
        orig_title, story_context=story_context, thumb_hook=thumb_hook
    )
    img_prompt = (
        f"Photorealistic 8K live-action dark horror movie still, shot on 35mm cinema lens, hyper-detailed gritty textures, "
        f"dramatic crimson-red emergency backlight and sharp cold cyan-teal rim lighting, atmospheric mist. {scene_desc}. "
        f"The entire LEFT 46% of the frame is deep dark shadowed rusted industrial wall negative space for clean bold title text. "
        f"16:9 widescreen, high contrast, strictly realistic photography, NOT cartoon, NOT comic book, NOT anime, NOT illustration, "
        f"strictly no text, no letters, no numbers, no SCP stamps, no logos, no caution tape, no watermarks"
    )
    print(f"Photorealistic Horror Art Prompt: {img_prompt[:190]}...")
    print("Generating photorealistic horror artwork via Cloudflare Workers AI (flux-1-schnell)...")
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_IMAGE_MODEL}"
    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json",
    }

    payload_options = [
        {"prompt": img_prompt[:1800], "steps": 8, "width": 1024, "height": 576},
        {"prompt": img_prompt[:1800], "steps": 8},
    ]

    for payload in payload_options:
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=90)
            if r.status_code != 200:
                print(f"Cloudflare AI HTTP {r.status_code} (payload keys={list(payload.keys())}): {r.text[:140]}")
                continue
            ctype = (r.headers.get("content-type") or "").lower()
            if "application/json" in ctype:
                b64_img = ((r.json().get("result") or {}).get("image")) or ""
                if not b64_img:
                    continue
                img_bytes = base64.b64decode(b64_img)
            else:
                img_bytes = r.content

            tmp_raw = out_path + "_cf.png"
            with open(tmp_raw, "wb") as f:
                f.write(img_bytes)
            try:
                im = Image.open(tmp_raw).convert("RGB")
                tw, th = 1280, 720
                scale = max(tw / im.width, th / im.height)
                nw, nh = int(round(im.width * scale)), int(round(im.height * scale))
                im = im.resize((nw, nh), Image.LANCZOS)
                left = (nw - tw) // 2
                top = (nh - th) // 2
                im = im.crop((left, top, left + tw, top + th))
                im.save(out_path, "JPEG", quality=94)
                print(f"Cloudflare AI photorealistic artwork generated ({im.width}x{im.height})!")
                return True
            finally:
                if os.path.exists(tmp_raw):
                    os.remove(tmp_raw)
        except Exception as e:
            print(f"Cloudflare AI thumbnail warning ({str(e)[:120]}), retrying/falling back...")

    return False


def _split_balanced_two_lines(draw, text, si_font, en_font):
    words = (text or "").split()
    if len(words) <= 1:
        return [text.strip()] if text.strip() else []
    best_pair = None
    best_score = float("inf")
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        w1 = _measure_mixed_width(draw, l1, si_font, en_font)
        w2 = _measure_mixed_width(draw, l2, si_font, en_font)
        score = max(w1, w2) + abs(w1 - w2) * 0.30
        if score < best_score:
            best_score = score
            best_pair = [l1, l2]
    return best_pair or [text.strip()]


def _draw_mixed_line(draw, x_start, y, text, si_font, en_font, fill, stroke_w=0, stroke_fill=(0, 0, 0, 255)):
    x_cur = x_start
    for run_text in re.findall(r"[\x00-\x7F]+|[^\x00-\x7F]+", text):
        is_ascii = all(ord(c) < 128 for c in run_text)
        fnt = en_font if is_ascii else si_font
        y_off = 4 if is_ascii else 0
        draw.text(
            (x_cur, y + y_off),
            run_text,
            font=fnt,
            fill=fill,
            stroke_width=stroke_w,
            stroke_fill=stroke_fill,
        )
        rbox = draw.textbbox((x_cur, y + y_off), run_text, font=fnt)
        x_cur = rbox[2]
    return x_cur - x_start


def _measure_mixed_width(draw, text, si_font, en_font):
    total = 0
    for run_text in re.findall(r"[\x00-\x7F]+|[^\x00-\x7F]+", text):
        is_ascii = all(ord(c) < 128 for c in run_text)
        fnt = en_font if is_ascii else si_font
        rbox = draw.textbbox((0, 0), run_text, font=fnt)
        total += rbox[2] - rbox[0]
    return total


def _render_clean_white_outline_line(text, si_font, en_font):
    """
    Reference-Matched Pure Bold WHITE Sinhala Typography with Thick Black Outline & Soft Drop Shadow:
    Matches the clean cinematic horror poster upper lines (e.g. 'මරණය' / 'කලින්ම කියන').
    """
    pad = 42
    tmp_d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = max(40, _measure_mixed_width(tmp_d, text, si_font, en_font))
    tb = tmp_d.textbbox((0, 0), text, font=si_font)
    th = max(54, tb[3] - tb[1] + 28)
    lw = tw + pad * 2 + 28
    lh = th + pad * 2 + 28

    # 1. Deep soft black drop shadow
    shadow_layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    _draw_mixed_line(sd, pad + 6, pad + 10, text, si_font, en_font, fill=(0, 0, 0, 235), stroke_w=16, stroke_fill=(0, 0, 0, 235))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=9))

    # 2. Crisp thick solid black outer stroke + pure clean white core (faux-heavy stroke_w=2)
    text_layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    td = ImageDraw.Draw(text_layer)
    _draw_mixed_line(td, pad, pad, text, si_font, en_font, fill=(0, 0, 0, 255), stroke_w=13, stroke_fill=(0, 0, 0, 255))
    _draw_mixed_line(td, pad, pad, text, si_font, en_font, fill=(255, 255, 255, 255), stroke_w=2, stroke_fill=(255, 255, 255, 255))

    return Image.alpha_composite(shadow_layer, text_layer)


def _render_glowing_yellow_line(text, si_font, en_font):
    """
    Reference-Matched Vibrant Glowing NEON YELLOW Bottom Impact Sinhala Typography:
    Matches the glowing yellow punchline word (e.g. 'පිළිමය!') with warm golden outer glow.
    """
    pad = 54
    tmp_d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = max(40, _measure_mixed_width(tmp_d, text, si_font, en_font))
    tb = tmp_d.textbbox((0, 0), text, font=si_font)
    th = max(60, tb[3] - tb[1] + 32)
    lw = tw + pad * 2 + 32
    lh = th + pad * 2 + 32

    # 1. Soft dark shadow underneath so yellow glows cleanly against any background
    shadow_layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    _draw_mixed_line(sd, pad + 5, pad + 9, text, si_font, en_font, fill=(0, 0, 0, 225), stroke_w=14, stroke_fill=(0, 0, 0, 225))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=10))

    # 2. Wide warm golden-yellow outer glow
    glow_wide = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_wide)
    _draw_mixed_line(gd, pad, pad, text, si_font, en_font, fill=(255, 200, 0, 185), stroke_w=16, stroke_fill=(255, 190, 0, 185))
    glow_wide = glow_wide.filter(ImageFilter.GaussianBlur(radius=18))

    # 3. Tight neon-yellow inner halo
    glow_tight = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    gtd = ImageDraw.Draw(glow_tight)
    _draw_mixed_line(gtd, pad, pad, text, si_font, en_font, fill=(255, 240, 40, 210), stroke_w=8, stroke_fill=(255, 235, 30, 210))
    glow_tight = glow_tight.filter(ImageFilter.GaussianBlur(radius=5))

    # 4. Subtle dark-olive edge + blazing pure neon-yellow face
    face_layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    fd = ImageDraw.Draw(face_layer)
    _draw_mixed_line(fd, pad, pad, text, si_font, en_font, fill=(45, 34, 0, 255), stroke_w=6, stroke_fill=(45, 34, 0, 255))
    _draw_mixed_line(fd, pad, pad, text, si_font, en_font, fill=(255, 242, 0, 255), stroke_w=3, stroke_fill=(255, 235, 0, 255))

    out = Image.alpha_composite(shadow_layer, glow_wide)
    out = Image.alpha_composite(out, glow_tight)
    out = Image.alpha_composite(out, face_layer)
    return out


def _render_scp_red_stamp(badge_text, en_path):
    """
    Render a distressed crimson-red rectangular 'SCP-XXX' rubber stamp tilted upward-right (+8 deg),
    matching the reference horror thumbnail aesthetic.
    """
    import random
    rng = random.Random(hash(badge_text) & 0xFFFFFFFF)
    font = _load_ttf(en_path, 52)
    tmp_d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tb = tmp_d.textbbox((0, 0), badge_text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 22, 14
    bw, bh = tw + pad_x * 2, th + pad_y * 2

    stamp = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    # Subtle dark translucent backing + bold distressed crimson border & text
    sd.rounded_rectangle([2, 2, bw - 3, bh - 3], radius=8, fill=(28, 4, 4, 145), outline=(218, 34, 34, 245), width=6)
    sd.text((pad_x - tb[0], pad_y - tb[1] - 2), badge_text, font=font, fill=(232, 38, 38, 250))

    # Add subtle rubber-stamp grunge speckles
    for _ in range(95):
        gx = rng.randint(4, bw - 5)
        gy = rng.randint(4, bh - 5)
        r = rng.randint(1, 3)
        sd.ellipse([gx - r, gy - r, gx + r, gy + r], fill=(12, 4, 4, rng.randint(70, 150)))

    # Soft dark drop shadow + crimson outer glow before rotating
    pad = 20
    canvas = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad + 3, pad + 6, pad + bw + 3, pad + bh + 6], radius=8, fill=(0, 0, 0, 200))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=7))
    canvas = Image.alpha_composite(canvas, sh)
    canvas.paste(stamp, (pad, pad), stamp)
    return canvas.rotate(8.0, resample=Image.BICUBIC, expand=True)


def make_thumb(video, thumb_path, title="භයානක අභිරහස් කතාව", orig_title=None, thumb_hook=None, story_context=""):
    """
    Generate a Reference-Matched 1280x720 Photorealistic Cinematic Dark Horror Sinhala Thumbnail:
    1. Primary (THUMB_ENGINE="auto" or "gemini"): Native Gemini Image API generates the complete
       photorealistic horror movie still (crimson-red & cyan-teal dual lighting) + optional red SCP stamp
       + clean stacked White/Yellow Sinhala typography in one shot.
    2. Fallback (or THUMB_ENGINE="pillow"): Cloudflare FLUX photorealistic horror artwork (or video frame)
       + upgraded Pillow compositor with auto-downloaded NotoSansSinhala-Bold font, optional tilted red SCP stamp,
       bold White+Black-Outline upper lines & Glowing Neon-Yellow impact line.
    """
    w, h = 1280, 720
    raw_bg = thumb_path + "_raw_bg.jpg"

    scp_badge = _extract_scp_badge_text(orig_title or "", title or "")

    raw_hook_str = (thumb_hook or title or "").strip()
    if "||" in raw_hook_str:
        top_part, accent_part = raw_hook_str.split("||", 1)
    else:
        clean_words = _strip_scp_words(_clean_thumb_caption(raw_hook_str.split("|")[0])).split()
        if len(clean_words) >= 3:
            top_part = " ".join(clean_words[:-1])
            accent_part = clean_words[-1].rstrip("!.") + "!"
        else:
            top_part, accent_part = raw_hook_str.split("|")[0], "භයානක අභිරහස!"

    top_si = _strip_scp_words(_clean_thumb_caption(re.sub(r"#\S+", "", top_part)))
    accent_si = _strip_scp_words(_clean_thumb_caption(re.sub(r"#\S+", "", accent_part)))
    if not top_si:
        top_si = "මරණය කලින්ම කියන"
    if not accent_si:
        accent_si = "භයානක අභිරහස!"
    if not accent_si.endswith("!"):
        accent_si += "!"

    # 1. Try Native Gemini Image Generation first for exact photorealistic reference quality!
    if THUMB_ENGINE in ("auto", "gemini") and GEMINI_API_KEYS:
        if generate_gemini_reference_thumbnail(
            orig_title or title,
            thumb_path,
            top_si=top_si,
            accent_si=accent_si,
            story_context=story_context,
            scp_badge=scp_badge,
        ):
            return

    # 2. Fallback: Cloudflare FLUX photorealistic horror art (or video frame) + clean Pillow compositor
    got_cf_bg = generate_cf_horror_bg(
        orig_title or title,
        raw_bg,
        story_context=story_context,
        thumb_hook=f"{top_si} {accent_si}",
    )

    if not got_cf_bg:
        dur = media_duration(video)
        t1 = min(max(dur * 0.35, 1.0), max(dur - 1.0, 0.5))
        run(
            [
                "ffmpeg", "-y", "-ss", f"{t1:.2f}", "-i", video,
                "-frames:v", "1", "-update", "1",
                "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},eq=contrast=1.22:saturation=1.12:brightness=-0.02",
                "-q:v", "2", raw_bg,
            ],
            timeout=120,
        )

    try:
        # 1. Full-bleed crisp photorealistic dark horror artwork across 1280x720
        art_im = Image.open(raw_bg).convert("RGB")
        scale = max(w / art_im.width, h / art_im.height)
        nw, nh = int(round(art_im.width * scale)), int(round(art_im.height * scale))
        art_im = art_im.resize((nw, nh), Image.LANCZOS)
        left = (nw - w) // 2
        top = (nh - h) // 2
        art_im = art_im.crop((left, top, left + w, top + h))
        art_im = ImageEnhance.Contrast(art_im).enhance(1.16)
        art_im = ImageEnhance.Color(art_im).enhance(1.10)
        art_im = ImageEnhance.Sharpness(art_im).enhance(1.25)
        canvas = art_im.convert("RGBA")

        # 2. Deep dark left-side atmospheric scrim + subtle cinematic crimson center-left glow
        scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        grad_end = int(w * 0.54)
        for x in range(grad_end):
            ratio = 1.0 - (x / float(grad_end))
            alpha = int(224 * (ratio ** 1.25))
            sd.line([(x, 0), (x, h)], fill=(4, 5, 8, alpha))
        canvas = Image.alpha_composite(canvas, scrim)

        red_glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rgd = ImageDraw.Draw(red_glow)
        rgd.ellipse([int(w * 0.30), int(h * 0.05), int(w * 0.66), int(h * 0.72)], fill=(195, 18, 18, 42))
        red_glow = red_glow.filter(ImageFilter.GaussianBlur(radius=65))
        canvas = Image.alpha_composite(canvas, red_glow)

        si_path = _ensure_sinhala_font()
        en_path = _ensure_english_bold_font(si_path)
        print(f"Pillow Thumbnail Fonts -> Sinhala: {si_path} | English: {en_path}")

        # 3. Fit top_si into 1-2 HUGE clean horizontal WHITE lines STRICTLY inside the left 44%
        tmp_d = ImageDraw.Draw(canvas)
        max_head_w = 510
        top_lines = [top_si]
        best_sz = 44
        best_si_f = _load_ttf(si_path, best_sz)
        best_en_f = _load_ttf(en_path, max(32, best_sz - 4))
        for sz in range(118, 36, -4):
            sf = _load_ttf(si_path, sz)
            ef = _load_ttf(en_path, max(32, sz - 4))
            pair = _split_balanced_two_lines(tmp_d, top_si, sf, ef) if len(top_si.split()) >= 2 else [top_si]
            if all(_measure_mixed_width(tmp_d, ln, sf, ef) <= max_head_w for ln in pair):
                top_lines, best_si_f, best_en_f, best_sz = pair, sf, ef, sz
                break

        # 4. Fit accent_si into 1 HUGE glowing NEON YELLOW impact line STRICTLY inside the left 44%
        #    (Never defaults to an oversized font if a 2-word accent is wide!)
        acc_start_sz = min(126, best_sz + 20)
        acc_sz = 44
        acc_si_f = _load_ttf(si_path, acc_sz)
        acc_en_f = _load_ttf(en_path, max(32, acc_sz - 4))
        for sz in range(acc_start_sz, 36, -4):
            sf = _load_ttf(si_path, sz)
            ef = _load_ttf(en_path, max(32, sz - 4))
            if _measure_mixed_width(tmp_d, accent_si, sf, ef) <= max_head_w:
                acc_si_f, acc_en_f, acc_sz = sf, ef, sz
                break

        stamp_img = _render_scp_red_stamp(scp_badge, en_path) if scp_badge else None
        line_imgs = [_render_clean_white_outline_line(ln, best_si_f, best_en_f) for ln in top_lines]
        accent_img = _render_glowing_yellow_line(accent_si, acc_si_f, acc_en_f)
        all_imgs = ([stamp_img] if stamp_img else []) + line_imgs + [accent_img]

        plate_w = max(im.width for im in all_imgs) + 16
        step_top = int(best_sz * 1.18)
        y_offsets = []
        cur_y = 0
        if stamp_img:
            y_offsets.append(cur_y)
            cur_y += max(54, stamp_img.height - 46)
        for im_ln in line_imgs:
            y_offsets.append(cur_y)
            cur_y += step_top
        y_offsets.append(cur_y + 4)
        plate_h = y_offsets[-1] + accent_img.height + 12

        plate = Image.new("RGBA", (plate_w, plate_h), (0, 0, 0, 0))
        for im_ln, oy in zip(all_imgs, y_offsets):
            lx = (plate_w - im_ln.width) // 2
            plate.alpha_composite(im_ln, (lx, oy))

        # Hard safety clamp: guarantee the entire caption block ALWAYS stays cleanly on the LEFT side (<= 580px wide)
        max_plate_w = int(w * 0.455)
        max_plate_h = int(h * 0.86)
        if plate.width > max_plate_w or plate.height > max_plate_h:
            shrink = min(max_plate_w / float(plate.width), max_plate_h / float(plate.height))
            new_pw = max(120, int(round(plate.width * shrink)))
            new_ph = max(120, int(round(plate.height * shrink)))
            plate = plate.resize((new_pw, new_ph), Image.LANCZOS)

        # Anchor strictly inside the left 47% zone (just like SCP-829 reference)
        head_x = max(18, (int(w * 0.47) - plate.width) // 2)
        head_y = max(24, (h - plate.height) // 2)
        canvas.alpha_composite(plate, (head_x, head_y))

        canvas.convert("RGB").save(thumb_path, "JPEG", quality=95)
    finally:
        if os.path.exists(raw_bg):
            os.remove(raw_bg)


# ==================================================================
# Publisher 1: Telegram (Telethon MTProto up to 2 GB)
# ==================================================================
def _resolve_telegram_target(chat_id_str):
    s = (chat_id_str or "").strip()
    if s.lstrip("-").isdigit():
        return int(s)
    return s


def upload_to_telegram(video_path, thumb_path, yt_title, yt_desc, vid):
    if not TELEGRAM_CHAT_ID:
        print("TELEGRAM_CHAT_ID not set — skipping Telegram upload.")
        return False

    caption = f"🎬 {yt_title}\n\n{yt_desc[:750]}\n\nSource ID: {vid}"

    if HAS_TELETHON and TELEGRAM_API_ID and TELEGRAM_API_HASH and (TELEGRAM_BOT_TOKEN or TELEGRAM_SESSION_STRING):
        print("Uploading video to Telegram via Telethon MTProto (supports up to 2 GB)...")
        target = _resolve_telegram_target(TELEGRAM_CHAT_ID)
        dur = int(media_duration(video_path))
        w, h = (720, 1280) if VIDEO_MODE == "vertical" else (1280, 720)

        async def _send():
            if TELEGRAM_SESSION_STRING:
                client = TelegramClient(
                    StringSession(TELEGRAM_SESSION_STRING), TELEGRAM_API_ID, TELEGRAM_API_HASH
                )
                await client.start()
            else:
                client = TelegramClient(
                    tempfile.mktemp(prefix="tg_bot_"), TELEGRAM_API_ID, TELEGRAM_API_HASH
                )
                await client.start(bot_token=TELEGRAM_BOT_TOKEN)
            try:
                from telethon.tl.types import DocumentAttributeVideo
                await client.send_file(
                    target,
                    file=video_path,
                    thumb=thumb_path if os.path.exists(thumb_path) else None,
                    caption=caption[:1024],
                    supports_streaming=True,
                    attributes=[
                        DocumentAttributeVideo(duration=dur, w=w, h=h, supports_streaming=True)
                    ],
                )
                if os.path.exists(thumb_path):
                    await client.send_file(
                        target,
                        file=thumb_path,
                        caption=f"🖼️ Thumbnail: {yt_title}",
                    )
            finally:
                await client.disconnect()

        asyncio.run(_send())
        print("Telegram MTProto upload complete!")
        return True

    if TELEGRAM_BOT_TOKEN:
        size_mb = os.path.getsize(video_path) / (1024 * 1024)
        if size_mb > 49.5:
            raise Exception(
                f"Video is {size_mb:.1f} MB (>50 MB Bot API limit). Set TELEGRAM_API_ID & TELEGRAM_API_HASH for 2 GB Telethon upload."
            )
        print(f"Uploading video ({size_mb:.1f} MB) via Telegram Bot API...")
        with open(video_path, "rb") as vf:
            r = requests.post(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo",
                data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024], "supports_streaming": "true"},
                files={"video": vf},
                timeout=600,
            )
        r.raise_for_status()
        print("Telegram Bot API upload complete!")
        return True

    print("Telegram credentials incomplete — skipping Telegram upload.")
    return False


def _make_tiktok_overlay(path, top_si, accent_si, scp_badge="", w=720, h=1280):
    """
    Create a clean 720x1280 transparent PNG overlay for the TikTok 9:16 vertical video:
    - Places the tilted red SCP-XXX stamp (if any) + bold White/Yellow Sinhala hook cleanly
      in the upper dark band above the centered 16:9 video (safe from TikTok's top/right/bottom UI).
    """
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    si_path = _ensure_sinhala_font()
    en_path = _ensure_english_bold_font(si_path)
    tmp_d = ImageDraw.Draw(canvas)
    max_w = int(w * 0.84)

    top_lines = [top_si] if top_si else []
    best_sz = 40
    best_si_f = _load_ttf(si_path, best_sz)
    best_en_f = _load_ttf(en_path, max(28, best_sz - 4))
    if top_si:
        for sz in range(66, 30, -2):
            sf = _load_ttf(si_path, sz)
            ef = _load_ttf(en_path, max(26, sz - 4))
            pair = _split_balanced_two_lines(tmp_d, top_si, sf, ef) if len(top_si.split()) >= 2 else [top_si]
            if all(_measure_mixed_width(tmp_d, ln, sf, ef) <= max_w for ln in pair):
                top_lines, best_si_f, best_en_f, best_sz = pair, sf, ef, sz
                break

    acc_sz = 42
    acc_si_f = _load_ttf(si_path, acc_sz)
    acc_en_f = _load_ttf(en_path, max(28, acc_sz - 4))
    if accent_si:
        for sz in range(min(78, best_sz + 14), 30, -2):
            sf = _load_ttf(si_path, sz)
            ef = _load_ttf(en_path, max(26, sz - 4))
            if _measure_mixed_width(tmp_d, accent_si, sf, ef) <= max_w:
                acc_si_f, acc_en_f, acc_sz = sf, ef, sz
                break

    stamp_img = _render_scp_red_stamp(scp_badge, en_path) if scp_badge else None
    if stamp_img and stamp_img.width > 240:
        r = 240.0 / float(stamp_img.width)
        stamp_img = stamp_img.resize((240, max(40, int(round(stamp_img.height * r)))), Image.LANCZOS)

    line_imgs = [_render_clean_white_outline_line(ln, best_si_f, best_en_f) for ln in top_lines]
    accent_img = _render_glowing_yellow_line(accent_si, acc_si_f, acc_en_f) if accent_si else None
    all_imgs = ([stamp_img] if stamp_img else []) + line_imgs + ([accent_img] if accent_img else [])

    if all_imgs:
        plate_w = max(im.width for im in all_imgs) + 12
        step_top = int(best_sz * 1.16)
        y_offsets = []
        cur_y = 0
        if stamp_img:
            y_offsets.append(cur_y)
            cur_y += max(44, stamp_img.height - 34)
        for _ in line_imgs:
            y_offsets.append(cur_y)
            cur_y += step_top
        if accent_img:
            y_offsets.append(cur_y + 2)
            plate_h = y_offsets[-1] + accent_img.height + 8
        else:
            plate_h = cur_y + 60

        plate = Image.new("RGBA", (plate_w, plate_h), (0, 0, 0, 0))
        for im_ln, oy in zip(all_imgs, y_offsets):
            lx = (plate_w - im_ln.width) // 2
            plate.alpha_composite(im_ln, (lx, oy))

        # Fit cleanly inside the upper dark band (y = 110 .. 410, above the centered 16:9 video at y=437..842)
        max_pw, max_ph = int(w * 0.90), 295
        if plate.width > max_pw or plate.height > max_ph:
            shrink = min(max_pw / float(plate.width), max_ph / float(plate.height))
            plate = plate.resize(
                (max(100, int(round(plate.width * shrink))), max(80, int(round(plate.height * shrink)))),
                Image.LANCZOS,
            )
        px = (w - plate.width) // 2
        py = 115 + max(0, (295 - plate.height) // 2)
        canvas.alpha_composite(plate, (px, py))

    canvas.save(path)


def make_tiktok_video(src_mp4, out_tiktok_mp4, wd, orig_title="", yt_title="", thumb_hook=""):
    """
    Convert the finished 16:9 YouTube video into a ready-to-upload 9:16 TikTok vertical video (720x1280)
    with dark blurred background, crisp centered main video, bold Sinhala top hook banner, and synced audio.
    """
    print("Rendering 9:16 TikTok vertical video (720x1280)...")
    w, h = 720, 1280
    scp_badge = _extract_scp_badge_text(orig_title or "", yt_title or "")
    raw_hook_str = (thumb_hook or yt_title or "").strip()
    if "||" in raw_hook_str:
        top_part, accent_part = raw_hook_str.split("||", 1)
    else:
        words = _strip_scp_words(_clean_thumb_caption(raw_hook_str.split("|")[0])).split()
        top_part = " ".join(words[:-1]) if len(words) >= 3 else raw_hook_str.split("|")[0]
        accent_part = (words[-1].rstrip("!.") + "!") if len(words) >= 3 else "භයානක අභිරහස!"

    top_si = _strip_scp_words(_clean_thumb_caption(re.sub(r"#\S+", "", top_part)))
    accent_si = _strip_scp_words(_clean_thumb_caption(re.sub(r"#\S+", "", accent_part)))
    if accent_si and not accent_si.endswith("!"):
        accent_si += "!"

    ov_path = os.path.join(wd, "tiktok_overlay.png")
    _make_tiktok_overlay(ov_path, top_si, accent_si, scp_badge=scp_badge, w=w, h=h)

    # Fast downscale-blur-upscale background (10x faster on 2-core GitHub Actions CPU, identical smooth blur)
    bw, bh = 180, 320
    fc = (
        f"[0:v]fps=24,split=2[vbg][vfg];"
        f"[vbg]scale={bw}:{bh}:force_original_aspect_ratio=increase:flags=fast_bilinear,crop={bw}:{bh},"
        f"boxblur=6:2,eq=brightness=-0.22:contrast=1.12,"
        f"scale={w}:{h}:flags=bilinear[bg];"
        f"[vfg]scale={w}:-2:force_original_aspect_ratio=decrease:flags=bilinear[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[vmid];"
        f"[vmid][1:v]overlay=0:0:shortest=1,format=yuv420p[vout]"
    )
    fc_f = os.path.join(wd, "tiktok_vertical.filter")
    with open(fc_f, "w", encoding="utf-8") as f:
        f.write(fc)

    cmd = ["ffmpeg", "-y", "-i", src_mp4, "-i", ov_path, "-filter_complex_script", fc_f, "-map", "[vout]", "-map", "0:a:0"]
    if TIKTOK_MAX_DURATION > 0:
        cmd += ["-t", str(TIKTOK_MAX_DURATION)]
    cmd += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "25", "-threads", "0",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart",
        out_tiktok_mp4,
    ]
    run(cmd, timeout=1800)
    if not os.path.exists(out_tiktok_mp4) or os.path.getsize(out_tiktok_mp4) < 20000:
        raise Exception("TikTok vertical video was not created correctly.")
    print(f"TikTok 9:16 video ready ({media_duration(out_tiktok_mp4):.1f}s, 720x1280)!")
    return out_tiktok_mp4


def upload_tiktok_to_telegram(tiktok_path, thumb_path, yt_title, vid):
    if not TELEGRAM_CHAT_ID or not os.path.exists(tiktok_path):
        return False

    tt_caption = (
        f"📱 TikTok 9:16 Video Ready!\n\n"
        f"{yt_title}\n\n"
        f"#DarkFilesLK #SinhalaHorror #SinhalaMystery #TikTokLK #SriLanka #HorrorStory\n"
        f"Source ID: {vid}"
    )

    if HAS_TELETHON and TELEGRAM_API_ID and TELEGRAM_API_HASH and (TELEGRAM_BOT_TOKEN or TELEGRAM_SESSION_STRING):
        print("Uploading 9:16 TikTok video to Telegram via Telethon MTProto...")
        target = _resolve_telegram_target(TELEGRAM_CHAT_ID)
        dur = int(media_duration(tiktok_path))

        async def _send_tt():
            if TELEGRAM_SESSION_STRING:
                client = TelegramClient(
                    StringSession(TELEGRAM_SESSION_STRING), TELEGRAM_API_ID, TELEGRAM_API_HASH
                )
                await client.start()
            else:
                client = TelegramClient(
                    tempfile.mktemp(prefix="tg_tt_"), TELEGRAM_API_ID, TELEGRAM_API_HASH
                )
                await client.start(bot_token=TELEGRAM_BOT_TOKEN)
            try:
                from telethon.tl.types import DocumentAttributeVideo
                await client.send_file(
                    target,
                    file=tiktok_path,
                    thumb=thumb_path if (thumb_path and os.path.exists(thumb_path)) else None,
                    caption=tt_caption[:1024],
                    supports_streaming=True,
                    attributes=[
                        DocumentAttributeVideo(duration=dur, w=720, h=1280, supports_streaming=True)
                    ],
                )
            finally:
                await client.disconnect()

        asyncio.run(_send_tt())
        print("TikTok 9:16 video sent to Telegram!")
        return True

    if TELEGRAM_BOT_TOKEN:
        size_mb = os.path.getsize(tiktok_path) / (1024 * 1024)
        if size_mb <= 49.5:
            with open(tiktok_path, "rb") as vf:
                r = requests.post(
                    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo",
                    data={"chat_id": TELEGRAM_CHAT_ID, "caption": tt_caption[:1024], "supports_streaming": "true"},
                    files={"video": vf},
                    timeout=600,
                )
            r.raise_for_status()
            print("TikTok 9:16 video sent via Telegram Bot API!")
            return True
    return False


# ==================================================================
# Publisher 2: YouTube Data API v3 (Direct Long Video Upload)
# ==================================================================
def upload_to_youtube_v3(video_path, thumb_path, yt_title, yt_desc, yt_tags):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("YouTube Data API v3 credentials not set — skipping YouTube upload.")
        return None
    if not HAS_YOUTUBE_API:
        raise Exception("google-api-python-client / google-auth not installed.")

    print("Uploading long video directly via YouTube Data API v3...")
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    creds.refresh(GoogleAuthRequest())
    youtube = google_build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": yt_title[:100],
            "description": yt_desc[:5000],
            "tags": yt_tags,
            "categoryId": YOUTUBE_CATEGORY_ID,
            "defaultLanguage": "si",
        },
        "status": {
            "privacyStatus": YOUTUBE_PRIVACY,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = req.next_chunk()
        if status:
            print(f" - YouTube upload progress: {int(status.progress() * 100)}%")

    uploaded_id = response.get("id")
    print(f"YouTube upload complete! Watch URL: https://www.youtube.com/watch?v={uploaded_id}")
    if uploaded_id and os.path.exists(thumb_path):
        try:
            youtube.thumbnails().set(
                videoId=uploaded_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg"),
            ).execute()
            print("Custom YouTube thumbnail set!")
        except Exception as te:
            print(f"Thumbnail set note: {str(te)[:120]}")
    return uploaded_id


# ==================================================================
# Publisher 3: PublishQ API (Auto-Schedule YouTube at 6:00 PM SLT)
# ==================================================================
def _compute_next_publishq_schedule_utc():
    """
    Compute the next scheduled publish time in ISO-8601 UTC for PUBLISHQ_SCHEDULE_TIME
    (default 18:00 = 6:00 PM Sri Lanka Time, UTC+05:30).
    If current Sri Lanka time is within 15 min of or past 6:00 PM, schedules for tomorrow 6:00 PM.
    """
    tz_local = timezone(timedelta(hours=PUBLISHQ_TZ_OFFSET))
    now_local = datetime.now(tz_local)
    try:
        hh, mm = [int(x) for x in PUBLISHQ_SCHEDULE_TIME.split(":", 1)]
    except Exception:
        hh, mm = 18, 30
    target_local = now_local.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target_local <= now_local + timedelta(minutes=15):
        target_local += timedelta(days=1)
    target_utc = target_local.astimezone(timezone.utc)
    return target_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), target_local.strftime("%Y-%m-%d %I:%M %p SLT")


def _publishq_upload_media(file_path, mime_type, headers):
    """
    Upload video (up to 4 GB via signed storage URL, or <=95 MB direct multipart)
    or thumbnail JPEG/PNG to PublishQ and return its media ID.
    """
    file_size = os.path.getsize(file_path)
    filename = os.path.basename(file_path)

    if file_size <= 95 * 1024 * 1024:
        with open(file_path, "rb") as f:
            r = requests.post(
                "https://publishq.com/api/v1/media",
                headers=headers,
                files={"file": (filename, f, mime_type)},
                timeout=300,
            )
        if r.status_code not in (200, 201):
            raise Exception(f"PublishQ direct media upload failed (HTTP {r.status_code}): {r.text[:200]}")
        data = r.json()
        mid = data.get("id") or (data.get("media") or {}).get("id") or (data.get("data") or {}).get("id")
        if not mid:
            raise Exception(f"PublishQ media upload returned no id: {str(data)[:200]}")
        return mid

    # Large video (> 95 MB, up to 4 GB): signed storage upload
    r = requests.post(
        "https://publishq.com/api/v1/media/uploads",
        headers={**headers, "Content-Type": "application/json"},
        json={"filename": filename, "contentType": mime_type, "fileSize": file_size},
        timeout=60,
    )
    if r.status_code not in (200, 201):
        raise Exception(f"PublishQ signed upload init failed (HTTP {r.status_code}): {r.text[:200]}")
    data = r.json()
    mid = data.get("id") or (data.get("media") or {}).get("id") or (data.get("data") or {}).get("id")
    upload_url = data.get("uploadUrl") or (data.get("data") or {}).get("uploadUrl")
    if not mid or not upload_url:
        raise Exception(f"PublishQ signed upload missing id/uploadUrl: {str(data)[:200]}")

    with open(file_path, "rb") as f:
        put_r = requests.put(
            upload_url,
            headers={"Content-Type": mime_type},
            data=f,
            timeout=900,
        )
    if put_r.status_code not in (200, 201, 204):
        raise Exception(f"PublishQ storage PUT failed (HTTP {put_r.status_code}): {put_r.text[:200]}")
    return mid


def _trim_youtube_tags_for_publishq(tags, max_total_chars=480):
    clean = []
    seen = set()
    used = 0
    for raw in tags or []:
        t = re.sub(r"[<>]", "", str(raw or "")).strip()[:30]
        if not t or t.lower() in seen:
            continue
        cost = len(t) + (2 if " " in t else 0) + (1 if clean else 0)
        if used + cost > max_total_chars:
            break
        clean.append(t)
        seen.add(t.lower())
        used += cost
    return clean


def upload_to_publishq(video_path, thumb_path, yt_title, yt_desc, yt_tags):
    if not PUBLISHQ_API_KEY:
        print("PUBLISHQ_API_KEY not set — skipping PublishQ YouTube scheduling.")
        return None

    headers = {"Authorization": f"Bearer {PUBLISHQ_API_KEY}"}
    account_id = PUBLISHQ_ACCOUNT_ID

    if not account_id:
        r = requests.get(
            "https://publishq.com/api/v1/accounts",
            headers=headers,
            params={"platform": "YOUTUBE"},
            timeout=30,
        )
        if r.status_code != 200:
            raise Exception(f"PublishQ list accounts failed (HTTP {r.status_code}): {r.text[:200]}")
        accounts = r.json().get("accounts") or r.json().get("data") or []
        if not accounts:
            raise Exception("No connected YouTube channel found in PublishQ! Connect your YouTube channel at publishq.com first.")
        account_id = accounts[0].get("id")
        ch_name = accounts[0].get("platformName") or accounts[0].get("platformUsername") or account_id
        print(f"PublishQ YouTube channel detected: {ch_name}")

    print("Uploading video to PublishQ...")
    video_media_id = _publishq_upload_media(video_path, "video/mp4", headers)
    print(f"PublishQ video uploaded (mediaId={video_media_id}).")

    thumb_media_id = None
    if thumb_path and os.path.exists(thumb_path):
        try:
            print("Uploading custom thumbnail to PublishQ...")
            thumb_media_id = _publishq_upload_media(thumb_path, "image/jpeg", headers)
            print(f"PublishQ thumbnail uploaded (thumbnailMediaId={thumb_media_id}).")
        except Exception as te:
            print(f"PublishQ thumbnail upload note: {str(te)[:140]}")

    scheduled_utc, scheduled_local_str = _compute_next_publishq_schedule_utc()
    safe_title = _sanitize_youtube_text(yt_title, 99)
    safe_desc = _sanitize_youtube_text(yt_desc, 4950)
    safe_tags = _trim_youtube_tags_for_publishq(yt_tags)

    yt_settings = {
        "description": safe_desc,
        "privacyStatus": YOUTUBE_PRIVACY or "public",
        "categoryId": YOUTUBE_CATEGORY_ID or "24",
        "tags": safe_tags,
        "madeForKids": False,
        "containsSyntheticMedia": False,
    }
    if thumb_media_id:
        yt_settings["thumbnailMediaId"] = thumb_media_id

    payload = {
        "content": safe_title,
        "mediaIds": [video_media_id],
        "scheduledAt": scheduled_utc,
        "accounts": [
            {
                "accountId": account_id,
                "platformSpecificSettings": yt_settings,
            }
        ],
    }

    print(f"Scheduling YouTube video via PublishQ for {scheduled_local_str} ({scheduled_utc})...")
    pr = requests.post(
        "https://publishq.com/api/v1/posts",
        headers={**headers, "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    if pr.status_code not in (200, 201):
        raise Exception(f"PublishQ create scheduled post failed (HTTP {pr.status_code}): {pr.text[:300]}")

    resp_json = pr.json()
    post_id = resp_json.get("id") or (resp_json.get("post") or {}).get("id") or (resp_json.get("data") or {}).get("id")
    print(f"PublishQ YouTube video SCHEDULED! Time: {scheduled_local_str} | Post ID: {post_id}")
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        _tg_send_text(
            f"📅 YouTube වීඩියෝව PublishQ හරහා Schedule කළා!\n"
            f"🎬 {safe_title}\n"
            f"⏰ Publish වෙලාව: {scheduled_local_str}"
        )
    return post_id or "scheduled"


# ==================================================================
# Pipeline Runner & Self-Test
# ==================================================================
def process(vid, skip_upload=False, enable_review=True):
    with tempfile.TemporaryDirectory() as wd:
        prepare_cookies_file(wd)
        src = os.path.join(wd, "in.mp4")
        orig_title = download_video(vid, src)
        out = os.path.join(wd, "out.mp4")
        thumb = os.path.join(wd, "thumb.jpg")
        story_context = final_edit(
            vid, src, out, wd, title=orig_title, enable_review=enable_review
        ) or ""
        yt_title, yt_desc, yt_tags, thumb_hook = generate_youtube_metadata(
            orig_title, story_context=story_context
        )
        make_thumb(
            out,
            thumb,
            title=yt_title,
            orig_title=orig_title,
            thumb_hook=thumb_hook,
            story_context=story_context,
        )

        # Build companion 9:16 TikTok vertical video from the finished YouTube video
        tiktok_out = None
        if ENABLE_TIKTOK_VERSION:
            try:
                tiktok_path = os.path.join(wd, "tiktok_out.mp4")
                tiktok_out = make_tiktok_video(
                    out,
                    tiktok_path,
                    wd,
                    orig_title=orig_title,
                    yt_title=yt_title,
                    thumb_hook=thumb_hook,
                )
            except Exception as tte:
                print(f"TikTok 9:16 render warning (YouTube pipeline unaffected): {str(tte)[:160]}")
                tiktok_out = None

        if skip_upload:
            local_out = f"output_{vid}.mp4"
            shutil.copy2(out, local_out)
            if tiktok_out and os.path.exists(tiktok_out):
                shutil.copy2(tiktok_out, f"tiktok_{vid}.mp4")
            print(f"Upload skipped (--no-upload). Saved locally to {local_out}")
            return

        sent_tg = False
        sent_yt = None
        sent_pq = None

        # 1. Send finished YouTube video + Thumbnail + TikTok 9:16 video to Telegram
        if TELEGRAM_CHAT_ID:
            sent_tg = upload_to_telegram(out, thumb, yt_title, yt_desc, vid)
            if tiktok_out and os.path.exists(tiktok_out):
                try:
                    upload_tiktok_to_telegram(tiktok_out, thumb, yt_title, vid)
                except Exception as tge:
                    print(f"TikTok Telegram upload warning: {str(tge)[:160]}")

        # 2. Ask explicit /ok permission on Telegram before uploading/scheduling to YouTube
        has_yt_dest = bool(PUBLISHQ_API_KEY or (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN))
        if has_yt_dest:
            sched_preview = ""
            if PUBLISHQ_API_KEY:
                _, sched_preview = _compute_next_publishq_schedule_utc()
            yt_allowed = confirm_youtube_upload_via_telegram(vid, yt_title, scheduled_str=sched_preview) if enable_review else True
            if yt_allowed:
                if PUBLISHQ_API_KEY:
                    sent_pq = upload_to_publishq(out, thumb, yt_title, yt_desc, yt_tags)
                if YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN:
                    sent_yt = upload_to_youtube_v3(out, thumb, yt_title, yt_desc, yt_tags)
            else:
                print("Skipped YouTube upload/scheduling per Telegram permission step.")

        if not sent_tg and not sent_yt and not sent_pq and not has_yt_dest:
            raise Exception(
                "No upload destination configured! Set PUBLISHQ_API_KEY, Telegram secrets, and/or YouTube Data API v3 secrets."
            )


def run_self_test(output_video_path="test_output.mp4"):
    print("Running end-to-end offline self-test...")
    with tempfile.TemporaryDirectory() as wd:
        src = os.path.join(wd, "sample_in.mp4")
        run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=10:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src,
            ],
            timeout=120,
        )
        final_edit(
            "SELFTEST001",
            src,
            output_video_path,
            wd,
            title="Horror Mystery Gemini TTS Test",
            enable_review=False,
        )
        dur = media_duration(output_video_path)
        size_kb = os.path.getsize(output_video_path) / 1024.0
        print(f"Self-test passed! Output: {output_video_path} ({dur:.2f}s, {size_kb:.1f} KB)")


def _should_skip_for_interval():
    """
    Enforce an exact N-day posting interval (e.g., every 3 days) using LAST_POST_FILE.
    Uses a 2-hour jitter buffer (70h for 3 days) so GitHub Actions cron delays never push a post to day 4.
    Manual runs with FORCE_RUN=true or CUSTOM_VIDEO_URL always run immediately.
    """
    if FORCE_RUN or CUSTOM_VIDEO_URL or POST_INTERVAL_DAYS <= 0:
        return False
    if not os.path.exists(LAST_POST_FILE):
        return False
    try:
        raw = open(LAST_POST_FILE, encoding="utf-8").read().strip()
        if not raw:
            return False
        last_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        now_utc = datetime.now(timezone.utc)
        elapsed_hours = (now_utc - last_dt).total_seconds() / 3600.0
        required_hours = max(1.0, POST_INTERVAL_DAYS * 24.0 - 2.0)
        if elapsed_hours < required_hours:
            next_dt = last_dt + timedelta(days=POST_INTERVAL_DAYS)
            tz_local = timezone(timedelta(hours=PUBLISHQ_TZ_OFFSET))
            next_str = next_dt.astimezone(tz_local).strftime("%Y-%m-%d %I:%M %p SLT")
            print(
                f"3-Day Schedule Guard: Last video was processed {elapsed_hours:.1f}h ago "
                f"(need {POST_INTERVAL_DAYS} days). Next automatic run around {next_str}. Skipping today."
            )
            return True
    except Exception as e:
        print(f"Schedule state read note ({e}), proceeding with run.")
    return False


def _record_last_post_timestamp():
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(LAST_POST_FILE, "w", encoding="utf-8") as f:
        f.write(now_iso + "\n")
    print(f"Updated {LAST_POST_FILE} -> {now_iso}")


def main():
    if "--test" in sys.argv:
        run_self_test()
        return
    skip_upload = "--no-upload" in sys.argv
    enable_review = "--no-review" not in sys.argv
    if not skip_upload and _should_skip_for_interval():
        return
    prepare_cookies_file()
    if not os.path.exists("done.txt"):
        open("done.txt", "w", encoding="utf-8").close()
    with open("done.txt", encoding="utf-8") as f:
        done = set(line.strip() for line in f if line.strip())

    channel_videos = get_popular_long_videos_from_channel()
    todo = [v for v in channel_videos if v not in done]
    if not todo:
        print(f"විනාඩි {MAX_VIDEO_DURATION // 60}ට අඩු නව ජනප්‍රිය වීඩියෝ කිසිවක් හමු නොවීය.")
        return

    print(f"විනාඩි {MAX_VIDEO_DURATION // 60}ට අඩු නව ජනප්‍රිය වීඩියෝ {len(todo)} ක් සැකසීමට ඇත.")
    success_count = 0
    for vid in todo[:MAX_TRIES]:
        if success_count >= PER_RUN:
            break
        try:
            process(vid, skip_upload=skip_upload, enable_review=enable_review)
            with open("done.txt", "a", encoding="utf-8") as f:
                f.write(vid + "\n")
            if not skip_upload:
                _record_last_post_timestamp()
            print(f"{vid} සාර්ථකව අවසන් කරන ලදී!")
            success_count += 1
        except Exception as e:
            print(f"{vid} failed: {e}")

    if success_count == 0:
        raise SystemExit("No video was processed successfully in this run.")


if __name__ == "__main__":
    main()
