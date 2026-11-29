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
GEMINI_TTS_VOICE = os.getenv("GEMINI_TTS_VOICE", "Charon").strip()   # Deep male narrator voice
GEMINI_TTS_STYLE = os.getenv(
    "GEMINI_TTS_STYLE",
    "Deep, calm, suspenseful, slightly eerie Sinhala male horror storyteller with natural human pacing",
).strip()
TTS_ENGINE = os.getenv("TTS_ENGINE", "gemini").strip().lower()       # "gemini" (primary + edge fallback) or "edge"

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

# Edge-TTS Fallback Settings (si-LK-SameeraNeural)
VOICE = os.getenv("TTS_VOICE", "si-LK-SameeraNeural").strip()
VOICE_PITCH = os.getenv("TTS_PITCH", "-2Hz").strip()
VOICE_RATE = os.getenv("TTS_RATE", "-4%").strip()
SPOOKY_AUDIO_FX = os.getenv("SPOOKY_AUDIO_FX", "true").lower() == "true"
ADD_DARK_AMBIENCE = os.getenv("ADD_DARK_AMBIENCE", "true").lower() == "true"

WORDS_PER_SECOND = float(os.getenv("WORDS_PER_SECOND", "2.15"))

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
    sec = max(float(seconds), 0.1)
    run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"anullsrc=r=44100:cl=stereo:d={sec:.2f}",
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
                r = requests.post(endpoint, headers=headers, json=payload, timeout=120)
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
                print(f"   [AI Fallback: Groq {model_name} — check GEMINI_API_KEY for best Sinhala!]")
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
# Continuous Natural Sinhala Storytelling + Proofreading Engine
# ==================================================================

