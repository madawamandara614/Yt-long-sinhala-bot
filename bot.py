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


# ==================================================================
# Configuration (ALL Secrets Loaded Strictly from Environment / GitHub Secrets)
# Safe for Public GitHub Repositories — NEVER hardcode keys or cookies here!
# ==================================================================

# Target YouTube Channel (supports @handle URL, channel URL, or UC... Channel ID)
YOUTUBE_CHANNEL_URL = os.getenv("YOUTUBE_CHANNEL_URL", "https://www.youtube.com/@Dr_Bob").strip()
CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
CUSTOM_VIDEO_URL = os.getenv("CUSTOM_VIDEO_URL", "").strip()

# Popular Long Video Filtering (in seconds)
MIN_VIDEO_DURATION = int(os.getenv("MIN_VIDEO_DURATION", "120"))     # Skip Shorts (< 2 min)
MAX_VIDEO_DURATION = int(os.getenv("MAX_VIDEO_DURATION", "1800"))    # Strictly under 30 min (< 1800s)
CHANNEL_SCAN_LIMIT = int(os.getenv("CHANNEL_SCAN_LIMIT", "200"))     # Videos to scan when sorting by Popular

# AI API Keys (Set in GitHub Repo -> Settings -> Secrets and variables -> Actions)
GEMINI_API_KEYS = [
    k.strip()
    for k in (os.getenv("GEMINI_API_KEYS") or os.getenv("GEMINI_API_KEY") or "").split(",")
    if k.strip()
]
GEMINI_MODELS = [
    m.strip()
    for m in os.getenv(
        "GEMINI_MODELS",
        "gemini-3.6-flash,gemini-3.5-flash-lite,gemini-3.8-flash",
    ).split(",")
    if m.strip()
]

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY", "").strip()
RAPIDAPI_HOST = os.getenv("RAPIDAPI_HOST", "youtube-v2.p.rapidapi.com").strip()

# Buffer GraphQL API Settings (YouTube Publishing)
BUFFER_GRAPHQL_URL = os.getenv("BUFFER_GRAPHQL_URL", "https://api.buffer.com").strip()
BUFFER_API_KEY = os.getenv("BUFFER_API_KEY", "").strip()
BUFFER_YOUTUBE_CHANNEL_ID = os.getenv("BUFFER_YOUTUBE_CHANNEL_ID", "").strip()  # Optional (auto-detected if empty)
BUFFER_POST_MODE = os.getenv("BUFFER_POST_MODE", "shareNow").strip()            # shareNow | addToQueue
YOUTUBE_CATEGORY_ID = os.getenv("YOUTUBE_CATEGORY_ID", "24").strip()            # 24=Entertainment, 1=Film & Animation
YOUTUBE_PRIVACY = os.getenv("YOUTUBE_PRIVACY", "public").strip()                # public | unlisted | private

# GitHub Release Public Media Hosting (built-in free hosting for Buffer video URLs on GitHub Actions)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "").strip()
MEDIA_RELEASE_TAG = os.getenv("MEDIA_RELEASE_TAG", "buffer-media").strip()

# YouTube Cookies (Optional — store in GitHub Secret YT_COOKIES_B64 or YT_COOKIES)
YT_COOKIES_B64 = os.getenv("YT_COOKIES_B64", "").strip()
YT_COOKIES = os.getenv("YT_COOKIES", "").strip()

# Bot Run Limits
PER_RUN = int(os.getenv("PER_RUN", "1"))
MAX_TRIES = int(os.getenv("MAX_TRIES", "3"))

# Video Layout & Speed
# "landscape" (1280x720, 16:9) or "vertical" (720x1280, 9:16)
VIDEO_MODE = os.getenv("VIDEO_MODE", "landscape").strip().lower()
SPEED = float(os.getenv("VIDEO_SPEED", "1.02"))

# Sinhala Male Spooky Voice Settings (Microsoft Edge Neural TTS — 100% Free, No API Key)
VOICE = os.getenv("TTS_VOICE", "si-LK-SameeraNeural").strip()
VOICE_PITCH = os.getenv("TTS_PITCH", "-10Hz").strip()
VOICE_RATE = os.getenv("TTS_RATE", "-5%").strip()
SPOOKY_AUDIO_FX = os.getenv("SPOOKY_AUDIO_FX", "true").lower() == "true"
ADD_DARK_AMBIENCE = os.getenv("ADD_DARK_AMBIENCE", "true").lower() == "true"

