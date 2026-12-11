```python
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
from PIL import Image, ImageDraw, ImageFont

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

# High-Retention Cold-Open Hook Settings (First 12-18 seconds trailer montage + AI hook)
ENABLE_COLD_OPEN_HOOK = os.getenv("ENABLE_COLD_OPEN_HOOK", "true").lower() == "true"
ENABLE_HOOK_OVERLAY = os.getenv("ENABLE_HOOK_OVERLAY", "true").lower() == "true"
ADD_HOOK_SFX = os.getenv("ADD_HOOK_SFX", "true").lower() == "true"
HOOK_TARGET_WORDS = int(os.getenv("HOOK_TARGET_WORDS", "38"))        # ~14-18s punchy cold-open narration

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

# YouTube Data API v3 Settings (Direct Long Video Upload)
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
                r = requests.post(endpoint, headers=headers, json=payload, timeout=55)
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
    t = re.sub(r"^(?:Part|Chapter|කොටස)\s*\d+[:.\-\s]*", "", t, flags=re.IGNORECASE | re.MULTILINE)
    for pattern, repl in _COMMON_PHONETIC_TERMS:
        t = re.sub(pattern, repl, t, flags=re.IGNORECASE)
    t = re.sub(r"\s*[—–\-]+\s*", ", ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ==================================================================
# High-Retention Cold-Open Hook Generator (First 12-18 Seconds)
# ==================================================================
def _build_full_story_digest(chapters, max_chars=3600):
    """Sample snippets from start, middle, and climax of the transcript so the hook knows the whole plot."""
    if not chapters:
        return ""
    n = len(chapters)
    per_ch = max(250, max_chars // max(n, 1))
    parts = []
    for ch in chapters:
        txt = (ch.get("text") or "").strip()
        if txt:
            parts.append(f"[{int(ch['start'])}s-{int(ch['end'])}s] {txt[:per_ch]}")
    return "\n".join(parts)[:max_chars]


def generate_cold_open_hook(chapters, title):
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

    digest = _build_full_story_digest(chapters)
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
    user_prompt = (
        f"Video Title: {title}\n\n"
        f"Full Story Transcript Highlights:\n{digest or title}\n\n"
        "Write the gripping Sinhala Cold-Open Hook JSON:"
    )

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


# ==================================================================
# Continuous Natural Sinhala Storytelling + Proofreading Engine
# ==================================================================
def group_segments_into_chapters(segments, total_video_sec, max_frames=None, target_frame_sec=None):
    """
    Split the FULL video [0, total_video_sec] into N <= 15 contiguous, non-overlapping time frames
    so BOTH the Sinhala voice narration AND the full video are cut into the exact same number of parts,
    with zero skipped footage.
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


def write_continuous_sinhala_story(chapters, title, cold_open_hook=""):
    """
    Write seamless, high-retention spoken Sinhala narration for each chronological time frame.
    Each part narrates ONLY the events in its own video timeframe [start, end], continuing naturally
    from the previous part (or from the Cold-Open Hook on Scene 1) and weaving subtle curiosity
    bridges at scene transitions so viewers stay engaged throughout the entire video.
    """
    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය යූටියුබ් භයානක හා අභිරහස් කතා (Horror / SCP Mystery) "
        "කියන දක්ෂ සිංහල කථිකයෙකි.\n\n"
        "ඉතා වැදගත් නීති:\n"
        "1. 100% නිවැරදි, පැහැදිලි, ස්වභාවික ශ්‍රී ලාංකික කථන සිංහල (Spoken Sinhala) භාවිතා කරන්න. "
        "'වුණා', 'කළා', 'තිබුණා', 'හැබැයි ඊට පස්සේ...', 'ඇත්තටම එතන වුණේ...' ලෙස මිනිසෙක් කුතුහලයෙන් කතාවක් කියන රටාවෙන් ලියන්න.\n"
        "2. මෙම කොටසේ ලබා දී ඇති ඉංග්‍රීසි පිටපතේ සිදුවීම් පමණක් අනුපිළිවෙළට විස්තර කරන්න — ඉදිරි සිදුවීම් හෝ වෙනත් කතා අනුමාන කර එකතු කරන්න එපා (වීඩියෝවේ පෙනෙන දර්ශන සමඟ හරියටම ගැළපීමට මෙය අත්‍යවශ්‍යයි).\n"
        "3. ප්‍රේක්ෂකයා දිගටම ඇද බැඳ තබාගැනීමට (High Retention), කම්මැලි පැහැදිලි කිරීම් වෙනුවට දර්ශනය ඇස් ඉස්සරහ මැවෙන විදියට කියන්න. "
        "අවසාන දර්ශනය නොවන සෑම කොටසකම අවසාන වාක්‍යය ඊළඟ දර්ශනය ගැන සියුම් කුතුහලයක් (Open Loop) ඉතිරි කරමින් අවසන් කරන්න.\n"
        "4. ඉංග්‍රීසි අකුරු (A-Z) සහ ඉලක්කම් (0-9) කිසිසේත්ම භාවිතා කරන්න එපා! "
        "සෑම ඉංග්‍රීසි නමක්ම, SCP අංකයක්ම, සහ ඉලක්කමක්ම සිංහල උච්චාරණයෙන්ම ලියන්න.\n"
        "5. ඉල්ලා ඇති වචන ගණනට (target words) ඉතා ආසන්නව ලියන්න — ඕනෑවට වඩා කෙටි හෝ දිග කරන්න එපා.\n"
        "6. Patreon, Sponsor, Merch, Dr. Bob subscribe වැනි ප්‍රචාරණ කොටස් ඉවත් කරන්න.\n"
        "7. ඉමෝජි, තරු ලකුණු (*), මාතෘකා, හෝ වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා."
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
            flow_note = (
                f"පෙර දර්ශනය අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "නැවත හැඳින්වීමක් නැතුව එතැනින්ම මේ දර්ශනයේ සිදුවීම් ස්වභාවිකව ඉදිරියට කියන්න. "
                "මෙම කොටසේ අවසාන වාක්‍යය ඊළඟ දර්ශනය බලන්න හිතෙන සියුම් කුතුහලයකින් අවසන් කරන්න."
            )

        src_text = ch["text"][:5000] if ch["text"] else f"Describe the eerie visual moment in: {title}"
        user_prompt = (
            f"Video Title: {title}\n"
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

    # Synthesize subtle heartbeat pulse + rising tension sweep + deep bass boom purely via FFmpeg
    # Keep volume low so Sinhala voiceover stays crystal-clear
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
        "3. වචන 4 සිට 7 දක්වා කෙටි, තියුණු, ස්වභාවික කථන සිංහල වාක්‍යයක් පමණක් ලියන්න (උපරිම අකුරු 48).\n"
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
    # Subtle cinematic letterbox bars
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

    # Top-left pulsing-style REC badge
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
    # Red recording dot
    d.ellipse([bx + 12, by + bh // 2 - 6, bx + 24, by + bh // 2 + 6], fill=(235, 32, 42, 255))
    d.text((bx + 32, by + 8), badge_text, font=badge_font, fill=(245, 245, 248, 255))

    # Bottom-center punchy Sinhala teaser pill
    clean_banner = _clean_thumb_caption(hook_banner)
    if clean_banner:
        max_w = int(w * 0.84)
        start_sz = 36 if w >= 1000 else 28
        min_sz = 22
        used_si = used_en = ImageFont.load_default()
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

    # Choose 3-5 fast teaser cuts depending on hook length (each ~2.8-3.6s)
    num_cuts = max(3, min(5, int(round(t_dur / 3.2))))
    xf_d = 0.22
    # Each clip needs extra xf_d overlap so total xfade duration == t_dur
    clip_len = (t_dur + xf_d * (num_cuts - 1)) / num_cuts
    clip_len = max(0.8, clip_len)

    # Pick exciting timestamps from middle/climax of the source video (avoiding boring 0s intro)
    ratios = [0.22, 0.42, 0.62, 0.78, 0.88][:num_cuts]
    max_start = max(0.0, total_dur - clip_len - 0.1)

    v_inputs = []
    filter_parts = []
    for k, ratio in enumerate(ratios):
        s_pos = min(max_start, max(0.0, total_dur * ratio))
        src_len = min(clip_len, max(0.5, total_dur - s_pos))
        v_inputs += ["-ss", f"{s_pos:.3f}", "-t", f"{src_len:.3f}", "-i", video]
        # Slight speed-up (1.08x) or gentle tpad if source video is very short (e.g. 10s self-test)
        pad_extra = max(0.0, clip_len - src_len + 0.15)
        tpad_str = f",tpad=stop_mode=clone:stop_duration={pad_extra:.2f}" if pad_extra > 0.02 else ""
        filter_parts.append(
            f"[{k}:v]setpts=PTS-STARTPTS,fps=30,{base_scale}{tpad_str},"
            f"trim=duration={clip_len:.3f},setpts=PTS-STARTPTS,format=yuv420p[h{k}]"
        )

    # Chain clips with horror-trailer fadeblack xfade transitions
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
    filter_parts.append(
        f"[hbase][{hook_ov_idx}:v]overlay=0:0[hov]"
    )
    filter_parts.append(
        f"[hov][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
    )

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
    High-Retention Cold-Open + Zero-Silence Continuous-Voice & Speed-Balanced Full-Video Engine:
    1. Splits the full video into N <= 15 contiguous time frames.
    2. Builds an explosive 12-18s Cold-Open Hook (dramatic montage cuts from the climax +
       curiosity-gap Sinhala hook voice + tension riser/impact SFX + REC/Sinhala overlay).
    3. Generates continuous Sinhala narration with subtle open-loop bridges for all N frames.
    4. Speed-balances every frame to match its exact voice window with ZERO silence gaps.
    """
    print(f"Editing video ({VIDEO_MODE} mode, Cold-Open Hook + <= {MAX_TIME_FRAMES} Frames Speed Sync)...")
    dur = media_duration(video)
    if dur <= 0:
        raise Exception("Could not read video duration.")

    w, h = (720, 1280) if VIDEO_MODE == "vertical" else (1280, 720)
    wm_path = os.path.join(wd, "watermark.png")
    make_watermark_overlay(wm_path, w, h)

    # 1. Fetch timestamped transcript & split FULL video into <= 15 contiguous time frames
    segments = fetch_youtube_transcript(vid, wd)
    if not segments:
        segments = transcribe_long_audio_groq(video, wd)

    chapters = group_segments_into_chapters(
        segments, dur, max_frames=MAX_TIME_FRAMES, target_frame_sec=TARGET_FRAME_SEC
    )
    print(f"Full video ({dur:.1f}s) split into {len(chapters)} time frames (max {MAX_TIME_FRAMES}).")

    # 2. Generate High-Retention Cold-Open Hook (replaces boring static intro!)
    use_cold_open = ENABLE_COLD_OPEN_HOOK and dur >= 8.0
    cold_open_narration = ""
    cold_open_banner = ""
    if use_cold_open:
        print("Generating video-specific Cold-Open Hook for maximum viewer retention...")
        cold_open_narration, cold_open_banner = generate_cold_open_hook(chapters, title)

    print("Writing continuous high-retention Sinhala story...")
    story_chapters = write_continuous_sinhala_story(
        chapters, title, cold_open_hook=cold_open_narration
    )
    if story_chapters:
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

    # 3. Synthesize Cold-Open Hook audio + SFX + Dramatic Teaser Montage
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

    # 4. Synthesize Main Story Chapter Audio
    for idx, ch_script in enumerate(story_chapters):
        ch_mp3 = os.path.join(wd, f"scene_audio_{idx:02d}.mp3")
        synthesize_chapter_audio(ch_script, ch_mp3, wd, prefix=f"sc{idx:02d}")
        a_dur = max(media_duration(ch_mp3), 0.5)
        voice_clips.append(ch_mp3)
        voice_durs.append(a_dur)

    # 5. Build ONE uninterrupted continuous master audio track across hook + full video
    master_aac = os.path.join(wd, "master_audio.m4a")
    master_audio_dur = _build_continuous_master_audio(voice_clips, master_aac, wd, xfade_sec=xfade_sec)

    # 6. Render each full video part speed-adjusted to match its exact voice window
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

    # 7. Seamlessly concatenate cold-open montage + all speed-balanced video parts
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

    # 8. Mux joined video + uninterrupted continuous master audio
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
        f"Cold-Open + {num_frames} story frames speed-balanced & muxed! "
        f"Video: {final_dur:.2f}s | Audio: {master_audio_dur:.2f}s (ZERO silence gaps)."
    )
    full_context = (f"{cold_open_narration} " if cold_open_narration else "") + " ".join(story_chapters)
    return full_context[:2400]


def generate_cf_horror_bg(orig_title, out_path):
    """
    Generate a dramatic, text-free 1280x720 horror thumbnail background via Cloudflare Workers AI
    (@cf/black-forest-labs/flux-1-schnell, free daily tier).
    """
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False

    img_prompt = (
        f"Ultra-detailed dark cinematic horror illustration inspired by {orig_title}, "
        "eerie shadowy monster silhouette in a dimly lit abandoned laboratory corridor, "
        "dramatic red and cold cyan volumetric lighting, intense suspenseful atmosphere, "
        "high contrast YouTube thumbnail composition, 16:9 widescreen, clean composition, "
        "strictly no text, no letters, no logos, no watermarks"
    )
    try:
        ai_p = ai_generate(
            "Write a single vivid English image-generation prompt (under 55 words) for a terrifying, "
            "high-CTR YouTube horror thumbnail artwork inspired by the given SCP/mystery video title. "
            "Focus on dramatic lighting, eerie shadows, and cinematic composition. "
            "MUST end with: '16:9 widescreen, no text, no letters, no watermarks'. Output ONLY the prompt.",
            f"Video title: {orig_title}",
            max_tokens=160,
        )
        if ai_p and len(ai_p) > 20:
            img_prompt = ai_p.strip()
    except Exception:
        pass

    print("Generating AI horror thumbnail artwork via Cloudflare Workers AI (flux-1-schnell)...")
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
    Generate a high-CTR 1280x720 Sri Lankan SCP YouTube Thumbnail:
    - Top solid dark header band with auto-fitted, balanced 2-line Sinhala viral hook
    - Clean red-accented English SCP subtitle beneath the Sinhala hook
    - Iconic giant crimson red circle badge on top-left ('SCP' + number) with white outline
    - Bottom 70% cinematic artwork (Cloudflare FLUX AI artwork OR video-frame horror collage)
    - Bottom-center black hook bar for maximum mobile readability
    """
    w, h = 1280, 720
    header_h = 224
    art_h = h - header_h
    raw_bg = thumb_path + "_raw_bg.jpg"
    raw_frame2 = thumb_path + "_raw_f2.jpg"

    art_seed = f"{orig_title or title} - {story_context[:260]}" if story_context else (orig_title or title)
    got_cf_bg = generate_cf_horror_bg(art_seed, raw_bg)

    if not got_cf_bg:
        dur = media_duration(video)
        t1 = min(15.0, max(dur * 0.25, 0.5))
        t2 = min(max(dur * 0.65, t1 + 1.0), max(dur - 1.0, 0.5))
        run(
            [
                "ffmpeg", "-y", "-ss", f"{t1:.2f}", "-i", video,
                "-frames:v", "1", "-update", "1",
                "-vf", f"scale={w}:{art_h}:force_original_aspect_ratio=increase,crop={w}:{art_h},eq=contrast=1.18:saturation=1.15:brightness=-0.04",
                "-q:v", "2", raw_bg,
            ],
            timeout=120,
        )
        try:
            run(
                [
                    "ffmpeg", "-y", "-ss", f"{t2:.2f}", "-i", video,
                    "-frames:v", "1", "-update", "1",
                    "-vf", "scale=360:360:force_original_aspect_ratio=increase,crop=360:360,eq=contrast=1.22:saturation=1.1",
                    "-q:v", "2", raw_frame2,
                ],
                timeout=120,
            )
        except Exception:
            pass

    try:
        canvas = Image.new("RGBA", (w, h), (5, 5, 7, 255))
        art_im = Image.open(raw_bg).convert("RGBA")
        scale = max(w / art_im.width, art_h / art_im.height)
        nw, nh = int(round(art_im.width * scale)), int(round(art_im.height * scale))
        art_im = art_im.resize((nw, nh), Image.LANCZOS)
        left = (nw - w) // 2
        top = (nh - art_h) // 2
        art_im = art_im.crop((left, top, left + w, top + art_h))

        vig = Image.new("RGBA", (w, art_h), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vig)
        for y in range(0, 52):
            a = int(200 * (1.0 - y / 52.0))
            vd.line([(0, y), (w, y)], fill=(5, 5, 7, a))
        art_im = Image.alpha_composite(art_im, vig)
        canvas.paste(art_im, (0, header_h))

        if os.path.exists(raw_frame2) and not got_cf_bg:
            try:
                ins = Image.open(raw_frame2).convert("RGBA").resize((240, 240), Image.LANCZOS)
                mask = Image.new("L", (240, 240), 0)
                ImageDraw.Draw(mask).ellipse([0, 0, 239, 239], fill=255)
                ring_x, ring_y = 290, 415
                d_tmp = ImageDraw.Draw(canvas)
                d_tmp.ellipse([ring_x - 6, ring_y - 6, ring_x + 246, ring_y + 246], fill=(245, 245, 245, 235))
                canvas.paste(ins, (ring_x, ring_y), mask)
            except Exception:
                pass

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

        try:
            en_sub_font = ImageFont.truetype(en_path, 30)
            circle_top_font = ImageFont.truetype(en_path, 76)
            circle_num_font = ImageFont.truetype(en_path, 86)
            bar_si_font = ImageFont.truetype(si_path, 32)
            bar_en_font = ImageFont.truetype(en_path, 30)
        except Exception:
            en_sub_font = circle_top_font = circle_num_font = bar_si_font = bar_en_font = ImageFont.load_default()

        # 1. Giant Iconic Red SCP Circle Badge
        cx, cy, rad = 165, 165, 145
        d.ellipse([cx - rad + 5, cy - rad + 7, cx + rad + 5, cy + rad + 7], fill=(0, 0, 0, 180))
        d.ellipse(
            [cx - rad, cy - rad, cx + rad, cy + rad],
            fill=(198, 12, 18, 255),
            outline=(255, 255, 255, 235),
            width=4,
        )
        scp_top, scp_num = _extract_scp_code(orig_title, title)
        tb1 = d.textbbox((0, 0), scp_top, font=circle_top_font)
        tb2 = d.textbbox((0, 0), scp_num, font=circle_num_font)
        w1, h1 = tb1[2] - tb1[0], tb1[3] - tb1[1]
        w2, h2 = tb2[2] - tb2[0], tb2[3] - tb2[1]
        d.text((cx - w1 // 2, cy - h1 - 12), scp_top, font=circle_top_font, fill=(255, 255, 255, 255))
        d.text((cx - w2 // 2, cy + 6), scp_num, font=circle_num_font, fill=(255, 255, 255, 255))

        # 2. Top-Right Auto-Fitted Balanced Sinhala Viral Hook
        right_x0, right_x1 = 335, w - 35
        right_w = right_x1 - right_x0
        clean_si = _clean_thumb_caption(re.sub(r"#\S+", "", (thumb_hook or title or "")).split("|")[0])
        if not clean_si:
            clean_si = "මේ භයානක අභිරහස දැනගත්තොත් පුදුම වෙයි!"

        lines, si_head_font, en_head_font, used_sz = _fit_balanced_thumb_lines(
            d, clean_si, si_path, en_path, max_width=right_w - 24, start_size=56, min_size=34
        )
        line_gap = int(used_sz * 1.28)
        block_h = line_gap * len(lines)
        avail_h = header_h - 56
        y_head = max(12, 10 + (avail_h - block_h) // 2)

        for idx_ln, ln in enumerate(lines):
            lw = _measure_mixed_width(d, ln, si_head_font, en_head_font)
            lx = right_x0 + max(0, (right_w - lw) // 2)
            text_fill = (255, 255, 255, 255) if (idx_ln == 0 and len(lines) > 1) else (255, 218, 42, 255)
            _draw_mixed_line(d, lx + 3, y_head + 3, ln, si_head_font, en_head_font, fill=(0, 0, 0, 220))
            _draw_mixed_line(d, lx, y_head, ln, si_head_font, en_head_font, fill=text_fill)
            y_head += line_gap

        # 3. Clean Uppercase English Subtitle
        sub_en = re.sub(r"[^A-Za-z0-9\s\-:\.'!?]", "", orig_title or "").strip().upper()
        if len(sub_en) > 38:
            sub_en = sub_en[:37].rsplit(" ", 1)[0]
        if not sub_en:
            sub_en = "SINHALA HORROR STORY"
        sb = d.textbbox((0, 0), sub_en, font=en_sub_font)
        sw = sb[2] - sb[0]
        sx = right_x0 + max(0, (right_w - sw) // 2)
        d.text((sx, header_h - 46), sub_en, font=en_sub_font, fill=(235, 78, 72, 255))

        # 4. Bottom-Center Black Hook Strip
        hook_text = f"{scp_top} {scp_num} සම්පූර්ණ සිංහල කතාව"
        hw = _measure_mixed_width(d, hook_text, bar_si_font, bar_en_font)
        pad_x = 34
        bar_w = min(w - 160, hw + pad_x * 2)
        bx0 = max(40, (w - bar_w) // 2 - 45)
        by0 = h - 72
        d.rounded_rectangle([bx0, by0, bx0 + bar_w, h - 14], radius=8, fill=(0, 0, 0, 232))
        _draw_mixed_line(
            d,
            bx0 + max(12, (bar_w - hw) // 2),
            by0 + 7,
            hook_text,
            bar_si_font,
            bar_en_font,
            fill=(255, 255, 255, 255),
        )

        canvas.convert("RGB").save(thumb_path, "JPEG", quality=94)
    finally:
        for tmp_f in (raw_bg, raw_frame2):
            if os.path.exists(tmp_f):
                os.remove(tmp_f)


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
        sent_yt = None
        if TELEGRAM_CHAT_ID:
            sent_tg = upload_to_telegram(out, thumb, yt_title, yt_desc, vid)
        if YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN:
            sent_yt = upload_to_youtube_v3(out, thumb, yt_title, yt_desc, yt_tags)
        if not sent_tg and not sent_yt:
            raise Exception(
                "No upload destination configured! Set Telegram secrets and/or YouTube Data API v3 secrets."
            )


def run_self_test(output_video_path="test_output.mp4"):
    print("Running end-to-end offline self-test (including Cold-Open Hook montage & SFX)...")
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
        final_edit("SELFTEST001", src, output_video_path, wd, title="SCP-096 Cold-Open Hook Test")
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
```
