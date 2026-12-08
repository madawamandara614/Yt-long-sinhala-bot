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
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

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

# Tighter Sentence-Aligned Scene Sync Settings (Natural 0.72x - 1.38x speed — ZERO cartoon fast-forward!)
MAX_TIME_FRAMES = max(1, min(20, int(os.getenv("MAX_TIME_FRAMES", "18"))))
TARGET_FRAME_SEC = float(os.getenv("TARGET_FRAME_SEC", "48.0"))      # Tighter ~45-55s scenes for pinpoint sync
MIN_VIDEO_SPEED = float(os.getenv("MIN_VIDEO_SPEED", "0.72"))        # Smooth atmospheric slow floor (no freezes)
MAX_VIDEO_SPEED = float(os.getenv("MAX_VIDEO_SPEED", "1.38"))        # Natural cinematic speed cap (no cartoon speed)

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
        "gemini-3.6-flash,gemini-3.8-flash,gemini-3.5-flash-lite,gemini-2.5-flash",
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
GEMINI_TTS_VOICE = os.getenv("GEMINI_TTS_VOICE", "Charon").strip()
GEMINI_TTS_STYLE = os.getenv(
    "GEMINI_TTS_STYLE",
    "Clear, deep, calm, suspenseful Sinhala male horror storyteller with crystal-clear pronunciation, natural breathing pauses, and smooth human emotional pacing",
).strip()
TTS_ENGINE = os.getenv("TTS_ENGINE", "gemini").strip().lower()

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

# Edge-TTS Fallback Settings (si-LK-SameeraNeural)
VOICE = os.getenv("TTS_VOICE", "si-LK-SameeraNeural").strip()
VOICE_PITCH = os.getenv("TTS_PITCH", "-1Hz").strip()
VOICE_RATE = os.getenv("TTS_RATE", "-2%").strip()
SPOOKY_AUDIO_FX = os.getenv("SPOOKY_AUDIO_FX", "true").lower() == "true"
ADD_DARK_AMBIENCE = os.getenv("ADD_DARK_AMBIENCE", "true").lower() == "true"

WORDS_PER_SECOND = float(os.getenv("WORDS_PER_SECOND", "2.15"))
CHAPTER_PAUSE_SEC = float(os.getenv("CHAPTER_PAUSE_SEC", "0.18"))    # Natural human breath between scenes