# Sinhala Horror Intro & Outro
INTRO_TEXT = os.getenv(
    "INTRO_TEXT",
    "අඳුරු රහස් ලෝකයට ඔබව සාදරයෙන් පිළිගන්නවා. මේ භයානක කතාව අවසානය තෙක්ම බලන්න.",
)
OUTRO_TEXT = os.getenv(
    "OUTRO_TEXT",
    "මෙවැනි තවත් භයානක හා අභිරහස් කතා බලන්න අපේ යූටියුබ් චැනලය සබ්ස්ක්‍රයිබ් කරන්න අමතක කරන්න එපා.",
)

BRAND_WATERMARK = os.getenv("BRAND_WATERMARK", "").strip()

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
# Helpers & Cloud Datacenter Bypass Setup
# ==================================================================

def _is_port_open(host, port):
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except Exception:
        return False


def ensure_cloud_bypass_env():
    global WARP_PROXY, _CLOUD_ENV_READY
    if _CLOUD_ENV_READY:
        return
    _CLOUD_ENV_READY = True

    if not os.getenv("GITHUB_ACTIONS") and not os.getenv("AUTO_CLOUD_BYPASS"):
        return

    if _is_port_open("127.0.0.1", 1080):
        WARP_PROXY = "socks5h://127.0.0.1:1080"
        return

    print("Setting up Cloudflare WARP proxy for cloud runner...")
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
        for _ in range(12):
            time.sleep(0.5)
            if _is_port_open("127.0.0.1", 1080):
                WARP_PROXY = "socks5h://127.0.0.1:1080"
                print("Cloudflare WARP proxy active on 127.0.0.1:1080!")
                break
    except Exception as e:
        print(f"WARP proxy setup skipped: {str(e)[:120]}")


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


def silent_audio(path, seconds=3.0):
    sec = max(float(seconds), 0.5)
    run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"anullsrc=r=44100:cl=stereo:d={sec:.2f}",
            "-c:a", "libmp3lame", "-q:a", "4", path,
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

def get_popular_long_videos_from_channel():
    """
    Fetch popular long-form YouTube videos strictly under MAX_VIDEO_DURATION (default < 30 min)
    and above MIN_VIDEO_DURATION (default >= 2 min), sorted by highest view count first.
    """
    if CUSTOM_VIDEO_URL:
        vid = extract_video_id(CUSTOM_VIDEO_URL)
        if vid:
            print(f"Using custom video override: {vid}")
            return [vid]

    videos_url = _normalize_channel_videos_url(YOUTUBE_CHANNEL_URL)
    print(f"Fetching POPULAR videos (< {MAX_VIDEO_DURATION // 60} min) from {videos_url}...")
    candidates = []

    # Method 1: yt-dlp flat playlist extraction + sort by view_count descending
    if HAS_YTDLP:
        try:
            ydl_opts = {
                "extract_flat": True,
                "playlistend": CHANNEL_SCAN_LIMIT,
                "quiet": True,
                "no_warnings": True,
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
                    if not vid or len(vid) != 11:
                        continue
                    # Enforce strictly under 30 minutes (< MAX_VIDEO_DURATION) and skip Shorts
                    if dur is None:
                        continue
                    if dur < MIN_VIDEO_DURATION or dur >= MAX_VIDEO_DURATION:
                        continue
                    candidates.append({"id": vid, "views": views, "duration": dur, "title": title})

            if candidates:
                # Sort by view_count descending (most popular first)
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

    # Method 2: RapidAPI /channel/videos?sort_by=popular fallback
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
                    length_str = str(item.get("video_length") or "")
                    dur_sec = _parse_duration_text(length_str)
                    if dur_sec and (dur_sec < MIN_VIDEO_DURATION or dur_sec >= MAX_VIDEO_DURATION):
                        continue
                    if vid and len(vid) == 11:
                        vids.append(vid)
                if vids:
                    return list(dict.fromkeys(vids))
        except Exception as e:
            print(f"RapidAPI popular fetch warning: {e}")

    # Method 3: YouTube RSS feed fallback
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


def _parse_duration_text(text):
    """Parse strings like '14:22' or '1:05:10' into total seconds."""
    parts = [p for p in re.findall(r"\d+", text or "")]
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    return 0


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


# ==================================================================
# Video Download (720p MP4 with Cloud Bypass + Duration Safety Check)
# ==================================================================

def download_video(vid, dest):
    ensure_cloud_bypass_env()
    print(f"Downloading video {vid}...")
    url = f"https://www.youtube.com/watch?v={vid}"
    title = get_video_title_oembed(vid)

    if HAS_YTDLP:
        proxy_list = [WARP_PROXY, None] if WARP_PROXY else [None]
        client_strategies = [
            (["tv_downgraded", "web_embedded"], False, True),
            (["android_vr", "tv_downgraded"], False, True),
            (["mweb", "tv_downgraded"], True, False),
            (["web_creator", "tv_downgraded"], True, False),
            (None, True, False),
            (["ios"], False, True),
        ]

        for proxy_url in proxy_list:
            for client, use_cookies, skip_webpage in client_strategies:
                _cleanup_partial(dest)
                ext_args = {}
                if client:
                    ext_args["player_client"] = client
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
                    "retries": 3,
                    "fragment_retries": 3,
                    "extractor_retries": 3,
                    "socket_timeout": 30,
                }
                if proxy_url:
                    opts["proxy"] = proxy_url
                if use_cookies and _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
                    opts["cookiefile"] = _TEMP_COOKIE_PATH
                if ext_args:
                    opts["extractor_args"] = {"youtube": ext_args}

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
                    print(f"yt-dlp ({client}, proxy={bool(proxy_url)}) failed: {str(e)[:140]}")

    try:
        from pytubefix import YouTube
        proxies = {"http": WARP_PROXY, "https": WARP_PROXY} if WARP_PROXY else None
        for client in ["WEB", "ANDROID_VR", "MWEB", "IOS"]:
            try:
                _cleanup_partial(dest)
                yt = YouTube(url, client=client, proxies=proxies)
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
                        return yt.title or title
            except Exception as e:
                print(f"pytubefix ({client}) failed: {str(e)[:120]}")
    except ImportError:
        pass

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
            }
            if _TEMP_COOKIE_PATH and os.path.exists(_TEMP_COOKIE_PATH):
                opts["cookiefile"] = _TEMP_COOKIE_PATH
            if WARP_PROXY:
                opts["proxy"] = WARP_PROXY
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
# AI Script Writer: Gemini API (Primary, Free Tier + Key Rotation) -> Groq Fallback
# ==================================================================