def group_segments_into_chapters(segments, total_video_sec, chapter_sec=210.0):
    if not segments:
        return [
            {
                "index": 0,
                "start": 0.0,
                "end": max(total_video_sec, 10.0),
                "duration": max(total_video_sec, 10.0),
                "text": "",
            }
        ]

    num_chapters = max(1, min(6, int(round(total_video_sec / chapter_sec)) or 1))
    span = max(total_video_sec / num_chapters, 30.0)
    chapters = [
        {"index": i, "start": i * span, "end": min((i + 1) * span, total_video_sec), "texts": []}
        for i in range(num_chapters)
    ]

    for seg in segments:
        s_start = float(seg.get("start", 0.0)) / SPEED
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        idx = min(num_chapters - 1, max(0, int(s_start // span)))
        chapters[idx]["texts"].append(txt)

    result = []
    for ch in chapters:
        dur = max(ch["end"] - ch["start"], 15.0)
        result.append(
            {
                "index": ch["index"],
                "start": ch["start"],
                "end": ch["end"],
                "duration": dur,
                "text": " ".join(ch["texts"]).strip(),
            }
        )
    return result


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


def write_continuous_sinhala_story(chapters, title):
    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය යූටියුබ් භයානක හා අභිරහස් කතා (Horror / SCP Mystery) "
        "කියන දක්ෂ සිංහල කථිකයෙකි.\n\n"
        "ඉතා වැදගත් නීති:\n"
        "1. 100% නිවැරදි, පැහැදිලි, ස්වභාවික ශ්‍රී ලාංකික කථන සිංහල (Spoken Sinhala) භාවිතා කරන්න. "
        "ව්‍යාකරණ වැරදි හෝ නීරස පොත් භාෂාව ('වන්නේය', 'කළේය') භාවිතා කරන්න එපා. "
        "'වුණා', 'කළා', 'තිබුණා', 'හැබැයි ඊට පස්සේ...', 'ඇත්තටම එතන වුණේ...' ලෙස මිනිසෙක් කතාවක් කියන රටාවෙන් ලියන්න.\n"
        "2. ඉංග්‍රීසි අකුරු (A-Z) සහ ඉලක්කම් (0-9) කිසිසේත්ම භාවිතා කරන්න එපා! "
        "සෑම ඉංග්‍රීසි නමක්ම, තාක්ෂණික වචනයක්ම, සහ අංකයක්ම කටහඬින් හරියටම උච්චාරණය වෙන ලෙස සිංහල අකුරෙන්ම ලියන්න.\n"
        "3. ඉල්ලා ඇති වචන ගණන (target words) අනිවාර්යයෙන්ම සම්පූර්ණ කරන්න — කතාව කෙටි කරන්න එපා.\n"
        "4. Patreon, Sponsor, Merch, Dr. Bob subscribe වැනි ප්‍රචාරණ කොටස් සම්පූර්ණයෙන්ම ඉවත් කරන්න.\n"
        "5. ඉමෝජි, තරු ලකුණු (*), මාතෘකා, හෝ වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා. "
        "කටහඬින් කෙලින්ම කියවිය හැකි පිරිසිදු සිංහල ඡේද පමණක් ලියන්න."
    )

    total_chapters = len(chapters)
    prev_tail = ""
    story_chapters = []

    for idx, ch in enumerate(chapters):
        target_words = max(40, int(ch["duration"] * WORDS_PER_SECOND))
        min_words = int(target_words * 0.78)
        part_num = idx + 1

        if part_num == 1:
            flow_note = "මෙය කතාවේ ආරම්භයයි. ප්‍රේක්ෂකයා ඇද බැඳ ගන්නා ලෙස කතාව කෙලින්ම පටන් ගන්න."
        elif part_num == total_chapters:
            flow_note = (
                f"පෙර කොටස අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "එතැනින්ම කතාව කැඩෙන්නේ නැතුව දිගටම ගෙනගොස්, තියුණු අවසානයක් දෙන්න."
            )
        else:
            flow_note = (
                f"පෙර කොටස අවසන් වූයේ මෙසේය: \"{prev_tail}\"\n"
                "කිසිම බාධාවක් හෝ නැවත හැඳින්වීමක් නැතුව එතැනින්ම කතාව දිගටම ගලාගෙන යන්න ලියන්න."
            )

        src_text = ch["text"][:9000] if ch["text"] else f"Tell a detailed, eerie Sinhala horror story based on: {title}"

        user_prompt = (
            f"Video Title: {title}\n"
            f"Story Part: {part_num} of {total_chapters}\n"
            f"Required Length: AT LEAST {min_words} to {target_words} Sinhala words.\n"
            f"{flow_note}\n\n"
            f"Original English Transcript for this section:\n{src_text}\n\n"
            "Write ONLY pure spoken Sinhala story paragraphs (ZERO English letters, ZERO digits):"
        )

        try:
            script = sinhala_phonetic_cleanup(ai_generate(system_prompt, user_prompt, max_tokens=4096))
        except Exception as e:
            print(f"Story chapter {part_num} warning: {str(e)[:120]}")
            script = ""

        word_count = len(script.split())
        if script and word_count < int(target_words * 0.72) and target_words >= 80:
            print(f"Chapter {part_num} had {word_count}/{target_words} words — expanding...")
            try:
                expand_prompt = (
                    f"පහත සිංහල කතා කොටස දැනට වචන {word_count} ක් පමණයි. මෙය වචන {target_words} ක් පමණ වෙනකම් "
                    "තවත් රසවත්ව, පැහැදිලි කථන සිංහලෙන් සම්පූර්ණ කර නැවත ලියන්න (ඉංග්‍රීසි අකුරු හෝ ඉලක්කම් එපා).\n\n"
                    f"Source details:\n{src_text[:5000]}\n\nCurrent draft:\n{script}"
                )
                expanded = sinhala_phonetic_cleanup(ai_generate(system_prompt, expand_prompt, max_tokens=4096))
                if len(expanded.split()) > word_count:
                    script = expanded
            except Exception as e:
                print(f"Chapter {part_num} expansion skipped: {str(e)[:100]}")

        if script:
            script = polish_sinhala_for_tts(script)
        else:
            script = (
                "මේ අඳුරු අභිරහස ඇතුළේ තවත් භයානක දේවල් සිද්ධ වෙමින් තිබුණා. "
                "එතැන හිටපු කාටවත් හිතාගන්න බැරි විදියට හැමදේම වෙනස් වෙන්න පටන් ගත්තා."
            )

        print(f" - Chapter {part_num}/{total_chapters} finalized: {len(script.split())} Sinhala words (target ~{target_words}).")
        story_chapters.append(script)

        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", script) if s.strip()]
        prev_tail = " ".join(sents[-2:])[-350:] if sents else script[-250:]
        time.sleep(1.0)

    return story_chapters


def _split_into_tts_paragraphs(text, max_chars=700):
    raw_paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    chunks = []
    for p in raw_paras:
        if len(p) <= max_chars:
            chunks.append(p)
        else:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", p) if s.strip()]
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
    """
    Generate expressive, human-like Sinhala horror narration using Gemini 3.8 Flash TTS
    (v1beta generateContent with responseModalities=['AUDIO'], prebuilt voice 'Charon',
    and speechMetadata.style). Returns True on success, False if unavailable/quota hit.
    """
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
                r = requests.post(endpoint, headers=headers, json=payload, timeout=120)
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

                # Gemini 3.8 TTS returns WAV with RIFF header by default; handle raw PCM too just in case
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
                                "-c:a", "libmp3lame", "-b:a", "128k", raw_out_mp3,
                            ],
                            timeout=120,
                        )
                    else:
                        run(
                            [
                                "ffmpeg", "-y", "-i", tmp_in, "-ar", "44100", "-ac", "2",
                                "-c:a", "libmp3lame", "-b:a", "128k", raw_out_mp3,
                            ],
                            timeout=120,
                        )
                finally:
                    if os.path.exists(tmp_in):
                        os.remove(tmp_in)

                if os.path.exists(raw_out_mp3) and media_duration(raw_out_mp3) > 0.3:
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(1.2)  # Polite pacing for free-tier RPM
                    return True
            except Exception as e:
                last_err = str(e)

    print(f"Gemini 3.8 TTS warning ({str(last_err)[:140]}), falling back to Edge-TTS...")
    return False


