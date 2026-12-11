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
import xml.etree.ElementTree as ET
import requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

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

MIN_VIDEO_DURATION = int(os.getenv("MIN_VIDEO_DURATION", "120"))     # Skip Shorts (< 2 min)
MAX_VIDEO_DURATION = int(os.getenv("MAX_VIDEO_DURATION", "1800"))    # Strictly under 30 min (< 1800s)
CHANNEL_SCAN_LIMIT = int(os.getenv("CHANNEL_SCAN_LIMIT", "200"))

# Time-Frame Splitting & Natural Speed-Sync Settings (<= 15 frames, 0.80x - 2.00x)
MAX_TIME_FRAMES = max(1, min(15, int(os.getenv("MAX_TIME_FRAMES", "15"))))
TARGET_FRAME_SEC = float(os.getenv("TARGET_FRAME_SEC", "85.0"))      # ~60-90s per frame, capped at <= 15 frames
MIN_VIDEO_SPEED = float(os.getenv("MIN_VIDEO_SPEED", "0.80"))        # Natural slowdown floor
MAX_VIDEO_SPEED = float(os.getenv("MAX_VIDEO_SPEED", "2.00"))        # Natural speedup ceiling

# High-Retention Cold-Open Hook & Full-Story Continuity Audit Settings
ENABLE_COLD_OPEN_HOOK = os.getenv("ENABLE_COLD_OPEN_HOOK", "true").lower() == "true"
ENABLE_HOOK_OVERLAY = os.getenv("ENABLE_HOOK_OVERLAY", "true").lower() == "true"
ADD_HOOK_SFX = os.getenv("ADD_HOOK_SFX", "true").lower() == "true"
HOOK_TARGET_WORDS = int(os.getenv("HOOK_TARGET_WORDS", "38"))        # ~14-18s punchy cold-open narration
ENABLE_FULL_STORY_AUDIT = os.getenv("ENABLE_FULL_STORY_AUDIT", "true").lower() == "true"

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
        "gemini-3.6-flash,gemini-3.8-flash,gemini-3.5-flash-lite",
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
GEMINI_HOOK_TTS_STYLE = os.getenv(
    "GEMINI_HOOK_TTS_STYLE",
    "Intense, gripping, dramatic, hushed-to-urgent Sinhala male thriller narrator delivering a chilling movie-trailer opening hook with sharp clarity and zero dead air",
).strip()
TTS_ENGINE = os.getenv("TTS_ENGINE", "gemini").strip().lower()      # "gemini" (primary + edge fallback) or "edge"

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "").strip()
RAPIDAPI_HOST = os.getenv("RAPIDAPI_HOST", "youtube-v2.p.rapidapi.com").strip()

# Telegram Settings (Supports up to 2 GB video uploads via Telethon MTProto)
TELEGRAM_API_ID = int(os.getenv("TELEGRAM_API_ID", "0") or "0")
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_SESSION_STRING = os.getenv("TELEGRAM_SESSION_STRING", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# PublishQ Settings (1-Key YouTube Auto-Upload — Free Plan: 15 uploads/month, up to 4 GB)
_RAW_PQ_KEY = os.getenv("PUBLISHQ_API_KEY", "").strip()
PUBLISHQ_API_KEY = (
    "pq_live_" + _RAW_PQ_KEY[8:] if _RAW_PQ_KEY.lower().startswith("pq_live_") else _RAW_PQ_KEY
)
PUBLISHQ_ACCOUNT_ID = os.getenv("PUBLISHQ_ACCOUNT_ID", "").strip()  # Optional: auto-detects connected YouTube channel

# YouTube Data API v3 Settings (Optional Direct Long Video Upload)
YT_CLIENT_ID = os.getenv("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.getenv("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.getenv("YT_REFRESH_TOKEN", "").strip()
YOUTUBE_CATEGORY_ID = os.getenv("YOUTUBE_CATEGORY_ID", "24").strip()
YOUTUBE_PRIVACY = os.getenv("YOUTUBE_PRIVACY", "public").strip()

# Cloudflare Workers AI Thumbnail Settings (100% Free Daily Neurons)
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
CF_IMAGE_MODEL = os.getenv("CF_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell").strip()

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
WORDS_PER_SECOND = float(os.getenv("WORDS_PER_SECOND", "2.25"))

INTRO_TEXT = os.getenv(
    "INTRO_TEXT",
    "අද අපි කතා කරන්න යන්නේ, හිතාගන්නවත් බැරි, හරිම අභිරහස් සහ භයානක සිදුවීමක් ගැන. කතාව අවසානය වෙනකම්ම අහගෙන ඉන්න.",
)
OUTRO_TEXT = os.getenv(
    "OUTRO_TEXT",
    "ඉතින් මේ අභිරහස් කතාව ගැන ඔයාලට මොකද හිතෙන්නේ? තවත් මේ වගේ භයානක කතා අහන්න අපිව සබ්ස්ක්‍රයිබ් කරලා එකතු වෙන්න.",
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
            cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout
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
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"anullsrc=r=44100:cl=stereo:d={sec:.2f}",
            "-c:a", "libmp3lame", "-b:a", "128k",
            path,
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
                url, headers=headers, params={"channel_id": cid, "sort_by": "popular"}, timeout=30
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
            return r.json().get("title", "SCP Mystery Story")
    except Exception:
        pass
    return "SCP Mystery Story"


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
                f"https://{RAPIDAPI_HOST}{ep}", headers=headers, params={"video_id": vid}, timeout=20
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
                    "-i", video_path, "-vn", "-map", "0:a:0",
                    "-ac", "1", "-ar", "16000", "-b:a", "48k",
                    part_mp3,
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
def gemini_generate(system_prompt, user_prompt, max_tokens=4096):
    global _GEMINI_KEY_IDX
    if not GEMINI_API_KEYS:
        raise Exception("GEMINI_API_KEY is not set.")
    last_err = None
    num_keys = len(GEMINI_API_KEYS)
    for model in GEMINI_MODELS:
        for attempt in range(num_keys):
            key = GEMINI_API_KEYS[(_GEMINI_KEY_IDX + attempt) % num_keys]
            endpoint = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent"
            )
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"maxOutputTokens": max_tokens},
            }
            try:
                r = requests.post(endpoint, headers=headers, json=payload, timeout=75)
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
                    text = "".join(p.get("text", "") for p in parts).strip()
                    if text:
                        _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                        print(f"  [AI Engine: Gemini {model}]")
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
                print(f"  [AI Fallback: Groq {model_name} — check GEMINI_API_KEY for best Sinhala!]")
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
    "0": "බිංදුව",
    "1": "එක",
    "2": "දෙක",
    "3": "තුන",
    "4": "හතර",
    "5": "පහ",
    "6": "හය",
    "7": "හත",
    "8": "අට",
    "9": "නවය",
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
    t = re.sub(r"\s*[—–\-]+\s*", ", ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ==================================================================
# Smart Sentence-Boundary Splitting + Global Story Bible + Full-Story Continuity Audit
# ==================================================================
def group_segments_into_chapters(segments, total_video_sec, max_frames=None, target_frame_sec=None):
    """
    Split the FULL video [0, total_video_sec] into N <= 15 contiguous, non-overlapping time frames.
    Snaps each split boundary to the nearest natural sentence ending ('.', '?', '!') or speech pause
    within +/- 12s so English sentences are NEVER chopped in half across frames.
    """
    total_dur = max(float(total_video_sec), 1.0)
    max_f = max(1, min(15, int(max_frames if max_frames is not None else MAX_TIME_FRAMES)))
    t_sec = max(30.0, float(target_frame_sec if target_frame_sec is not None else TARGET_FRAME_SEC))

    num_frames = max(1, min(max_f, int(math.ceil(total_dur / t_sec))))
    span = total_dur / num_frames

    clean_segs = sorted(
        [s for s in (segments or []) if (s.get("text") or "").strip()],
        key=lambda x: float(x.get("start", 0.0)),
    )

    # Compute smart cut points snapped to sentence boundaries
    boundaries = [0.0]
    for i in range(1, num_frames):
        ideal_t = i * span
        min_t = max(boundaries[-1] + 15.0, ideal_t - 12.0)
        max_t = min(total_dur - 15.0, ideal_t + 12.0)
        best_t = ideal_t
        if clean_segs and min_t < max_t:
            best_score = float("inf")
            for idx_s, seg in enumerate(clean_segs):
                seg_end = float(seg.get("end", seg.get("start", 0.0)))
                if not (min_t <= seg_end <= max_t):
                    continue
                txt = seg["text"].strip()
                dist = abs(seg_end - ideal_t)
                ends_sentence = bool(re.search(r"[.!?\"']$", txt))
                next_gap = 0.0
                if idx_s + 1 < len(clean_segs):
                    next_gap = max(0.0, float(clean_segs[idx_s + 1]["start"]) - seg_end)
                # Strongly prefer clean sentence endings and natural speech pauses
                score = dist - (8.0 if ends_sentence else 0.0) - min(next_gap * 3.0, 5.0)
                if score < best_score:
                    best_score = score
                    best_t = seg_end
        boundaries.append(best_t)
    boundaries.append(total_dur)

    chapters = []
    for i in range(num_frames):
        start_t = boundaries[i]
        end_t = boundaries[i + 1]
        chapters.append(
            {
                "index": i,
                "start": start_t,
                "end": end_t,
                "duration": max(end_t - start_t, 1.0),
                "texts": [],
            }
        )

    for seg in clean_segs:
        s_mid = (float(seg.get("start", 0.0)) + float(seg.get("end", seg.get("start", 0.0)))) / 2.0
        placed = False
        for ch in chapters:
            if ch["start"] <= s_mid < ch["end"]:
                ch["texts"].append(seg["text"].strip())
                placed = True
                break
        if not placed:
            chapters[-1]["texts"].append(seg["text"].strip())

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


def _build_full_story_digest(chapters, max_chars=7500):
    """Build a complete chronological digest across ALL chapters so AI sees the entire story arc."""
    if not chapters:
        return ""
    n = len(chapters)
    per_ch = max(280, max_chars // max(n, 1))
    parts = []
    for ch in chapters:
        txt = (ch.get("text") or "").strip()
        if txt:
            parts.append(f"[Scene {ch['index'] + 1} | {int(ch['start'])}s-{int(ch['end'])}s] {txt[:per_ch]}")
    return "\n".join(parts)[:max_chars]


def build_story_bible(chapters, title):
    """
    PASS 0 (Global Context): Read the ENTIRE transcript before writing any scene and build a
    compact Sinhala Story Bible (consistent SCP/character names, rules, and plot timeline)
    so every scene understands the full story and never produces confusing or contradictory lines.
    """
    digest = _build_full_story_digest(chapters, max_chars=8000)
    if not digest:
        return ""

    sys_prompt = (
        "You are a Senior Sinhala Horror Story Editor preparing a Story Bible before writing a voiceover script.\n"
        "Read the ENTIRE English video transcript below and output a concise, crystal-clear Sinhala Story Bible:\n"
        "1. ප්‍රධාන සත්වයා / අභිරහස (SCP නම සිංහල උච්චාරණයෙන් — මුළු කතාවේම එකම නම භාවිතා කිරීමට).\n"
        "2. ප්‍රධාන චරිත සහ ඔවුන්ගේ භූමිකාවන් (උදා: පර්යේෂකයා, ඩී ක්ලාස් සිරකරුවා — නම් සිංහලෙන්).\n"
        "3. මෙම සත්වයාගේ / අභිරහසේ ඇත්තම නීති සහ හැකියාවන්.\n"
        "4. මුල සිට අගටම සිදුවෙන කතාවේ ප්‍රධාන සිදුවීම් 5-7 ක අනුපිළිවෙළ.\n"
        "Keep it under 280 words, clear and factual based strictly on the transcript."
    )
    user_prompt = f"Video Title: {title}\n\nFull Transcript Overview:\n{digest}"

    try:
        bible = ai_generate(sys_prompt, user_prompt, max_tokens=900)
        if bible and len(bible.strip()) > 40:
            print(f"Global Story Bible built ({len(bible.split())} words) — all frames now share full story context.")
            return bible.strip()
    except Exception as e:
        print(f"Story Bible note ({str(e)[:120]}), continuing without Story Bible.")
    return ""


def generate_cold_open_hook(chapters, title, story_bible=""):
    """
    Generate an irresistible, video-specific 12-18 second Sinhala Cold-Open Hook +
    a short 4-6 word on-screen Sinhala teaser banner so viewers stay glued from second 1.
    Returns: (hook_narration_si, hook_banner_si)
    """
    fallback_narration = (
        "ඔයාට හිතාගන්න පුළුවන්ද, ඇස් ඉස්සරහම වෙන දේ විශ්වාස කරන්නවත් බැරි තරම් භයානක රහසක් ගැන? "
        "මේ සිදුවීම ආරම්භ වුණේ හරිම සාමාන්‍ය විදියට, හැබැයි අවසානයේ සිද්ධ වුණු දේ දැක්කම කාටවත් හිතාගන්න බැරි වුණා. "
        "දැන් අපි මුල ඉඳන්ම බලමු ඇත්තටම එතන මොකද වුණේ කියලා."
    )
    fallback_banner = "අවසානය වෙනකම්ම බලන්න — භයානක සත්‍යය!"

    digest = _build_full_story_digest(chapters, max_chars=3600)
    sys_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ වැඩිම Audience Retention (මුල සිට අගටම බලන) Horror / SCP Mystery "
        "YouTube නාලිකාවක (Dark Files LK) ප්‍රවීණ Scriptwriter කෙනෙකි.\n"
        "වීඩියෝවේ පළමු තත්පර 12-18 (Cold-Open Hook) සඳහා ප්‍රේක්ෂකයාට වීඩියෝව Skip කරන්න හිතෙන්නේවත් නැති, "
        "කුතුහලය උපරිමයෙන් අවුස්සන සිංහල ආරම්භක කොටසක් (hook_narration) සහ තිරයේ පෙන්වීමට කෙටි වාක්‍යයක් (hook_banner) ලියන්න.\n\n"
        "අනිවාර්ය නීති:\n"
        "1. 'අද අපි කතා කරන්න යන්නේ...', 'ආයුබෝවන්', 'වෙල්කම්' වගේ කම්මැලි සාමාන්‍ය ආරම්භ කිසිසේත්ම එපා!\n"
        "2. කෙලින්ම කතාවේ භයානකම ප්‍රශ්නයකින්, අනතුරු ඇඟවීමකින්, හෝ කම්පනීය සිදුවීමකින් පටන් ගන්න "
        "(උදා: 'ඔයා එක තත්පරයකට හරි මෙයා දිහා බැලුවොත්...').\n"
        "3. කතාවේ අවසාන රහස (ending) එළි නොකර, අවසානය වෙනකම්ම බලන්න හිතෙන තියුණු කුතුහලයක් (Curiosity Gap) හදලා, "
        "කෙලින්ම කතාවේ ආරම්භයට සම්බන්ධ කරන්න.\n"
        f"4. 'hook_narration' වචන {max(28, HOOK_TARGET_WORDS - 6)} සිට {HOOK_TARGET_WORDS + 8} අතර (තත්පර 14-18 කට ගැළපෙන) "
        "100% ස්වභාවික කථන සිංහලෙන් ලියන්න. ඉංග්‍රීසි අකුරු (A-Z), ඉලක්කම් (0-9), ඉමෝජි කිසිවක් එපා!\n"
        "5. 'hook_banner' තිරයේ යටින් පෙන්වීමට වචන 4-6 ක තියුණු සිංහල වාක්‍යයක් පමණක් ලියන්න (උපරිම අකුරු 44, ඉමෝජි එපා).\n"
        '6. Return ONLY valid JSON: {"hook_narration": "...", "hook_banner": "..."}'
    )
    user_prompt = f"Video Title: {title}\n"
    if story_bible:
        user_prompt += f"\nStory Bible:\n{story_bible}\n"
    user_prompt += f"\nFull Story Transcript Highlights:\n{digest or title}\n\nWrite the gripping Sinhala Cold-Open Hook JSON:"

    try:
        raw = ai_generate(sys_prompt, user_prompt, max_tokens=700)
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)
        nar = sinhala_phonetic_cleanup(parsed.get("hook_narration") or "")
        ban = _clean_thumb_caption(parsed.get("hook_banner") or "")
        if nar and re.search(r"[A-Za-z0-9]", nar):
            nar = polish_sinhala_for_tts(nar)
        if not (_has_sinhala(nar) and len(nar.split()) >= 15):
            nar = fallback_narration
        if not (_has_sinhala(ban) and len(ban.split()) >= 2):
            ban = fallback_banner
        if len(ban) > 52:
            ban = " ".join(ban.split()[:6]).rstrip(",.;:-")
        print(f"Cold-Open Hook ready ({len(nar.split())} words) | Banner: {ban}")
        return nar, ban
    except Exception as e:
        print(f"Cold-Open Hook AI note ({str(e)[:120]}), using suspense fallback.")
        return fallback_narration, fallback_banner