def gemini_generate(system_prompt, user_prompt, max_tokens=2048, temperature=0.75):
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
                f"{model}:generateContent?key={key}"
            )
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": max_tokens,
                },
            }
            try:
                r = requests.post(endpoint, json=payload, timeout=90)
                if r.status_code == 429:
                    last_err = f"{model} rate-limited (429)"
                    _GEMINI_KEY_IDX = (_GEMINI_KEY_IDX + 1) % num_keys
                    time.sleep(1.5)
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
                        return text
            except Exception as e:
                last_err = str(e)

    raise Exception(f"All Gemini models/keys failed: {last_err}")


def groq_chat(system_prompt, user_prompt, max_tokens=1500):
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
                "temperature": 0.75,
                "max_tokens": max_tokens,
            }
            r = requests.post(url, headers=headers, json=payload, timeout=60)
            if r.status_code != 200:
                last_err = f"{model_name} HTTP {r.status_code}: {r.text[:160]}"
                continue
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            if content:
                return content
        except Exception as e:
            last_err = str(e)
    raise Exception(f"All Groq models failed: {last_err}")


def ai_generate(system_prompt, user_prompt, max_tokens=2048):
    if GEMINI_API_KEYS:
        try:
            return gemini_generate(system_prompt, user_prompt, max_tokens=max_tokens)
        except Exception as e:
            print(f"Gemini warning ({str(e)[:120]}), trying Groq fallback...")
    if GROQ_API_KEY:
        return groq_chat(system_prompt, user_prompt, max_tokens=max_tokens)
    raise Exception("Neither GEMINI_API_KEY nor GROQ_API_KEY is configured.")


def group_segments_into_beats(segments, beat_seconds=45.0):
    if not segments:
        return []
    beats = []
    curr_start = float(segments[0]["start"]) / SPEED
    curr_end = float(segments[0]["end"]) / SPEED
    curr_texts = []

    for seg in segments:
        s_start = float(seg["start"]) / SPEED
        s_end = float(seg["end"]) / SPEED
        txt = (seg.get("text") or "").strip()
        if not txt:
            continue
        if curr_texts and (s_end - curr_start) >= beat_seconds:
            beats.append(
                {
                    "start": curr_start,
                    "end": curr_end,
                    "duration": max(curr_end - curr_start, 4.0),
                    "text": " ".join(curr_texts),
                }
            )
            curr_start = s_start
            curr_texts = []
        curr_texts.append(txt)
        curr_end = max(curr_end, s_end)

    if curr_texts:
        beats.append(
            {
                "start": curr_start,
                "end": curr_end,
                "duration": max(curr_end - curr_start, 4.0),
                "text": " ".join(curr_texts),
            }
        )
    return beats