def make_natural_sinhala_tts(text, out_path):
    clean_text = sinhala_phonetic_cleanup(text)
    if not clean_text:
        silent_audio(out_path, 0.35)
        return

    raw_tts = out_path + "_raw.mp3"
    generated = False
    used_gemini_tts = False

    # 1. Primary: Gemini 3.8 Flash TTS (expressive human Sinhala horror narrator, free tier!)
    if TTS_ENGINE == "gemini" and GEMINI_API_KEYS:
        if synthesize_gemini_38_tts(clean_text, raw_tts):
            generated = True
            used_gemini_tts = True

    # 2. Fallback: Edge-TTS (si-LK-SameeraNeural)
    if not generated and HAS_EDGE_TTS:
        for retry in range(3):
            try:
                async def _go():
                    await asyncio.wait_for(
                        edge_tts.Communicate(
                            clean_text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH
                        ).save(raw_tts),
                        timeout=75,
                    )
                asyncio.run(_go())
                if os.path.exists(raw_tts) and os.path.getsize(raw_tts) > 200:
                    generated = True
                    break
            except Exception as e:
                print(f"Edge-TTS attempt {retry + 1} warning: {str(e)[:100]}")
                time.sleep(1.5)

    # 3. Last-resort fallback: gTTS Sinhala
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

    # Clean studio vocal mastering (light touch for Gemini TTS since it already sounds studio-grade)
    if SPOOKY_AUDIO_FX and not used_gemini_tts:
        afilter = (
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=75,lowshelf=g=2.2:f=120,"
            "equalizer=f=2800:t=q:w=1.2:g=2.0,"
            "alimiter=limit=0.95"
        )
    else:
        afilter = "aresample=44100,aformat=channel_layouts=stereo,highpass=f=65,alimiter=limit=0.95"

    try:
        run(
            ["ffmpeg", "-y", "-i", raw_tts, "-filter:a", afilter, "-c:a", "libmp3lame", "-b:a", "128k", out_path],
            timeout=180,
        )
    finally:
        if os.path.exists(raw_tts):
            os.remove(raw_tts)