def polish_sinhala_for_tts(raw_script):
    if not GEMINI_API_KEYS or not raw_script.strip():
        return sinhala_phonetic_cleanup(raw_script)
    editor_system = (
        "ඔබ ශ්‍රී ලංකාවේ ප්‍රවීණ සිංහල භාෂා සංස්කාරකවරයෙක් සහ හඬකැවීම් (Voiceover) පිටපත් සකසන්නෙකි.\n"
        "පහත සිංහල කතා පිටපත AI කටහඬකට ඉතාම පැහැදිලිව කියවීමට හැකි වන සේ සංස්කරණය කරන්න:\n"
        "1. සියලුම සිංහල අක්ෂර වින්‍යාස (spelling) සහ ව්‍යාකරණ වැරදි නිවැරදි කර, 100% ස්වභාවික ශ්‍රී ලාංකික කථන සිංහලෙන් ලියන්න.\n"
        "2. ඉංග්‍රීසි අකුරු (A-Z) හෝ ඉලක්කම් (0-9) එකක්වත් තියන්න එපා! සෑම ඉංග්‍රීසි වචනයක්ම, නමක්ම, සහ ඉලක්කමක්ම "
        "සිංහලෙන් හරියටම උච්චාරණය වෙන විදියට සිංහල අකුරෙන්ම ලියන්න "
        "(උදා: SCP-096 -> එස් සී පී බිංදුවයි නවයයි හය, Foundation -> ෆවුන්ඩේෂන්, Keter -> කීටර්, "
        "Lab -> ලැබ් එක, Security -> සිකියුරිටි, 1995 -> එක්දාස් නවසිය අනූ පහ, 20 -> විස්ස).\n"
        "3. වාක්‍යවල දිග අඩු කරන්න එපා — කතාවේ සම්පූර්ණ දිග එලෙසම තබාගන්න.\n"
        "4. හුස්ම ගන්න තැන්වලට කොමා (,) සහ තිත් (.) නිවැරදිව යොදන්න. අමතර සටහන් කිසිවක් නොදා සංස්කරණය කළ සිංහල පෙළ පමණක් දෙන්න."
    )
    try:
        polished = gemini_generate(editor_system, raw_script, max_tokens=4096)
        if polished and len(polished.split()) >= int(len(raw_script.split()) * 0.7):
            return sinhala_phonetic_cleanup(polished)
    except Exception as e:
        print(f"Sinhala proofread pass note: {str(e)[:100]}")
    return sinhala_phonetic_cleanup(raw_script)


def _parse_tagged_frames(raw_text, expected_indices):
    """Extract [FRAME_k]...[/FRAME_k] blocks reliably from the full-story continuity editor."""
    parsed = {}
    for idx in expected_indices:
        num = idx + 1
        pat = rf"\[FRAME_{num}\](.*?)\[/FRAME_{num}\]"
        m = re.search(pat, raw_text or "", flags=re.DOTALL | re.IGNORECASE)
        if m:
            txt = sinhala_phonetic_cleanup(m.group(1))
            if _has_sinhala(txt):
                parsed[idx] = txt
    return parsed