# Empty by default so Frame 1 opens directly with a viral 15s cold-open hook
INTRO_TEXT = os.getenv("INTRO_TEXT", "").strip()
OUTRO_TEXT = os.getenv(
    "OUTRO_TEXT",
    "ඉතින් මේ අභිරහස් කතාව ගැන ඔයාලට මොකද හිතෙන්නේ? පහළින් කමෙන්ට් කරලා, තවත් මේ වගේ භයානක කතා අහන්න අපිව සබ්ස්ක්‍රයිබ් කරලා එකතු වෙන්න.",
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
                check=True, timeout=30,
            )
            os.chmod(wgcf_bin, 0o755)

        if not os.path.exists(wp_bin):
            wp_tar = os.path.join(warp_dir, "wireproxy.tar.gz")
            subprocess.run(
                [
                    "curl", "-fsSL", "-o", wp_tar,
                    "https://github.com/pufferffish/wireproxy/releases/download/v1.0.9/wireproxy_linux_amd64.tar.gz",
                ],
                check=True, timeout=30,
            )
            subprocess.run(["tar", "-xzf", wp_tar, "-C", warp_dir], check=True, timeout=15)
            os.chmod(wp_bin, 0o755)

        acct_toml = os.path.join(warp_dir, "wgcf-account.toml")
        prof_conf = os.path.join(warp_dir, "wgcf-profile.conf")
        if not os.path.exists(acct_toml):
            subprocess.run(
                [wgcf_bin, "register", "--accept-tos"],
                cwd=warp_dir, check=True, timeout=25,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        subprocess.run(
            [wgcf_bin, "generate"],
            cwd=warp_dir, check=True, timeout=20,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        with open(prof_conf, "r", encoding="utf-8") as f:
            conf_text = f.read()
        if "[Socks5]" not in conf_text:
            with open(prof_conf, "a", encoding="utf-8") as f:
                f.write("\n[Socks5]\nBindAddress = 127.0.0.1:1080\n")

        subprocess.Popen(
            [wp_bin, "-c", prof_conf],
            cwd=warp_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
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
                url, params=params, headers=headers, proxies=proxies,
                impersonate="chrome120", timeout=timeout,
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
            capture_output=True, text=True, check=True, timeout=60,
        ).stdout
        return float(json.loads(out)["format"]["duration"])
    except Exception:
        return 0.0


def silent_audio(path, seconds=0.4):
    sec = max(float(seconds), 0.05)
    run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"anullsrc=r=44100:cl=stereo:d={sec:.3f}",
            "-c:a", "libmp3lame", "-b:a", "192k", path,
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
                    print(f"  - {top['id']} | {top['views']:,} views | {mins}:{secs:02d} | {top['title'][:55]}")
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
                    "-ac", "1", "-ar", "16000", "-b:a", "48k", part_mp3,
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
                        print(f"   [AI Engine: Gemini {model}]")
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
                "temperature": 0.65,
                "max_tokens": max_tokens,
            }
            r = requests.post(url, headers=headers, json=payload, timeout=90)
            if r.status_code != 200:
                last_err = f"{model_name} HTTP {r.status_code}: {r.text[:160]}"
                continue
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            if content:
                print(f"   [AI Fallback: Groq {model_name}]")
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
    t = re.sub(r"^(?:Part|Chapter|Scene|කොටස|දර්ශනය)\s*\d+[:.\-\s]*", "", t, flags=re.IGNORECASE | re.MULTILINE)

    for pattern, repl in _COMMON_PHONETIC_TERMS:
        t = re.sub(pattern, repl, t, flags=re.IGNORECASE)

    t = re.sub(r"\s*[—–\-]+\s*", ", ", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ==================================================================
# Sentence-Aligned Scene Splitting + Story Bible + Seamless Narration
# ==================================================================

def group_segments_into_chapters(segments, total_video_sec, max_frames=None, target_frame_sec=None):
    """
    Split the FULL video [0, total_video_sec] at NATURAL SENTENCE BOUNDARIES
    instead of blindly chopping mid-sentence. Keeps scenes ~45-55s long so visuals
    and Sinhala storytelling stay tightly locked with smooth transitions.
    """
    total_dur = max(float(total_video_sec), 1.0)
    max_f = max(1, min(20, int(max_frames if max_frames is not None else MAX_TIME_FRAMES)))
    t_sec = max(25.0, float(target_frame_sec if target_frame_sec is not None else TARGET_FRAME_SEC))

    num_frames = max(1, min(max_f, int(math.ceil(total_dur / t_sec))))
    span = total_dur / num_frames

    # Snap split points to nearest sentence-ending transcript boundary (within +-12s)
    boundaries = [0.0]
    segs_sorted = sorted(segments or [], key=lambda s: float(s.get("start", 0.0)))
    for i in range(1, num_frames):
        ideal_t = i * span
        min_t = max(boundaries[-1] + 12.0, ideal_t - 12.0)
        max_t = min(total_dur - 12.0, ideal_t + 12.0)

        best_t = ideal_t
        best_score = float("inf")
        for seg in segs_sorted:
            end_t = float(seg.get("end", seg.get("start", 0.0)))
            if min_t <= end_t <= max_t:
                txt = (seg.get("text") or "").strip()
                dist = abs(end_t - ideal_t)
                # Strongly prefer clean sentence endings (. ? !)
                penalty = 0.0 if re.search(r"[.!?][\"']?$", txt) else 6.0
                score = dist + penalty
                if score < best_score:
                    best_score = score
                    best_t = end_t
        if best_t > boundaries[-1] + 5.0 and best_t < total_dur - 5.0:
            boundaries.append(best_t)
        else:
            boundaries.append(ideal_t)
    boundaries.append(total_dur)

    chapters = []
    for i in range(len(boundaries) - 1):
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

    for seg in segs_sorted:
        s_mid = (float(seg.get("start", 0.0)) + float(seg.get("end", seg.get("start", 0.0)))) * 0.5
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        placed = False
        for ch in chapters:
            if ch["start"] <= s_mid < ch["end"]:
                ch["texts"].append(txt)
                placed = True
                break
        if not placed:
            chapters[-1]["texts"].append(txt)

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


def build_story_bible(chapters, title):
    """
    Create a compact Sinhala Story Bible from the full transcript BEFORE writing
    individual scenes so character names, the central anomaly/object, tone, and
    narrative arc stay 100% consistent from start to finish.
    """
    full_sample = " ".join(ch["text"][:320] for ch in chapters if ch["text"])[:4500]
    if not full_sample:
        return ""

    sys_prompt = (
        "You are a Sri Lankan Sinhala horror/mystery script director. "
        "Read the full story summary and output a concise 6-line Sinhala 'Story Bible' containing:\n"
        "- ප්‍රධාන අභිරහස් වස්තුව / සත්වයා (exact Sinhala name to use consistently everywhere)\n"
        "- ප්‍රධාන චරිත නම් (exact Sinhala phonetic spelling for every character)\n"
        "- කතාවේ මුල් තත්පර 12ට ගැළපෙන භයානක Hook අදහස\n"
        "- කතාවේ සමස්ත ගලායාම (ආරම්භය -> මැද -> උච්චතම අවස්ථාව -> අවසානය)\n"
        "Keep it under 120 words, pure Sinhala."
    )
    try:
        bible = ai_generate(sys_prompt, f"Title: {title}\n\nTranscript highlights:\n{full_sample}", max_tokens=450)
        if bible:
            print("Story Bible created for 100% consistent Sinhala flow!")
            return bible.strip()
    except Exception as e:
        print(f"Story Bible note: {str(e)[:100]}")
    return ""


def polish_sinhala_for_tts(raw_script, target_words=None):
    """
    Always polish Sinhala narration for crystal-clear human flow, natural spoken
    Sri Lankan phrasing, proper breath punctuation, and ZERO raw English/digits.
    """
    if not raw_script.strip():
        return ""
    if not GEMINI_API_KEYS:
        return sinhala_phonetic_cleanup(raw_script)

    len_rule = (
        f"3. වචන ගණන ආසන්න වශයෙන් වචන {target_words} ක් (උපරිම {int(target_words * 1.12)}) ලෙස රඳවාගන්න — අනවශ්‍ය ලෙස දිග කරන්න හෝ කෙටි කරන්න එපා.\n"
        if target_words
        else "3. වාක්‍යවල දිග අඩු කරන්න එපා — කතාවේ සම්පූර්ණ දිග එලෙසම තබාගන්න.\n"
    )

    editor_system = (
        "ඔබ ශ්‍රී ලංකාවේ ප්‍රවීණ සිංහල භාෂා සංස්කාරකවරයෙක් සහ YouTube හඬකැවීම් (Voiceover) පිටපත් සකසන්නෙකි.\n"
        "පහත සිංහල කතා කොටස කියවද්දී කිසිම තැනක හිර නොවී, ඉතාම පැහැදිලිව සහ රසවත්ව ගලා යන සේ සංස්කරණය කරන්න:\n"
        "1. අස්වාභාවික, කැඩුණු හෝ ඉංග්‍රීසි පරිවර්තන වගේ පෙනෙන වාක්‍ය 100% ස්වභාවික ශ්‍රී ලාංකික කථන සිංහලෙන් සුමටව සකසන්න.\n"
        "2. ඉංග්‍රීසි අකුරු (A-Z) හෝ ඉලක්කම් (0-9) එකක්වත් තියන්න එපා! සෑම ඉංග්‍රීසි නමක්ම සහ ඉලක්කමක්ම "
        "සිංහල උච්චාරණයෙන්ම ලියන්න (උදා: SCP-096 -> එස් සී පී බිංදුවයි නවයයි හය, 1995 -> එක්දාස් නවසිය අනූ පහ).\n"
        + len_rule +
        "4. හුස්ම ගන්න තැන්වලට කොමා (,) සහ තිත් (.) නිවැරදිව යොදන්න. අමතර සටහන් කිසිවක් නොදා සංස්කරණය කළ සිංහල පෙළ පමණක් දෙන්න."
    )
    try:
        polished = gemini_generate(editor_system, raw_script, max_tokens=2600)
        if polished and len(polished.split()) >= int(len(raw_script.split()) * 0.65):
            return sinhala_phonetic_cleanup(polished)
    except Exception as e:
        print(f"Sinhala proofread pass note: {str(e)[:100]}")

    return sinhala_phonetic_cleanup(raw_script)


def write_continuous_sinhala_story(chapters, title):
    """
    Write seamless, crystal-clear spoken Sinhala narration locked to each scene:
    - Uses a unified Story Bible so names & facts stay 100% consistent
    - Connects each frame smoothly to previous tail AND anticipates next scene cleanly
    - Enforces strict word-count bounds so video never needs cartoon speed or freezes
    - Always runs a flow-polish pass for smooth, natural Sri Lankan storytelling
    """
    story_bible = build_story_bible(chapters, title)

    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය යූටියුබ් භයානක හා අභිරහස් කතා (Horror / Mystery) "
        "කියන දක්ෂ සිංහල කථිකයෙකි.\n\n"
        "අනිවාර්ය නීති:\n"
        "1. 100% පැහැදිලි, සුමට, ස්වභාවික ශ්‍රී ලාංකික කථන සිංහල (Spoken Sinhala) භාවිතා කරන්න. "
        "ඉංග්‍රීසි වාක්‍ය වචනෙන් වචනේ පරිවර්තනය කරන්න එපා — මිනිසෙක් ඇත්තටම භයානක කතාවක් රස කරලා කියන රටාවෙන් ලියන්න.\n"
        "2. කිසිම වෙලාවක 'ආයුබෝවන්', 'අද අපි කතා කරන්න යන්නේ', 'සබ්ස්ක්‍රයිබ් කරන්න' වගේ සාමාන්‍ය intro මුලට දාන්න එපා! "
        "පළවෙනි තත්පරයෙන්ම කුතුහලය අවුස්සන භයානක සිදුවීමෙන් කෙලින්ම පටන් ගන්න.\n"
        "3. Story Bible එකේ ඇති නම් සහ වචන කතාව පුරාම එකම විදියට භාවිතා කරන්න.\n"
        "4. මෙම දර්ශනයේ ලබා දී ඇති ඉංග්‍රීසි පිටපතේ සිදුවීම් පමණක් විස්තර කරන්න (වීඩියෝවේ පෙනෙන දර්ශන සමඟ හරියටම ගැළපෙන්න).\n"
        "5. ඉංග්‍රීසි අකුරු (A-Z) සහ ඉලක්කම් (0-9) එකක්වත් භාවිතා කරන්න එපා — සියල්ල සිංහල උච්චාරණයෙන් ලියන්න.\n"
        "6. ඉල්ලා ඇති වචන ගණනට ඉතා නිවැරදිව සමානව ලියන්න (ඕනෑවට වඩා දිග හෝ කෙටි කරන්න එපා).\n"
        "7. Patreon, Sponsor, Merch, Dr. Bob subscribe වැනි ප්‍රචාරණ කොටස් ඉවත් කරන්න.\n"
        "8. ඉමෝජි, තරු ලකුණු (*), මාතෘකා, හෝ වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා."
    )

    total_chapters = len(chapters)
    prev_tail = ""
    story_chapters = []

    for idx, ch in enumerate(chapters):
        target_words = max(22, int(ch["duration"] * WORDS_PER_SECOND))
        min_words = max(18, int(target_words * 0.85))
        max_words = int(target_words * 1.12)
        part_num = idx + 1
        next_preview = (chapters[idx + 1]["text"][:220] if idx + 1 < total_chapters else "")

        if part_num == 1:
            flow_note = (
                "මෙය වීඩියෝවේ ආරම්භක දර්ශනයයි (VIRAL HOOK).\n"
                "පළවෙනි වාක්‍ය දෙකෙන්ම ප්‍රේක්ෂකයාගේ කුතුහලය උපරිමයෙන් අවුස්සන භයානක ප්‍රශ්නයකින් හෝ අනතුරු ඇඟවීමකින් පටන් ගෙන, "
                "කිසිම බාධාවක් නැතුව සුමටව මේ පළවෙනි දර්ශනයේ කතාවට සම්බන්ධ කරන්න."
            )
        elif part_num == total_chapters:
            flow_note = (
                f"පෙර දර්ශනය අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "එතැනින්ම කතාව සුමටව ඉදිරියට ගෙනගොස්, සම්පූර්ණ කතාවට ගැළපෙන තියුණු අවසානයක් දෙන්න."
            )
        else:
            flow_note = (
                f"පෙර දර්ශනය අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "නැවත හැඳින්වීමක් නොකර, පෙර වාක්‍යයට ස්වභාවිකව ගැළපෙන සේ ('හැබැයි ඊළඟ මොහොතේ...', 'ඒ එක්කම...' වැනි සුමට සම්බන්ධයකින්) "
                "මේ දර්ශනය ඉදිරියට කියන්න. වාක්‍යය සම්පූර්ණ කර අවසන් කරන්න."
            )

        src_text = ch["text"][:4500] if ch["text"] else f"Describe the eerie visual moment in: {title}"

        user_prompt = (
            f"Video Title: {title}\n"
            f"Scene {part_num} of {total_chapters} (Video window: {int(ch['start'])}s to {int(ch['end'])}s)\n"
            f"STRICT Target Length: {min_words} to {max_words} Sinhala words (ideal: ~{target_words}).\n"
            + (f"\nStory Bible (Keep names/terms 100% consistent):\n{story_bible}\n" if story_bible else "")
            + f"\n{flow_note}\n"
            + (f"\nUpcoming Scene Hint (DO NOT narrate yet — only end smoothly toward this): {next_preview}\n" if next_preview else "")
            + f"\nExact English Transcript for THIS scene ONLY:\n{src_text}\n\n"
            "Write ONLY pure, smooth spoken Sinhala narration matching THIS scene (ZERO English letters, ZERO digits):"
        )

        try:
            script = sinhala_phonetic_cleanup(ai_generate(system_prompt, user_prompt, max_tokens=2200))
        except Exception as e:
            print(f"Scene {part_num} script warning: {str(e)[:120]}")
            script = ""

        word_count = len(script.split())
        # Auto-expand if too short (prevents video speeding up awkwardly)
        if script and word_count < int(target_words * 0.78) and target_words >= 45:
            try:
                expand_prompt = (
                    f"පහත සිංහල දර්ශනය දැනට වචන {word_count} ක් පමණයි. මෙම දර්ශනයේ සිදුවීම් පමණක් තව ටිකක් විස්තරාත්මකව හා "
                    f"කුතුහලයෙන් ලියා වචන {target_words} ක් පමණ වෙනකම් සම්පූර්ණ කරන්න (ඉංග්‍රීසි අකුරු/ඉලක්කම් එපා).\n\n"
                    f"Scene transcript:\n{src_text[:3000]}\n\nCurrent draft:\n{script}"
                )
                expanded = sinhala_phonetic_cleanup(ai_generate(system_prompt, expand_prompt, max_tokens=2200))
                if len(expanded.split()) > word_count:
                    script = expanded
                    word_count = len(script.split())
            except Exception:
                pass
        # Auto-tighten if way too long (prevents video slowing/freezing awkwardly)
        elif script and word_count > int(target_words * 1.28) and target_words >= 35:
            try:
                trim_prompt = (
                    f"පහත සිංහල දර්ශනය දැනට වචන {word_count} ක් දිග වැඩියි. වැදගත් කිසිම සිදුවීමක් අඩු නොකර, "
                    f"අනවශ්‍ය වචන අයින් කර වචන {target_words} ක් පමණ වෙනකම් තියුණුව හා සුමටව කෙටි කරන්න (ඉංග්‍රීසි අකුරු/ඉලක්කම් එපා).\n\n"
                    f"Current draft:\n{script}"
                )
                trimmed = sinhala_phonetic_cleanup(ai_generate(system_prompt, trim_prompt, max_tokens=2000))
                if trimmed and int(target_words * 0.75) <= len(trimmed.split()) < word_count:
                    script = trimmed
            except Exception:
                pass

        if script:
            # Always run clarity & flow proofread pass so every single scene sounds natural and crisp
            script = polish_sinhala_for_tts(script, target_words=target_words)
        else:
            script = "මේ අවස්ථාවේදී පරිසරය තවත් අඳුරු වෙමින් කවුරුත් නොහිතපු අමුතු දෙයක් සිද්ධ වෙන්න පටන් ගත්තා."

        print(f" - Frame {part_num}/{total_chapters} [{int(ch['start'])}s-{int(ch['end'])}s]: {len(script.split())} Sinhala words (target ~{target_words}).")
        story_chapters.append(script)

        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
        prev_tail = " ".join(sents[-2:])[-300:] if sents else script[-220:]
        time.sleep(0.6)

    return story_chapters


def _split_into_tts_paragraphs(text, max_chars=2200):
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
                            mime_type = str(inline.get("mimeType") or inline.get("mime_type") or "audio/wav").lower()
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
    Studio-grade clear Sinhala voice mastering:
    - Preserves ALL natural internal breathing pauses and soft Sinhala word endings
      (NO destructive stop_periods=-1 clipping!)
    - Trims only dead leading/trailing silence gently at -54dB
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

    # Gentle studio mastering: trim ONLY outer dead silence (-54dB) — keeps internal pauses 100% natural!
    if SPOOKY_AUDIO_FX and not used_gemini_tts:
        afilter = (
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=75,lowshelf=g=1.4:f=135,"
            "equalizer=f=2800:t=q:w=1.3:g=2.0,"
            "acompressor=threshold=-19dB:ratio=2.2:attack=18:release=180:makeup=1.3,"
            "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-54dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-54dB,"
            "areverse,"
            "alimiter=limit=0.95"
        )
    else:
        afilter = (
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=65,equalizer=f=2800:t=q:w=1.3:g=1.5,"
            "acompressor=threshold=-19dB:ratio=2.0:attack=18:release=180:makeup=1.2,"
            "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-54dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-54dB,"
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
            print(f"TTS filter fallback triggered ({str(fe)[:120]}), retrying safe filter...")
            safe_filter = "aresample=44100,aformat=channel_layouts=stereo,highpass=f=65,alimiter=limit=0.95"
            run(
                ["ffmpeg", "-y", "-i", raw_tts, "-filter:a", safe_filter, "-c:a", "libmp3lame", "-b:a", "192k", out_path],
                timeout=180,
            )
    finally:
        if os.path.exists(raw_tts):
            os.remove(raw_tts)


def synthesize_chapter_audio(ch_text, out_mp3, wd, prefix):
    """
    Voice a single scene continuously, adding a tiny natural 0.12s pause if split
    into sub-paragraphs so sentences never collide.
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

    breath_mp3 = os.path.join(wd, f"{prefix}_breath.mp3")
    silent_audio(breath_mp3, 0.12)
    clist = os.path.join(wd, f"{prefix}_list.txt")
    with open(clist, "w", encoding="utf-8") as cf:
        for i, fp in enumerate(files):
            safe_fp = fp.replace("'", "'\\''")
            cf.write(f"file '{safe_fp}'\n")
            if i < len(files) - 1:
                safe_br = breath_mp3.replace("'", "'\\''")
                cf.write(f"file '{safe_br}'\n")
    run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", clist,
            "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", out_mp3,
        ],
        timeout=240,
    )


# ==================================================================
# High-CTR Pure Sinhala Metadata & Short Mobile Thumbnail Hook
# ==================================================================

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
    Generate an ultra-short, giant-font-ready Sinhala thumbnail hook (2 to 4 words MAX)
    tied directly to the main scary object/twist of THIS story.
    """
    context_snip = (story_context or "").strip()[:1800]
    sys_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ වැඩිම CTR ගන්නා Horror / Mystery YouTube Thumbnail Copywriter කෙනෙකි.\n"
        "වීඩියෝවේ කතාව කියවා, Mobile phone එකෙන් දැක්ක ගමන් CLICK කරන්න හිතෙන, "
        "ඉතාම කෙටි, තියුණු සිංහල වචන 2 සිට 4 ක් පමණක් ලියන්න.\n\n"
        "අනිවාර්ය නීති:\n"
        "1. උපරිම වචන 4 යි! (උපරිම අකුරු 28). දිග වාක්‍ය කිසිසේත්ම එපා!\n"
        "2. වීඩියෝවේ ඇත්තම භයානක දේට කෙලින්ම අදාළ විය යුතුයි.\n"
        "3. ඉංග්‍රීසි අකුරු, SCP අංක, ඉමෝජි, උදෘත පාඨ (\") කිසිවක් එපා.\n"
        "4. හොඳ උදාහරණ: 'මේ ෆ්‍රිජ් එක අරින්න එපා!', 'මූණ බැලුවොත් මරණය!', "
        "'රෑට මේක ඇහුණොත් දුවන්න!', 'කන්නාඩිය දිහා බලන්න එපා!'\n"
        "5. Thumbnail එකේ දාන සිංහල වචන 2-4 පමණක් ප්‍රතිදානය කරන්න."
    )
    user_prompt = f"Original Video Title: {orig_title}\n"
    if context_snip:
        user_prompt += f"\nVideo Story Context:\n{context_snip}\n"
    user_prompt += "\nWrite ONLY 2 to 4 punchy Sinhala words (max 28 chars):"

    for attempt in range(2):
        try:
            if attempt == 0 and GEMINI_API_KEYS:
                raw = gemini_generate(sys_prompt, user_prompt, max_tokens=100)
            else:
                raw = ai_generate(sys_prompt, user_prompt, max_tokens=100)
            first_line = next((ln.strip() for ln in (raw or "").splitlines() if ln.strip()), "")
            cand = _clean_thumb_caption(first_line)
            cand = re.sub(r"[A-Za-z0-9]+", "", cand).strip()
            cand = re.sub(r"\s+", " ", cand)
            words = cand.split()
            if _has_sinhala(cand) and len(words) >= 2:
                if len(words) > 4:
                    cand = " ".join(words[:4]).rstrip(",.;:-") + "!"
                print(f"Generated Short Viral Thumbnail Hook: {cand}")
                return cand
        except Exception as e:
            print(f"Thumbnail caption attempt {attempt + 1} note: {str(e)[:120]}")

    return ""


def generate_youtube_metadata(orig_title, story_context=""):
    """
    Generate a 100% SINHALA-FIRST curiosity-gap title (SCP code strictly at the end),
    ultra-short 2-4 word mobile thumbnail hook, Sinhala description, and Sri Lankan tags.
    """
    scp_top, scp_num = _extract_scp_code(orig_title, "")
    scp_tag = f"{scp_top}-{scp_num}" if scp_num != "FILE" else ""

    dedicated_hook = generate_viral_thumbnail_caption(orig_title, story_context=story_context)

    fallback_hook = dedicated_hook or "මේක දැක්කොත් ඉවරයි!"
    fallback_title = _sanitize_youtube_text(
        f"{fallback_hook} - ඇඟ හිරිවැටෙන අභිරහස් සත්‍යය" + (f" | {scp_tag}" if scp_tag else ""),
        95,
    )
    fallback_desc = _sanitize_youtube_text(
        f"{fallback_hook}\n\n"
        "මෙම භයානක අභිරහස් කතාව අවසානය තෙක්ම බලන්න!\n"
        "තවත් මෙවැනි සිංහල අභිරහස් හා භයානක කතා සඳහා Dark Files LK Subscribe කරන්න.\n\n"
        "#DarkFilesLK #SinhalaHorror #SCPSinhala #භයානකකතා #අභිරහස්කතා #SriLanka",
        4800,
    )
    fallback_tags = [
        "සිංහල හොල්මන් කතා", "අභිරහස් කතා", "භයානක කතා",
        "Sinhala Horror", "SCP Sinhala", "Dark Files LK", "Mystery Sinhala", "Sri Lanka",
    ]
    if scp_tag:
        fallback_tags.append(scp_tag)

    sys_prompt = (
        "You are a viral Sri Lankan Sinhala Horror & Mystery YouTube strategist.\n"
        "Create a high-CTR, pure SINHALA curiosity-gap title, ultra-short thumbnail hook, description, and tags.\n"
        "STRICT RULES:\n"
        "1. 'title' MUST be written in 100% natural, curiosity-driven SINHALA script (50-75 chars). "
        "NEVER start with 'SCP' or ANY English word! Make Sri Lankan viewers curious immediately "
        "(e.g., 'මේ ෆ්‍රිජ් එක ඇරපු හැමෝටම වුණු භයානක දේ!'). Do NOT put SCP code at the start.\n"
        "2. 'thumb_hook' MUST be 2 to 4 punchy SINHALA words ONLY (max 28 chars, NO English, NO emojis).\n"
        "3. 'description' MUST be 3-4 engaging lines in pure Sinhala + Sinhala/English horror hashtags.\n"
        '4. Return ONLY valid JSON: {"title": "...", "thumb_hook": "...", "description": "...", "tags": [...]}'
    )

    user_msg = f"Original English story title: {orig_title}"
    if story_context:
        user_msg += f"\n\nVideo Story Summary:\n{story_context[:1500]}"

    try:
        raw = ai_generate(sys_prompt, user_msg, max_tokens=700)
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)

        raw_title = re.sub(r"^[\W_A-Za-z0-9\-]+", "", _sanitize_youtube_text(parsed.get("title") or "", 82)).strip()
        raw_hook = _clean_thumb_caption(_sanitize_youtube_text(parsed.get("thumb_hook") or "", 35))
        raw_hook = re.sub(r"[A-Za-z0-9]+", "", raw_hook).strip()
        yt_desc = _sanitize_youtube_text(parsed.get("description") or fallback_desc, 4800)
        yt_tags = [str(t)[:30] for t in (parsed.get("tags") or fallback_tags)[:12] if str(t).strip()]

        yt_title = raw_title if _has_sinhala(raw_title) else fallback_title.split("|")[0].strip()
        yt_title = re.sub(r"\s*\|\s*SCP[\-\s]*\d+\s*$", "", yt_title, flags=re.IGNORECASE).strip()
        if scp_tag and len(yt_title) + len(scp_tag) + 3 <= 98:
            yt_title = f"{yt_title} | {scp_tag}"

        thumb_hook = dedicated_hook or (raw_hook if _has_sinhala(raw_hook) else fallback_hook)
        if len(thumb_hook.split()) > 4:
            thumb_hook = " ".join(thumb_hook.split()[:4])

        print(f"Generated Pure Sinhala Title: {yt_title}")
        print(f"Final Giant Thumbnail Hook: {thumb_hook}")
        return yt_title, yt_desc, (yt_tags or fallback_tags), thumb_hook
    except Exception as e:
        print(f"Metadata AI fallback note: {str(e)[:120]}")
        return fallback_title, fallback_desc, fallback_tags, fallback_hook