def rewrite_beats_to_sinhala_horror(beats, title):
    system_prompt = (
        "ඔබ ශ්‍රී ලංකාවේ අතිශය ජනප්‍රිය භයානක හා අභිරහස් (Horror / SCP Mystery) කතා කියන කථිකයෙකි. "
        "ඔබට ලැබෙන ඉංග්‍රීසි වීඩියෝ ස්ක්‍රිප්ට් කොටස් (JSON array) ඉතා ස්වභාවික, කුතුහලය දනවන, "
        "ටිකක් බය හිතෙන සිංහල කථන ශෛලියෙන් (Spoken Sinhala horror narration) නැවත ලියන්න.\n"
        "වැදගත් නීති:\n"
        "1. සෑම කොටසකම 'target_words' ගණනට ඉතා ආසන්නව සිංහල වචන ගණන තබා ගන්න (වීඩියෝවේ වේලාවට ගැළපීමට).\n"
        "2. වචනෙන් වචන පරිවර්තනය නොකර, රසවත් හා භීතිය දනවන කතන්දර රටාවකින් ලියන්න.\n"
        "3. මුල් වීඩියෝවේ ඇති Patreon, sponsor, subscribe, Dr. Bob merch වැනි ප්‍රචාරණ කොටස් ඉවත් කර "
        "ඒ වෙනුවට අභිරහස් කතාවට ගැළපෙන සිංහල වාක්‍යයක් දමන්න.\n"
        "4. ඉමෝජි, තරු ලකුණු (*), වරහන් ඇතුළේ ශබ්ද උපදෙස් කිසිවක් දාන්න එපා — "
        "කටහඬින් කෙලින්ම කියවිය හැකි පිරිසිදු සිංහල පෙළ පමණක් ලියන්න.\n"
        "5. පිළිතුර අනිවාර්යයෙන්ම වලංගු JSON array එකක් ලෙස පමණක් දෙන්න: "
        '[{"id": 0, "sinhala": "..."}, ...]'
    )

    batch_size = 4
    sinhala_map = {}

    for start_idx in range(0, len(beats), batch_size):
        batch = beats[start_idx : start_idx + batch_size]
        req_items = []
        for offset, b in enumerate(batch):
            idx = start_idx + offset
            target_words = max(10, int(b["duration"] * 1.9))
            req_items.append(
                {
                    "id": idx,
                    "duration_sec": round(b["duration"], 1),
                    "target_words": target_words,
                    "english_transcript": b["text"][:1800],
                }
            )

        user_prompt = (
            f"Video Title: {title}\n"
            f"Rewrite these sequential story beats into spooky spoken Sinhala narration. "
            f"Return ONLY valid JSON array.\n\n"
            f"{json.dumps(req_items, ensure_ascii=False)}"
        )

        try:
            raw = ai_generate(system_prompt, user_prompt, max_tokens=3000)
            m = re.search(r"\[.*\]", raw, flags=re.DOTALL)
            parsed = json.loads(m.group(0) if m else raw)
            for obj in parsed:
                if isinstance(obj, dict) and "id" in obj and obj.get("sinhala"):
                    cleaned = re.sub(r"[*_#`\[\]()]", "", str(obj["sinhala"])).strip()
                    sinhala_map[int(obj["id"])] = cleaned
            print(f"Rewrote Sinhala horror script beats {start_idx + 1}-{start_idx + len(batch)}/{len(beats)}.")
            time.sleep(1.0)
        except Exception as e:
            print(f"Batch {start_idx} JSON script rewrite warning: {str(e)[:140]}")
            for offset, b in enumerate(batch):
                idx = start_idx + offset
                target_words = max(10, int(b["duration"] * 1.9))
                try:
                    single = ai_generate(
                        "Rewrite the given English horror transcript into spooky, natural spoken Sinhala "
                        f"in about {target_words} words. Output ONLY clean Sinhala narration text with no symbols.",
                        b["text"][:1500],
                        max_tokens=600,
                    )
                    sinhala_map[idx] = re.sub(r"[*_#`\[\]()]", "", single).strip()
                except Exception:
                    sinhala_map[idx] = "මෙම අභිරහස් සිදුවීම තවදුරටත් භයානක අතට හැරෙමින් තිබුණා."

    for idx, b in enumerate(beats):
        b["sinhala"] = sinhala_map.get(
            idx, "මේ අඳුරු අභිරහස තුළ සැඟවුණු භයානක සත්‍යය දැන් එළිවෙමින් තිබෙනවා."
        )
    return beats


# ==================================================================
# Sinhala Male Spooky TTS (Edge-TTS si-LK-SameeraNeural + Horror Audio FX)
# ==================================================================