def audit_and_fix_full_story_continuity(story_chapters, chapters, title, story_bible="", cold_open_hook=""):
    """
    PASS 2 (Full-Story Continuity & Sync Editor):
    Reads the ENTIRE drafted Sinhala story across all frames together, detects any confusing,
    awkwardly translated, contradictory, or out-of-sync parts, and rewrites them so:
    - Every frame flows smoothly from the previous frame into the next with zero broken thoughts
    - Character names, SCP names, pronouns, and plot logic are 100% consistent from start to finish
    - Each frame stays strictly locked to its own video timeframe and target word count
    - Zero English letters (A-Z) or digits (0-9) remain anywhere
    """
    if not ENABLE_FULL_STORY_AUDIT or not story_chapters:
        return story_chapters
    if not (GEMINI_API_KEYS or GROQ_API_KEY):
        return story_chapters

    n = len(story_chapters)
    fixed = list(story_chapters)
    print(f"Running Full-Story Continuity & Coherency Editor across all {n} frames...")

    editor_system = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ප්‍රවීණ සිංහල චිත්‍රපට හා භයානක කතා ප්‍රධාන සංස්කාරකවරයෙකි (Chief Story Editor).\n"
        "මෙම කතාව දර්ශන කොටස් (FRAMES) වෙන වෙනම ලියා ඇති නිසා, සමහර තැන්වල කතාවට ගැළපෙන්නේ නැති වාක්‍ය, "
        "අමුතු පරිවර්තන, කැඩුණු සම්බන්ධතා (broken transitions), හෝ චරිත/නම් පැටලීම් තිබිය හැක.\n\n"
        "ඔබේ කාර්යය:\n"
        "1. සම්පූර්ණ කතාවම එක දිගට කියවා, අසන්නාට තේරෙන්නේ නැති, කතාවට ගැළපෙන්නේ නැති, හෝ අමුතු ඉංග්‍රීසි පරිවර්තන වගේ "
        "ඇහෙන සෑම වාක්‍යයක්ම 100% පැහැදිලි, තර්කානුකූල, ස්වභාවික ශ්‍රී ලාංකික කථන සිංහලට සකස් කරන්න.\n"
        "2. එක් Frame එකක් අවසන් වී ඊළඟ Frame එක පටන් ගන්නා තැන (Transition) කිසිම බාධාවක් හෝ නැවත කීමක් (repetition) නැතුව "
        "එකම අඛණ්ඩ කතාවක් වගේ ගලාගෙන යන ලෙස සම්බන්ධ කරන්න.\n"
        "3. සෑම Frame එකක්ම එහි දී ඇති වීඩියෝ දර්ශනයට (Scene Anchor) සහ ඉලක්කගත වචන ගණනට (target words ±20%) "
        "හරියටම ගැළපෙන ලෙස තබාගන්න — එක් Frame එකක සිදුවීමක් වෙනත් Frame එකකට මාරු කරන්න එපා! (වීඩියෝ sync එක රැකගැනීමට මෙය අනිවාර්යයි).\n"
        "4. මුළු කතාව පුරාම SCP නම, චරිත නම්, සහ සිදුවීම් තර්කය 100% එකම විදියට තබාගන්න.\n"
        "5. ඉංග්‍රීසි අකුරු (A-Z), ඉලක්කම් (0-9), ඉමෝජි, හෝ වරහන් සටහන් කිසිවක් තියන්න එපා.\n"
        "6. සෑම Frame එකක්ම අනිවාර්යයෙන්ම පහත ආකෘතියෙන්ම පමණක් ප්‍රතිදානය කරන්න:\n"
        "[FRAME_1]\nසංස්කරණය කළ සිංහල පෙළ...\n[/FRAME_1]\n"
        "[FRAME_2]\nසංස්කරණය කළ සිංහල පෙළ...\n[/FRAME_2]"
    )

    # Process in unified pass (<= 8 frames) or overlapping 7-frame windows (> 8 frames) so output never truncates
    window_size = 8 if n <= 8 else 7
    step = window_size if n <= 8 else (window_size - 1)

    start_i = 0
    while start_i < n:
        end_i = min(n, start_i + window_size)
        idxs = list(range(start_i, end_i))

        blocks = []
        for idx in idxs:
            ch = chapters[idx]
            target_w = max(25, int(ch["duration"] * WORDS_PER_SECOND))
            en_anchor = (ch.get("text") or "")[:360].replace("\n", " ")
            blocks.append(
                f"[FRAME_{idx + 1}] (Target ~{target_w} Sinhala words | Video {int(ch['start'])}s-{int(ch['end'])}s | "
                f"Scene Anchor: {en_anchor})\n{fixed[idx]}\n[/FRAME_{idx + 1}]"
            )

        ctx_header = f"Video Title: {title}\n"
        if story_bible:
            ctx_header += f"\nGlobal Story Bible:\n{story_bible}\n"
        if start_i == 0 and cold_open_hook:
            ctx_header += f"\nCold-Open Hook (plays right before FRAME_1 — do NOT repeat this inside FRAME_1):\n{cold_open_hook}\n"
        elif start_i > 0:
            prev_sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", fixed[start_i - 1]) if s.strip()]
            ctx_header += f"\nPrevious already-edited Frame {start_i} ended with:\n\"{' '.join(prev_sents[-2:])}\"\n"

        user_prompt = (
            f"{ctx_header}\n"
            f"Read ALL frames below together, fix every confusing/mismatched/awkward part, smooth all transitions, "
            f"and return ONLY the cleaned [FRAME_k]...[/FRAME_k] blocks for frames {idxs[0] + 1} to {idxs[-1] + 1}:\n\n"
            + "\n\n".join(blocks)
        )

        try:
            raw_edited = ai_generate(editor_system, user_prompt, max_tokens=8192)
            parsed = _parse_tagged_frames(raw_edited, idxs)
            applied_count = 0
            for idx in idxs:
                cand = parsed.get(idx, "")
                orig_wc = max(len(fixed[idx].split()), 1)
                cand_wc = len(cand.split())
                # Accept edited frame only if it preserved story length (no accidental truncation)
                if cand and cand_wc >= int(orig_wc * 0.58) and cand_wc <= int(orig_wc * 1.65):
                    if re.search(r"[A-Za-z0-9]", cand):
                        cand = polish_sinhala_for_tts(cand)
                    fixed[idx] = cand
                    applied_count += 1
            print(f" - Continuity Editor polished {applied_count}/{len(idxs)} frames (Frames {idxs[0] + 1}-{idxs[-1] + 1}).")
        except Exception as e:
            print(f"Continuity Editor window ({idxs[0] + 1}-{idxs[-1] + 1}) note: {str(e)[:140]}")

        if end_i >= n:
            break
        start_i += step
        time.sleep(0.8)

    return fixed