# ==================================================================
# Main Video Editor (Crisp Cinematic Look + Smooth Natural Speed Sync)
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


def _render_speed_balanced_video_part(video, v_start, v_end, target_dur, out_mp4, wm_path, wd, scene_idx, is_first=False, is_last=False):
    """
    Smooth, cinema-grade video sync inside natural speed limits [0.72x .. 1.38x]:
    - Within 0.72x..1.38x: single continuous, smoothly speed-adjusted full scene (ZERO jump cuts, ZERO freezes!).
    - Above 1.38x: caps speed at natural 1.22x and blends 2-3 evenly spaced sub-clips with silky 0.35s cross-dissolves (xfade).
    - Below 0.72x: slows smoothly to 0.72x and appends a subtle cinematic slow-zoom tail instead of a frozen frame.
    """
    v_dur = max(v_end - v_start, 0.5)
    t_dur = max(float(target_dur), 0.4)

    if VIDEO_MODE == "vertical":
        w, h = 720, 1280
        grade = (
            f"hflip,split=2[vbg][vfg];"
            f"[vbg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=24:24,eq=brightness=-0.16:contrast=1.10[bg];"
            f"[vfg]scale={w}:-2:force_original_aspect_ratio=decrease,"
            f"unsharp=5:5:0.45:5:5:0.0,eq=brightness=-0.02:contrast=1.08:saturation=0.95[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2"
        )
    else:
        w, h = 1280, 720
        grade = (
            f"hflip,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"unsharp=5:5:0.45:5:5:0.0,eq=brightness=-0.02:contrast=1.07:saturation=0.94,vignette=PI/5"
        )

    needed_speed = v_dur / t_dur
    vfade_in = "fade=t=in:st=0:d=0.45," if is_first else ""
    vfade_out = f",fade=t=out:st={max(t_dur - 0.7, 0.1):.2f}:d=0.7" if is_last else ""

    if needed_speed <= MAX_VIDEO_SPEED:
        eff_speed = max(MIN_VIDEO_SPEED, min(MAX_VIDEO_SPEED, needed_speed))
        rendered_v_dur = v_dur / eff_speed
        v_inputs = ["-ss", f"{v_start:.3f}", "-t", f"{v_dur:.3f}", "-i", video]
        wm_idx = 1

        if rendered_v_dur < t_dur - 0.12:
            # Gentle animated zoom tail (avoids dead frozen frame look!)
            extra_pad = max(0.15, t_dur - rendered_v_dur + 0.15)
            pad_fx = (
                f",tpad=stop_mode=clone:stop_duration={extra_pad:.2f},"
                f"scale=iw*1.04:ih*1.04,crop={w}:{h}:(iw-{w})/2:(ih-{h})/2"
            )
            mode_note = f"{eff_speed:.2f}x smooth + soft pad"
        else:
            pad_fx = ""
            mode_note = f"{eff_speed:.2f}x continuous"

        fc = (
            f"[0:v]setpts=(PTS-STARTPTS)/{eff_speed:.6f},fps=30,"
            f"{vfade_in}{grade}{pad_fx}{vfade_out}[vbase];"
            f"[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
        )
    else:
        # Video is >1.38x longer than narration: cap at natural 1.22x + silky 0.35s cross-dissolves
        eff_speed = 1.22
        sub_n = 3 if t_dur >= 24.0 else 2
        xf = 0.35 if t_dur >= 6.0 else 0.0
        out_each = (t_dur + (sub_n - 1) * xf) / sub_n
        src_each = out_each * eff_speed

        # Safety check: ensure we have enough source footage for all sub-clips
        if src_each * sub_n > v_dur * 0.98:
            sub_n = 2
            xf = 0.25 if t_dur >= 5.0 else 0.0
            out_each = (t_dur + xf) / sub_n
            src_each = min(v_dur / sub_n, out_each * eff_speed)
            out_each = src_each / eff_speed

        win_each = v_dur / sub_n
        v_inputs = []
        prep = []
        for k in range(sub_n):
            if k == sub_n - 1:
                s_pos = max(v_start, v_end - src_each)
            else:
                s_pos = min(v_start + k * win_each, max(v_start, v_end - src_each))
            v_inputs += ["-ss", f"{s_pos:.3f}", "-t", f"{src_each:.3f}", "-i", video]
            prep.append(
                f"[{k}:v]setpts=(PTS-STARTPTS)/{eff_speed:.6f},fps=30,settb=1/30000,"
                f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=yuv420p[c{k}]"
            )

        wm_idx = sub_n
        if xf > 0.0 and sub_n >= 2:
            xf_chain = []
            cur_lbl = "[c0]"
            cur_dur = out_each
            for k in range(1, sub_n):
                off = max(0.1, cur_dur - xf)
                nxt_out = f"[xf{k}]"
                xf_chain.append(
                    f"{cur_lbl}[c{k}]xfade=transition=fade:duration={xf:.2f}:offset={off:.3f}{nxt_out}"
                )
                cur_lbl = nxt_out
                cur_dur = off + out_each
            join_stage = ";".join(xf_chain)
            fc = (
                ";".join(prep) + ";" + join_stage + ";"
                + f"{cur_lbl}{vfade_in}{grade}{vfade_out}[vbase];"
                + f"[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
            )
            mode_note = f"{eff_speed:.2f}x smooth xfade ({sub_n} clips)"
        else:
            lbls = "".join(f"[c{k}]" for k in range(sub_n))
            fc = (
                ";".join(prep) + ";"
                + f"{lbls}concat=n={sub_n}:v=1:a=0,{vfade_in}{grade}{vfade_out}[vbase];"
                + f"[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout]"
            )
            mode_note = f"{eff_speed:.2f}x ({sub_n} clips)"

    fc_f = os.path.join(wd, f"scene_v_{scene_idx:02d}.filter")
    with open(fc_f, "w", encoding="utf-8") as f:
        f.write(fc)

    run(
        [
            "ffmpeg", "-y",
            *v_inputs,
            "-i", wm_path,
            "-filter_complex_script", fc_f,
            "-map", "[vout]", "-an",
            "-t", f"{t_dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-r", "30",
            out_mp4,
        ],
        timeout=900,
    )
    print(
        f"   -> Scene {scene_idx + 1} synced: [{v_start:.1f}s-{v_end:.1f}s] ({v_dur:.1f}s) "
        f"[{mode_note}] -> voice window {t_dur:.2f}s."
    )