def make_spooky_sinhala_tts(text, out_path, max_duration_sec=None):
    clean_text = (text or "").strip()
    if not clean_text:
        silent_audio(out_path, 1.5)
        return

    raw_tts = out_path + "_raw.mp3"
    generated = False

    if HAS_EDGE_TTS:
        for retry in range(2):
            try:
                async def _go():
                    await asyncio.wait_for(
                        edge_tts.Communicate(
                            clean_text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH
                        ).save(raw_tts),
                        timeout=60,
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
                    "-filter:a", "asetrate=24000*0.86,atempo=1.08,aresample=44100",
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
        silent_audio(out_path, 2.0)
        return

    atempo_filter = ""
    if max_duration_sec and max_duration_sec > 2.0:
        actual_dur = media_duration(raw_tts)
        if actual_dur > max_duration_sec:
            ratio = min(actual_dur / max_duration_sec, 1.24)
            if ratio > 1.03:
                atempo_filter = f"atempo={ratio:.3f},"

    if SPOOKY_AUDIO_FX:
        afilter = (
            f"{atempo_filter}"
            "aresample=44100,aformat=channel_layouts=stereo,"
            "highpass=f=65,bass=g=4:f=110:w=0.6,"
            "aecho=0.82:0.70:42|78:0.20|0.11,"
            "alimiter=limit=0.95"
        )
    else:
        afilter = f"{atempo_filter}aresample=44100,aformat=channel_layouts=stereo,alimiter=limit=0.95"

    try:
        run(
            ["ffmpeg", "-y", "-i", raw_tts, "-filter:a", afilter, "-c:a", "libmp3lame", "-b:a", "128k", out_path],
            timeout=180,
        )
    finally:
        if os.path.exists(raw_tts):
            os.remove(raw_tts)


# ==================================================================
# Synced Long-Video Voiceover Builder
# ==================================================================

def generate_synced_horror_voiceover(
    vid, video_path, audio_out_path, wd, safe_start_ms, max_end_ms, title, out_dur
):
    segments = fetch_youtube_transcript(vid, wd)
    if not segments:
        segments = transcribe_long_audio_groq(video_path, wd)

    if segments:
        beats = group_segments_into_beats(segments, beat_seconds=45.0)
    else:
        print("No transcript/speech found; generating short Sinhala horror narration from title...")
        beats = [
            {
                "start": safe_start_ms / 1000.0,
                "end": min(out_dur - 2.0, (safe_start_ms / 1000.0) + 25.0),
                "duration": 25.0,
                "text": f"Introduce the terrifying SCP mystery titled '{title}' in an eerie, suspenseful way.",
            }
        ]

    print(f"Video grouped into {len(beats)} narrative beats. Writing Sinhala horror script...")
    beats = rewrite_beats_to_sinhala_horror(beats, title)

    print("Synthesizing Sinhala male horror voiceover (si-LK-SameeraNeural)...")
    placed_chunks = []
    last_end_ms = safe_start_ms

    for i, b in enumerate(beats):
        orig_start_ms = int(b["start"] * 1000)
        actual_delay = max(orig_start_ms, last_end_ms + 150)
        if max_end_ms and actual_delay >= (max_end_ms - 800):
            break

        next_beat_start_ms = (
            int(beats[i + 1]["start"] * 1000) if (i + 1) < len(beats) else max_end_ms
        )
        slot_sec = max(((next_beat_start_ms or int(out_dur * 1000)) - actual_delay) / 1000.0, 3.0)

        chunk_path = os.path.join(wd, f"beat_{i}.mp3")
        try:
            make_spooky_sinhala_tts(b["sinhala"], chunk_path, max_duration_sec=slot_sec)
            c_dur = int(media_duration(chunk_path) * 1000)
            if c_dur <= 0:
                continue
            placed_chunks.append({"path": chunk_path, "delay": actual_delay})
            last_end_ms = actual_delay + c_dur
            print(f" - Beat {i + 1}/{len(beats)} ready at {actual_delay / 1000:.1f}s ({c_dur / 1000:.1f}s)")
        except Exception as e:
            print(f"TTS error on beat {i + 1}: {e}")

    if not placed_chunks:
        silent_audio(audio_out_path, seconds=max(out_dur, 5.0))
        return

    print("Compositing synced Sinhala voiceover track...")
    cmd = ["ffmpeg", "-y"]
    for p in placed_chunks:
        cmd.extend(["-i", p["path"]])

    if len(placed_chunks) == 1:
        dly = placed_chunks[0]["delay"]
        fc = f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,adelay={dly}|{dly}[aout]"
    else:
        fc_lines = []
        mix_inputs = ""
        for idx, p in enumerate(placed_chunks):
            dly = p["delay"]
            fc_lines.append(
                f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35,adelay={dly}|{dly}[a{idx}]"
            )
            mix_inputs += f"[a{idx}]"
        fc_lines.append(
            f"{mix_inputs}amix=inputs={len(placed_chunks)}:duration=longest:"
            "dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
        )
        fc = ";".join(fc_lines)

    fc_file = os.path.join(wd, "voice_mix.filter")
    with open(fc_file, "w", encoding="utf-8") as f:
        f.write(fc)

    cmd.extend(["-filter_complex_script", fc_file, "-map", "[aout]", "-c:a", "libmp3lame", "-b:a", "128k", audio_out_path])
    run(cmd, timeout=900)


# ==================================================================
# YouTube Title & Description Generator (Sanitized for Buffer YouTube Rules)
# ==================================================================

def _sanitize_youtube_text(text, max_len):
    """Buffer & YouTube reject '<' and '>' in titles and descriptions."""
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
    try:
        raw = ai_generate(
            "You are a Sri Lankan YouTube horror channel SEO expert. "
            "Given an English SCP/horror video title, return ONLY valid JSON with two fields:\n"
            '{"title": "catchy Sinhala horror YouTube title under 85 characters", '
            '"description": "engaging 3-4 line Sinhala horror YouTube description + 8 relevant hashtags"}\n'
            "Do NOT use '<' or '>' characters anywhere.",
            f"Original title: {orig_title}",
            max_tokens=450,
        )
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        parsed = json.loads(m.group(0) if m else raw)
        yt_title = _sanitize_youtube_text(parsed.get("title") or fallback_title, 95)
        yt_desc = _sanitize_youtube_text(parsed.get("description") or fallback_desc, 4800)
        return yt_title, yt_desc
    except Exception:
        return fallback_title, fallback_desc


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


def final_edit(vid, video, out, wd, title="SCP Horror Story"):
    print(f"Editing video ({VIDEO_MODE} mode, dark horror grade, synced Sinhala voice)...")

    dur = media_duration(video)
    if dur <= 0:
        raise Exception("Could not read video duration.")
    out_dur = dur / SPEED

    t_intro = os.path.join(wd, "intro.mp3")
    t_outro = os.path.join(wd, "outro.mp3")
    make_spooky_sinhala_tts(INTRO_TEXT, t_intro)
    make_spooky_sinhala_tts(OUTRO_TEXT, t_outro)

    intro_ms = 400
    intro_dur_ms = int(media_duration(t_intro) * 1000)
    safe_main_start = intro_ms + intro_dur_ms + 300

    outro_dur = media_duration(t_outro)
    outro_start = out_dur - outro_dur - 0.5
    use_outro = outro_start > (safe_main_start / 1000.0) + 1.0
    outro_ms = int(max(outro_start, 0) * 1000)

    t_main = os.path.join(wd, "main_voice.mp3")
    generate_synced_horror_voiceover(
        vid, video, t_main, wd,
        safe_main_start,
        max_end_ms=(outro_ms if use_outro else int(out_dur * 1000)),
        title=title,
        out_dur=out_dur,
    )

    if VIDEO_MODE == "vertical":
        w, h = 720, 1280
        v_chain = (
            f"[0:v]hflip,setpts=(PTS-STARTPTS)/{SPEED},split=2[vbg][vfg];"
            f"[vbg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=25:25,eq=brightness=-0.18:contrast=1.1[bg];"
            f"[vfg]scale={w}:-2:force_original_aspect_ratio=decrease,"
            f"eq=brightness=-0.04:contrast=1.08:saturation=0.92[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[vbase]"
        )
    else:
        w, h = 1280, 720
        v_chain = (
            f"[0:v]hflip,scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"eq=brightness=-0.04:contrast=1.08:saturation=0.90,"
            f"vignette=PI/4.5,setpts=(PTS-STARTPTS)/{SPEED}[vbase]"
        )

    wm_path = os.path.join(wd, "watermark.png")
    make_watermark_overlay(wm_path, w, h)

    inputs = ["-i", video, "-i", wm_path, "-i", t_main, "-i", t_intro]
    audio_labels = ["[main_voice]", "[t1]"]
    a_chain = (
        f"[2:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.35[main_voice];"
        f"[3:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.40,adelay={intro_ms}|{intro_ms}[t1];"
    )
    next_idx = 4

    if use_outro:
        inputs += ["-i", t_outro]
        a_chain += (
            f"[{next_idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
            f"volume=1.40,adelay={outro_ms}|{outro_ms}[t2];"
        )
        audio_labels.append("[t2]")
        next_idx += 1

    if ADD_DARK_AMBIENCE:
        a_chain += (
            f"sine=frequency=55:sample_rate=44100:duration={out_dur:.2f}[d1];"
            f"sine=frequency=58.5:sample_rate=44100:duration={out_dur:.2f}[d2];"
            f"[d1][d2]amix=inputs=2:normalize=0,lowpass=f=180,volume=0.045,"
            f"aformat=channel_layouts=stereo[drone];"
        )
        audio_labels.append("[drone]")

    mix_in = "".join(audio_labels)
    fc = (
        f"{v_chain};"
        f"[vbase][1:v]overlay=0:0,format=yuv420p[vout];"
        f"{a_chain}"
        f"{mix_in}amix=inputs={len(audio_labels)}:duration=longest:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.95,apad[aout]"
    )

    fc_file = os.path.join(wd, "final_edit.filter")
    with open(fc_file, "w", encoding="utf-8") as f:
        f.write(fc)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex_script", fc_file,
        "-map", "[vout]", "-map", "[aout]",
        "-t", f"{out_dur:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
        "-r", "30", "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out,
    ]
    run(cmd, timeout=2400)

    if not os.path.exists(out) or os.path.getsize(out) < 20000:
        raise Exception("Final video was not created correctly.")