# ==================================================================
# Seamless Continuous Voiceover Builder (Zero Dead-Silence Gaps!)
# ==================================================================

def generate_continuous_horror_voiceover(vid, video_path, audio_out_path, wd, title, target_dur):
    segments = fetch_youtube_transcript(vid, wd)
    if not segments:
        segments = transcribe_long_audio_groq(video_path, wd)

    chapters = group_segments_into_chapters(segments, target_dur, chapter_sec=210.0)
    print(f"Story divided into {len(chapters)} continuous chapters for {target_dur:.0f}s video. Writing & polishing Sinhala...")
    story_chapters = write_continuous_sinhala_story(chapters, title)

    short_pause = os.path.join(wd, "pause_short.mp3")
    chap_pause = os.path.join(wd, "pause_chap.mp3")
    silent_audio(short_pause, 0.30)
    silent_audio(chap_pause, 0.55)

    concat_files = []
    part_idx = 0

    engine_label = f"Gemini 3.8 Flash TTS ({GEMINI_TTS_VOICE})" if (TTS_ENGINE == "gemini" and GEMINI_API_KEYS) else f"Edge-TTS ({VOICE})"
    print(f"Synthesizing clear natural Sinhala narration via {engine_label}...")
    for c_idx, ch_text in enumerate(story_chapters):
        paras = _split_into_tts_paragraphs(ch_text, max_chars=700)
        for p_idx, p_text in enumerate(paras):
            part_path = os.path.join(wd, f"story_part_{part_idx:03d}.mp3")
            make_natural_sinhala_tts(p_text, part_path)
            if os.path.exists(part_path) and media_duration(part_path) > 0.2:
                concat_files.append(part_path)
                if p_idx < len(paras) - 1:
                    concat_files.append(short_pause)
            part_idx += 1
        if c_idx < len(story_chapters) - 1 and concat_files:
            concat_files.append(chap_pause)
        print(f" - Chapter {c_idx + 1}/{len(story_chapters)} voiced ({len(paras)} smooth paragraphs).")

    if not concat_files:
        silent_audio(audio_out_path, max(target_dur, 3.0))
        return

    concat_list = os.path.join(wd, "concat_voice.txt")
    with open(concat_list, "w", encoding="utf-8") as cf:
        for fp in concat_files:
            safe_fp = fp.replace("'", "'\\''")
            cf.write(f"file '{safe_fp}'\n")

    raw_full = os.path.join(wd, "story_full_raw.mp3")
    run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-c:a", "libmp3lame", "-b:a", "128k", raw_full,
        ],
        timeout=900,
    )

    actual_dur = media_duration(raw_full)
    print(f"Continuous voiceover built: {actual_dur:.1f}s vs target video slot {target_dur:.1f}s.")

    if actual_dur > 5.0 and target_dur > 5.0:
        ratio = actual_dur / target_dur
        if ratio > 1.03 or ratio < 0.96:
            clamped = max(0.93, min(1.12, ratio))
            print(f"Applying gentle global pace fit (atempo={clamped:.3f})...")
            run(
                [
                    "ffmpeg", "-y", "-i", raw_full,
                    "-filter:a", f"atempo={clamped:.3f},aresample=44100,aformat=channel_layouts=stereo",
                    "-c:a", "libmp3lame", "-b:a", "128k", audio_out_path,
                ],
                timeout=600,
            )
            return

    shutil.copy2(raw_full, audio_out_path)


# ==================================================================
# Sinhala YouTube Title, Description & Tags Generator
# ==================================================================