def write_continuous_sinhala_story(chapters, title, cold_open_hook="", story_bible=""):
    """
    PASS 1: Write seamless, high-retention spoken Sinhala narration for each chronological time frame
    with full awareness of the Global Story Bible, previous frame tail, and next frame preview.
    """
    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය යූටියුබ් භයානක හා අභිරහස් කතා (Horror / SCP Mystery) "
        "කියන දක්ෂ සිංහල කථිකයෙකි.\n\n"
        "ඉතා වැදගත් නීති:\n"
        "1. 100% නිවැරදි, පැහැදිලි, ස්වභාවික ශ්‍රී ලාංකික කථන සිංහල (Spoken Sinhala) භාවිතා කරන්න. "
        "ඉංග්‍රීසි වාක්‍ය වචනෙන් වචනෙට පරිවර්තනය නොකර, ඇත්තම කතාව තේරුම් අරගෙන ලස්සනට සිංහලෙන් විස්තර කරන්න.\n"
        "2. මෙම කොටසේ ලබා දී ඇති ඉංග්‍රීසි පිටපතේ සිදුවීම් පමණක් අනුපිළිවෙළට විස්තර කරන්න — ඉදිරි සිදුවීම් හෝ වෙනත් කතා අනුමාන කර එකතු කරන්න එපා (වීඩියෝවේ පෙනෙන දර්ශන සමඟ හරියටම ගැළපීමට මෙය අත්‍යවශ්‍යයි).\n"
        "3. Story Bible එකේ දී ඇති SCP නම, චරිත නම්, සහ නීති 100% නිවැරදිව භාවිතා කරන්න — කිසිවිටෙක චරිත හෝ සිදුවීම් පටලවා ගන්න එපා.\n"
        "4. ප්‍රේක්ෂකයා දිගටම ඇද බැඳ තබාගැනීමට (High Retention), අවසාන දර්ශනය නොවන සෑම කොටසකම අවසාන වාක්‍යය ඊළඟ දර්ශනයට ස්වභාවිකව සම්බන්ධ වන සියුම් කුතුහලයකින් (Open Loop) අවසන් කරන්න.\n"
        "5. ඉංග්‍රීසි අකුරු (A-Z) සහ ඉලක්කම් (0-9) කිසිසේත්ම භාවිතා කරන්න එපා! "
        "සෑම ඉංග්‍රීසි නමක්ම, SCP අංකයක්ම, සහ ඉලක්කමක්ම සිංහල උච්චාරණයෙන්ම ලියන්න.\n"
        "6. ඉල්ලා ඇති වචන ගණනට (target words) ඉතා ආසන්නව ලියන්න — ඕනෑවට වඩා කෙටි හෝ දිග කරන්න එපා.\n"
        "7. Patreon, Sponsor, Merch, Dr. Bob subscribe වැනි ප්‍රචාරණ කොටස් ඉවත් කරන්න.\n"
        "8. ඉමෝජි, තරු ලකුණු (*), මාතෘකා, හෝ වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා."
    )

    total_chapters = len(chapters)
    prev_tail = ""
    story_chapters = []

    for idx, ch in enumerate(chapters):
        target_words = max(25, int(ch["duration"] * WORDS_PER_SECOND))
        min_words = int(target_words * 0.82)
        part_num = idx + 1

        if part_num == 1:
            if cold_open_hook:
                flow_note = (
                    f"වීඩියෝවේ පළමු තත්පර 15 (Cold-Open Hook) දැනටමත් මෙසේ කියා අවසන් වී ඇත:\n"
                    f"\"{cold_open_hook}\"\n"
                    "එම Hook එක නැවත කියන්නේ හෝ 'අද අපි කතා කරන්නේ' කියන්නේ නැතුව, "
                    "එතැනින්ම කෙලින්ම පළමු දර්ශනයේ සිදුවීම ඇතුළට ප්‍රේක්ෂකයා ඇදගෙන යන්න."
                )
            else:
                flow_note = "මෙය කතාවේ ආරම්භක දර්ශනයයි. ප්‍රේක්ෂකයා ඇද බැඳ ගන්නා ලෙස කතාව කෙලින්ම පටන් ගන්න."
        elif part_num == total_chapters:
            flow_note = (
                f"පෙර දර්ශනය අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "එතැනින්ම කතාව දිගටම ගෙනගොස්, අවසාන දර්ශනයට ගැළපෙන තියුණු, මතක හිටින අවසානයක් දෙන්න."
            )
        else:
            next_hint = (chapters[idx + 1].get("text") or "")[:220]
            flow_note = (
                f"පෙර දර්ශනය අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "නැවත හැඳින්වීමක් නැතුව එතැනින්ම මේ දර්ශනයේ සිදුවීම් ස්වභාවිකව ඉදිරියට කියන්න.\n"
                f"(සන්දර්භය සඳහා පමණයි — ඊළඟ දර්ශනය පටන් ගන්නේ මෙතැනින්: \"{next_hint}\" — ඒක දැන්ම කියන්න එපා, එතැනට ලස්සනට සම්බන්ධ වෙන්න පමණක් මේ කොටස අවසන් කරන්න.)"
            )

        src_text = ch["text"][:5000] if ch["text"] else f"Describe the eerie visual moment in: {title}"
        bible_block = f"\nGlobal Story Bible (for consistent names & plot):\n{story_bible}\n" if story_bible else ""
        user_prompt = (
            f"Video Title: {title}\n"
            f"{bible_block}"
            f"Scene {part_num} of {total_chapters} (Video window: {int(ch['start'])}s to {int(ch['end'])}s)\n"
            f"Target Length: {min_words} to {target_words} Sinhala words.\n"
            f"{flow_note}\n\n"
            f"Exact English Transcript for THIS scene ONLY:\n{src_text}\n\n"
            "Write ONLY pure spoken Sinhala narration matching THIS scene (ZERO English letters, ZERO digits):"
        )

        try:
            script = sinhala_phonetic_cleanup(ai_generate(system_prompt, user_prompt, max_tokens=2400))
        except Exception as e:
            print(f"Scene {part_num} script warning: {str(e)[:120]}")
            script = ""

        word_count = len(script.split())
        if script and word_count < int(target_words * 0.72) and target_words >= 55:
            try:
                expand_prompt = (
                    f"පහත සිංහල දර්ශන විස්තරය දැනට වචන {word_count} ක් පමණයි. මෙම දර්ශනයේ සිදුවීම් පමණක් තව ටිකක් පැහැදිලිව විස්තර කර "
                    f"වචන {target_words} ක් පමණ වෙනකම් ස්වභාවික කථන සිංහලෙන් සම්පූර්ණ කරන්න (ඉංග්‍රීසි අකුරු/ඉලක්කම් එපා).\n\n"
                    f"Scene transcript:\n{src_text[:3500]}\n\nCurrent draft:\n{script}"
                )
                expanded = sinhala_phonetic_cleanup(ai_generate(system_prompt, expand_prompt, max_tokens=2400))
                if len(expanded.split()) > word_count:
                    script = expanded
            except Exception:
                pass

        if script:
            if re.search(r"[A-Za-z0-9]", script):
                script = polish_sinhala_for_tts(script)
            else:
                script = sinhala_phonetic_cleanup(script)
        else:
            script = "මේ අවස්ථාවේදී පරිසරය තවත් අඳුරු වෙමින් අමුතු දෙයක් සිද්ධ වෙන්න පටන් ගත්තා."

        print(
            f" - Frame {part_num}/{total_chapters} [{int(ch['start'])}s-{int(ch['end'])}s]: "
            f"{len(script.split())} Sinhala words (target ~{target_words})."
        )
        story_chapters.append(script)
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
        prev_tail = " ".join(sents[-2:])[-300:] if sents else script[-220:]
        time.sleep(0.8)

    return story_chapters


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
def synthesize_gemini_38_tts(clean_text, raw_out_mp3, style_override=None):
    global _GEMINI_KEY_IDX, _GEMINI_TTS_DISABLED
    if _GEMINI_TTS_DISABLED or not GEMINI_API_KEYS:
        return False

    num_keys = len(GEMINI_API_KEYS)
    last_err = None
    tts_style = style_override or GEMINI_TTS_STYLE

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
                                "speechMetadata": {"style": tts_style},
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


def make_natural_sinhala_tts(text, out_path, style_override=None, edge_rate_override=None):
    """
    Synthesize crystal-clear, smooth Sinhala voiceover with gentle broadcast clarity EQ,
    soft compression, and trimmed edge silence so there are no awkward robotic gaps.
    """
    clean_text = sinhala_phonetic_cleanup(text)
    if not clean_text:
        silent_audio(out_path, 0.35)
        return

    raw_tts = out_path + "_raw.mp3"
    generated = False
    used_gemini_tts = False

    if TTS_ENGINE == "gemini" and GEMINI_API_KEYS:
        if synthesize_gemini_38_tts(clean_text, raw_tts, style_override=style_override):
            generated = True
            used_gemini_tts = True

    if not generated and HAS_EDGE_TTS:
        use_rate = edge_rate_override or VOICE_RATE
        for retry in range(3):
            try:
                async def _go():
                    await asyncio.wait_for(
                        edge_tts.Communicate(
                            clean_text, VOICE, rate=use_rate, pitch=VOICE_PITCH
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
        silent_audio(out_path, 3.0 if style_override else 0.5)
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


def synthesize_chapter_audio(ch_text, out_mp3, wd, prefix, style_override=None, edge_rate_override=None):
    """
    Voice a single time frame as ONE continuous TTS clip whenever possible
    (joining any overflow chunk with a smooth 60ms crossfade — zero choppy pauses).
    """
    paras = _split_into_tts_paragraphs(ch_text, max_chars=2200)
    files = []
    for p_idx, p_text in enumerate(paras):
        part_p = os.path.join(wd, f"{prefix}_p{p_idx:02d}.mp3")
        make_natural_sinhala_tts(
            p_text,
            part_p,
            style_override=style_override,
            edge_rate_override=edge_rate_override,
        )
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


def _build_hook_audio_with_sfx(hook_voice_mp3, out_mp3, wd):
    """
    Enhance the Cold-Open Hook narration with a subtle suspense heartbeat pulse
    and a cinematic sub-bass tension riser + impact hit right at the transition into Scene 1.
    """
    dur = max(media_duration(hook_voice_mp3), 1.5)
    if not ADD_HOOK_SFX or dur < 1.8:
        shutil.copy2(hook_voice_mp3, out_mp3)
        return

    riser_start = max(0.2, dur - 1.7)
    impact_start = max(0.2, dur - 0.55)

    expr = (
        f"0.055*sin(2*PI*52*t)*(0.5+0.5*sin(2*PI*1.35*t))"
        f"+0.09*gte(t,{riser_start:.3f})*((t-{riser_start:.3f})/1.7)*sin(2*PI*(65+140*((t-{riser_start:.3f})/1.7))*t)"
        f"+0.24*gte(t,{impact_start:.3f})*exp(-5.5*(t-{impact_start:.3f}))*sin(2*PI*48*t)"
    )
    af = (
        f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.08[hv];"
        f"aevalsrc='{expr}':s=44100:d={dur:.3f},lowpass=f=320,aformat=channel_layouts=stereo[sfx];"
        f"[hv][sfx]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
    )
    af_path = os.path.join(wd, "hook_sfx.filter")
    with open(af_path, "w", encoding="utf-8") as f:
        f.write(af)
    try:
        run(
            [
                "ffmpeg", "-y", "-i", hook_voice_mp3,
                "-filter_complex_script", af_path,
                "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "192k",
                out_mp3,
            ],
            timeout=120,
        )
    except Exception as e:
        print(f"Hook SFX fallback note ({str(e)[:120]}), using clean hook voice.")
        shutil.copy2(hook_voice_mp3, out_mp3)


def _sanitize_youtube_text(text, max_len):
    cleaned = (text or "").replace("<", "").replace(">", "").strip()
    return cleaned[:max_len].strip()


def _has_sinhala(text):
    return bool(re.search(r"[\u0D80-\u0DFF]", text or ""))


def _clean_thumb_caption(text):
    t = re.sub(r'["`*#_~<>|\[\]()]', "", text or "")
    t = re.sub(r"^(?:caption|hook|title|thumbnail)\s*[:\-]\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^[^\u0D80-\u0DFFA-Za-z0-9]+", "", t).strip()
    return t


def generate_viral_thumbnail_caption(orig_title, story_context=""):
    """
    Ask Gemini specifically for an irresistible, high-CTR Sinhala YouTube thumbnail caption
    tailored directly to THIS video's plot/twist (4 to 7 punchy Sinhala words).
    """
    context_snip = (story_context or "").strip()[:1800]
    sys_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ වැඩිම Views ගන්නා Horror / Mystery / SCP YouTube නාලිකාවක "
        "(SN Studio / Dark Files LK වැනි) ප්‍රවීණ Thumbnail Copywriter කෙනෙකි.\n"
        "ලබා දී ඇති වීඩියෝවේ මාතෘකාව සහ කතාවේ සාරාංශය කියවා, ප්‍රේක්ෂකයා දැක්ක ගමන් "
        "CLICK කරන්න හිතෙන, කුතුහලය උපරිමයෙන් අවුස්සන සිංහල Thumbnail Caption එකක් පමණක් ලියන්න.\n\n"
        "අනිවාර්ය නීති:\n"
        "1. වීඩියෝවේ ඇත්තම සිදුවීමට, සත්වයාට, හෝ භයානක ගිවිසුමට/අභිරහසට කෙලින්ම අදාළ විය යුතුයි.\n"
        "2. 'මේ භයානක අභිරහස ඇහුවොත් ඇඟ හිරිවැටෙනවා' වගේ සාමාන්‍ය පොදු වාක්‍ය කිසිසේත්ම එපා!\n"
        "3. Mobile තිරයේ ඉතා ලොකුවට පෙනෙන ලෙස වචන 2 සිට 5 දක්වා ඉතා කෙටි, තියුණු කථන සිංහල වාක්‍යයක් පමණක් ලියන්න (උපරිම අකුරු 34).\n"
        "4. ඉංග්‍රීසි අකුරු, SCP අංක, ඉමෝජි, උදෘත පාඨ (\"), හෝ අමතර විස්තර කිසිවක් දාන්න එපා.\n"
        "5. උදාහරණ රටාවන්: 'යක්ෂයා එක්ක ගිවිසුමක් ගැහුවොත් වෙන දේ!', "
        "'මෙයාගේ මූණ දිහා බැලුවොත් මරණය!', 'මේ ෆ්‍රිජ් එකේ චිත්‍ර බැලුවොත් ඉවරයි!'\n"
        "6. Thumbnail එකේ දාන සිංහල වාක්‍යය පමණක් ප්‍රතිදානය කරන්න."
    )
    user_prompt = f"Original Video Title: {orig_title}\n"
    if context_snip:
        user_prompt += f"\nVideo Story Context:\n{context_snip}\n"
    user_prompt += "\nWrite ONLY the 4-7 word viral Sinhala thumbnail caption:"

    for attempt in range(2):
        try:
            if attempt == 0 and GEMINI_API_KEYS:
                raw = gemini_generate(sys_prompt, user_prompt, max_tokens=160)
            else:
                raw = ai_generate(sys_prompt, user_prompt, max_tokens=160)
            first_line = next((ln.strip() for ln in (raw or "").splitlines() if ln.strip()), "")
            cand = _clean_thumb_caption(first_line)
            if _has_sinhala(cand) and len(cand.split()) >= 3 and "ඇඟ හිරිවැටෙනවා" not in cand:
                if len(cand) > 58:
                    words = cand.split()
                    cand = " ".join(words[:7]).rstrip(",.;:-")
                print(f"Generated Video-Specific Thumbnail Caption: {cand}")
                return cand
        except Exception as e:
            print(f"Thumbnail caption Gemini attempt {attempt + 1} note: {str(e)[:120]}")
    return ""


def generate_youtube_metadata(orig_title, story_context=""):
    """
    Generate a viral, curiosity-gap SINHALA-FIRST YouTube title, a video-specific click-worthy
    Sinhala thumbnail caption from Gemini, description, and tags.
    """
    scp_top, scp_num = _extract_scp_code(orig_title, "")
    scp_tag = f"{scp_top}-{scp_num}" if scp_num != "FILE" else "SCP"

    dedicated_hook = generate_viral_thumbnail_caption(orig_title, story_context=story_context)
    fallback_hook = dedicated_hook or "මේ භයානක සත්‍යය දැනගත්තොත් පුදුම වෙයි!"
    fallback_title = _sanitize_youtube_text(f"{fallback_hook} | {scp_tag} සිංහල කතාව", 95)
    fallback_desc = _sanitize_youtube_text(
        f"{fallback_hook}\n\n"
        f"මුල් මාතෘකාව: {orig_title}\n"
        "මෙම භයානක අභිරහස් කතාව අවසානය තෙක්ම බලන්න!\n"
        "තවත් මෙවැනි අභිරහස් හා භයානක කතා සඳහා Dark Files LK Subscribe කරන්න.\n\n"
        "#DarkFilesLK #SCPSinhala #SinhalaHorror #Mystery #HorrorStory #SriLanka",
        4800,
    )
    fallback_tags = ["Dark Files LK", "SCP Sinhala", "Sinhala Horror", scp_tag, "Mystery", "Sri Lanka"]

    sys_prompt = (
        "You are a viral Sri Lankan Sinhala Horror & SCP YouTube strategist (like SN Studio).\n"
        "Given an English SCP video title and its story summary, create a high-CTR, curiosity-gap SINHALA title, "
        "thumbnail hook, description, and tags specifically about THIS video's events.\n"
        "STRICT RULES:\n"
        "1. 'title' MUST start with an irresistible, scary, video-specific SINHALA sentence (in Sinhala script!) "
        "and end with ' | SCP-XXX'. NEVER start with English words, NEVER use emojis at the start, keep under 85 characters.\n"
        "2. 'thumb_hook' MUST be a short, shocking 4-to-7 word SINHALA curiosity hook specific to THIS video "
        "(pure Sinhala script, NO English words, NO emojis, max 48 characters).\n"
        "3. 'description' MUST be a 3-4 line engaging Sinhala description based on the video + 8 hashtags (#DarkFilesLK #SCPSinhala ...).\n"
        '4. Return ONLY valid JSON: {"title": "...", "thumb_hook": "...", "description": "...", "tags": [...]}'
    )
    user_msg = f"Original English SCP title: {orig_title}"
    if story_context:
        user_msg += f"\n\nVideo Story Summary:\n{story_context[:1500]}"

    try:
        raw = ai_generate(sys_prompt, user_msg, max_tokens=700)
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)
        raw_title = re.sub(r"^[\W_]+", "", _sanitize_youtube_text(parsed.get("title") or "", 95)).strip()
        raw_hook = _clean_thumb_caption(_sanitize_youtube_text(parsed.get("thumb_hook") or "", 60))
        yt_desc = _sanitize_youtube_text(parsed.get("description") or fallback_desc, 4800)
        yt_tags = [str(t)[:30] for t in (parsed.get("tags") or fallback_tags)[:10] if str(t).strip()]

        yt_title = raw_title if _has_sinhala(raw_title) else fallback_title
        if scp_tag not in yt_title and len(yt_title) + len(scp_tag) + 3 <= 98:
            yt_title = f"{yt_title} | {scp_tag}"

        thumb_hook = dedicated_hook or (raw_hook if _has_sinhala(raw_hook) else yt_title.split("|")[0].strip())
        if not _has_sinhala(thumb_hook):
            thumb_hook = fallback_hook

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