def _build_continuous_master_audio(audio_clips, out_aac, wd, pause_sec=None):
    """
    Join all scene voice clips with a clean, natural human breath pause (0.18s)
    underneath ONE continuous, seamless dark ambience track (zero abrupt collisions,
    zero dead silence, zero clicks).
    """
    valid = [p for p in audio_clips if os.path.exists(p) and media_duration(p) > 0.1]
    if not valid:
        silent_audio(out_aac, 2.0)
        return 2.0

    p_sec = CHAPTER_PAUSE_SEC if pause_sec is None else float(pause_sec)

    if len(valid) == 1:
        master_voice = valid[0]
    else:
        breath_wav = os.path.join(wd, "scene_breath.mp3")
        silent_audio(breath_wav, max(p_sec, 0.05))
        vlist = os.path.join(wd, "voice_concat.txt")
        with open(vlist, "w", encoding="utf-8") as vf:
            for i, vp in enumerate(valid):
                safe_vp = vp.replace("'", "'\\''")
                vf.write(f"file '{safe_vp}'\n")
                if i < len(valid) - 1 and p_sec > 0.01:
                    safe_br = breath_wav.replace("'", "'\\''")
                    vf.write(f"file '{safe_br}'\n")
        master_voice = os.path.join(wd, "voice_master_joined.wav")
        run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", vlist,
                "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", master_voice,
            ],
            timeout=300,
        )

    total_voice_dur = media_duration(master_voice)
    fade_out_st = max(total_voice_dur - 0.65, 0.1)

    if ADD_DARK_AMBIENCE:
        afilter = (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22[voice];"
            f"sine=frequency=55:sample_rate=44100:duration={total_voice_dur:.3f}[d1];"
            f"sine=frequency=58.2:sample_rate=44100:duration={total_voice_dur:.3f}[d2];"
            f"[d1][d2]amix=inputs=2:normalize=0,lowpass=f=145,volume=0.020,"
            f"aformat=channel_layouts=stereo[drone];"
            f"[voice][drone]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            f"afade=t=in:st=0:d=0.05,afade=t=out:st={fade_out_st:.3f}:d=0.65,"
            f"alimiter=limit=0.95[aout]"
        )
    else:
        afilter = (
            f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.22,"
            f"afade=t=in:st=0:d=0.05,afade=t=out:st={fade_out_st:.3f}:d=0.65,"
            f"alimiter=limit=0.95[aout]"
        )

    af_script = os.path.join(wd, "master_audio.filter")
    with open(af_script, "w", encoding="utf-8") as f:
        f.write(afilter)

    run(
        [
            "ffmpeg", "-y", "-i", master_voice,
            "-filter_complex_script", af_script,
            "-map", "[aout]",
            "-c:a", "aac", "-b:a", "192k",
            out_aac,
        ],
        timeout=600,
    )
    return media_duration(out_aac)