def _sanitize_youtube_text(text, max_len):
    cleaned = (text or "").replace("<", "").replace(">", "").strip()
    return cleaned[:max_len].strip()


def generate_youtube_metadata(orig_title):
    fallback_title = _sanitize_youtube_text(f"{orig_title} | සිංහල භයානක කතා", 95)
    fallback_desc = _sanitize_youtube_text(
        f"{orig_title}\n\n"
        "මෙම භයානක අභිරහස් කතාව අවසානය තෙක්ම බලන්න!\n"
        "තවත් මෙවැනි අභිරහස් හා භයානක කතා සඳහා Subscribe කරන්න.\n\n"
        "#SinhalaHorror #SCP #Mystery #HorrorStory #SriLanka",
        4800,
    )
    fallback_tags = ["Sinhala Horror", "SCP Sinhala", "Mystery", "Horror Story", "Sri Lanka"]
    try:
        raw = ai_generate(
            "You are a Sri Lankan YouTube horror channel SEO expert. "
            "Given an English SCP/horror video title, return ONLY valid JSON:\n"
            '{"title": "catchy, grammatically correct Sinhala horror YouTube title under 85 characters", '
            '"description": "engaging 3-4 line natural Sinhala horror YouTube description + 8 hashtags", '
            '"tags": ["tag1", "tag2", "tag3", "tag4", "tag5"]}\n'
            "Do NOT use '<' or '>' characters anywhere.",
            f"Original title: {orig_title}",
            max_tokens=500,
        )
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)
        yt_title = _sanitize_youtube_text(parsed.get("title") or fallback_title, 95)
        yt_desc = _sanitize_youtube_text(parsed.get("description") or fallback_desc, 4800)
        yt_tags = [str(t)[:30] for t in (parsed.get("tags") or fallback_tags)[:10] if str(t).strip()]
        return yt_title, yt_desc, yt_tags or fallback_tags
    except Exception:
        return fallback_title, fallback_desc, fallback_tags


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


def _build_synced_video_clips(video, orig_dur, target_dur, wd):
    """
    Match the video length EXACTLY to the finished Sinhala narration duration so
    voice and video always end together with zero silent tail:
    - If target_dur is within ~12% of orig_dur: gently adjust playback speed.
    - If voice is shorter than video (< 88% of orig_dur): evenly keep smooth clips
      across the entire video timeline (preserving start, middle, and ending scenes)
      so the cut video matches target_dur to the exact second.
    Returns (input_args, v_chain_prefix, w, h, effective_dur).
    """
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

    fade_start = max(target_dur - 1.0, 0.2)

    # Case 1: Voice is close to original video length -> gentle speed sync (0.88x to 1.14x)
    needed_speed = orig_dur / max(target_dur, 1.0)
    if 0.88 <= needed_speed <= 1.14 or orig_dur <= 15.0:
        eff_speed = max(0.88, min(1.14, needed_speed))
        print(f"Syncing video via gentle speed fit ({eff_speed:.3f}x) -> exact {target_dur:.1f}s.")
        inputs = ["-i", video]
        v_chain = (
            f"[0:v]setpts=(PTS-STARTPTS)/{eff_speed:.4f},{grade},"
            f"fade=t=out:st={fade_start:.2f}:d=1.0[vbase]"
        )
        return inputs, v_chain, w, h, 1

    # Case 2: Voice is shorter than video -> evenly trim smooth clips across the whole story
    if needed_speed > 1.14:
        num_clips = max(4, min(16, int(target_dur / 22) or 4))
        keep_dur = target_dur / num_clips
        win_dur = orig_dur / num_clips
        print(
            f"Voice ({target_dur:.1f}s) is shorter than video ({orig_dur:.1f}s): "
            f"cutting into {num_clips} smooth clips ({keep_dur:.1f}s each) across the full story..."
        )
        inputs = []
        concat_labels = []
        prep_lines = []
        for k in range(num_clips):
            if k == num_clips - 1:
                # Preserve the actual ending scene of the video
                start_sec = max(0.0, orig_dur - keep_dur)
            else:
                start_sec = min(k * win_dur, max(0.0, orig_dur - keep_dur))
            inputs += ["-ss", f"{start_sec:.2f}", "-t", f"{keep_dur:.3f}", "-i", video]
            prep_lines.append(
                f"[{k}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"fps=30,setpts=PTS-STARTPTS[c{k}]"
            )
            concat_labels.append(f"[c{k}]")

        v_chain = (
            ";".join(prep_lines)
            + ";"
            + "".join(concat_labels)
            + f"concat=n={num_clips}:v=1:a=0,{grade},"
            + f"fade=t=out:st={fade_start:.2f}:d=1.0[vbase]"
        )
        return inputs, v_chain, w, h, num_clips

    # Case 3: Voice is slightly longer than video -> gently slow down video to match
    eff_speed = max(0.78, needed_speed)
    print(f"Voice slightly longer than video -> gentle slow-down ({eff_speed:.3f}x) to {target_dur:.1f}s.")
    inputs = ["-i", video]
    v_chain = (
        f"[0:v]setpts=(PTS-STARTPTS)/{eff_speed:.4f},{grade},"
        f"fade=t=out:st={fade_start:.2f}:d=1.0[vbase]"
    )
    return inputs, v_chain, w, h, 1