def make_hook_overlay_png(path, w, h, orig_title, hook_banner):
    """
    Create a sleek movie-trailer overlay for the Cold-Open Hook:
    - Subtle cinematic letterbox bars (top & bottom)
    - Top-left dark crimson 'REC | SCP-XXX CLASSIFIED' badge
    - Bottom-center high-contrast Sinhala teaser bar (readable even on muted autoplay!)
    """
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not ENABLE_HOOK_OVERLAY:
        img.save(path)
        return

    d = ImageDraw.Draw(img)
    bar_h = int(h * 0.055)
    d.rectangle([0, 0, w, bar_h], fill=(5, 5, 8, 220))
    d.rectangle([0, h - bar_h, w, h], fill=(5, 5, 8, 220))

    sinhala_fonts = [
        "/usr/share/fonts/truetype/noto/NotoSansSinhala-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSinhala-Regular.ttf",
        FONT_PATH,
    ]
    en_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        FONT_PATH,
    ]
    si_path = next((p for p in sinhala_fonts if os.path.exists(p)), FONT_PATH)
    en_path = next((p for p in en_candidates if os.path.exists(p)), FONT_PATH)

    scp_top, scp_num = _extract_scp_code(orig_title, "")
    badge_text = f"REC  |  {scp_top}-{scp_num} CLASSIFIED" if scp_num != "FILE" else "REC  |  CLASSIFIED FILE"
    try:
        badge_font = ImageFont.truetype(en_path, 22 if w >= 1000 else 18)
    except Exception:
        badge_font = ImageFont.load_default()

    bx, by = 28, bar_h + 18
    tbox = d.textbbox((0, 0), badge_text, font=badge_font)
    bw = (tbox[2] - tbox[0]) + 46
    bh = (tbox[3] - tbox[1]) + 20
    d.rounded_rectangle(
        [bx, by, bx + bw, by + bh],
        radius=6,
        fill=(14, 14, 18, 215),
        outline=(210, 28, 36, 235),
        width=2,
    )
    d.ellipse([bx + 12, by + bh // 2 - 6, bx + 24, by + bh // 2 + 6], fill=(235, 32, 42, 255))
    d.text((bx + 32, by + 8), badge_text, font=badge_font, fill=(245, 245, 248, 255))

    clean_banner = _clean_thumb_caption(hook_banner)
    if clean_banner:
        max_w = int(w * 0.84)
        start_sz = 36 if w >= 1000 else 28
        min_sz = 22
        used_si = used_en = ImageFont.load_default()
        sz = start_sz
        for sz in range(start_sz, min_sz - 1, -2):
            try:
                used_si = ImageFont.truetype(si_path, sz)
                used_en = ImageFont.truetype(en_path, max(18, sz - 2))
            except Exception:
                break
            if _measure_mixed_width(d, clean_banner, used_si, used_en) <= max_w:
                break

        tw = _measure_mixed_width(d, clean_banner, used_si, used_en)
        pad_x, pad_y = 32, 14
        pill_w = min(w - 60, tw + pad_x * 2)
        pill_h = int(sz * 1.45) + pad_y
        px0 = (w - pill_w) // 2
        py0 = h - bar_h - pill_h - 18

        d.rounded_rectangle(
            [px0, py0, px0 + pill_w, py0 + pill_h],
            radius=10,
            fill=(10, 10, 14, 222),
            outline=(255, 210, 48, 220),
            width=2,
        )
        tx = px0 + max(14, (pill_w - tw) // 2)
        ty = py0 + (pill_h - int(sz * 1.15)) // 2 - 2
        _draw_mixed_line(d, tx + 2, ty + 2, clean_banner, used_si, used_en, fill=(0, 0, 0, 220))
        _draw_mixed_line(d, tx, ty, clean_banner, used_si, used_en, fill=(255, 222, 66, 255))

    img.save(path)


def _render_cold_open_video(video, total_dur, target_dur, out_mp4, wm_path, hook_overlay_path, wd):
    """
    Build a fast-paced, high-retention Cold-Open Teaser Montage (first 12-18s):
    - Pulls 4-5 dramatic preview clips from across the story (22%, 42%, 62%, 78%, 88%)
    - Joins them with crisp horror-trailer flash-to-black transitions (xfade=fadeblack)
    - Applies a dark thriller trailer color grade + REC/Sinhala hook overlay
    - Matches exact voice duration (target_dur) with ZERO silence
    """
    t_dur = max(float(target_dur), 1.5)
    if VIDEO_MODE == "vertical":
        w, h = 720, 1280
        base_scale = (
            f"hflip,split=2[vbg][vfg];"
            f"[vbg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=25:25,eq=brightness=-0.20:contrast=1.14[bg];"
            f"[vfg]scale={w}:-2:force_original_aspect_ratio=decrease,"
            f"eq=brightness=-0.05:contrast=1.16:saturation=0.84[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        w, h = 1280, 720
        base_scale = (
            f"hflip,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"eq=brightness=-0.06:contrast=1.16:saturation=0.82,vignette=PI/3.8"
        )

    num_cuts = max(3, min(5, int(round(t_dur / 3.2))))
    xf_d = 0.22
    clip_len = (t_dur + xf_d * (num_cuts - 1)) / num_cuts
    clip_len = max(0.8, clip_len)

    ratios = [0.22, 0.42, 0.62, 0.78, 0.88][:num_cuts]
    max_start = max(0.0, total_dur - clip_len - 0.1)

    v_inputs = []
    filter_parts = []
    for k, ratio in enumerate(ratios):
        s_pos = min(max_start, max(0.0, total_dur * ratio))
        src_len = min(clip_len, max(0.5, total_dur - s_pos))
        v_inputs += ["-ss", f"{s_pos:.3f}", "-t", f"{src_len:.3f}", "-i", video]
        pad_extra = max(0.0, clip_len - src_len + 0.15)
        tpad_str = f",tpad=stop_mode=clone:stop_duration={pad_extra:.2f}" if pad_extra > 0.02 else ""
        filter_parts.append(
            f"[{k}:v]setpts=PTS-STARTPTS,fps=30,{base_scale}{tpad_str},"
            f"trim=duration={clip_len:.3f},setpts=PTS-STARTPTS,format=yuv420p[h{k}]"
        )

    cur_lbl = "[h0]"
    cur_dur = clip_len
    for k in range(1, num_cuts):
        offset = max(0.1, cur_dur - xf_d)
        nxt_lbl = f"[hx{k}]"
        filter_parts.append(
            f"{cur_lbl}[h{k}]xfade=transition=fadeblack:duration={xf_d:.2f}:offset={offset:.3f}{nxt_lbl}"
        )
        cur_lbl = nxt_lbl
        cur_dur = offset + clip_len

    hook_ov_idx = num_cuts
    wm_idx = num_cuts + 1
    fade_out_st = max(0.1, t_dur - 0.35)

    filter_parts.append(
        f"{cur_lbl}fade=t=in:st=0:d=0.25,fade=t=out:st={fade_out_st:.3f}:d=0.35[hbase]"
    )
    filter_parts.append(f"[hbase][{hook_ov_idx}:v]overlay=0:0[hov]")
    filter_parts.append(f"[hov][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]")

    fc = ";".join(filter_parts)
    fc_f = os.path.join(wd, "cold_open.filter")
    with open(fc_f, "w", encoding="utf-8") as f:
        f.write(fc)

    run(
        [
            "ffmpeg", "-y",
            *v_inputs,
            "-i", hook_overlay_path,
            "-i", wm_path,
            "-filter_complex_script", fc_f,
            "-map", "[vout]",
            "-an",
            "-t", f"{t_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-r", "30",
            out_mp4,
        ],
        timeout=600,
    )
    print(f" -> Cold-Open Montage rendered: {num_cuts} dramatic cuts ({t_dur:.2f}s, flash-to-black trailer style).")


def _render_speed_balanced_video_part(
    video, v_start, v_end, target_dur, out_mp4, wm_path, wd, scene_idx, is_first=False, is_last=False
):
    """
    Render ONE video time-frame [v_start, v_end] as a video-only clip whose exact duration equals
    target_dur while keeping playback speed strictly inside [MIN_VIDEO_SPEED, MAX_VIDEO_SPEED].
    """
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
            ";".join(prep)
            + ";"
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


def _build_continuous_master_audio(audio_clips, out_aac, wd, xfade_sec=0.04):
    """
    Join all frame voice clips into ONE uninterrupted, smoothly flowing master narration track
    (with subtle 40ms crossfades between frames and ONE continuous dark ambience bed across the full duration).
    """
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
                    "-map", "[aout]", "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le",
                    merged,
                ],
                timeout=300,
            )
            cur = merged
        master_voice = cur

    total_voice_dur = media_duration(master_voice)
    fade_out_st = max(total_voice_dur - 0.65, 0.1)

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
            "-map", "[aout]", "-c:a", "aac", "-b:a", "192k",
            out_aac,
        ],
        timeout=600,
    )
    return media_duration(out_aac)