# ==================================================================
# Free Public Video Hosting for Buffer (GitHub Release Asset -> Litterbox Fallback)
# ==================================================================

def upload_video_for_public_url(video_path, asset_name):
    """
    Buffer's GraphQL API requires a publicly accessible HTTPS URL for video assets.
    1. On GitHub Actions (Public Repo): uploads to a GitHub Release asset (free, up to 2 GB, permanent URL).
    2. Fallback: uploads to litterbox.catbox.moe (free 72h host, up to 1 GB).
    """
    if GITHUB_TOKEN and GITHUB_REPOSITORY:
        try:
            print(f"Hosting {asset_name} on GitHub Release ({MEDIA_RELEASE_TAG}) for Buffer...")
            gh_headers = {
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
            }
            rel_api = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"
            r = requests.get(f"{rel_api}/tags/{MEDIA_RELEASE_TAG}", headers=gh_headers, timeout=30)
            if r.status_code == 404:
                r = requests.post(
                    rel_api,
                    headers=gh_headers,
                    json={
                        "tag_name": MEDIA_RELEASE_TAG,
                        "name": "Buffer Media Hosting",
                        "body": "Auto-hosted rendered videos for Buffer GraphQL publishing.",
                        "draft": False,
                        "prerelease": False,
                    },
                    timeout=30,
                )
            r.raise_for_status()
            rel_data = r.json()
            upload_url_base = rel_data["upload_url"].split("{")[0]

            # Remove existing asset with the same name if re-running
            for existing in rel_data.get("assets", []):
                if existing.get("name") == asset_name:
                    requests.delete(
                        f"{rel_api}/assets/{existing['id']}", headers=gh_headers, timeout=30
                    )

            with open(video_path, "rb") as vf:
                up = requests.post(
                    upload_url_base,
                    params={"name": asset_name},
                    headers={
                        "Authorization": f"Bearer {GITHUB_TOKEN}",
                        "Content-Type": "video/mp4",
                    },
                    data=vf,
                    timeout=1800,
                )
            up.raise_for_status()
            public_url = up.json().get("browser_download_url")
            if public_url:
                print(f"Public video URL ready: {public_url}")
                return public_url
        except Exception as e:
            print(f"GitHub Release upload warning ({str(e)[:140]}), trying Litterbox fallback...")

    # Fallback: Litterbox (72-hour public file host, up to 1 GB)
    print("Uploading rendered video to Litterbox (72h temporary public host)...")
    with open(video_path, "rb") as vf:
        r = requests.post(
            "https://litterbox.catbox.moe/resources/internals/api.php",
            data={"reqtype": "fileupload", "time": "72h"},
            files={"fileToUpload": (asset_name, vf, "video/mp4")},
            timeout=1800,
        )
    r.raise_for_status()
    public_url = r.text.strip()
    if not public_url.startswith("http"):
        raise Exception(f"Unexpected host response: {public_url[:150]}")
    print(f"Public video URL ready: {public_url}")
    return public_url