def final_edit(vid, video, out, wd, title="SCP Horror Story"):
    print(f"Editing video ({VIDEO_MODE} mode, dark horror grade, exact voice-to-video end sync)...")

    dur = media_duration(video)
    if dur <= 0:
        raise Exception("Could not read video duration.")
    approx_out_dur = dur / SPEED

    t_intro = os.path.join(wd, "intro.mp3")
    t_outro = os.path.join(wd, "outro.mp3")
    make_natural_sinhala_tts(INTRO_TEXT, t_intro)
    make_natural_sinhala_tts(OUTRO_TEXT, t_outro)

    intro_dur = media_duration(t_intro)
    outro_dur = media_duration(t_outro)
    use_outro = approx_out_dur > (intro_dur + outro_dur + 4.0)

    story_slot_sec = max(approx_out_dur - intro_dur - (outro_dur if use_outro else 0.0) - 1.2, 4.0)
    t_main = os.path.join(wd, "main_voice.mp3")
    generate_continuous_horror_voiceover(vid, video, t_main, wd, title=title, target_dur=story_slot_sec)

    pause_gap = os.path.join(wd, "gap_intro.mp3")
    silent_audio(pause_gap, 0.45)

    full_narration = os.path.join(wd, "full_narration.mp3")
    nar_list = os.path.join(wd, "nar_concat.txt")
    seq = [t_intro, pause_gap, t_main]
    if use_outro:
        seq += [pause_gap, t_outro]
    with open(nar_list, "w", encoding="utf-8") as nf:
        for fp in seq:
            nf.write(f"file '{fp}'\n")
    run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", nar_list, "-c:a", "libmp3lame", "-b:a", "128k", full_narration],
        timeout=600,
    )

    # Lock final video duration to the EXACT finished narration length (+0.8s smooth fade-out)
    narration_dur = media_duration(full_narration)
    if narration_dur > 4.0:
        final_dur = narration_dur + 0.8
    else:
        final_dur = approx_out_dur

    print(f"Exact End-Sync: narration={narration_dur:.1f}s, orig_video={dur:.1f}s -> final_output={final_dur:.1f}s.")

    v_inputs, v_chain, w, h, v_input_count = _build_synced_video_clips(video, dur, final_dur, wd)
    wm_idx = v_input_count
    nar_idx = v_input_count + 1

    wm_path = os.path.join(wd, "watermark.png")
    make_watermark_overlay(wm_path, w, h)

    inputs = [*v_inputs, "-i", wm_path, "-i", full_narration]
    if ADD_DARK_AMBIENCE:
        a_chain = (
            f"[{nar_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,adelay=300|300[voice];"
            f"sine=frequency=55:sample_rate=44100:duration={final_dur:.2f}[d1];"
            f"sine=frequency=58.2:sample_rate=44100:duration={final_dur:.2f}[d2];"
            f"[d1][d2]amix=inputs=2:normalize=0,lowpass=f=160,volume=0.030,"
            f"aformat=channel_layouts=stereo[drone];"
            f"[voice][drone]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,"
            f"afade=t=out:st={max(final_dur - 1.0, 0.2):.2f}:d=1.0,"
            f"alimiter=limit=0.95,apad[aout]"
        )
    else:
        a_chain = (
            f"[{nar_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,"
            f"adelay=300|300,afade=t=out:st={max(final_dur - 1.0, 0.2):.2f}:d=1.0,"
            f"alimiter=limit=0.95,apad[aout]"
        )

    fc = f"{v_chain};[vbase][{wm_idx}:v]overlay=0:0,format=yuv420p[vout];{a_chain}"
    fc_file = os.path.join(wd, "final_edit.filter")
    with open(fc_file, "w", encoding="utf-8") as f:
        f.write(fc)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex_script", fc_file,
        "-map", "[vout]", "-map", "[aout]",
        "-t", f"{final_dur:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
        "-r", "30", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out,
    ]
    run(cmd, timeout=2400)

    if not os.path.exists(out) or os.path.getsize(out) < 20000:
        raise Exception("Final video was not created correctly.")