def final_edit(vid, video, out, wd, title="SCP Horror Story"):
    """
    3-Pass Story-Coherent + Cold-Open Hook + Zero-Silence Speed-Sync Engine:
    - Smart sentence-boundary frame splitting (zero mid-sentence cuts)
    - Pass 0: Global Story Bible (reads entire transcript first for 100% consistent names & plot)
    - Pass 1: Context-aware scene narration + Cold-Open Hook montage
    - Pass 2: Full-Story Continuity & Coherency Editor (reads entire drafted story and fixes any
      confusing, mismatched, or out-of-sync parts before voicing)
    """
    print(f"Editing video ({VIDEO_MODE} mode, 3-Pass Story Continuity + Cold-Open Hook)...")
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
    print(f"Full video ({dur:.1f}s) smart-split into {len(chapters)} sentence-aligned frames (max {MAX_TIME_FRAMES}).")

    # PASS 0: Global Story Bible
    story_bible = build_story_bible(chapters, title)

    # Cold-Open Hook (aware of full Story Bible)
    use_cold_open = ENABLE_COLD_OPEN_HOOK and dur >= 8.0
    cold_open_narration = ""
    cold_open_banner = ""
    if use_cold_open:
        print("Generating video-specific Cold-Open Hook for maximum viewer retention...")
        cold_open_narration, cold_open_banner = generate_cold_open_hook(
            chapters, title, story_bible=story_bible
        )

    # PASS 1: Scene-by-Scene Draft with Global Story Bible + Next-Scene Awareness
    print("Writing continuous high-retention Sinhala story (Pass 1)...")
    story_chapters = write_continuous_sinhala_story(
        chapters, title, cold_open_hook=cold_open_narration, story_bible=story_bible
    )

    # PASS 2: Full-Story Continuity & Coherency Audit (reads ALL frames together and fixes mismatches)
    if story_chapters:
        story_chapters = audit_and_fix_full_story_continuity(
            story_chapters,
            chapters,
            title,
            story_bible=story_bible,
            cold_open_hook=cold_open_narration,
        )
        if not use_cold_open and INTRO_TEXT.strip():
            story_chapters[0] = f"{INTRO_TEXT.strip()} {story_chapters[0]}"
        if dur > 12.0 and OUTRO_TEXT.strip():
            story_chapters[-1] = f"{story_chapters[-1]} {OUTRO_TEXT.strip()}"

    engine_label = (
        f"Gemini 3.8 Flash TTS ({GEMINI_TTS_VOICE})"
        if (TTS_ENGINE == "gemini" and GEMINI_API_KEYS)
        else f"Edge-TTS ({VOICE})"
    )
    print(f"Voicing & speed-balancing via {engine_label}...")

    xfade_sec = 0.04
    voice_clips = []
    voice_durs = []
    scene_video_mp4s = []

    if use_cold_open and cold_open_narration:
        hook_raw_mp3 = os.path.join(wd, "cold_open_voice_raw.mp3")
        hook_sfx_mp3 = os.path.join(wd, "cold_open_voice_sfx.mp3")
        synthesize_chapter_audio(
            cold_open_narration,
            hook_raw_mp3,
            wd,
            prefix="hook",
            style_override=GEMINI_HOOK_TTS_STYLE,
            edge_rate_override="+3%",
        )
        _build_hook_audio_with_sfx(hook_raw_mp3, hook_sfx_mp3, wd)
        hook_dur = max(media_duration(hook_sfx_mp3), 2.0)

        hook_ov_png = os.path.join(wd, "hook_overlay.png")
        make_hook_overlay_png(hook_ov_png, w, h, title, cold_open_banner)

        hook_v_mp4 = os.path.join(wd, "scene_video_hook.mp4")
        hook_v_target = max(1.5, hook_dur - xfade_sec)
        _render_cold_open_video(
            video, dur, hook_v_target, hook_v_mp4, wm_path, hook_ov_png, wd
        )
        voice_clips.append(hook_sfx_mp3)
        scene_video_mp4s.append(hook_v_mp4)

    for idx, ch_script in enumerate(story_chapters):
        ch_mp3 = os.path.join(wd, f"scene_audio_{idx:02d}.mp3")
        synthesize_chapter_audio(ch_script, ch_mp3, wd, prefix=f"sc{idx:02d}")
        a_dur = max(media_duration(ch_mp3), 0.5)
        voice_clips.append(ch_mp3)
        voice_durs.append(a_dur)

    master_aac = os.path.join(wd, "master_audio.m4a")
    master_audio_dur = _build_continuous_master_audio(voice_clips, master_aac, wd, xfade_sec=xfade_sec)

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
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", join_list, "-c", "copy", joined_video,
            ],
            timeout=600,
        )

    run(
        [
            "ffmpeg", "-y", "-i", joined_video, "-i", master_aac,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy",
            "-shortest", "-movflags", "+faststart",
            out,
        ],
        timeout=600,
    )

    if not os.path.exists(out) or os.path.getsize(out) < 20000:
        raise Exception("Final video was not created correctly.")

    final_dur = media_duration(out)
    print(
        f"Cold-Open + {num_frames} story frames audited, speed-balanced & muxed! "
        f"Video: {final_dur:.2f}s | Audio: {master_audio_dur:.2f}s (ZERO silence gaps)."
    )
    full_context = (f"{cold_open_narration} " if cold_open_narration else "") + " ".join(story_chapters)
    return full_context[:2400]