def final_edit(vid, video, out, wd, title="SCP Horror Story"):
    """
    Smooth Story-Flow & Natural Speed-Synced Full-Video Engine:
    - Sentence-aligned scene chapters (zero mid-sentence cuts)
    - Unified Story Bible + continuous flow proofreading
    - Natural 0.18s storyteller pauses over uninterrupted dark ambience
    - Cinema-smooth 0.72x-1.38x video sync with cross-dissolves
    """
    print(f"Editing video ({VIDEO_MODE} mode, Smooth Sentence-Aligned Scene Sync)...")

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
    print(f"Full video ({dur:.1f}s) split into {len(chapters)} sentence-aligned scenes. Writing Sinhala story...")
    story_chapters = write_continuous_sinhala_story(chapters, title)

    if story_chapters:
        if INTRO_TEXT.strip():
            story_chapters[0] = f"{INTRO_TEXT.strip()} {story_chapters[0]}"
        if dur > 12.0 and OUTRO_TEXT.strip():
            story_chapters[-1] = f"{story_chapters[-1]} {OUTRO_TEXT.strip()}"

    engine_label = (
        f"Gemini 3.8 Flash TTS ({GEMINI_TTS_VOICE})"
        if (TTS_ENGINE == "gemini" and GEMINI_API_KEYS)
        else f"Edge-TTS ({VOICE})"
    )
    print(f"Voicing & smooth-syncing {len(chapters)} scenes via {engine_label}...")

    voice_clips = []
    voice_durs = []

    for idx, ch_script in enumerate(story_chapters):
        ch_mp3 = os.path.join(wd, f"scene_audio_{idx:02d}.mp3")
        synthesize_chapter_audio(ch_script, ch_mp3, wd, prefix=f"sc{idx:02d}")
        a_dur = max(media_duration(ch_mp3), 0.5)
        voice_clips.append(ch_mp3)
        voice_durs.append(a_dur)

    master_aac = os.path.join(wd, "master_audio.m4a")
    master_audio_dur = _build_continuous_master_audio(voice_clips, master_aac, wd, pause_sec=CHAPTER_PAUSE_SEC)

    scene_video_mp4s = []
    num_frames = len(chapters)
    for idx, (ch, a_dur) in enumerate(zip(chapters, voice_durs)):
        # Include the natural 0.18s breath pause on non-last frames so video & voice remain 100% locked
        v_target = a_dur + (CHAPTER_PAUSE_SEC if idx < num_frames - 1 else 0.0)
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
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", join_list,
                "-c", "copy", joined_video,
            ],
            timeout=600,
        )

    run(
        [
            "ffmpeg", "-y",
            "-i", joined_video,
            "-i", master_aac,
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
        f"All {len(scene_video_mp4s)} scenes synced smoothly! "
        f"Video: {final_dur:.2f}s | Audio: {master_audio_dur:.2f}s."
    )
    return " ".join(story_chapters)[:2400]


# ==================================================================
# ADVANCED Studio-Grade Viral Thumbnail Engine
# (Exact Hook-to-Visual Match + 2x Supersampled 3D Gradient Glow Text)
# ==================================================================

def generate_cf_horror_bg(orig_title, thumb_hook, story_context, out_path):
    """
    Generate a jaw-dropping, Netflix/MrBeast-style cinematic horror thumbnail image
    STRICTLY MATCHED to the exact Sinhala thumbnail hook & story object/creature,
    with focal subject in the upper 60% and moody shadow space at the bottom for giant 3D text.
    """
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        return False

    img_prompt = (
        f"Ultra-cinematic dark thriller YouTube thumbnail scene depicting {orig_title}, "
        "terrifying mysterious focal subject clearly positioned in the upper-center frame, "
        "intense crimson red key light and eerie cold cyan rim lighting, dramatic supernatural glow, "
        "shocked human silhouette or creeping shadows in background, shallow depth of field, "
        "dark misty shadow area at the bottom third, hyper-detailed movie poster realism, "
        "16:9 widescreen, strictly no text, no letters, no logos, no watermarks"
    )
    try:
        prompt_sys = (
            "You are a world-class viral YouTube Horror/Mystery thumbnail art director.\n"
            "Write ONE vivid English image-generation prompt (50-75 words) for FLUX that creates an "
            "IRRESISTIBLE, high-CTR thumbnail visual.\n"
            "CRITICAL RULES:\n"
            "1. The visual MUST literally and unmistakably match the EXACT object, creature, or scary moment "
            "mentioned in the Sinhala Thumbnail Hook (e.g. if the hook mentions a bottle, show a creepy cursed bottle "
            "with eerie glowing mist/trapped eyes inside — NEVER a plain cup! If it mentions a fridge, show a terrifying "
            "cracked-open fridge glowing crimson in a dark room!).\n"
            "2. Include dramatic cinematic storytelling: intense facial emotion OR ominous glowing anomaly + dual-tone "
            "lighting (blood-red & cold teal/emerald contrast), high saturation, ultra-sharp focal subject.\n"
            "3. Frame the main subject in the UPPER 60% of the image, leaving dark moody shadow space in the bottom third.\n"
            "4. MUST end with: 'hyper-realistic cinematic thriller poster, 16:9 widescreen, no text, no letters, no watermarks'.\n"
            "Output ONLY the English prompt."
        )
        prompt_usr = (
            f"Original Title: {orig_title}\n"
            f"Sinhala Thumbnail Hook (MUST MATCH THIS VISUAL EXACTLY): {thumb_hook}\n"
            f"Story Context: {(story_context or '')[:700]}"
        )
        ai_p = ai_generate(prompt_sys, prompt_usr, max_tokens=200)
        if ai_p and len(ai_p) > 25:
            img_prompt = ai_p.strip()
            print(f"Thumbnail Art Prompt: {img_prompt[:140]}...")
    except Exception:
        pass

    print("Generating advanced high-CTR horror artwork via Cloudflare Workers AI...")
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{CF_IMAGE_MODEL}"
    headers = {
        "Authorization": f"Bearer {CF_API_TOKEN}",
        "Content-Type": "application/json",
    }
    try:
        r = requests.post(
            url,
            headers=headers,
            json={"prompt": img_prompt[:1800], "steps": 8},
            timeout=95,
        )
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
            im.save(out_path, "JPEG", quality=95)
            print("Advanced Cloudflare AI horror visual generated!")
            return True
        finally:
            if os.path.exists(tmp_raw):
                os.remove(tmp_raw)
    except Exception as e:
        print(f"Cloudflare AI thumbnail warning ({str(e)[:120]}), falling back to best video frame...")
        return False


def _extract_scp_code(orig_title, yt_title):
    for t in (orig_title or "", yt_title or ""):
        m = re.search(r"SCP[\s\-]*(\d{2,5})", t, flags=re.IGNORECASE)
        if m:
            return "SCP", m.group(1)
    return "SCP", "FILE"


def _measure_sinhala_width(draw, text, si_font, en_font):
    total = 0
    for run_text in re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]+", text):
        fnt = en_font if run_text.isascii() and run_text.isalnum() else si_font
        rbox = draw.textbbox((0, 0), run_text, font=fnt)
        total += (rbox[2] - rbox[0])
    return total