# ==================================================================
# Buffer GraphQL API Publisher (YouTube Channel)
# ==================================================================

def _buffer_graphql(query, variables=None):
    if not BUFFER_API_KEY:
        raise Exception("BUFFER_API_KEY secret is not configured.")
    headers = {
        "Authorization": f"Bearer {BUFFER_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    r = requests.post(BUFFER_GRAPHQL_URL, headers=headers, json=payload, timeout=90)
    r.raise_for_status()
    data = r.json()
    if data.get("errors"):
        raise Exception(f"Buffer GraphQL Error: {json.dumps(data['errors'])[:300]}")
    return data.get("data") or {}


def get_buffer_youtube_channel_id():
    """Return BUFFER_YOUTUBE_CHANNEL_ID if set, else auto-discover the connected YouTube channel."""
    if BUFFER_YOUTUBE_CHANNEL_ID:
        return BUFFER_YOUTUBE_CHANNEL_ID

    print("Auto-discovering YouTube channel connected to Buffer...")
    org_query = """
    query GetOrganizations {
      account {
        organizations {
          id
          name
        }
      }
    }
    """
    org_data = _buffer_graphql(org_query)
    orgs = ((org_data.get("account") or {}).get("organizations")) or []
    if not orgs:
        raise Exception("No Buffer organizations found for this API key.")

    ch_query = """
    query GetChannels($orgId: OrganizationId!) {
      channels(input: { organizationId: $orgId }) {
        id
        name
        service
      }
    }
    """
    for org in orgs:
        ch_data = _buffer_graphql(ch_query, {"orgId": org["id"]})
        for ch in ch_data.get("channels") or []:
            if str(ch.get("service", "")).lower() == "youtube":
                print(f"Found Buffer YouTube channel: {ch.get('name')} ({ch.get('id')})")
                return ch["id"]

    raise Exception(
        "No YouTube channel found in your Buffer account. Connect YouTube in Buffer or set BUFFER_YOUTUBE_CHANNEL_ID."
    )


def publish_to_youtube_via_buffer(video_path, vid, yt_title, yt_description):
    """Host rendered video publicly and publish to YouTube via Buffer GraphQL API."""
    channel_id = get_buffer_youtube_channel_id()
    asset_name = f"drbob_si_{vid}_{int(time.time())}.mp4"
    public_video_url = upload_video_for_public_url(video_path, asset_name)

    print(f"Publishing to YouTube via Buffer GraphQL ({BUFFER_GRAPHQL_URL})...")
    mutation = """
    mutation CreateYouTubePost(
      $channelId: ChannelId!
      $text: String!
      $videoUrl: String!
      $title: String!
      $categoryId: String!
      $mode: ShareMode!
      $privacy: YoutubePrivacy!
    ) {
      createPost(
        input: {
          channelId: $channelId
          text: $text
          schedulingType: automatic
          mode: $mode
          assets: [
            {
              video: {
                url: $videoUrl
              }
            }
          ]
          metadata: {
            youtube: {
              title: $title
              categoryId: $categoryId
              privacy: $privacy
              madeForKids: false
              notifySubscribers: true
              embeddable: true
            }
          }
        }
      ) {
        ... on PostActionSuccess {
          post {
            id
            status
            dueAt
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """
    variables = {
        "channelId": channel_id,
        "text": yt_description,
        "videoUrl": public_video_url,
        "title": yt_title,
        "categoryId": YOUTUBE_CATEGORY_ID,
        "mode": BUFFER_POST_MODE,
        "privacy": YOUTUBE_PRIVACY,
    }
    res = _buffer_graphql(mutation, variables)
    result = res.get("createPost") or {}
    if result.get("message"):
        raise Exception(f"Buffer createPost rejected: {result['message']}")
    post = result.get("post") or {}
    print(f"Buffer YouTube post created! ID={post.get('id')}, status={post.get('status')}")
    return post


# ==================================================================
# Pipeline Runner & Self-Test
# ==================================================================

def process(vid, skip_upload=False):
    with tempfile.TemporaryDirectory() as wd:
        prepare_cookies_file(wd)
        src = os.path.join(wd, "in.mp4")
        orig_title = download_video(vid, src)
        yt_title, yt_desc = generate_youtube_metadata(orig_title)
        out = os.path.join(wd, "out.mp4")
        final_edit(vid, src, out, wd, title=orig_title)
        if skip_upload:
            local_out = f"output_{vid}.mp4"
            shutil.copy2(out, local_out)
            print(f"Upload skipped (--no-upload). Saved locally to {local_out}")
        else:
            publish_to_youtube_via_buffer(out, vid, yt_title, yt_desc)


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
        final_edit("SELFTEST001", src, output_video_path, wd, title="SCP-096 Popular Test")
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