def generate_cf_horror_bg(orig_title, out_path):
    """
    Generate a high-CTR, full-bleed 1280x720 horror thumbnail background via Cloudflare Workers AI
    (@cf/black-forest-labs/flux-1-schnell): bright dramatic focal subject/face on the RIGHT side
    and clean dark negative space on the LEFT side for huge Sinhala typography.
    """
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False

    img_prompt = (
        f"High-CTR cinematic YouTube horror thumbnail artwork inspired by {orig_title}, "
        "terrifying detailed close-up monster face with bright glowing eyes positioned on the RIGHT half of the frame, "
        "vivid crimson red and bright icy cyan rim lighting, high contrast bright highlights so it pops on mobile screens, "
        "clean dark shadowy negative space on the LEFT side for text, 16:9 widescreen, "
        "strictly no text, no letters, no logos, no watermarks"
    )
    try:
        ai_p = ai_generate(
            "Write a single vivid English image-generation prompt (under 55 words) for a high-CTR YouTube horror thumbnail "
            "inspired by the given SCP/mystery video title. "
            "Place a terrifying, brightly lit, ultra-detailed close-up subject or creature face with glowing eyes on the RIGHT side of the frame, "
            "with vivid high-contrast red/cyan or amber rim lighting and clean dark empty space on the LEFT side for text. "
            "Never make it a muddy dark silhouette. "
            "MUST end with: '16:9 widescreen, no text, no letters, no watermarks'. Output ONLY the prompt.",
            f"Video title: {orig_title}",
            max_tokens=160,
        )
        if ai_p and len(ai_p) > 20:
            img_prompt = ai_p.strip()
    except Exception:
        pass

    print("Generating high-CTR AI horror thumbnail artwork via Cloudflare Workers AI (flux-1-schnell)...")
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_IMAGE_MODEL}"
    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json",
    }
    try:
        r = requests.post(url, headers=headers, json={"prompt": img_prompt[:1800], "steps": 6}, timeout=90)
        if r.status_code != 200:
            print(f"Cloudflare AI HTTP {r.status_code}: {r.text[:160]}")
            return False
        ctype = (r.headers.get("content-type") or "").lower()
        if "application/json" in ctype:
            b64_img = ((r.json().get("result") or {}).get("image")) or ""
            if not b64_img:
                return False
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
            print("Cloudflare AI horror background generated!")
            return True
        finally:
            if os.path.exists(tmp_raw):
                os.remove(tmp_raw)
    except Exception as e:
        print(f"Cloudflare AI thumbnail warning ({str(e)[:120]}), falling back to video frame...")
        return False


def _split_balanced_two_lines(draw, text, si_font, en_font):
    """Split text into 2 visually balanced lines (no ugly 1-word orphan)."""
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
        score = max(w1, w2) + abs(w1 - w2) * 0.35
        if score < best_score:
            best_score = score
            best_pair = [l1, l2]
    return best_pair or [text.strip()]


def _fit_balanced_thumb_lines(draw, text, si_path, en_path, max_width, start_size=56, min_size=34):
    """
    Auto-fit the ENTIRE Sinhala caption onto 1 or 2 balanced lines without EVER dropping
    or truncating a single word!
    """
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        clean = "භයානක අභිරහස් කතාව!"

    for size in range(start_size, min_size - 1, -2):
        try:
            si_f = ImageFont.truetype(si_path, size)
            en_f = ImageFont.truetype(en_path, max(24, size - 2))
        except Exception:
            si_f = en_f = ImageFont.load_default()
            return [clean], si_f, en_f, size

        if _measure_mixed_width(draw, clean, si_f, en_f) <= max_width:
            return [clean], si_f, en_f, size

        pair = _split_balanced_two_lines(draw, clean, si_f, en_f)
        if all(_measure_mixed_width(draw, ln, si_f, en_f) <= max_width for ln in pair):
            return pair, si_f, en_f, size

    try:
        si_f = ImageFont.truetype(si_path, min_size)
        en_f = ImageFont.truetype(en_path, max(22, min_size - 2))
    except Exception:
        si_f = en_f = ImageFont.load_default()
    return _split_balanced_two_lines(draw, clean, si_f, en_f), si_f, en_f, min_size


def _draw_mixed_line(draw, x_start, y, text, si_font, en_font, fill, stroke_w=0, stroke_fill=(0, 0, 0, 255)):
    """Draw a line containing both Sinhala and ASCII/English runs with zero tofu boxes."""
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


def _extract_scp_code(orig_title, yt_title):
    for t in (orig_title or "", yt_title or ""):
        m = re.search(r"SCP[\s\-]*(\d{2,5})", t, flags=re.IGNORECASE)
        if m:
            return "SCP", m.group(1)
    return "SCP", "FILE"