def _wrap_thumb_lines(draw, text, font, max_width, max_lines=2):
    words = (text or "").split()
    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip() if cur else w
        box = draw.textbbox((0, 0), test, font=font, stroke_width=6)
        if (box[2] - box[0]) <= max_width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines


def generate_cf_horror_bg(orig_title, out_path):
    """
    Generate a dramatic, text-free 1280x720 horror thumbnail background via
    Cloudflare Workers AI (@cf/black-forest-labs/flux-1-schnell, free daily tier).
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
        r = requests.post(
            url,
            headers=headers,
            json={"prompt": img_prompt[:1800], "steps": 6},
            timeout=90,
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
            # Cover-crop cleanly to 1280x720 without stretching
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
        total += (rbox[2] - rbox[0])
    return total


def _extract_scp_code(orig_title, yt_title):
    for t in (orig_title or "", yt_title or ""):
        m = re.search(r"SCP[\s\-]*(\d{2,5})", t, flags=re.IGNORECASE)
        if m:
            return "SCP", m.group(1)
    return "SCP", "FILE"


def make_thumb(video, thumb_path, title="භයානක අභිරහස් කතාව", orig_title=None):
    """
    Generate a high-CTR 1280x720 Sri Lankan SCP YouTube Thumbnail:
    - Top solid black header band with bold 2-line white Sinhala hook + yellow English subtitle
    - Iconic giant crimson red circle badge on top-left ('SCP' + number) with crisp white outline
    - Bottom 70% cinematic artwork (Cloudflare FLUX AI artwork OR dual video-frame horror collage)
    - Bottom-center black hook bar for maximum mobile readability
    """
    w, h = 1280, 720
    header_h = 212
    art_h = h - header_h

    raw_bg = thumb_path + "_raw_bg.jpg"
    raw_frame2 = thumb_path + "_raw_f2.jpg"
    got_cf_bg = generate_cf_horror_bg(orig_title or title, raw_bg)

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

        # Place bottom artwork (y = header_h .. h)
        art_im = Image.open(raw_bg).convert("RGBA")
        scale = max(w / art_im.width, art_h / art_im.height)
        nw, nh = int(round(art_im.width * scale)), int(round(art_im.height * scale))
        art_im = art_im.resize((nw, nh), Image.LANCZOS)
        left = (nw - w) // 2
        top = (nh - art_h) // 2
        art_im = art_im.crop((left, top, left + w, top + art_h))

        # Subtle dark vignette at top edge of artwork so header blends smoothly
        vig = Image.new("RGBA", (w, art_h), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vig)
        for y in range(0, 48):
            a = int(190 * (1.0 - y / 48.0))
            vd.line([(0, y), (w, y)], fill=(5, 5, 7, a))
        art_im = Image.alpha_composite(art_im, vig)
        canvas.paste(art_im, (0, header_h))

        # Optional circular zoomed inset on bottom-left/center if second video frame exists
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

        # Load Sinhala & English fonts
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
            si_head_font = ImageFont.truetype(si_path, 50)
            en_head_font = ImageFont.truetype(en_path, 48)
            en_sub_font = ImageFont.truetype(en_path, 34)
            circle_top_font = ImageFont.truetype(en_path, 76)
            circle_num_font = ImageFont.truetype(en_path, 86)
            bar_si_font = ImageFont.truetype(si_path, 32)
            bar_en_font = ImageFont.truetype(en_path, 30)
        except Exception:
            si_head_font = en_head_font = en_sub_font = circle_top_font = circle_num_font = bar_si_font = bar_en_font = ImageFont.load_default()

        # 1. Giant Iconic Red SCP Circle Badge (top-left, overlapping black header & art)
        cx, cy, rad = 165, 165, 145
        # Drop shadow
        d.ellipse([cx - rad + 5, cy - rad + 7, cx + rad + 5, cy + rad + 7], fill=(0, 0, 0, 180))
        # Red circle with crisp white border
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

        # 2. Top-Right Bold 2-Line White Sinhala Headline (centered in x = 335..1245)
        right_x0, right_x1 = 335, w - 35
        right_w = right_x1 - right_x0
        clean_si = re.sub(r"#\S+", "", title or "").split("|")[0].strip()
        if not clean_si:
            clean_si = "භයානක අභිරහස් කතාව අවසානය දක්වා බලන්න"

        lines = _wrap_thumb_lines(d, clean_si, si_head_font, max_width=right_w - 20, max_lines=2)
        y_head = 16 if len(lines) == 2 else 46
        for ln in lines:
            lw = _measure_mixed_width(d, ln, si_head_font, en_head_font)
            lx = right_x0 + max(0, (right_w - lw) // 2)
            _draw_mixed_line(d, lx, y_head, ln, si_head_font, en_head_font, fill=(255, 255, 255, 255))
            y_head += 66

        # 3. Yellow/Gold Uppercase English Subtitle directly beneath Sinhala headline
        sub_en = re.sub(r"[^A-Za-z0-9\s\-:\.'!?]", "", orig_title or "").strip().upper()
        if len(sub_en) > 36:
            sub_en = sub_en[:35].rsplit(" ", 1)[0]
        if not sub_en:
            sub_en = "SINHALA HORROR STORY"
        sb = d.textbbox((0, 0), sub_en, font=en_sub_font)
        sw = sb[2] - sb[0]
        sx = right_x0 + max(0, (right_w - sw) // 2)
        d.text((sx, header_h - 52), sub_en, font=en_sub_font, fill=(228, 198, 28, 255))

        # 4. Bottom-Center Black Hook Strip (just like viral Sri Lankan SCP thumbnails)
        hook_text = f"{scp_top} {scp_num} සම්පූර්ණ සිංහල කතාව"
        hw = _measure_mixed_width(d, hook_text, bar_si_font, bar_en_font)
        pad_x = 34
        bar_w = min(w - 160, hw + pad_x * 2)
        bx0 = (w - bar_w) // 2
        by0 = h - 68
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
        yt_title, yt_desc, yt_tags = generate_youtube_metadata(orig_title)
        out = os.path.join(wd, "out.mp4")
        thumb = os.path.join(wd, "thumb.jpg")
        final_edit(vid, src, out, wd, title=orig_title)
        make_thumb(out, thumb, title=yt_title, orig_title=orig_title)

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