def _draw_sinhala_runs(draw, x_start, y, text, si_font, en_font, fill, stroke_w=0, stroke_fill=(0, 0, 0, 255)):
    """Keep Sinhala words + spaces in ONE shaped run for flawless kerning and ligatures."""
    x_cur = x_start
    for run_text in re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]+", text):
        is_alnum = run_text.isascii() and run_text.isalnum()
        fnt = en_font if is_alnum else si_font
        y_off = 4 if is_alnum else 0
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


def _split_balanced_two_lines(draw, text, si_font, en_font):
    words = (text or "").split()
    if len(words) <= 1:
        return [text.strip()] if text.strip() else []

    best_pair = None
    best_score = float("inf")
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        w1 = _measure_sinhala_width(draw, l1, si_font, en_font)
        w2 = _measure_sinhala_width(draw, l2, si_font, en_font)
        score = max(w1, w2) + abs(w1 - w2) * 0.35
        if score < best_score:
            best_score = score
            best_pair = [l1, l2]
    return best_pair or [text.strip()]


def _fit_balanced_thumb_lines(draw, text, si_path, en_path, max_width, start_size=220, min_size=140):
    """Auto-fit caption at 2x supersampled resolution onto 1 or 2 crisp balanced lines."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        clean = "මේක දැක්කොත් ඉවරයි!"

    for size in range(start_size, min_size - 1, -4):
        try:
            si_f = ImageFont.truetype(si_path, size)
            en_f = ImageFont.truetype(en_path, max(48, size - 4))
        except Exception:
            si_f = en_f = ImageFont.load_default()
            return [clean], si_f, en_f, size

        if len(clean.split()) <= 2 and _measure_sinhala_width(draw, clean, si_f, en_f) <= max_width:
            return [clean], si_f, en_f, size

        pair = _split_balanced_two_lines(draw, clean, si_f, en_f)
        if all(_measure_sinhala_width(draw, ln, si_f, en_f) <= max_width for ln in pair):
            return pair, si_f, en_f, size

    try:
        si_f = ImageFont.truetype(si_path, min_size)
        en_f = ImageFont.truetype(en_path, max(44, min_size - 4))
    except Exception:
        si_f = en_f = ImageFont.load_default()
    return _split_balanced_two_lines(draw, clean, si_f, en_f), si_f, en_f, min_size


def _make_vertical_gradient(w, h, top_rgb, bottom_rgb):
    """Create a smooth vertical RGBA linear gradient strip."""
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    gd = ImageDraw.Draw(grad)
    denom = max(1, h - 1)
    for y in range(h):
        t = y / denom
        r = int(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * t)
        gd.line([(0, y), (w, y)], fill=(r, g, b, 255))
    return grad


def _render_pro_3d_gradient_line(canvas_2x, x, y, text, si_font, en_font, top_rgb, bot_rgb, glow_rgb):
    """
    Photoshop-grade 2x supersampled 3D Sinhala text rendering:
    1. Ambient fiery/crimson outer aura glow
    2. Multi-step 3D extruded dark drop shadow
    3. Crisp heavy black stroke outline
    4. Smooth vertical metallic/fire gradient fill
    """
    W, H = canvas_2x.size

    # 1. Outer ambient glow layer
    glow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    _draw_sinhala_runs(
        gd, x, y + 6, text, si_font, en_font,
        fill=(glow_rgb[0], glow_rgb[1], glow_rgb[2], 145),
        stroke_w=26,
        stroke_fill=(glow_rgb[0], glow_rgb[1], glow_rgb[2], 145),
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=34))
    canvas_2x.alpha_composite(glow_layer)

    # 2. Deep 3D extruded shadow layer
    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    for step in (18, 12, 6):
        _draw_sinhala_runs(
            sd, x + step // 2, y + step, text, si_font, en_font,
            fill=(0, 0, 0, 225),
            stroke_w=20,
            stroke_fill=(0, 0, 0, 225),
        )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=10))
    canvas_2x.alpha_composite(shadow_layer)

    # 3. Razor-sharp black border stroke
    stroke_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    std = ImageDraw.Draw(stroke_layer)
    _draw_sinhala_runs(
        std, x, y, text, si_font, en_font,
        fill=(0, 0, 0, 255),
        stroke_w=18,
        stroke_fill=(0, 0, 0, 255),
    )
    canvas_2x.alpha_composite(stroke_layer)

    # 4. Smooth vertical gradient fill clipped strictly to the letterforms
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    _draw_sinhala_runs(md, x, y, text, si_font, en_font, fill=255, stroke_w=0)

    bbox = mask.getbbox()
    if bbox:
        bx0, by0, bx1, by1 = bbox
        grad_patch = _make_vertical_gradient(max(1, bx1 - bx0), max(1, by1 - by0), top_rgb, bot_rgb)
        grad_full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        grad_full.paste(grad_patch, (bx0, by0))
        grad_full.putalpha(mask)
        canvas_2x.alpha_composite(grad_full)


def _apply_cinematic_thumbnail_grade(canvas_rgba):
    """Add studio thriller polish: crisp contrast, vibrant color pop, dark edge vignette & subtle crimson rim."""
    w, h = canvas_rgba.size
    rgb = canvas_rgba.convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(1.16)
    rgb = ImageEnhance.Color(rgb).enhance(1.14)
    rgb = ImageEnhance.Sharpness(rgb).enhance(1.22)
    out = rgb.convert("RGBA")

    # Smooth dark radial vignette around edges so center subject pops
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-int(w * 0.12), -int(h * 0.22), int(w * 1.12), int(h * 1.05)], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(radius=140))
    # Invert mask so edges get darkened
    edge_mask = Image.eval(vig, lambda p: int(max(0, 255 - p) * 0.68))
    dark_overlay = Image.new("RGBA", (w, h), (6, 4, 10, 255))
    dark_overlay.putalpha(edge_mask)
    out = Image.alpha_composite(out, dark_overlay)

    # Subtle cinematic dark gradient rising from bottom + faint crimson underglow behind text
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    grad_start_y = int(h * 0.44)
    for y in range(grad_start_y, h):
        ratio = (y - grad_start_y) / float(h - grad_start_y)
        alpha = int(242 * (ratio ** 1.45))
        # Deep shadow with subtle blood-crimson tint near the lower center
        r_col = int(22 * (ratio ** 2))
        gd.line([(0, y), (w, y)], fill=(r_col, 4, 8, alpha))
    out = Image.alpha_composite(out, grad)

    # Sleek ultra-thin glowing crimson border vignette along the bottom edge (high-CTR thriller touch)
    rim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim)
    rd.ellipse([int(w * 0.18), int(h * 0.78), int(w * 0.82), int(h * 1.15)], fill=(215, 18, 28, 70))
    rim = rim.filter(ImageFilter.GaussianBlur(radius=75))
    out = Image.alpha_composite(out, rim)
    return out


def make_thumb(video, thumb_path, title="මේක දැක්කොත් ඉවරයි!", orig_title=None, thumb_hook=None, story_context=""):
    """
    Advanced Studio-Grade 1280x720 High-CTR Thumbnail:
    - Visual strictly matched to the exact Sinhala hook (NO glass-vs-bottle mismatch!)
    - Cinematic contrast, radial vignette & subtle crimson thriller underglow
    - 2x Supersampled 3D vertical-gradient Sinhala typography (White->Silver + Gold->Fiery Orange)
    - Sleek glowing crimson accent bar framing the headline
    """
    w, h = 1280, 720
    raw_bg = thumb_path + "_raw_bg.jpg"

    # Clean 2-4 word GIANT Sinhala hook FIRST so the AI artwork matches it 100%!
    clean_si = _clean_thumb_caption(re.sub(r"#\S+", "", (thumb_hook or title or "")).split("|")[0])
    clean_si = re.sub(r"[A-Za-z0-9]+", "", clean_si).strip()
    clean_si = re.sub(r"\s+", " ", clean_si)
    if not clean_si:
        clean_si = "මේක දැක්කොත් ඉවරයි!"
    if len(clean_si.split()) > 4:
        clean_si = " ".join(clean_si.split()[:4])

    got_cf_bg = generate_cf_horror_bg(orig_title or title, clean_si, story_context, raw_bg)

    if not got_cf_bg:
        dur = media_duration(video)
        # Sample 3 timestamps and keep the sharpest/most visually rich frame
        best_frame = None
        best_size = -1
        for frac in (0.28, 0.50, 0.72):
            cand_f = f"{thumb_path}_cand_{int(frac * 100)}.jpg"
            ts = min(max(dur * frac, 1.5), max(dur - 1.5, 0.5))
            try:
                run(
                    [
                        "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", video,
                        "-frames:v", "1", "-update", "1",
                        "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                        "-q:v", "2", cand_f,
                    ],
                    timeout=90,
                )
                sz = os.path.getsize(cand_f) if os.path.exists(cand_f) else 0
                if sz > best_size:
                    if best_frame and os.path.exists(best_frame):
                        os.remove(best_frame)
                    best_size = sz
                    best_frame = cand_f
                elif os.path.exists(cand_f):
                    os.remove(cand_f)
            except Exception:
                if os.path.exists(cand_f):
                    os.remove(cand_f)
        if best_frame and os.path.exists(best_frame):
            shutil.move(best_frame, raw_bg)

    try:
        # 1. Full-bleed 1280x720 visual + cinematic thriller color grading
        canvas = Image.open(raw_bg).convert("RGBA")
        if canvas.size != (w, h):
            scale = max(w / canvas.width, h / canvas.height)
            nw, nh = int(round(canvas.width * scale)), int(round(canvas.height * scale))
            canvas = canvas.resize((nw, nh), Image.LANCZOS)
            left, top = (nw - w) // 2, (nh - h) // 2
            canvas = canvas.crop((left, top, left + w, top + h))

        canvas = _apply_cinematic_thumbnail_grade(canvas)

        # 2. Render typography at 2x resolution (2560x1440) for razor-sharp anti-aliased 3D edges
        W2, H2 = w * 2, h * 2
        text_layer_2x = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
        d2 = ImageDraw.Draw(text_layer_2x)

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

        lines, si_head_font, en_head_font, used_sz = _fit_balanced_thumb_lines(
            d2, clean_si, si_path, en_path, max_width=W2 - 220, start_size=224, min_size=144
        )
        line_gap = int(used_sz * 1.18)
        block_h = line_gap * len(lines)
        # Position cleanly in lower third (well above YouTube timestamp badge)
        y_head = H2 - block_h - 108

        # Sleek glowing crimson-gold accent bar right beneath the headline
        accent_w = min(W2 - 520, max(540, int(max(_measure_sinhala_width(d2, ln, si_head_font, en_head_font) for ln in lines) * 0.62)))
        ax0 = (W2 - accent_w) // 2
        ay0 = H2 - 74
        bar_glow = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
        bgd = ImageDraw.Draw(bar_glow)
        bgd.rounded_rectangle([ax0, ay0, ax0 + accent_w, ay0 + 14], radius=7, fill=(255, 45, 35, 220))
        bar_glow_soft = bar_glow.filter(ImageFilter.GaussianBlur(radius=18))
        text_layer_2x.alpha_composite(bar_glow_soft)
        text_layer_2x.alpha_composite(bar_glow)

        for idx_ln, ln in enumerate(lines):
            lw = _measure_sinhala_width(d2, ln, si_head_font, en_head_font)
            lx = max(80, (W2 - lw) // 2)
            if idx_ln == 0 and len(lines) > 1:
                # Line 1: Crisp Pure White -> Cool Metallic Silver with subtle crimson glow
                _render_pro_3d_gradient_line(
                    text_layer_2x, lx, y_head, ln, si_head_font, en_head_font,
                    top_rgb=(255, 255, 255),
                    bot_rgb=(215, 224, 236),
                    glow_rgb=(220, 20, 30),
                )
            else:
                # Shock/Climax Line: Electric Gold-Yellow -> Fiery Orange with intense red-orange glow
                _render_pro_3d_gradient_line(
                    text_layer_2x, lx, y_head, ln, si_head_font, en_head_font,
                    top_rgb=(255, 245, 70),
                    bot_rgb=(255, 148, 0),
                    glow_rgb=(255, 38, 18),
                )
            y_head += line_gap

        # 3. Downscale 2x typography smoothly onto 1280x720 thumbnail
        text_layer_1x = text_layer_2x.resize((w, h), Image.LANCZOS)
        canvas = Image.alpha_composite(canvas, text_layer_1x)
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
            "defaultAudioLanguage": "si",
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
        yt_title, yt_desc, yt_tags, thumb_hook = generate_youtube_metadata(orig_title, story_context=story_context)
        make_thumb(out, thumb, title=yt_title, orig_title=orig_title, thumb_hook=thumb_hook, story_context=story_context)

        if skip_upload:
            local_out = f"output_{vid}.mp4"
            local_thumb = f"thumb_{vid}.jpg"
            shutil.copy2(out, local_out)
            if os.path.exists(thumb):
                shutil.copy2(thumb, local_thumb)
            print(f"Upload skipped (--no-upload). Saved locally to {local_out} & {local_thumb}")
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
    print("Running end-to-end offline self-test...")
    with tempfile.TemporaryDirectory() as wd:
        src = os.path.join(wd, "sample_in.mp4")
        run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", "testsrc=duration=10:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", src,
            ],
            timeout=120,
        )
        final_edit("SELFTEST001", src, output_video_path, wd, title="SCP-096 Gemini TTS Test")
        make_thumb(output_video_path, "test_thumb.jpg", title="මේ බෝතලේ බොන්න එපා!", orig_title="SCP-096 Test", thumb_hook="මේ බෝතලේ බොන්න එපා!")
        dur = media_duration(output_video_path)
        size_kb = os.path.getsize(output_video_path) / 1024.0
        print(f"Self-test passed! Output: {output_video_path} ({dur:.2f}s, {size_kb:.1f} KB) + test_thumb.jpg")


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