def make_thumb(video, thumb_path, title="භයානක අභිරහස් කතාව", orig_title=None, thumb_hook=None, story_context=""):
    """
    Generate a High-CTR (6-10%+) Full-Bleed 1280x720 Sri Lankan Horror YouTube Thumbnail:
    - 100% full-bleed cinematic artwork (ZERO black top bar chopping off the subject!)
    - Smooth left-side dark gradient scrim so the subject on the right stays vivid & bright
    - Compact, sleek crimson 'SCP-XXXX' pill badge at top-left (no giant distracting circle)
    - HUGE, bold 2-5 word Sinhala hook on the left (72-90px, white + electric yellow, thick black stroke)
    - ZERO cluttered English subtitles or redundant bottom bars
    """
    w, h = 1280, 720
    raw_bg = thumb_path + "_raw_bg.jpg"

    art_seed = f"{orig_title or title} - {story_context[:260]}" if story_context else (orig_title or title)
    got_cf_bg = generate_cf_horror_bg(art_seed, raw_bg)

    if not got_cf_bg:
        dur = media_duration(video)
        t1 = min(max(dur * 0.35, 1.0), max(dur - 1.0, 0.5))
        run(
            [
                "ffmpeg", "-y", "-ss", f"{t1:.2f}", "-i", video,
                "-frames:v", "1", "-update", "1",
                "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},eq=contrast=1.20:saturation=1.18:brightness=0.02",
                "-q:v", "2", raw_bg,
            ],
            timeout=120,
        )

    try:
        # 1. Full-bleed crisp high-contrast artwork across entire 1280x720 canvas
        art_im = Image.open(raw_bg).convert("RGB")
        scale = max(w / art_im.width, h / art_im.height)
        nw, nh = int(round(art_im.width * scale)), int(round(art_im.height * scale))
        art_im = art_im.resize((nw, nh), Image.LANCZOS)
        left = (nw - w) // 2
        top = (nh - h) // 2
        art_im = art_im.crop((left, top, left + w, top + h))
        art_im = ImageEnhance.Contrast(art_im).enhance(1.16)
        art_im = ImageEnhance.Color(art_im).enhance(1.12)
        art_im = ImageEnhance.Sharpness(art_im).enhance(1.22)
        canvas = art_im.convert("RGBA")

        # 2. Smooth left-to-right dark gradient scrim for ultra-clean text readability
        scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        grad_end = int(w * 0.62)
        for x in range(grad_end):
            ratio = 1.0 - (x / float(grad_end))
            alpha = int(225 * (ratio ** 1.35))
            sd.line([(x, 0), (x, h)], fill=(6, 6, 10, alpha))
        # Subtle dark bottom-left glow
        for y in range(h - 90, h):
            a = int(110 * ((y - (h - 90)) / 90.0))
            sd.line([(0, y), (w, y)], fill=(6, 6, 10, a))
        canvas = Image.alpha_composite(canvas, scrim)

        d = ImageDraw.Draw(canvas)
        sinhala_fonts = [
            "/usr/share/fonts/truetype/noto/NotoSansSinhala-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansSinhala-Regular.ttf",
            FONT_PATH,
        ]
        en_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            FONT_PATH,
        ]
        si_path = next((p for p in sinhala_fonts if os.path.exists(p)), FONT_PATH)
        en_path = next((p for p in en_candidates if os.path.exists(p)), FONT_PATH)

        # 3. Compact, Sleek Crimson SCP Pill Badge (Top-Left)
        scp_top, scp_num = _extract_scp_code(orig_title, title)
        badge_str = f"{scp_top}-{scp_num}" if scp_num != "FILE" else "DARK FILES"
        try:
            badge_font = ImageFont.truetype(en_path, 42)
        except Exception:
            badge_font = ImageFont.load_default()

        bx, by = 46, 42
        bb = d.textbbox((0, 0), badge_str, font=badge_font)
        bw = (bb[2] - bb[0]) + 46
        bh = (bb[3] - bb[1]) + 24
        # Drop shadow
        d.rounded_rectangle([bx + 4, by + 5, bx + bw + 4, by + bh + 5], radius=12, fill=(0, 0, 0, 170))
        d.rounded_rectangle(
            [bx, by, bx + bw, by + bh],
            radius=12,
            fill=(208, 16, 26, 255),
            outline=(255, 255, 255, 235),
            width=3,
        )
        d.text((bx + 23, by + 8), badge_str, font=badge_font, fill=(255, 255, 255, 255))

        # 4. HUGE High-Contrast 2-5 Word Sinhala Hook on Left (max mobile legibility!)
        clean_si = _clean_thumb_caption(re.sub(r"#\S+", "", (thumb_hook or title or "")).split("|")[0])
        if not clean_si:
            clean_si = "මේක දැක්කොත් ඉවරයි!"

        text_x = 46
        text_max_w = 640

        # Auto-fit across 2-3 bold stacked lines at HUGE font sizes (88px down to 54px)
        best_lines = None
        best_si_f = best_en_f = ImageFont.load_default()
        best_sz = 64
        words = clean_si.split()
        for sz in range(88, 52, -4):
            try:
                si_f = ImageFont.truetype(si_path, sz)
                en_f = ImageFont.truetype(en_path, max(36, sz - 4))
            except Exception:
                break
            # Word-wrap into <= 3 punchy lines
            wrapped = []
            cur = ""
            for wd_tok in words:
                cand = f"{cur} {wd_tok}".strip()
                if cur and _measure_mixed_width(d, cand, si_f, en_f) > text_max_w:
                    wrapped.append(cur)
                    cur = wd_tok
                else:
                    cur = cand
            if cur:
                wrapped.append(cur)
            if len(wrapped) <= 3 and all(_measure_mixed_width(d, ln, si_f, en_f) <= text_max_w for ln in wrapped):
                best_lines, best_si_f, best_en_f, best_sz = wrapped, si_f, en_f, sz
                break

        if not best_lines:
            best_lines, best_si_f, best_en_f, best_sz = _fit_balanced_thumb_lines(
                d, clean_si, si_path, en_path, max_width=text_max_w, start_size=60, min_size=44
            )

        line_gap = int(best_sz * 1.28)
        block_h = line_gap * len(best_lines)
        # Center vertically below the top-left badge
        y_start = max(by + bh + 38, (h - block_h) // 2 + 24)

        for idx_ln, ln in enumerate(best_lines):
            # Final punchline line in vivid electric yellow; earlier lines crisp pure white
            is_punch = (idx_ln == len(best_lines) - 1)
            fill_col = (255, 224, 30, 255) if is_punch else (255, 255, 255, 255)
            # Soft drop shadow + thick 6px black outline for instant mobile pop
            _draw_mixed_line(d, text_x + 5, y_start + 6, ln, best_si_f, best_en_f, fill=(0, 0, 0, 210), stroke_w=6, stroke_fill=(0, 0, 0, 210))
            _draw_mixed_line(d, text_x, y_start, ln, best_si_f, best_en_f, fill=fill_col, stroke_w=6, stroke_fill=(0, 0, 0, 255))
            y_start += line_gap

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


# ==================================================================
# Publisher 2: PublishQ API (1-Key YouTube Auto-Upload up to 4 GB)
# ==================================================================
def _pq_trim_tags(tags, max_total_chars=450):
    clean_tags = []
    total = 0
    for t in tags or []:
        s = str(t).replace("<", "").replace(">", "").strip()
        if not s:
            continue
        cost = len(s) + (2 if " " in s else 0) + (1 if clean_tags else 0)
        if total + cost > max_total_chars:
            break
        clean_tags.append(s)
        total += cost
    return clean_tags


def _pq_upload_media(file_path, content_type, headers):
    """Upload video (up to 4 GB via signed storage URL) or image to PublishQ media API."""
    file_size = os.path.getsize(file_path)
    filename = os.path.basename(file_path)
    base = "https://publishq.com/api/v1"

    if content_type.startswith("video/") or file_size > 20 * 1024 * 1024:
        init_res = requests.post(
            f"{base}/media/uploads",
            headers={**headers, "Content-Type": "application/json"},
            json={"filename": filename, "contentType": content_type, "fileSize": file_size},
            timeout=60,
        )
        if init_res.status_code in (200, 201):
            init_data = init_res.json()
            media_id = init_data.get("id") or init_data.get("mediaId") or (init_data.get("data") or {}).get("id")
            upload_url = init_data.get("uploadUrl") or (init_data.get("data") or {}).get("uploadUrl")
            if media_id and upload_url:
                print(f" - Streaming {filename} ({file_size / (1024 * 1024):.1f} MB) to PublishQ storage...")
                with open(file_path, "rb") as f:
                    put_res = requests.put(
                        upload_url,
                        data=f,
                        headers={"Content-Type": content_type},
                        timeout=1800,
                    )
                    if put_res.status_code not in (200, 201, 204):
                        raise Exception(f"PublishQ storage PUT failed ({put_res.status_code}): {put_res.text[:200]}")
                return media_id
        if file_size > 95 * 1024 * 1024:
            raise Exception(f"PublishQ /media/uploads failed ({init_res.status_code}): {init_res.text[:250]}")

    with open(file_path, "rb") as f:
        res = requests.post(
            f"{base}/media",
            headers=headers,
            files={"file": (filename, f, content_type)},
            timeout=600,
        )
    if res.status_code not in (200, 201):
        raise Exception(f"PublishQ media upload failed ({res.status_code}): {res.text[:250]}")
    data = res.json()
    media_id = data.get("id") or data.get("mediaId") or (data.get("data") or {}).get("id")
    if not media_id:
        raise Exception(f"PublishQ media upload returned no id: {str(data)[:200]}")
    return media_id


def upload_to_publishq(video_path, thumb_path, yt_title, yt_desc, yt_tags):
    if not PUBLISHQ_API_KEY:
        print("PUBLISHQ_API_KEY not set — skipping PublishQ YouTube upload.")
        return None

    print("Uploading long video to YouTube via PublishQ API...")
    base = "https://publishq.com/api/v1"
    headers = {"Authorization": f"Bearer {PUBLISHQ_API_KEY}"}

    account_id = PUBLISHQ_ACCOUNT_ID
    if not account_id:
        acc_res = requests.get(f"{base}/accounts", headers=headers, params={"platform": "YOUTUBE"}, timeout=30)
        if acc_res.status_code != 200:
            raise Exception(f"PublishQ /accounts failed ({acc_res.status_code}): {acc_res.text[:250]}")
        acc_json = acc_res.json()
        accounts = acc_json.get("accounts") if isinstance(acc_json, dict) else acc_json
        if not accounts and isinstance(acc_json, dict):
            accounts = acc_json.get("data") or []
        yt_acc = next(
            (a for a in (accounts or []) if str(a.get("platform", "")).upper() == "YOUTUBE"),
            (accounts[0] if accounts else None),
        )
        if not yt_acc or not yt_acc.get("id"):
            raise Exception("No connected YouTube channel found in PublishQ! Connect YouTube under All Accounts.")
        account_id = yt_acc["id"]
        print(f" - PublishQ YouTube channel: {yt_acc.get('platformName') or yt_acc.get('platformUsername') or account_id}")

    video_media_id = _pq_upload_media(video_path, "video/mp4", headers)
    thumb_media_id = None
    if thumb_path and os.path.exists(thumb_path):
        try:
            thumb_media_id = _pq_upload_media(thumb_path, "image/jpeg", headers)
            print(" - Custom thumbnail uploaded to PublishQ!")
        except Exception as te:
            print(f"PublishQ thumbnail upload note (video will still publish): {str(te)[:140]}")

    safe_title = _sanitize_youtube_text(yt_title, 99)
    safe_desc = _sanitize_youtube_text(yt_desc, 4950)
    yt_settings = {
        "description": safe_desc,
        "privacyStatus": YOUTUBE_PRIVACY or "public",
        "categoryId": YOUTUBE_CATEGORY_ID or "24",
        "tags": _pq_trim_tags(yt_tags),
        "madeForKids": False,
    }
    if thumb_media_id:
        yt_settings["thumbnailMediaId"] = thumb_media_id

    payload = {
        "content": safe_title,
        "mediaIds": [video_media_id],
        "accounts": [
            {
                "accountId": account_id,
                "platformSpecificSettings": yt_settings,
            }
        ],
        "publishNow": True,
    }
    post_res = requests.post(
        f"{base}/posts",
        headers={**headers, "Content-Type": "application/json"},
        json=payload,
        timeout=120,
    )
    if post_res.status_code not in (200, 201, 202):
        raise Exception(f"PublishQ /posts failed ({post_res.status_code}): {post_res.text[:300]}")

    post_data = post_res.json()
    post_id = post_data.get("id") or (post_data.get("data") or {}).get("id") or "created"
    print(f"PublishQ YouTube upload triggered successfully! Post ID: {post_id}")
    return post_id


# ==================================================================
# Publisher 3: YouTube Data API v3 (Optional Direct Long Video Upload)
# ==================================================================
def upload_to_youtube_v3(video_path, thumb_path, yt_title, yt_desc, yt_tags):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        print("YouTube Data API v3 credentials not set — skipping direct YouTube API upload.")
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
# Pipeline Runner & Self-Test
# ==================================================================
def process(vid, skip_upload=False):
    with tempfile.TemporaryDirectory() as wd:
        prepare_cookies_file(wd)
        src = os.path.join(wd, "in.mp4")
        orig_title = download_video(vid, src)
        out = os.path.join(wd, "out.mp4")
        thumb = os.path.join(wd, "thumb.jpg")

        story_context = final_edit(vid, src, out, wd, title=orig_title) or ""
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

        if skip_upload:
            local_out = f"output_{vid}.mp4"
            shutil.copy2(out, local_out)
            print(f"Upload skipped (--no-upload). Saved locally to {local_out}")
            return

        sent_tg = False
        sent_pq = None
        sent_yt = None
        if TELEGRAM_CHAT_ID:
            sent_tg = upload_to_telegram(out, thumb, yt_title, yt_desc, vid)
        if PUBLISHQ_API_KEY:
            sent_pq = upload_to_publishq(out, thumb, yt_title, yt_desc, yt_tags)
        elif YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN:
            sent_yt = upload_to_youtube_v3(out, thumb, yt_title, yt_desc, yt_tags)

        if not sent_tg and not sent_pq and not sent_yt:
            raise Exception(
                "No upload destination configured! Set PUBLISHQ_API_KEY, Telegram secrets, and/or YouTube Data API v3 secrets."
            )


def run_self_test(output_video_path="test_output.mp4"):
    print("Running end-to-end offline self-test (3-Pass Continuity + Cold-Open Hook + SFX)...")
    with tempfile.TemporaryDirectory() as wd:
        src = os.path.join(wd, "sample_in.mp4")
        run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "testsrc=duration=10:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                src,
            ],
            timeout=120,
        )
        final_edit("SELFTEST001", src, output_video_path, wd, title="SCP-096 Story Continuity Test")
        dur = media_duration(output_video_path)
        size_kb = os.path.getsize(output_video_path) / 1024.0
        print(f"Self-test passed! Output: {output_video_path} ({dur:.2f}s, {size_kb:.1f} KB)")


def main():
    if "--test" in sys.argv:
        run_self_test()
        return

    skip_upload = "--no-upload" in sys.argv
    prepare_cookies_file()

    if not os.path.exists("done.txt"):
        open("done.txt", "w", encoding="utf-8").close()
    with open("done.txt", encoding="utf-8") as f:
        done = set(line.strip() for line in f if line.strip())

    channel_videos = get_popular_long_videos_from_channel()
    todo = [v for v in channel_videos if v not in done]
    if not todo:
        print("විනාඩි 30ට අඩු නව ජනප්‍රිය වීඩියෝ කිසිවක් හමු නොවීය.")
        return

    print(f"විනාඩි 30ට අඩු නව ජනප්‍රිය වීඩියෝ {len(todo)} ක් සැකසීමට ඇත.")
    success_count = 0
    for vid in todo[:MAX_TRIES]:
        if success_count >= PER_RUN:
            break
        try:
            process(vid, skip_upload=skip_upload)
            with open("done.txt", "a", encoding="utf-8") as f:
                f.write(vid + "\n")
            print(f"{vid} සාර්ථකව අවසන් කරන ලදී!")
            success_count += 1
        except Exception as e:
            print(f"{vid} failed: {e}")

    if success_count == 0:
        raise SystemExit("No video was processed successfully in this run.")


if __name__ == "__main__":
    main()
