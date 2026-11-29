"""
ViralScope AI — Universal Media Downloader Service

Supports: YouTube, Instagram, Pinterest, TikTok, Twitter/X, Facebook,
          TeraBox, Reddit, Bluesky, Threads, Vimeo, Dailymotion, SoundCloud,
          Twitch, Bilibili, Likee, Snapchat, LinkedIn, Tumblr & 1000+ more.

Features:
- Multi-platform URL detection, normalization & share-link resolution
- Single-pass unified Instagram post, Reel & multi-photo carousel extraction
- Multi-image post & gallery extraction (Instagram, Pinterest, Twitter/X, Reddit, Bluesky)
- Resilient fallbacks: FxTwitter for X/Twitter, PullPush for Reddit, Bluesky public XRPC
- Native TeraBox metadata & high-speed M3U8/dlink streaming extraction
- MP4 video download up to 4K (2160p) with FFmpeg muxing + 12-connection concurrency
- 320kbps MP3 / WAV lossless audio extraction
- Full-resolution uncompressed image & concurrent batch ZIP album packaging
- Real-time progress reporting & thread-safe TTL metadata caching
- Automatic temporary workspace cleanup
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional
from urllib.parse import urlparse
import zipfile

import httpx
from PIL import Image

logger = logging.getLogger(__name__)

# ── Platform Detection ────────────────────────────────────────

PLATFORM_PATTERNS: list[tuple[str, str, str, list[str]]] = [
    # (id, display_name, color_hex, domain_substrings)
    ("youtube",     "YouTube",      "#FF0000", ["youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com"]),
    ("instagram",   "Instagram",    "#E1306C", ["instagram.com", "instagr.am"]),
    ("tiktok",      "TikTok",       "#000000", ["tiktok.com", "vm.tiktok.com"]),
    ("twitter",     "Twitter / X",  "#1DA1F2", ["twitter.com", "x.com", "t.co", "fxtwitter.com", "vxtwitter.com", "fixupx.com"]),
    ("facebook",    "Facebook",     "#1877F2", ["facebook.com", "fb.watch", "fb.com"]),
    ("pinterest",   "Pinterest",    "#E60023", ["pinterest.com", "pin.it"]),
    ("terabox",     "TeraBox",      "#2B7DE9", [
        "terabox.com", "teraboxapp.com", "1024tera.com", "1024terabox.com",
        "terabox.app", "terasharelink.com", "teraboxlink.com", "freeterabox.com", "tibibox.com"
    ]),
    ("diskwala",    "DiskWala",     "#2563EB", ["diskwala.com", "www.diskwala.com"]),
    ("mdisk",       "MDisk",        "#10B981", ["mdisk.me", "mdiskshortner.link", "mdisk.pro"]),
    ("reddit",      "Reddit",       "#FF4500", ["reddit.com", "redd.it", "v.redd.it", "rxddit.com", "vxreddit.com"]),
    ("bluesky",     "Bluesky",      "#0085FF", ["bsky.app"]),
    ("threads",     "Threads",      "#000000", ["threads.net", "threads.com"]),
    ("vimeo",       "Vimeo",        "#1AB7EA", ["vimeo.com"]),
    ("dailymotion", "Dailymotion",  "#0066DC", ["dailymotion.com", "dai.ly"]),
    ("soundcloud",  "SoundCloud",   "#FF5500", ["soundcloud.com"]),
    ("twitch",      "Twitch",       "#9146FF", ["twitch.tv", "clips.twitch.tv"]),
    ("bilibili",    "Bilibili",     "#00A1D6", ["bilibili.com", "b23.tv"]),
    ("likee",       "Likee",        "#00E676", ["likee.video", "like.video", "l.likee.video"]),
    ("snapchat",    "Snapchat",     "#FFFC00", ["snapchat.com", "story.snapchat.com"]),
    ("linkedin",    "LinkedIn",     "#0A66C2", ["linkedin.com"]),
    ("tumblr",      "Tumblr",       "#35465C", ["tumblr.com"]),
    ("ok",          "OK.ru",        "#EE8208", ["ok.ru"]),
    ("rutube",      "Rutube",       "#1B1B1B", ["rutube.ru"]),
    ("loom",        "Loom",         "#625DF5", ["loom.com"]),
]

DEFAULT_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

ProgressCallback = Optional[Callable[[dict], None]]

# ── Thread-Safe TTL Caches & Temp Cleanup ─────────────────────

_CACHE_LOCK = threading.Lock()
_INFO_CACHE: dict[str, tuple[float, dict]] = {}
_FALLBACK_STREAMS: dict[str, tuple[float, dict]] = {}
_REDIRECT_CACHE: dict[str, tuple[float, dict]] = {}
_INFO_CACHE_TTL = 300.0
_INFO_CACHE_MAX = 128


def _cache_get(cache: dict[str, tuple[float, dict]], key: str) -> Optional[dict]:
    now = time.time()
    with _CACHE_LOCK:
        entry = cache.get(key)
        if not entry:
            return None
        ts, payload = entry
        if now - ts > _INFO_CACHE_TTL:
            cache.pop(key, None)
            return None
        return copy.deepcopy(payload)


def _cache_set(cache: dict[str, tuple[float, dict]], key: str, payload: dict):
    now = time.time()
    with _CACHE_LOCK:
        if len(cache) >= _INFO_CACHE_MAX:
            expired = [k for k, (ts, _) in cache.items() if now - ts > _INFO_CACHE_TTL]
            for k in expired:
                cache.pop(k, None)
            if len(cache) >= _INFO_CACHE_MAX:
                oldest_key = min(cache.items(), key=lambda item: item[1][0])[0]
                cache.pop(oldest_key, None)
        cache[key] = (now, copy.deepcopy(payload))


def cleanup_temp_path(file_path: str):
    """Safely remove the viralscope temporary workspace containing file_path."""
    if not file_path:
        return
    try:
        parent = os.path.dirname(os.path.abspath(file_path))
        if os.path.basename(parent).startswith("viralscope_") and os.path.isdir(parent):
            shutil.rmtree(parent, ignore_errors=True)
    except Exception:
        pass


def cleanup_old_temp_dirs(max_age_seconds: int = 1800):
    """Prune stale viralscope_* temporary folders older than max_age_seconds."""
    tmp_root = tempfile.gettempdir()
    now = time.time()
    try:
        for name in os.listdir(tmp_root):
            if name.startswith("viralscope_"):
                full = os.path.join(tmp_root, name)
                if os.path.isdir(full):
                    try:
                        if now - os.path.getmtime(full) > max_age_seconds:
                            shutil.rmtree(full, ignore_errors=True)
                    except Exception:
                        pass
    except Exception:
        pass


def _emit_progress(
    cb: ProgressCallback,
    stage: str,
    percent: float,
    speed_text: str = "",
    downloaded_mb: float = 0.0,
    total_mb: float = 0.0,
    eta_seconds: Optional[int] = None,
):
    if not cb:
        return
    try:
        cb({
            "stage": stage,
            "percent": round(max(0.0, min(100.0, percent)), 1),
            "speed_text": speed_text,
            "downloaded_mb": round(downloaded_mb, 2),
            "total_mb": round(total_mb, 2),
            "eta_seconds": eta_seconds,
        })
    except Exception:
        pass


def _curl_cffi_get(url: str, headers: Optional[dict] = None, timeout: float = 10.0, **kwargs):
    """Perform an HTTP GET with Chrome TLS impersonation if curl_cffi is available, falling back to httpx."""
    req_headers = {"User-Agent": DEFAULT_BROWSER_UA, **(headers or {})}
    try:
        from curl_cffi import requests as c_req
        return c_req.get(
            url,
            headers=req_headers,
            impersonate="chrome",
            timeout=timeout,
            allow_redirects=True,
            **kwargs,
        )
    except Exception:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            params = kwargs.get("params")
            return client.get(url, headers=req_headers, params=params)


def detect_platform(url: str) -> dict:
    """Detect the platform from a URL and return metadata using strict domain matching."""
    url_lower = url.lower().strip()

    try:
        parsed = urlparse(url_lower if "://" in url_lower else f"https://{url_lower}")
        host = (parsed.hostname or "").lower()
    except Exception:
        host = ""

    for pid, name, color, domains in PLATFORM_PATTERNS:
        for domain in domains:
            if host == domain or host.endswith("." + domain):
                return {"id": pid, "name": name, "color": color}

    return {"id": "other", "name": "Web Media", "color": "#6B7280"}


# ── TeraBox Dedicated Extractor ───────────────────────────────

def extract_terabox_info(url: str) -> dict:
    """
    Extract file metadata, thumbnails, duration, resolution, and format info
    directly from TeraBox / 1024TeraBox share links without yt-dlp.
    """
    cookie = os.getenv("TERABOX_COOKIE", "")
    headers = {
        "User-Agent": DEFAULT_BROWSER_UA,
        "Accept-Language": "en-US,en;q=0.9",
    }
    if cookie:
        headers["Cookie"] = cookie

    try:
        with httpx.Client(follow_redirects=True, timeout=20.0) as client:
            res = client.get(url, headers=headers)
            html = res.text
            final_url = str(res.url)

            title = "TeraBox Shared File"
            size = 0
            duration = 0
            width = 0
            height = 0
            thumbnail = ""
            fs_id = ""
            uploader = "TeraBox User"

            match = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});", html)
            if match:
                try:
                    state = json.loads(match.group(1))
                    share = state.get("pinia", {}).get("share", {})
                    share_info = share.get("shareInfo", {})
                    uploader = (
                        share_info.get("username")
                        or share_info.get("share_username")
                        or uploader
                    )

                    current_file = (
                        share.get("currentFile")
                        or (share.get("initialFiles", [{}])[0])
                        or (share.get("shareFiles", [{}])[0])
                        or {}
                    )
                    if current_file:
                        title = current_file.get("server_filename") or title
                        size = int(current_file.get("size") or 0)
                        duration = int(current_file.get("duration") or 0)
                        width = int(current_file.get("width") or 0)
                        height = int(current_file.get("height") or 0)
                        fs_id = str(current_file.get("fs_id") or "")
                        thumbs = current_file.get("thumbs", {})
                        thumbnail = (
                            thumbs.get("url3")
                            or thumbs.get("url2")
                            or thumbs.get("url1")
                            or thumbs.get("icon")
                            or ""
                        )
                except Exception as e:
                    logger.warning(f"Error parsing TeraBox INITIAL_STATE: {e}")

            if not fs_id or title == "TeraBox Shared File":
                surl = ""
                if "surl=" in final_url:
                    surl = final_url.split("surl=")[-1].split("&")[0]
                elif "/s/" in final_url:
                    surl = final_url.split("/s/")[-1].split("?")[0].strip("/")

                if surl:
                    api_url = f"https://www.terabox.app/share/list?app_id=250528&shorturl={surl}&root=1"
                    try:
                        resp = client.get(api_url, headers={"Referer": final_url, "User-Agent": headers["User-Agent"]})
                        if resp.status_code == 200:
                            api_data = resp.json()
                            files = api_data.get("list", [])
                            if files:
                                f = files[0]
                                title = f.get("server_filename") or title
                                size = int(f.get("size") or size)
                                duration = int(f.get("duration") or duration)
                                width = int(f.get("width") or width)
                                height = int(f.get("height") or height)
                                fs_id = str(f.get("fs_id") or fs_id)
                                thumbs = f.get("thumbs", {})
                                thumbnail = (
                                    thumbnail
                                    or thumbs.get("url3")
                                    or thumbs.get("url2")
                                    or thumbs.get("url1")
                                    or ""
                                )
                    except Exception as e:
                        logger.warning(f"Error querying TeraBox share/list: {e}")

    except Exception as e:
        logger.error(f"TeraBox metadata extraction failed: {e}")
        raise ValueError(f"Could not connect to TeraBox server: {str(e)}")

    h = height or 720
    size_mb = round(size / (1024 * 1024), 1) if size else 0

    image_qualities = []
    gallery_images = []
    if thumbnail:
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Poster" + (f" ({width}x{height})" if width and height else ""),
            "width": width,
            "height": height,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": thumbnail,
            "quality_label": "High-Definition Cover Art & Poster",
        })
        gallery_images.append({
            "id": "img_0",
            "index": 1,
            "url": thumbnail,
            "preview_url": thumbnail,
            "resolution": "Original Poster",
            "ext": "jpg",
            "title": title,
        })

    return {
        "id": fs_id or "terabox_media",
        "title": title,
        "channel": uploader,
        "duration_seconds": duration,
        "duration_formatted": format_seconds(duration),
        "view_count": 0,
        "like_count": 0,
        "thumbnail": thumbnail,
        "platform": {"id": "terabox", "name": "TeraBox", "color": "#2B7DE9"},
        "webpage_url": final_url,
        "description": f"TeraBox Cloud File • Size: {size_mb} MB" + (f" • {width}x{height}" if width and height else ""),
        "is_image_only": False,
        "is_multi_image": False,
        "gallery_images": gallery_images,
        "video_qualities": [
            {
                "format_id": "best",
                "resolution": f"{h}p" if h else "Best",
                "height": h,
                "ext": "mp4",
                "filesize_mb": size_mb,
            }
        ],
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
        ],
        "image_qualities": image_qualities,
    }


def download_terabox_file(
    url: str,
    media_type: str = "video",
    quality: str = "720",
    image_url: Optional[str] = None,
    progress_callback: ProgressCallback = None,
) -> tuple[str, str, str]:
    """
    Download a TeraBox file using high-speed M3U8 streaming or direct dlink fallback.
    """
    if media_type == "image":
        return download_image_file(url, quality, platform_id="terabox", image_url=image_url, progress_callback=progress_callback)

    _emit_progress(progress_callback, "Connecting to TeraBox...", 5.0)
    cookie = os.getenv("TERABOX_COOKIE", "").strip() or os.getenv("COOKIE_JSON", "").strip()
    headers = {
        "User-Agent": DEFAULT_BROWSER_UA,
        "Accept-Language": "en-US,en;q=0.9",
    }
    if cookie:
        if not cookie.startswith("ndus=") and "=" not in cookie:
            cookie = f"ndus={cookie}"
        headers["Cookie"] = cookie

    try:
        with httpx.Client(follow_redirects=True, timeout=25.0) as client:
            res = client.get(url, headers=headers)
            html = res.text
            final_url = str(res.url)
            headers["Referer"] = final_url

            surl = ""
            if "surl=" in final_url:
                surl = final_url.split("surl=")[-1].split("&")[0]
            elif "/s/" in final_url:
                surl = final_url.split("/s/")[-1].split("?")[0].strip("/")

            match = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\});", html)
            if not match:
                raise ValueError("Could not parse TeraBox webpage state.")

            state = json.loads(match.group(1))
            share_info = state.get("pinia", {}).get("share", {}).get("shareInfo", {})
            shareid = share_info.get("shareid")
            uk = share_info.get("uk")
            sign = share_info.get("sign")
            timestamp = share_info.get("timestamp")

            api_url = f"https://www.terabox.app/share/list?app_id=250528&shorturl={surl}&root=1"
            list_resp = client.get(api_url, headers=headers)
            list_data = list_resp.json()
            files = list_data.get("list", [])
            if not files:
                raise ValueError("No files found in this TeraBox share link.")

            file_item = files[0]
            fs_id = file_item.get("fs_id")
            video_title = file_item.get("server_filename") or "terabox_download"
            dlink = file_item.get("dlink")

            temp_dir = tempfile.mkdtemp(prefix="viralscope_tb_")
            ext = os.path.splitext(video_title)[1].lstrip(".") or ("mp4" if media_type == "video" else "mp3")
            out_file = os.path.join(temp_dir, f"terabox_media.{ext}")

            # 1. High-Speed Direct Stream Extraction via FFmpeg
            if fs_id and shareid and media_type in ("video", "audio"):
                res_types = ["M3U8_AUTO_1080", "M3U8_AUTO_720", "M3U8_AUTO_480", "M3U8_AUTO_360"]
                if quality in ("1080", "1080p"):
                    res_types = ["M3U8_AUTO_1080", "M3U8_AUTO_720", "M3U8_AUTO_480"]
                elif quality in ("720", "720p"):
                    res_types = ["M3U8_AUTO_720", "M3U8_AUTO_480", "M3U8_AUTO_1080"]
                elif quality in ("480", "480p"):
                    res_types = ["M3U8_AUTO_480", "M3U8_AUTO_720", "M3U8_AUTO_360"]

                cookie_str = headers.get("Cookie", "")
                ffmpeg_headers = f"User-Agent: {headers['User-Agent']}\r\n"
                if cookie_str:
                    ffmpeg_headers += f"Cookie: {cookie_str}\r\n"
                ffmpeg_headers += "Referer: https://www.terabox.com/\r\n"

                for rtype in res_types:
                    stream_url = (
                        f"https://www.terabox.app/share/streaming"
                        f"?app_id=250528&web=1&channel=dubox&clienttype=0"
                        f"&shorturl={surl}&shareid={shareid}&uk={uk}&sign={sign}&timestamp={timestamp}"
                        f"&fid={fs_id}&type={rtype}"
                    )

                    try:
                        chk = client.get(stream_url, headers=headers, timeout=10.0)
                        if chk.status_code == 200 and "#EXTM3U" in chk.text:
                            _emit_progress(progress_callback, f"Downloading TeraBox stream ({rtype.split('_')[-1]}p)...", 35.0)
                            logger.info(f"🚀 Direct TeraBox stream playlist acquired ({rtype}). Downloading via FFmpeg...")

                            ffmpeg_cmd = [
                                "ffmpeg", "-y",
                                "-headers", ffmpeg_headers,
                                "-extension_picky", "0",
                                "-protocol_whitelist", "file,http,https,tcp,tls,crypto",
                                "-i", stream_url,
                            ]

                            if media_type == "audio":
                                out_file = os.path.join(temp_dir, "terabox_audio.mp3")
                                ffmpeg_cmd.extend(["-vn", "-acodec", "libmp3lame", "-b:a", "320k", out_file])
                                ext = "mp3"
                            else:
                                ffmpeg_cmd.extend(["-c", "copy", "-bsf:a", "aac_adtstoasc", out_file])

                            p = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
                            if p.returncode == 0 and os.path.exists(out_file) and os.path.getsize(out_file) > 1024:
                                _emit_progress(progress_callback, "Complete!", 100.0, downloaded_mb=os.path.getsize(out_file) / (1024 * 1024))
                                safe_title = re.sub(r'[\\/*?:"<>|]', "_", video_title).strip()[:50] or "terabox_file"
                                final_filename = f"{safe_title}.{ext}"
                                content_type = "video/mp4" if ext == "mp4" else "audio/mpeg" if ext == "mp3" else "application/octet-stream"
                                return out_file, final_filename, content_type
                            else:
                                logger.warning(f"FFmpeg stream download attempt failed for {rtype}: {p.stderr[:300]}")
                    except Exception as stream_err:
                        logger.warning(f"Error checking TeraBox stream {rtype}: {stream_err}")

            # 2. Fallback to Direct dlink if available
            if not dlink and fs_id and shareid:
                dl_url = f"https://www.terabox.app/share/download?app_id=250528&shorturl={surl}&sign={sign}&timestamp={timestamp}&shareid={shareid}&uk={uk}&primaryid={shareid}&fid_list=%5B{fs_id}%5D"
                dl_res = client.get(dl_url, headers=headers)
                dl_json = dl_res.json()
                dlink = dl_json.get("dlink")

            if dlink:
                _download_url_with_progress(
                    client,
                    dlink,
                    out_file,
                    headers={"User-Agent": headers["User-Agent"], "Referer": final_url},
                    progress_callback=progress_callback,
                    stage="Downloading TeraBox file...",
                )
                safe_title = re.sub(r'[\\/*?:"<>|]', "_", video_title).strip()[:50] or "terabox_file"
                final_filename = f"{safe_title}.{ext}"
                content_type = "video/mp4" if ext == "mp4" else "application/octet-stream"
                return out_file, final_filename, content_type

            raise ValueError(
                "Unable to generate stream or download handle for this TeraBox file. "
                "Please ensure the file is public and accessible."
            )

    except ValueError:
        raise
    except Exception as e:
        logger.error(f"TeraBox download error: {e}", exc_info=True)
        raise ValueError(f"TeraBox download failed: {str(e)}")


# ── URL Normalization & Platform Fallbacks ────────────────────

def normalize_media_url(url: str) -> str:
    """Normalize URLs: rewrite wrappers, follow Instagram/TikTok share links, and standardize hosts."""
    clean = url.strip()
    if not clean.startswith(("http://", "https://")):
        clean = "https://" + clean

    try:
        parsed = urlparse(clean)
        host = (parsed.hostname or "").lower()

        # Normalize x.com & Twitter wrapper links -> twitter.com
        if host in ("x.com", "www.x.com", "fxtwitter.com", "www.fxtwitter.com", "vxtwitter.com", "www.vxtwitter.com", "fixupx.com", "www.fixupx.com"):
            clean = f"https://twitter.com{parsed.path}"
            if parsed.query:
                clean += f"?{parsed.query}"

        # Normalize Reddit wrapper links -> www.reddit.com
        elif host in ("old.reddit.com", "np.reddit.com", "rxddit.com", "www.rxddit.com", "vxreddit.com", "www.vxreddit.com"):
            clean = f"https://www.reddit.com{parsed.path}"
            if parsed.query:
                clean += f"?{parsed.query}"

        # Normalize threads.com -> threads.net
        elif host in ("threads.com", "www.threads.com"):
            clean = f"https://www.threads.net{parsed.path}"
            if parsed.query:
                clean += f"?{parsed.query}"

        # Resolve Pinterest short links (pin.it/<code_or_slug>) -> canonical pinterest.com/pin/<id>/
        elif host in ("pin.it", "www.pin.it"):
            cached_red = _cache_get(_REDIRECT_CACHE, clean)
            if cached_red and cached_red.get("url"):
                return cached_red["url"]
            try:
                res = _curl_cffi_get(clean, timeout=8.0)
                resolved = str(getattr(res, "url", "") or "")
                if "pinterest." in resolved:
                    canonical = resolved.split("?")[0]
                    _cache_set(_REDIRECT_CACHE, clean, {"url": canonical})
                    clean = canonical
            except Exception:
                pass

        # Resolve Instagram share links (/share/<token>) or instagr.am to canonical /p/ or /reel/ URL
        elif ("instagram.com" in host or host == "instagr.am") and ("/share/" in parsed.path or host == "instagr.am"):
            cached_red = _cache_get(_REDIRECT_CACHE, clean)
            if cached_red and cached_red.get("url"):
                return cached_red["url"]
            try:
                with httpx.Client(follow_redirects=True, timeout=8.0) as client:
                    head_res = client.head(clean, headers={"User-Agent": "Mozilla/5.0"})
                    resolved = str(head_res.url)
                    if "/p/" in resolved or "/reel/" in resolved or "/tv/" in resolved:
                        canonical = resolved.split("?")[0]
                        _cache_set(_REDIRECT_CACHE, clean, {"url": canonical})
                        clean = canonical
            except Exception:
                pass
    except Exception:
        pass
    return clean


def is_likely_image_url(url: str, platform_id: str = "other") -> bool:
    """
    Check if a URL targets an image/photo post rather than a pure video stream.
    """
    clean_url = url.split("?")[0].lower().strip()

    if clean_url.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp", ".svg", ".tiff")):
        return True

    if platform_id in ("pinterest", "bluesky", "threads"):
        return True

    if platform_id == "instagram":
        # Reels and IGTV are explicitly video unless fallback fails
        return "/reel/" not in clean_url and "/tv/" not in clean_url

    if platform_id == "twitter" or "twitter.com" in clean_url or "x.com" in clean_url:
        return True

    if platform_id == "reddit" or "reddit.com" in clean_url or "redd.it" in clean_url:
        return True

    image_hosts = (
        "imgur.com", "i.redd.it", "flickr.com", "unsplash.com",
        "pexels.com", "ibb.co", "postimg.cc", "prnt.sc", "twimg.com",
        "pinimg.com", "images.unsplash.com", "cdn.bsky.app",
    )
    return any(h in clean_url for h in image_hosts)


def _extract_instagram_unified(url: str) -> Optional[dict]:
    """
    Perform a single-pass Instagram extraction using yt-dlp's InstagramIE.
    Returns rich video + multi-image carousel data cleanly without double network fetches.
    """
    import yt_dlp
    import yt_dlp.extractor.instagram as ig

    try:
        ydl = yt_dlp.YoutubeDL(_get_base_opts("instagram"))
        ie = ig.InstagramIE(ydl)
        ie._real_initialize()
        res = ie._real_extract(url)
    except Exception as e:
        logger.warning(f"Unified InstagramIE error for {url}: {e}")
        return None

    if not res:
        return None

    title = res.get("title") or res.get("description", "")[:80] or "Instagram Post"
    entries = list(res.get("entries") or [])
    platform = {"id": "instagram", "name": "Instagram", "color": "#E1306C"}

    video_qualities: list[dict] = []
    seen_heights: set[int] = set()
    gallery_images: list[dict] = []
    image_qualities: list[dict] = []
    first_video_url: Optional[str] = None
    has_audio = False

    def _best_thumb(thumbs: list[dict]) -> tuple[str, str, int, int]:
        if not thumbs:
            return "", "", 0, 0
        sorted_t = sorted(thumbs, key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
        best = sorted_t[-1]
        prev = sorted_t[min(1, len(sorted_t) - 1)] if len(sorted_t) > 1 else best
        return (
            best.get("url") or "",
            prev.get("url") or best.get("url") or "",
            best.get("width") or 0,
            best.get("height") or 0,
        )

    channel = (
        res.get("uploader")
        or res.get("channel")
        or res.get("uploader_id")
        or "Instagram Creator"
    )
    like_count = res.get("like_count") or 0
    description = (res.get("description") or "")[:300]
    duration = res.get("duration") or 0

    if entries:
        for i, entry in enumerate(entries):
            if channel == "Instagram Creator":
                channel = entry.get("uploader") or entry.get("channel") or entry.get("uploader_id") or channel
            if not like_count:
                like_count = entry.get("like_count") or 0
            if not description:
                description = (entry.get("description") or "")[:300]
            if not duration:
                duration = entry.get("duration") or 0

            # Collect video formats if any slide is a video
            e_formats = entry.get("formats") or []
            if e_formats and not first_video_url:
                v_list, a_flag = _build_video_qualities(e_formats, "instagram", entry.get("height"))
                if v_list:
                    video_qualities.extend(v_list)
                    has_audio = a_flag
                    seen_heights.update(q["height"] for q in v_list)
                    # Record playable format url as direct stream fallback
                    best_f = sorted([f for f in e_formats if f.get("url")], key=lambda f: f.get("height") or 0)
                    if best_f:
                        first_video_url = best_f[-1]["url"]

            # Collect slide photo
            best_img, prev_img, w, h = _best_thumb(entry.get("thumbnails") or [])
            if best_img:
                res_str = f"{w}x{h}" if w and h else "Original Ultra HD"
                gallery_images.append({
                    "id": f"img_{i}",
                    "index": i + 1,
                    "url": best_img,
                    "preview_url": prev_img,
                    "resolution": res_str,
                    "ext": "jpg",
                    "title": f"Photo #{i + 1}",
                })
    else:
        formats = res.get("formats") or []
        if formats:
            video_qualities, has_audio = _build_video_qualities(formats, "instagram", res.get("height"))
        best_img, prev_img, w, h = _best_thumb(res.get("thumbnails") or [])
        if best_img:
            gallery_images.append({
                "id": "img_0",
                "index": 1,
                "url": best_img,
                "preview_url": prev_img,
                "resolution": f"{w}x{h}" if w and h else "Original",
                "ext": "jpg",
                "title": title,
            })

    if gallery_images:
        count = len(gallery_images)
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Ultra HD (All)" if count > 1 else "Original Ultra HD",
            "width": 1440,
            "height": 1440,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": gallery_images[0]["url"],
            "quality_label": f"Instagram Album of {count} Photos" if count > 1 else "Master Original Photo",
        })

    if not video_qualities and not gallery_images:
        return None

    thumbnail = res.get("thumbnail") or (gallery_images[0]["preview_url"] if gallery_images else "")
    is_image_only = len(video_qualities) == 0 and len(gallery_images) > 0

    if first_video_url:
        _cache_set(_FALLBACK_STREAMS, url, {"video_url": first_video_url})

    return {
        "id": res.get("id") or "instagram_post",
        "title": title,
        "channel": channel,
        "duration_seconds": duration,
        "duration_formatted": format_seconds(duration),
        "view_count": res.get("view_count") or 0,
        "like_count": like_count,
        "thumbnail": thumbnail,
        "platform": platform,
        "webpage_url": url,
        "description": description or (f"Instagram Album • {len(gallery_images)} High-Resolution Photos" if len(gallery_images) > 1 else "Instagram Media"),
        "is_image_only": is_image_only,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
            {"format": "mp3", "bitrate": "192kbps", "quality_label": "192 kbps (Standard MP3)"},
            {"format": "wav", "bitrate": "lossless", "quality_label": "Lossless WAV (Studio Audio)"},
        ] if (video_qualities and has_audio) else [],
        "image_qualities": image_qualities,
    }


def _fetch_fxtwitter_tweet(url: str) -> Optional[dict]:
    """
    Resolve X / Twitter video variants, GIFs, and multi-photo tweets via api.fxtwitter.com.
    Used both for photo gallery detection and when GraphQL hits rate limits.
    """
    match = re.search(r"(?:twitter\.com|x\.com)/([^/]+)/status/(\d+)", url)
    if not match:
        id_match = re.search(r"/status/(\d+)", url)
        if not id_match:
            return None
        user, tweet_id = "i", id_match.group(1)
    else:
        user, tweet_id = match.group(1), match.group(2)

    api_url = f"https://api.fxtwitter.com/{user}/status/{tweet_id}"
    try:
        r = _curl_cffi_get(api_url, timeout=10.0)
        if r.status_code != 200:
            return None
        data = r.json()
        tweet = data.get("tweet")
        if not tweet:
            return None
    except Exception as e:
        logger.debug(f"FxTwitter lookup failed for {url}: {e}")
        return None

    media = tweet.get("media") or {}
    photos = media.get("photos") or []
    videos = media.get("videos") or []

    author = tweet.get("author") or {}
    channel = author.get("name") or f"@{author.get('screen_name', 'X_User')}"
    raw_text = (tweet.get("text") or "").strip()
    title = raw_text[:80] or f"Post by {channel}"

    gallery_images: list[dict] = []
    image_qualities: list[dict] = []
    for i, ph in enumerate(photos):
        raw_img = ph.get("url") or ""
        if not raw_img:
            continue
        orig_url = raw_img.split("?")[0] + "?name=orig" if "pbs.twimg.com" in raw_img else raw_img
        prev_url = raw_img.split("?")[0] + "?name=medium" if "pbs.twimg.com" in raw_img else raw_img
        w = ph.get("width") or 0
        h = ph.get("height") or 0
        gallery_images.append({
            "id": f"img_{i}",
            "index": i + 1,
            "url": orig_url,
            "preview_url": prev_url,
            "resolution": f"{w}x{h}" if w and h else "Original Ultra HD",
            "ext": "jpg",
            "title": f"Photo #{i + 1}",
        })

    if gallery_images:
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Ultra HD" if len(gallery_images) == 1 else f"Original Album ({len(gallery_images)} Photos)",
            "width": photos[0].get("width") or 2048,
            "height": photos[0].get("height") or 2048,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": gallery_images[0]["url"],
            "quality_label": "Full Uncompressed Photo (?name=orig)",
        })

    video_qualities: list[dict] = []
    mp4_variants: list[dict] = []
    duration = 0
    thumb = gallery_images[0]["preview_url"] if gallery_images else ""

    if videos:
        v0 = videos[0]
        duration = int(v0.get("duration") or 0)
        thumb = thumb or v0.get("thumbnail_url") or ""
        raw_variants = [v for v in (v0.get("variants") or []) if v.get("content_type") == "video/mp4" and v.get("url")]
        if not raw_variants and v0.get("url"):
            raw_variants = [{"url": v0["url"], "bitrate": 2176000}]

        # Sort highest bitrate first and map standard resolution tiers from MP4 URL (/1280x720/, etc.)
        raw_variants.sort(key=lambda x: x.get("bitrate") or 0, reverse=True)
        seen_h: set[int] = set()
        for var in raw_variants:
            vurl = var["url"]
            dim_m = re.search(r"/(\d+)x(\d+)/", vurl)
            vh = int(dim_m.group(2)) if dim_m else (1080 if not seen_h else 720)
            mp4_variants.append({"height": vh, "url": vurl, "bitrate": var.get("bitrate") or 0})
            if vh not in seen_h:
                seen_h.add(vh)
                video_qualities.append({
                    "format_id": f"fx-{vh}",
                    "resolution": f"{vh}p",
                    "height": vh,
                    "ext": "mp4",
                    "filesize_mb": 0,
                })

    if not gallery_images and not video_qualities:
        return None

    if mp4_variants:
        _cache_set(_FALLBACK_STREAMS, url, {"mp4_variants": mp4_variants})

    return {
        "id": str(tweet.get("id") or tweet_id),
        "title": title,
        "channel": channel,
        "duration_seconds": duration,
        "duration_formatted": format_seconds(duration),
        "view_count": tweet.get("views") or 0,
        "like_count": tweet.get("likes") or 0,
        "thumbnail": thumb,
        "platform": {"id": "twitter", "name": "Twitter / X", "color": "#1DA1F2"},
        "webpage_url": tweet.get("url") or url,
        "description": raw_text[:300],
        "is_image_only": len(video_qualities) == 0 and len(gallery_images) > 0,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
            {"format": "wav", "bitrate": "lossless", "quality_label": "Lossless WAV (Studio Audio)"},
        ] if video_qualities else [],
        "image_qualities": image_qualities,
    }


def _fetch_reddit_pullpush(url: str) -> Optional[dict]:
    """
    Unauthenticated Reddit video, GIF & multi-image gallery extractor via PullPush archive index
    when Reddit's primary endpoint gates unauthenticated requests.
    """
    post_id = ""
    m = re.search(r"/comments/([a-z0-9]+)", url, flags=re.I)
    if m:
        post_id = m.group(1)
    else:
        m2 = re.search(r"redd\.it/([a-z0-9]+)", url, flags=re.I)
        if m2:
            post_id = m2.group(1)
    if not post_id:
        return None

    try:
        r = httpx.get(f"https://api.pullpush.io/reddit/search/submission/?ids={post_id}", timeout=8.0)
        if r.status_code != 200:
            return None
        items = r.json().get("data") or []
        if not items:
            return None
        post = items[0]
    except Exception as e:
        logger.debug(f"PullPush fallback error for {post_id}: {e}")
        return None

    title = post.get("title") or "Reddit Post"
    author = post.get("author") or "Redditor"
    subreddit = post.get("subreddit") or ""
    channel = f"u/{author}" + (f" • r/{subreddit}" if subreddit else "")
    platform = {"id": "reddit", "name": "Reddit", "color": "#FF4500"}

    gallery_images: list[dict] = []
    image_qualities: list[dict] = []
    video_qualities: list[dict] = []
    duration = 0
    thumb = ""
    fallback_video_url = ""

    # 1. Reddit native video (v.redd.it)
    sm = post.get("secure_media") or post.get("media") or {}
    rv = sm.get("reddit_video") if isinstance(sm, dict) else None
    if rv and (rv.get("hls_url") or rv.get("fallback_url")):
        duration = int(rv.get("duration") or 0)
        max_h = int(rv.get("height") or 720)
        fallback_video_url = rv.get("hls_url") or rv.get("fallback_url")
        for h in [1080, 720, 480, 360]:
            if h <= max_h or (not video_qualities and h == 720):
                video_qualities.append({
                    "format_id": f"reddit-{h}",
                    "resolution": f"{h}p",
                    "height": h,
                    "ext": "mp4",
                    "filesize_mb": 0,
                })
        preview_imgs = (post.get("preview") or {}).get("images") or []
        if preview_imgs:
            thumb = (preview_imgs[0].get("source") or {}).get("url", "").replace("&amp;", "&")
        _cache_set(_FALLBACK_STREAMS, url, {"ytdlp_url": fallback_video_url})

    # 2. Reddit multi-image gallery
    elif post.get("is_gallery") and post.get("media_metadata"):
        meta = post["media_metadata"]
        ordered_ids = [item["media_id"] for item in (post.get("gallery_data") or {}).get("items", []) if "media_id" in item]
        if not ordered_ids:
            ordered_ids = list(meta.keys())

        for i, mid in enumerate(ordered_ids):
            info_m = meta.get(mid) or {}
            if info_m.get("status") != "valid":
                continue
            mime = info_m.get("m") or "image/jpeg"
            ext = "jpg" if "jpeg" in mime else mime.split("/")[-1]
            orig_u = ((info_m.get("s") or {}).get("u") or "").replace("&amp;", "&") or f"https://i.redd.it/{mid}.{ext}"
            w = (info_m.get("s") or {}).get("x") or 0
            h = (info_m.get("s") or {}).get("y") or 0
            gallery_images.append({
                "id": f"img_{i}",
                "index": i + 1,
                "url": f"https://i.redd.it/{mid}.{ext}",
                "preview_url": orig_u,
                "resolution": f"{w}x{h}" if w and h else "Original Ultra HD",
                "ext": ext,
                "title": f"Photo #{i + 1}",
            })
        if gallery_images:
            thumb = gallery_images[0]["preview_url"]
            image_qualities.append({
                "format_id": "image-orig",
                "resolution": f"Reddit Gallery ({len(gallery_images)} Photos)",
                "width": 1920,
                "height": 1920,
                "ext": gallery_images[0]["ext"],
                "filesize_mb": 0,
                "url": gallery_images[0]["url"],
                "quality_label": "Full Original Resolution Album",
            })

    # 3. Single image link (i.redd.it / imgur / etc.)
    else:
        direct_u = post.get("url_overridden_by_dest") or post.get("url") or ""
        if direct_u.split("?")[0].lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif")):
            ext = direct_u.split("?")[0].lower().split(".")[-1]
            thumb = direct_u
            gallery_images.append({
                "id": "img_0",
                "index": 1,
                "url": direct_u,
                "preview_url": direct_u,
                "resolution": "Original Ultra HD",
                "ext": ext,
                "title": title,
            })
            image_qualities.append({
                "format_id": "image-orig",
                "resolution": "Original Ultra HD",
                "width": 1920,
                "height": 1920,
                "ext": ext,
                "filesize_mb": 0,
                "url": direct_u,
                "quality_label": "Original Reddit Image",
            })

    if not video_qualities and not gallery_images:
        return None

    return {
        "id": post_id,
        "title": title,
        "channel": channel,
        "duration_seconds": duration,
        "duration_formatted": format_seconds(duration),
        "view_count": 0,
        "like_count": post.get("score") or 0,
        "thumbnail": thumb,
        "platform": platform,
        "webpage_url": url,
        "description": (post.get("selftext") or "")[:300] or f"Reddit Post • {channel}",
        "is_image_only": len(video_qualities) == 0 and len(gallery_images) > 0,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
        ] if video_qualities else [],
        "image_qualities": image_qualities,
    }


def _extract_bluesky_post(url: str) -> Optional[dict]:
    """Extract Bluesky multi-image albums via the public AT Protocol API."""
    m = re.search(r"bsky\.app/profile/([^/]+)/post/([a-zA-Z0-9]+)", url)
    if not m:
        return None
    handle, rkey = m.group(1), m.group(2)
    api_url = f"https://public.api.bsky.app/xrpc/app.bsky.feed.getPostThread?uri=at://{handle}/app.bsky.feed.post/{rkey}&depth=0"
    try:
        r = httpx.get(api_url, timeout=8.0)
        if r.status_code != 200:
            return None
        post = (r.json().get("thread") or {}).get("post") or {}
    except Exception:
        return None

    embed = post.get("embed") or {}
    images = embed.get("images") or (embed.get("media") or {}).get("images") or []
    if not images:
        return None

    author = post.get("author") or {}
    record = post.get("record") or {}
    channel = author.get("displayName") or f"@{author.get('handle', handle)}"
    title = (record.get("text") or "").strip()[:80] or f"Bluesky Post by {channel}"

    gallery_images = []
    for i, img in enumerate(images):
        full_u = img.get("fullsize") or img.get("thumb")
        if not full_u:
            continue
        ar = img.get("aspectRatio") or {}
        w, h = ar.get("width") or 0, ar.get("height") or 0
        gallery_images.append({
            "id": f"img_{i}",
            "index": i + 1,
            "url": full_u,
            "preview_url": img.get("thumb") or full_u,
            "resolution": f"{w}x{h}" if w and h else "Original Ultra HD",
            "ext": "jpg",
            "title": f"Photo #{i + 1}",
        })

    if not gallery_images:
        return None

    return {
        "id": rkey,
        "title": title,
        "channel": channel,
        "duration_seconds": 0,
        "duration_formatted": "0:00",
        "view_count": 0,
        "like_count": post.get("likeCount") or 0,
        "thumbnail": gallery_images[0]["preview_url"],
        "platform": {"id": "bluesky", "name": "Bluesky", "color": "#0085FF"},
        "webpage_url": url,
        "description": (record.get("text") or "")[:300],
        "is_image_only": True,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": [],
        "audio_qualities": [],
        "image_qualities": [{
            "format_id": "image-orig",
            "resolution": f"Bluesky Album ({len(gallery_images)} Photos)" if len(gallery_images) > 1 else "Original Ultra HD",
            "width": 2000,
            "height": 2000,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": gallery_images[0]["url"],
            "quality_label": "Full Resolution Bluesky Image",
        }],
    }


def _extract_threads_post(url: str) -> Optional[dict]:
    """Extract public Threads video/image metadata from embedded page tags/JSON."""
    try:
        r = _curl_cffi_get(url, timeout=10.0)
        if r.status_code != 200:
            return None
        html = r.text
    except Exception:
        return None

    title_m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    title = title_m.group(1).strip() if title_m else "Threads Post"

    vid_urls = list(dict.fromkeys(re.findall(r'"video_versions":\[\{[^}]*"url":"([^"]+)"', html)))
    img_matches = re.findall(r'<meta property="og:image" content="([^"]+)"', html)
    clean_imgs = [
        u.replace("&amp;", "&")
        for u in img_matches
        if "static.cdninstagram.com" not in u and "rsrc.php" not in u
    ]

    video_qualities = []
    gallery_images = []
    image_qualities = []

    if vid_urls:
        vurl = vid_urls[0].replace("\\u0026", "&").replace("\\/", "/")
        _cache_set(_FALLBACK_STREAMS, url, {"video_url": vurl})
        video_qualities.append({
            "format_id": "best",
            "resolution": "1080p",
            "height": 1080,
            "ext": "mp4",
            "filesize_mb": 0,
        })

    for i, u in enumerate(clean_imgs):
        gallery_images.append({
            "id": f"img_{i}",
            "index": i + 1,
            "url": u,
            "preview_url": u,
            "resolution": "Original Ultra HD",
            "ext": "jpg",
            "title": f"Photo #{i + 1}",
        })

    if gallery_images:
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Ultra HD",
            "width": 1080,
            "height": 1080,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": gallery_images[0]["url"],
            "quality_label": "Original Threads Media",
        })

    if not video_qualities and not gallery_images:
        return None

    return {
        "id": "threads_post",
        "title": title[:80],
        "channel": "Threads User",
        "duration_seconds": 0,
        "duration_formatted": "0:00",
        "view_count": 0,
        "like_count": 0,
        "thumbnail": gallery_images[0]["url"] if gallery_images else "",
        "platform": {"id": "threads", "name": "Threads", "color": "#000000"},
        "webpage_url": url,
        "description": title[:300],
        "is_image_only": len(video_qualities) == 0 and len(gallery_images) > 0,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [{"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps MP3"}] if video_qualities else [],
        "image_qualities": image_qualities,
    }


def _extract_pinterest_pin(url: str) -> Optional[dict]:
    """
    Extract exact high-resolution images, multi-photo Idea/Carousel albums, or MP4/HLS videos
    directly from Pinterest's PinResource JSON API. Avoids CSS UI sprite false-positives and
    gets the true original extension (.jpg / .png / .webp / .gif) without 403 guesswork.
    """
    m = re.search(r"/pin/(?:[\w-]+--)?(\d+)", url)
    if not m:
        return None
    pin_id = m.group(1)

    try:
        api_url = "https://www.pinterest.com/resource/PinResource/get/"
        params = {
            "data": json.dumps({
                "options": {
                    "field_set_key": "unauth_react_main_pin",
                    "id": pin_id,
                }
            })
        }
        resp = _curl_cffi_get(
            api_url,
            headers={
                "X-Pinterest-PWS-Handler": "www/[username].js",
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Referer": "https://www.pinterest.com/",
            },
            timeout=12.0,
            params=params,
        )
        if getattr(resp, "status_code", 0) != 200:
            return None
        data = (resp.json().get("resource_response") or {}).get("data")
        if not isinstance(data, dict):
            return None
    except Exception as e:
        logger.debug(f"Pinterest PinResource API fallback error for {pin_id}: {e}")
        return None

    title = (
        (data.get("title") or data.get("grid_title") or data.get("seo_alt_text") or "").strip()
        or "Pinterest Pin"
    )
    description = (data.get("description") or data.get("seo_description") or "").strip()[:300]
    attrib = data.get("closeup_attribution") or {}
    channel = (attrib.get("full_name") or attrib.get("username") or "Pinterest Creator") if isinstance(attrib, dict) else "Pinterest Creator"

    gallery_images: list[dict] = []
    image_qualities: list[dict] = []
    seen_img_urls: set[str] = set()

    def _pick_best_image_entry(img_dict: dict) -> tuple[str, str, int, int]:
        if not isinstance(img_dict, dict):
            return "", "", 0, 0
        best = img_dict.get("orig") or img_dict.get("1200x") or img_dict.get("736x") or img_dict.get("564x")
        if not isinstance(best, dict) or not best.get("url"):
            candidates = [v for v in img_dict.values() if isinstance(v, dict) and v.get("url")]
            if not candidates:
                return "", "", 0, 0
            candidates.sort(key=lambda c: (c.get("width") or 0) * (c.get("height") or 0))
            best = candidates[-1]
        best_url = best.get("url") or ""
        prev_obj = img_dict.get("736x") or img_dict.get("564x") or best
        prev_url = (prev_obj.get("url") if isinstance(prev_obj, dict) else "") or best_url
        return best_url, prev_url, int(best.get("width") or 0), int(best.get("height") or 0)

    def _add_gallery_item(img_url: str, prev_url: str, w: int, h: int):
        if not img_url or img_url in seen_img_urls:
            return
        seen_img_urls.add(img_url)
        idx = len(gallery_images)
        ext = img_url.split("?")[0].rsplit(".", 1)[-1].lower()
        if ext not in ("jpg", "jpeg", "png", "webp", "gif", "avif"):
            ext = "jpg"
        elif ext == "jpeg":
            ext = "jpg"
        gallery_images.append({
            "id": f"img_{idx}",
            "index": idx + 1,
            "url": img_url,
            "preview_url": prev_url or img_url,
            "resolution": f"{w}x{h}" if w and h else "Original Ultra HD",
            "ext": ext,
            "title": f"Photo #{idx + 1}" if idx > 0 or len(gallery_images) > 0 else title,
        })

    # 1. Check multi-slide Carousel Pins
    carousel_slots = ((data.get("carousel_data") or {}).get("carousel_slots")) or []
    for slot in carousel_slots:
        if isinstance(slot, dict):
            u, pu, w, h = _pick_best_image_entry(slot.get("images") or {})
            _add_gallery_item(u, pu, w, h)

    # 2. Check Video streams (standard video pins + Idea/Story pin video blocks)
    video_qualities: list[dict] = []
    mp4_variants: list[dict] = []
    hls_fallback_url = ""
    duration = 0

    def _collect_video_list(vlist: dict):
        nonlocal duration, hls_fallback_url
        if not isinstance(vlist, dict):
            return
        seen_h: set[int] = {q["height"] for q in video_qualities}
        for fmt_id, fdict in vlist.items():
            if not isinstance(fdict, dict) or not fdict.get("url"):
                continue
            vurl = fdict["url"]
            dur_ms = fdict.get("duration") or 0
            if dur_ms and not duration:
                duration = int(round(dur_ms / 1000.0)) if dur_ms > 500 else int(dur_ms)
            vh = int(fdict.get("height") or 720)
            if ".m3u8" in vurl.lower() or "hls" in fmt_id.lower():
                if not hls_fallback_url:
                    hls_fallback_url = vurl
                continue
            mp4_variants.append({"height": vh, "url": vurl, "bitrate": int(fdict.get("width") or 0) * vh})
            if vh not in seen_h:
                seen_h.add(vh)
                video_qualities.append({
                    "format_id": fmt_id,
                    "resolution": f"{vh}p",
                    "height": vh,
                    "ext": "mp4",
                    "filesize_mb": 0,
                })

    _collect_video_list((data.get("videos") or {}).get("video_list") or {})

    # 3. Check Story / Idea Pin pages (both multi-page photos and embedded video blocks)
    story_pages = ((data.get("story_pin_data") or {}).get("pages")) or []
    for page in story_pages:
        if not isinstance(page, dict):
            continue
        p_imgs = (page.get("image") or {}).get("images") or {}
        if p_imgs:
            u, pu, w, h = _pick_best_image_entry(p_imgs)
            _add_gallery_item(u, pu, w, h)
        for block in page.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            b_vid = (block.get("video") or {}).get("video_list") or {}
            if b_vid:
                _collect_video_list(b_vid)
            b_img = (block.get("image") or {}).get("images") or {}
            if b_img:
                u, pu, w, h = _pick_best_image_entry(b_img)
                _add_gallery_item(u, pu, w, h)

    # 4. Primary pin image (when not already added by carousel/story or if story only had cover)
    if not gallery_images and data.get("images"):
        u, pu, w, h = _pick_best_image_entry(data["images"])
        _add_gallery_item(u, pu, w, h)

    if not video_qualities and not hls_fallback_url and not gallery_images:
        return None

    if mp4_variants:
        mp4_variants.sort(key=lambda x: x["height"], reverse=True)
        video_qualities.sort(key=lambda x: x["height"], reverse=True)
        _cache_set(_FALLBACK_STREAMS, url, {"mp4_variants": mp4_variants})
    elif hls_fallback_url:
        _cache_set(_FALLBACK_STREAMS, url, {"ytdlp_url": hls_fallback_url})
        video_qualities.append({
            "format_id": "hls-best",
            "resolution": "1080p",
            "height": 1080,
            "ext": "mp4",
            "filesize_mb": 0,
        })

    if gallery_images:
        if len(gallery_images) == 1:
            gallery_images[0]["title"] = title
        g0 = gallery_images[0]
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Ultra HD (All)" if len(gallery_images) > 1 else (
                f"Original ({g0['resolution']})" if "x" in g0["resolution"] else "Original Ultra HD"
            ),
            "width": 2160,
            "height": 3840,
            "ext": g0["ext"],
            "filesize_mb": 0,
            "url": g0["url"],
            "quality_label": (
                f"Album of {len(gallery_images)} Photos (Max Resolution)"
                if len(gallery_images) > 1
                else f"Original Uncompressed Pin ({g0['ext'].upper()})"
            ),
        })

    is_image_only = len(video_qualities) == 0 and len(gallery_images) > 0
    return {
        "id": pin_id,
        "title": title[:120],
        "channel": channel,
        "duration_seconds": duration,
        "duration_formatted": format_seconds(duration),
        "view_count": 0,
        "like_count": int(data.get("repin_count") or 0),
        "thumbnail": gallery_images[0]["preview_url"] if gallery_images else "",
        "platform": {"id": "pinterest", "name": "Pinterest", "color": "#E60023"},
        "webpage_url": f"https://www.pinterest.com/pin/{pin_id}/",
        "description": description or (f"Pinterest Album • {len(gallery_images)} High-Resolution Photos" if len(gallery_images) > 1 else "Pinterest High-Resolution Pin"),
        "is_image_only": is_image_only,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
            {"format": "wav", "bitrate": "lossless", "quality_label": "Lossless WAV (Studio Audio)"},
        ] if video_qualities else [],
        "image_qualities": image_qualities,
    }


def extract_image_post_info(url: str, platform_id: str = "other") -> dict:
    """
    Extract high-resolution image assets for image posts, Pinterest pins,
    multi-image carousels, Twitter photos, Reddit galleries, Bluesky photos, or direct image URLs.
    """
    if not is_likely_image_url(url, platform_id):
        return {
            "title": "",
            "thumbnail": "",
            "image_qualities": [],
            "gallery_images": [],
        }

    headers = {
        "User-Agent": DEFAULT_BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    image_qualities = []
    gallery_images = []
    title = "High-Resolution Image"
    thumbnail = ""

    # 1. Inspect direct images & image CDN links (including extensionless CDNs like Unsplash)
    image_hosts = ("unsplash.com", "imgur.com", "i.redd.it", "pexels.com", "ibb.co", "postimg.cc", "cdn.bsky.app")
    has_img_ext = url.split("?")[0].lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp"))
    is_known_host = any(h in url.lower() for h in image_hosts)

    if has_img_ext or is_known_host:
        try:
            r = _curl_cffi_get(url, headers=headers, timeout=15.0)
            c_type = r.headers.get("content-type", "").lower()
            if r.status_code == 200 and ("image/" in c_type or has_img_ext):
                try:
                    img = Image.open(io.BytesIO(r.content))
                    w, h = img.size
                    fmt = (img.format or "jpg").lower()
                    ext = "jpg" if fmt in ("jpeg", "jpg") else fmt
                except Exception:
                    w, h = (0, 0)
                    ext = "jpg"

                size_mb = round(len(r.content) / (1024 * 1024), 2)
                clean_name = os.path.basename(url.split("?")[0]) or "Direct Image"
                title = clean_name if len(clean_name) > 3 else "High-Resolution Photo"

                image_qualities.append({
                    "format_id": "image-orig",
                    "resolution": f"Original ({w}x{h})" if w and h else "Original Ultra HD",
                    "width": w,
                    "height": h,
                    "ext": ext,
                    "filesize_mb": size_mb,
                    "url": str(r.url),
                    "quality_label": f"Lossless Master ({ext.upper()})",
                })
                gallery_images.append({
                    "id": "img_0",
                    "index": 1,
                    "url": str(r.url),
                    "preview_url": str(r.url),
                    "resolution": f"{w}x{h}" if w and h else "Original",
                    "ext": ext,
                    "title": title,
                })
                thumbnail = str(r.url)
                return {
                    "title": title,
                    "thumbnail": thumbnail,
                    "image_qualities": image_qualities,
                    "gallery_images": gallery_images,
                }
        except Exception as e:
            logger.debug(f"Direct image probe error: {e}")

    # 2. Pinterest Pins (uses PinResource JSON API first, then clean HTML fallback)
    if platform_id == "pinterest" or "pin.it" in url or "pinterest." in url:
        pin_data = _extract_pinterest_pin(url)
        if pin_data and pin_data.get("gallery_images"):
            return {
                "title": pin_data["title"],
                "thumbnail": pin_data["thumbnail"],
                "image_qualities": pin_data["image_qualities"],
                "gallery_images": pin_data["gallery_images"],
            }
        try:
            r = _curl_cffi_get(url, headers=headers, timeout=15.0)
            html = getattr(r, "text", "") or ""

            title_match = (
                re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', html)
                or re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:title"', html)
            )
            if title_match:
                title = title_match.group(1).strip()
            else:
                title_tag = re.search(r"<title>([^<]+)</title>", html)
                if title_tag:
                    clean = title_tag.group(1).replace("\n", " ").strip()
                    clean = re.sub(r"\s*\|\s*(Pinterest|Salva).*$", "", clean, flags=re.I).strip()
                    if clean:
                        title = clean

            # Prioritize og:image (actual pin asset) and skip Pinterest CSS UI sprites
            ignored_hashes = {"d53b014d86a6b6761bf649a0ed813c2b"}
            og_img_match = (
                re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
                or re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html)
            )

            # Group URLs by 32-hex asset stem so originals + resized thumbs don't create duplicates
            assets_by_hash: dict[str, dict[str, str]] = {}
            full_pattern = r"https://i\.pinimg\.com/(originals|\d+x\d*)/([0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{2}/([0-9a-f]{32}))\.(jpg|jpeg|png|webp|gif)"
            for size_tier, stem_path, img_hash, ext in re.findall(full_pattern, html, flags=re.I):
                if img_hash.lower() in ignored_hashes:
                    continue
                full_u = f"https://i.pinimg.com/{size_tier}/{stem_path}.{ext}"
                entry = assets_by_hash.setdefault(stem_path, {})
                if size_tier == "originals":
                    entry["orig"] = full_u
                    entry["ext"] = "jpg" if ext.lower() == "jpeg" else ext.lower()
                elif size_tier in ("1200x", "736x", "564x") and "preview" not in entry:
                    entry["preview"] = full_u
                elif "fallback" not in entry:
                    entry["fallback"] = full_u

            if not assets_by_hash and og_img_match:
                base_img = og_img_match.group(1)
                orig_img = re.sub(r"/\d+x(\d+)?/", "/originals/", base_img)
                ext = orig_img.split("?")[0].rsplit(".", 1)[-1].lower()
                if ext not in ("jpg", "png", "webp", "gif"):
                    ext = "jpg"
                gallery_images.append({
                    "id": "img_0",
                    "index": 1,
                    "url": orig_img,
                    "preview_url": base_img,
                    "resolution": "Original Ultra HD",
                    "ext": ext,
                    "title": title,
                })
            else:
                # Cap fallback HTML scrape to avoid pulling unrelated "More like this" feed pins
                for i, (stem_path, entry) in enumerate(list(assets_by_hash.items())[:10]):
                    preview_url = entry.get("preview") or f"https://i.pinimg.com/736x/{stem_path}.jpg"
                    orig_url = entry.get("orig") or re.sub(r"/\d+x\d*/", "/originals/", entry.get("preview") or entry.get("fallback") or preview_url)
                    ext = entry.get("ext") or orig_url.rsplit(".", 1)[-1].lower()
                    gallery_images.append({
                        "id": f"img_{i}",
                        "index": i + 1,
                        "url": orig_url,
                        "preview_url": preview_url,
                        "resolution": "Original Ultra HD",
                        "ext": "jpg" if ext == "jpeg" else ext,
                        "title": title if len(assets_by_hash) == 1 else f"Photo #{i + 1}",
                    })

            if gallery_images:
                thumbnail = gallery_images[0]["preview_url"]
                image_qualities.append({
                    "format_id": "image-orig",
                    "resolution": "Original Ultra HD (All)" if len(gallery_images) > 1 else "Original Ultra HD",
                    "width": 2160,
                    "height": 3840,
                    "ext": gallery_images[0]["ext"],
                    "filesize_mb": 0,
                    "url": gallery_images[0]["url"],
                    "quality_label": (
                        f"Album of {len(gallery_images)} Photos (Max Resolution)"
                        if len(gallery_images) > 1
                        else "Original Uncompressed Pin"
                    ),
                })

        except Exception as e:
            logger.warning(f"Pinterest image extraction error: {e}")

    # 3. Twitter / X Image Posts via FxTwitter API (single or multi-photo)
    elif platform_id == "twitter" or "x.com" in url or "twitter.com" in url:
        fx = _fetch_fxtwitter_tweet(url)
        if fx and fx.get("gallery_images"):
            return {
                "title": fx["title"],
                "thumbnail": fx["thumbnail"],
                "image_qualities": fx["image_qualities"],
                "gallery_images": fx["gallery_images"],
            }

    # 4. Instagram Posts & Carousels fallback
    elif platform_id == "instagram" or "instagram.com" in url:
        ig_data = _extract_instagram_unified(normalize_media_url(url))
        if ig_data and ig_data.get("gallery_images"):
            return {
                "title": ig_data["title"],
                "thumbnail": ig_data["thumbnail"],
                "image_qualities": ig_data["image_qualities"],
                "gallery_images": ig_data["gallery_images"],
            }

    # 5. Reddit Image & Gallery Posts via PullPush fallback
    elif platform_id == "reddit":
        rd = _fetch_reddit_pullpush(url)
        if rd and rd.get("gallery_images"):
            return {
                "title": rd["title"],
                "thumbnail": rd["thumbnail"],
                "image_qualities": rd["image_qualities"],
                "gallery_images": rd["gallery_images"],
            }

    # 6. Bluesky Image Posts
    elif platform_id == "bluesky":
        bsky = _extract_bluesky_post(url)
        if bsky and bsky.get("gallery_images"):
            return {
                "title": bsky["title"],
                "thumbnail": bsky["thumbnail"],
                "image_qualities": bsky["image_qualities"],
                "gallery_images": bsky["gallery_images"],
            }

    return {
        "title": title,
        "thumbnail": thumbnail,
        "image_qualities": image_qualities,
        "gallery_images": gallery_images,
    }


def _build_image_fallback_candidates(target_img_url: str) -> list[str]:
    """
    Generate ordered CDN fallback URLs when a primary image URL returns 403/404.
    Handles Pinterest original extension mismatches (.webp/.png/.jpeg vs .jpg -> S3 403),
    YouTube maxresdefault 404s -> sddefault/hqdefault, and Twitter ?name=orig -> large/medium.
    """
    candidates = [target_img_url]

    pin_m = re.match(
        r"^(https?://i\.pinimg\.com)/(?:originals|\d+x\d*)/([0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{32})\.(\w+)(\?.*)?$",
        target_img_url,
        flags=re.I,
    )
    if pin_m:
        host_prefix, stem, orig_ext, qs = pin_m.groups()
        qs = qs or ""
        for ext in ("webp", "png", "jpg", "jpeg", "gif"):
            candidates.append(f"{host_prefix}/originals/{stem}.{ext}{qs}")
        for tier in ("1200x", "736x", "564x"):
            candidates.append(f"{host_prefix}/{tier}/{stem}.jpg{qs}")
    elif "i.ytimg.com/vi/" in target_img_url and "maxresdefault" in target_img_url:
        for alt in ("sddefault.jpg", "hqdefault.jpg", "mqdefault.jpg"):
            candidates.append(target_img_url.replace("maxresdefault.jpg", alt))
    elif "pbs.twimg.com/" in target_img_url and "?name=orig" in target_img_url:
        candidates.append(target_img_url.replace("?name=orig", "?name=large"))
        candidates.append(target_img_url.replace("?name=orig", "?name=medium"))

    return list(dict.fromkeys(candidates))


def _validate_and_inspect_image(content: bytes) -> Optional[tuple[str, int, int]]:
    """Verify raw bytes decode as a real image (prevents saving HTML/XML CDN error responses as .jpg)."""
    if not content or len(content) < 64:
        return None
    try:
        pil_img = Image.open(io.BytesIO(content))
        pil_img.load()
        fmt = (pil_img.format or "JPEG").lower()
        w, h = pil_img.size
        ext = "jpg" if fmt in ("jpeg", "jpg") else fmt
        return ext, w, h
    except Exception:
        # Handle SVG / AVIF when Pillow lacks an optional decoder plugin
        head = content[:256].lstrip().lower()
        if b"<svg" in head:
            return "svg", 0, 0
        if b"ftypavif" in content[:32]:
            return "avif", 0, 0
        return None


def _fetch_single_image_bytes(target_img_url: str, headers: dict, progress_callback: ProgressCallback = None) -> tuple[bytes, str, int, int]:
    """Fetch valid image bytes using Chrome TLS impersonation with automatic CDN fallback probing."""
    candidates = _build_image_fallback_candidates(target_img_url)
    last_err: str = "no valid image returned"

    for candidate_url in candidates:
        req_headers = dict(headers)
        if "cdninstagram" in candidate_url or "fbcdn.net" in candidate_url:
            req_headers["Referer"] = "https://www.instagram.com/"
        elif "pinimg.com" in candidate_url:
            req_headers["Referer"] = "https://www.pinterest.com/"
        elif "twimg.com" in candidate_url:
            req_headers["Referer"] = "https://twitter.com/"
        else:
            req_headers.pop("Referer", None)

        content = b""
        # Try curl_cffi first (Chrome TLS impersonation bypasses CDN 403 blocks)
        try:
            from curl_cffi import requests as c_req
            resp = c_req.get(
                candidate_url,
                headers=req_headers,
                impersonate="chrome",
                timeout=20.0,
                allow_redirects=True,
            )
            if resp.status_code == 200:
                content = resp.content
                if progress_callback and content:
                    _emit_progress(
                        progress_callback,
                        "Downloading high-res photo...",
                        92.0,
                        downloaded_mb=len(content) / (1024 * 1024),
                        total_mb=len(content) / (1024 * 1024),
                    )
            else:
                last_err = f"HTTP {resp.status_code}"
        except Exception as curl_err:
            last_err = str(curl_err)

        # Fallback to httpx if curl_cffi didn't yield bytes (or curl_cffi is unavailable)
        if not content:
            try:
                with httpx.Client(follow_redirects=True, timeout=20.0) as client:
                    with client.stream("GET", candidate_url, headers=req_headers) as r:
                        if r.status_code != 200:
                            last_err = f"HTTP {r.status_code}"
                            continue
                        total = int(r.headers.get("content-length") or 0)
                        chunks = []
                        downloaded = 0
                        for chunk in r.iter_bytes(chunk_size=65536):
                            chunks.append(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total > 0:
                                _emit_progress(
                                    progress_callback,
                                    "Downloading high-res photo...",
                                    min(92.0, (downloaded / total) * 100.0),
                                    downloaded_mb=downloaded / (1024 * 1024),
                                    total_mb=total / (1024 * 1024),
                                )
                        content = b"".join(chunks)
            except Exception as httpx_err:
                last_err = str(httpx_err)
                continue

        parsed = _validate_and_inspect_image(content)
        if parsed:
            ext, w, h = parsed
            return content, ext, w, h
        last_err = "response was not a valid image"

    raise ValueError(f"Could not download image from CDN ({last_err}). The link may be private or expired.")


def _download_url_with_progress(
    client: httpx.Client,
    target_url: str,
    out_file: str,
    headers: dict,
    progress_callback: ProgressCallback = None,
    stage: str = "Downloading media...",
):
    """Stream any HTTP direct media URL to disk with smooth speed and percentage callbacks."""
    start = time.time()
    with client.stream("GET", target_url, headers=headers) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        downloaded = 0
        last_emit = 0.0
        with open(out_file, "wb") as f:
            for chunk in r.iter_bytes(chunk_size=131072):
                f.write(chunk)
                downloaded += len(chunk)
                now = time.time()
                if progress_callback and (now - last_emit >= 0.15 or downloaded == total):
                    elapsed = max(0.05, now - start)
                    mbps = (downloaded / (1024 * 1024)) / elapsed
                    pct = (downloaded / total) * 98.0 if total > 0 else min(90.0, 20.0 + downloaded / (1024 * 1024) * 2)
                    eta = int((total - downloaded) / (downloaded / elapsed)) if (total > 0 and downloaded > 0) else None
                    _emit_progress(
                        progress_callback,
                        stage,
                        pct,
                        speed_text=f"{mbps:.1f} MB/s",
                        downloaded_mb=downloaded / (1024 * 1024),
                        total_mb=total / (1024 * 1024),
                        eta_seconds=eta,
                    )
                    last_emit = now


def download_image_file(
    url: str,
    quality: str = "orig",
    platform_id: str = "other",
    image_url: Optional[str] = None,
    title: str = "",
    progress_callback: ProgressCallback = None,
) -> tuple[str, str, str]:
    """Download a high-resolution image asset directly, from a gallery item, or from cached video cover art."""
    _emit_progress(progress_callback, "Preparing original image...", 5.0)
    headers = {
        "User-Agent": DEFAULT_BROWSER_UA,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
    }

    target_img_url = url
    if image_url and image_url.startswith(("http://", "https://")):
        target_img_url = image_url
    elif quality and quality.startswith(("http://", "https://")):
        target_img_url = quality
    elif not url.split("?")[0].lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")):
        img_info = extract_image_post_info(url, platform_id)
        if not img_info.get("gallery_images") and not img_info.get("image_qualities"):
            # Resolve thumbnails / cover art for video/audio platforms (YouTube, TikTok, Reels, TeraBox)
            try:
                img_info = extract_video_info(url)
            except Exception:
                img_info = {}

        found_in_gallery = False
        if img_info.get("gallery_images"):
            for g in img_info["gallery_images"]:
                if g["id"] == quality:
                    target_img_url = g["url"]
                    found_in_gallery = True
                    break

        if not found_in_gallery and img_info.get("image_qualities"):
            chosen = img_info["image_qualities"][0]
            if quality != "orig":
                for q in img_info["image_qualities"]:
                    if q.get("format_id") == quality or quality in (q.get("resolution") or "").lower():
                        chosen = q
                        break
            target_img_url = chosen.get("url") or target_img_url
        elif not found_in_gallery and img_info.get("thumbnail"):
            target_img_url = img_info["thumbnail"]

        if not title and img_info.get("title"):
            title = img_info["title"]

    content, ext, w, h = _fetch_single_image_bytes(target_img_url, headers, progress_callback=progress_callback)

    temp_dir = tempfile.mkdtemp(prefix="viralscope_img_")
    out_file = os.path.join(temp_dir, f"media_image.{ext}")
    with open(out_file, "wb") as f:
        f.write(content)

    _emit_progress(progress_callback, "Complete!", 100.0, downloaded_mb=len(content) / (1024 * 1024))
    res_str = f"_{w}x{h}" if w and h else ""
    safe_prefix = re.sub(r'[\\/*?:"<>|]', "_", title or "").strip()[:40] or "image_download"
    filename = f"{safe_prefix}{res_str}.{ext}"
    mime_ext = "svg+xml" if ext == "svg" else "jpeg" if ext == "jpg" else ext
    content_type = f"image/{mime_ext}"

    return out_file, filename, content_type


def download_album_zip(
    image_urls: list[str],
    title: str = "photo_album",
    progress_callback: ProgressCallback = None,
) -> tuple[str, str, str]:
    """
    Download all gallery photos concurrently and bundle them into a clean ZIP archive.
    Prevents mobile browser multiple-download pop-up blocking and completes 4x-6x faster.
    """
    valid_urls = [u for u in image_urls if u and u.startswith(("http://", "https://"))]
    if not valid_urls:
        raise ValueError("No valid photo URLs supplied for album download.")

    _emit_progress(progress_callback, f"Downloading 0/{len(valid_urls)} album photos...", 5.0)
    headers = {
        "User-Agent": DEFAULT_BROWSER_UA,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }

    temp_dir = tempfile.mkdtemp(prefix="viralscope_zip_")
    safe_title = re.sub(r'[\\/*?:"<>|]', "_", title).strip()[:40] or "photo_album"
    zip_filename = f"{safe_title}_{len(valid_urls)}_photos.zip"
    zip_path = os.path.join(temp_dir, "album.zip")

    results: dict[int, tuple[bytes, str]] = {}
    total = len(valid_urls)
    done_count = 0
    total_bytes = 0
    lock = threading.Lock()

    def _worker(idx: int, u: str) -> tuple[int, bytes, str]:
        content, ext, _, _ = _fetch_single_image_bytes(u, headers)
        return idx, content, ext

    with ThreadPoolExecutor(max_workers=min(6, total)) as pool:
        futures = {pool.submit(_worker, i, u): i for i, u in enumerate(valid_urls)}
        for fut in as_completed(futures):
            idx = futures[fut]
            try:
                i, data, ext = fut.result()
                results[i] = (data, ext)
                with lock:
                    done_count += 1
                    total_bytes += len(data)
                    pct = 5.0 + (done_count / total) * 85.0
                    _emit_progress(
                        progress_callback,
                        f"Downloaded {done_count}/{total} photos...",
                        pct,
                        downloaded_mb=total_bytes / (1024 * 1024),
                    )
            except Exception as e:
                logger.warning(f"Album photo #{idx + 1} fetch failed: {e}")

    if not results:
        cleanup_temp_path(zip_path)
        raise ValueError("Failed to download photos from album.")

    _emit_progress(progress_callback, "Packing ZIP archive...", 95.0, downloaded_mb=total_bytes / (1024 * 1024))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        for idx in sorted(results.keys()):
            data, ext = results[idx]
            zf.writestr(f"{safe_title}_photo_{idx + 1:02d}.{ext}", data)

    _emit_progress(progress_callback, "ZIP archive ready!", 100.0, downloaded_mb=os.path.getsize(zip_path) / (1024 * 1024))
    return zip_path, zip_filename, "application/zip"


# ── yt-dlp Options & Shared Quality Builder ───────────────────

def _get_base_opts(platform_id: str = "other") -> dict:
    """Build base yt-dlp options with 12-stream fragment concurrency and smart client routing."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 12,
        "buffersize": 1024 * 1024,
        "http_chunk_size": 10485760,
        "continuedl": True,
        "http_headers": {
            "User-Agent": DEFAULT_BROWSER_UA,
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
        },
        "noplaylist": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "ios", "mweb", "web"],
                "player_skip": ["js", "configs", "webpage"],
            },
            "twitter": {
                "api": ["graphql"],
            },
        },
    }

    if platform_id == "instagram":
        opts["http_headers"]["Referer"] = "https://www.instagram.com/"
    elif platform_id == "tiktok":
        opts["http_headers"]["Referer"] = "https://www.tiktok.com/"
    elif platform_id == "twitter":
        opts["http_headers"]["Referer"] = "https://twitter.com/"

    try:
        from yt_dlp.networking.impersonate import ImpersonateTarget
        opts["impersonate"] = ImpersonateTarget.from_str("chrome")
    except Exception:
        pass

    return opts


def _build_video_qualities(formats: list[dict], platform_id: str, fallback_height: Optional[int] = None) -> tuple[list[dict], bool]:
    """Construct deduplicated sorted quality options and audio flag from yt-dlp format descriptors."""
    video_qualities: list[dict] = []
    seen_heights: set[int] = set()
    standard_heights = {360, 480, 720, 1080, 1440, 2160}

    for f in formats:
        height = f.get("height")
        vcodec = f.get("vcodec", "none")
        if not height or vcodec in ("none", None) or f.get("fps") is None:
            continue
        if height not in standard_heights or height in seen_heights:
            continue
        seen_heights.add(height)
        filesize = f.get("filesize") or f.get("filesize_approx") or 0
        video_qualities.append({
            "format_id": f.get("format_id"),
            "resolution": f"{height}p",
            "height": height,
            "ext": "mp4",
            "filesize_mb": round(filesize / (1024 * 1024), 1) if filesize else 0,
        })

    if not video_qualities and formats:
        for f in formats:
            height = f.get("height")
            vcodec = f.get("vcodec", "")
            if height and vcodec and vcodec != "none" and height not in seen_heights:
                seen_heights.add(height)
                filesize = f.get("filesize") or f.get("filesize_approx") or 0
                video_qualities.append({
                    "format_id": f.get("format_id"),
                    "resolution": f"{height}p",
                    "height": height,
                    "ext": "mp4",
                    "filesize_mb": round(filesize / (1024 * 1024), 1) if filesize else 0,
                })

    if platform_id == "youtube":
        for h in [2160, 1440, 1080, 720, 480, 360]:
            if h not in seen_heights:
                video_qualities.append({
                    "format_id": f"auto-{h}",
                    "resolution": f"{h}p",
                    "height": h,
                    "ext": "mp4",
                    "filesize_mb": 0,
                })
    elif not video_qualities and fallback_height:
        video_qualities.append({
            "format_id": "best",
            "resolution": f"{fallback_height}p",
            "height": fallback_height,
            "ext": "mp4",
            "filesize_mb": 0,
        })

    video_qualities.sort(key=lambda x: x["height"], reverse=True)
    has_audio = any(f.get("acodec") and f.get("acodec") != "none" for f in formats) or bool(formats)
    return video_qualities, has_audio


# ── Video Info Extraction ─────────────────────────────────────

def extract_video_info(url: str) -> dict:
    """
    Extract video metadata, thumbnails, available video resolutions, audio formats,
    and high-resolution image / multi-image gallery assets with 5-minute TTL caching.
    """
    cleanup_old_temp_dirs()
    url = normalize_media_url(url)

    cached = _cache_get(_INFO_CACHE, url)
    if cached:
        logger.debug(f"⚡ Cache hit for {url}")
        return cached

    platform = detect_platform(url)

    # 1. TeraBox native extractor
    if platform["id"] == "terabox":
        result = extract_terabox_info(url)
        _cache_set(_INFO_CACHE, url, result)
        return result

    # 2. DiskWala explicit diagnostic
    if platform["id"] == "diskwala":
        raise ValueError(
            "DiskWala protects video playback behind their official mobile app (com.diskwalaapp) with AppiCrypt cryptographic signatures. "
            "Direct web streaming is restricted by DiskWala. "
            "Please click 'Open Original Post' or open in the DiskWala app to watch or download."
        )

    # 3. Direct image URLs
    clean_url = url.split("?")[0].lower()
    if clean_url.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")):
        img_data = extract_image_post_info(url, platform["id"])
        result = {
            "id": "direct_image",
            "title": img_data["title"],
            "channel": "Image Host",
            "duration_seconds": 0,
            "duration_formatted": "0:00",
            "view_count": 0,
            "like_count": 0,
            "thumbnail": img_data["thumbnail"],
            "platform": platform,
            "webpage_url": url,
            "description": "Direct High-Resolution Image",
            "is_image_only": True,
            "is_multi_image": len(img_data.get("gallery_images", [])) > 1,
            "gallery_images": img_data.get("gallery_images", []),
            "video_qualities": [],
            "audio_qualities": [],
            "image_qualities": img_data["image_qualities"],
        }
        _cache_set(_INFO_CACHE, url, result)
        return result

    # 4. Pinterest Pins (Video Pins, Story/Idea Pins, Carousels & Single HD Images)
    if platform["id"] == "pinterest" or "pin.it" in url or "pinterest." in url:
        pin_result = _extract_pinterest_pin(url)
        if pin_result:
            _cache_set(_INFO_CACHE, url, pin_result)
            return pin_result
        img_data = extract_image_post_info(url, platform["id"])
        if img_data.get("gallery_images"):
            result = {
                "id": "pinterest_pin",
                "title": img_data["title"],
                "channel": "Pinterest Creator",
                "duration_seconds": 0,
                "duration_formatted": "0:00",
                "view_count": 0,
                "like_count": 0,
                "thumbnail": img_data["thumbnail"],
                "platform": platform,
                "webpage_url": url,
                "description": f"Pinterest Album • {len(img_data['gallery_images'])} High-Resolution Photos",
                "is_image_only": True,
                "is_multi_image": len(img_data["gallery_images"]) > 1,
                "gallery_images": img_data["gallery_images"],
                "video_qualities": [],
                "audio_qualities": [],
                "image_qualities": img_data["image_qualities"],
            }
            _cache_set(_INFO_CACHE, url, result)
            return result

    # 5. Instagram /p/ posts & carousels -> unified single-pass extraction (2x faster)
    if platform["id"] == "instagram" and "/reel/" not in clean_url and "/tv/" not in clean_url:
        ig_unified = _extract_instagram_unified(url)
        if ig_unified:
            _cache_set(_INFO_CACHE, url, ig_unified)
            return ig_unified

    # 6. Standard yt-dlp extraction
    import yt_dlp

    ydl_opts = _get_base_opts(platform["id"])
    ydl_opts["skip_download"] = True
    ydl_opts["extract_flat"] = False

    info = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        logger.warning(f"yt-dlp extract failed for {url} [{platform['name']}]: {e}")

    # 7. Intelligent Platform Fallbacks if yt-dlp returned nothing / hit auth / hit photo-only post
    if not info or not info.get("formats"):
        if platform["id"] == "twitter":
            fx = _fetch_fxtwitter_tweet(url)
            if fx:
                _cache_set(_INFO_CACHE, url, fx)
                return fx

        if platform["id"] == "reddit":
            rd = _fetch_reddit_pullpush(url)
            if rd:
                _cache_set(_INFO_CACHE, url, rd)
                return rd

        if platform["id"] == "bluesky":
            bsky = _extract_bluesky_post(url)
            if bsky:
                _cache_set(_INFO_CACHE, url, bsky)
                return bsky

        if platform["id"] == "threads":
            th = _extract_threads_post(url)
            if th:
                _cache_set(_INFO_CACHE, url, th)
                return th

        if is_likely_image_url(url, platform["id"]):
            img_data = extract_image_post_info(url, platform["id"])
            if img_data.get("image_qualities"):
                result = {
                    "id": "image_post",
                    "title": img_data["title"],
                    "channel": platform["name"],
                    "duration_seconds": 0,
                    "duration_formatted": "0:00",
                    "view_count": 0,
                    "like_count": 0,
                    "thumbnail": img_data["thumbnail"],
                    "platform": platform,
                    "webpage_url": url,
                    "description": f"{platform['name']} High-Resolution Image Post",
                    "is_image_only": True,
                    "is_multi_image": len(img_data.get("gallery_images", [])) > 1,
                    "gallery_images": img_data.get("gallery_images", []),
                    "video_qualities": [],
                    "audio_qualities": [],
                    "image_qualities": img_data["image_qualities"],
                }
                _cache_set(_INFO_CACHE, url, result)
                return result

        p_name = platform.get("name") or "this site"
        pid = platform.get("id")

        if pid == "tiktok":
            raise ValueError(
                "TikTok is blocked by local network/ISP firewalls in your region. "
                "TikTok extraction works automatically on cloud deployments (e.g. Render) or when connected through a VPN."
            )
        elif pid == "reddit":
            raise ValueError(
                "Reddit has restricted unauthenticated access for this post or subreddit. "
                "Very recent, NSFW, or private posts may require a Reddit session."
            )
        elif pid == "facebook":
            raise ValueError(
                "Facebook requires this video or reel to be set to Public. "
                "Private videos, group posts, or stories cannot be extracted without an account login."
            )
        elif pid == "vimeo":
            raise ValueError(
                "Vimeo has restricted direct web streaming for this video (login or password required)."
            )
        elif pid == "twitter":
            raise ValueError(
                "Could not extract video or photo from this Tweet. "
                "Please verify the tweet is public, contains media, and is not age-restricted."
            )

        raise ValueError(
            f"Could not extract video stream from {p_name}. "
            f"The media might be private, region-restricted, or require login/mobile app access."
        )

    # Flatten playlist if applicable
    if info.get("_type") == "playlist" and info.get("entries"):
        entries = list(info["entries"])
        if entries:
            first_url = entries[0].get("url") or entries[0].get("webpage_url")
            if first_url:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl2:
                    try:
                        info = ydl2.extract_info(first_url, download=False)
                    except Exception:
                        info = entries[0]

    formats = info.get("formats", [])
    video_qualities, has_audio = _build_video_qualities(formats, platform["id"], info.get("height"))

    thumbnail = (
        info.get("thumbnail")
        or (info.get("thumbnails", [{}])[-1].get("url") if info.get("thumbnails") else None)
        or ""
    )

    image_qualities = []
    gallery_images = []
    if platform["id"] == "youtube" and info.get("id"):
        yt_id = info["id"]
        image_qualities.append({
            "format_id": "image-maxres",
            "resolution": "1080p Ultra HD (1920x1080)",
            "width": 1920,
            "height": 1080,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": f"https://i.ytimg.com/vi/{yt_id}/maxresdefault.jpg",
            "quality_label": "Official Full HD Master Thumbnail",
        })
        image_qualities.append({
            "format_id": "image-hq",
            "resolution": "High Quality (640x480)",
            "width": 640,
            "height": 480,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg",
            "quality_label": "Standard High Quality Preview",
        })
        gallery_images.append({
            "id": "img_0",
            "index": 1,
            "url": f"https://i.ytimg.com/vi/{yt_id}/maxresdefault.jpg",
            "preview_url": f"https://i.ytimg.com/vi/{yt_id}/maxresdefault.jpg",
            "resolution": "1920x1080",
            "ext": "jpg",
            "title": "Master Cover Art",
        })
    elif thumbnail:
        image_qualities.append({
            "format_id": "image-orig",
            "resolution": "Original Ultra HD",
            "width": 1920,
            "height": 1080,
            "ext": "jpg",
            "filesize_mb": 0,
            "url": thumbnail,
            "quality_label": "High-Definition Cover Art / Poster",
        })
        gallery_images.append({
            "id": "img_0",
            "index": 1,
            "url": thumbnail,
            "preview_url": thumbnail,
            "resolution": "Ultra HD",
            "ext": "jpg",
            "title": "Cover Image",
        })

    # Avoid extra duplicate network calls for pure video reels (Instagram reels / YouTube / TikTok)
    native_imgs = {}
    if platform["id"] == "twitter":
        native_imgs = extract_image_post_info(url, platform["id"])
        if native_imgs.get("gallery_images"):
            for g in native_imgs["gallery_images"]:
                if not any(item["url"] == g["url"] for item in gallery_images):
                    gallery_images.append(g)

    is_image_only = len(video_qualities) == 0 and len(gallery_images) > 0

    result = {
        "id": info.get("id", ""),
        "title": info.get("title") or info.get("description", "")[:80] or "Untitled Media",
        "channel": (
            info.get("uploader")
            or info.get("channel")
            or info.get("uploader_id")
            or info.get("creator")
            or "Unknown Creator"
        ),
        "duration_seconds": info.get("duration") or 0,
        "duration_formatted": format_seconds(info.get("duration") or 0),
        "view_count": info.get("view_count") or 0,
        "like_count": info.get("like_count") or 0,
        "thumbnail": thumbnail or (gallery_images[0]["preview_url"] if gallery_images else ""),
        "platform": platform,
        "webpage_url": info.get("webpage_url") or url,
        "description": (info.get("description") or "")[:300],
        "is_image_only": is_image_only,
        "is_multi_image": len(gallery_images) > 1,
        "gallery_images": gallery_images,
        "video_qualities": video_qualities,
        "audio_qualities": [
            {"format": "mp3", "bitrate": "320kbps", "quality_label": "320 kbps (High Quality MP3)"},
            {"format": "mp3", "bitrate": "192kbps", "quality_label": "192 kbps (Standard MP3)"},
            {"format": "wav", "bitrate": "lossless", "quality_label": "Lossless WAV (Studio Audio)"},
        ] if has_audio else [],
        "image_qualities": image_qualities or native_imgs.get("image_qualities", []),
    }

    _cache_set(_INFO_CACHE, url, result)
    return result


# ── Media Download ────────────────────────────────────────────

def download_media_file(
    url: str,
    media_type: str = "video",
    quality: str = "720",
    image_url: Optional[str] = None,
    image_urls: Optional[list[str]] = None,
    title: str = "",
    progress_callback: ProgressCallback = None,
) -> tuple[str, str, str]:
    """
    Download video, audio, high-resolution image, or batch album ZIP from any supported platform.

    Returns:
        tuple of (file_path, clean_filename, content_type)
    """
    cleanup_old_temp_dirs()
    url = normalize_media_url(url)
    platform = detect_platform(url)

    # Batch ZIP album download
    if media_type == "album_zip":
        urls_to_zip = image_urls or []
        if not urls_to_zip:
            info = extract_video_info(url)
            urls_to_zip = [g["url"] for g in info.get("gallery_images", []) if g.get("url")]
            title = title or info.get("title") or "photo_album"
        return download_album_zip(urls_to_zip, title=title or "photo_album", progress_callback=progress_callback)

    # Single image download
    if media_type == "image":
        return download_image_file(
            url,
            quality,
            platform_id=platform["id"],
            image_url=image_url,
            title=title,
            progress_callback=progress_callback,
        )

    # TeraBox native download route
    if platform["id"] == "terabox":
        return download_terabox_file(url, media_type, quality, image_url=image_url, progress_callback=progress_callback)

    _emit_progress(progress_callback, f"Connecting to {platform['name']}...", 5.0)

    # Check if we already have a resolved direct fallback stream (Reddit PullPush / FxTwitter / Threads / IG slide)
    fb = _cache_get(_FALLBACK_STREAMS, url)
    download_target_url = (fb or {}).get("ytdlp_url") or url

    # If we have a direct MP4 fallback (e.g. FxTwitter or Threads) and want video:
    if media_type == "video" and fb and (fb.get("mp4_variants") or fb.get("video_url")):
        direct_mp4 = fb.get("video_url")
        if not direct_mp4 and fb.get("mp4_variants"):
            target_h = int(re.sub(r"\D", "", quality) or 720)
            variants = fb["mp4_variants"]
            matching = [v for v in variants if v["height"] <= target_h]
            chosen = matching[0] if matching else variants[0]
            direct_mp4 = chosen["url"]

        if direct_mp4:
            temp_dir = tempfile.mkdtemp(prefix="viralscope_dl_")
            out_file = os.path.join(temp_dir, "output.mp4")
            try:
                with httpx.Client(follow_redirects=True, timeout=60.0) as client:
                    _download_url_with_progress(
                        client,
                        direct_mp4,
                        out_file,
                        headers={"User-Agent": DEFAULT_BROWSER_UA},
                        progress_callback=progress_callback,
                        stage=f"Downloading {platform['name']} HD MP4...",
                    )
                if os.path.exists(out_file) and os.path.getsize(out_file) > 1024:
                    safe_t = re.sub(r'[\\/*?:"<>|]', "_", title or "media").strip()[:50] or "media_download"
                    _emit_progress(progress_callback, "Complete!", 100.0, downloaded_mb=os.path.getsize(out_file) / (1024 * 1024))
                    return out_file, f"{safe_t}_{platform['id']}_{quality}.mp4", "video/mp4"
            except Exception as direct_err:
                logger.warning(f"Direct MP4 fallback failed, continuing to yt-dlp: {direct_err}")
                cleanup_temp_path(out_file)

    import yt_dlp

    temp_dir = tempfile.mkdtemp(prefix="viralscope_dl_")
    out_template = os.path.join(temp_dir, "output_%(id)s.%(ext)s")

    ydl_opts = _get_base_opts(platform["id"])
    ydl_opts["outtmpl"] = out_template

    # Wire real-time yt-dlp progress & postprocessor hooks
    if progress_callback:
        def _yt_hook(d):
            st = d.get("status")
            if st == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                pct = (downloaded / total) * 88.0 if total > 0 else 45.0
                spd = d.get("speed") or 0
                spd_str = f"{spd / (1024 * 1024):.1f} MB/s" if spd else ""
                _emit_progress(
                    progress_callback,
                    f"Downloading {platform['name']}...",
                    max(5.0, pct),
                    speed_text=spd_str,
                    downloaded_mb=downloaded / (1024 * 1024),
                    total_mb=total / (1024 * 1024),
                    eta_seconds=d.get("eta"),
                )
            elif st == "finished":
                _emit_progress(progress_callback, "Merging & finalizing format...", 92.0)

        def _pp_hook(d):
            if d.get("status") == "started":
                _emit_progress(progress_callback, "Processing high-speed FFmpeg mux...", 95.0)
            elif d.get("status") == "finished":
                _emit_progress(progress_callback, "Ready!", 99.0)

        ydl_opts["progress_hooks"] = [_yt_hook]
        ydl_opts["postprocessor_hooks"] = [_pp_hook]

    if media_type == "audio":
        ext = "wav" if quality == "wav" else "mp3"
        bitrate = "320" if quality == "320" else "192"

        ydl_opts["format"] = "bestaudio/best"
        ydl_opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": ext,
            "preferredquality": bitrate,
        }]
        content_type = f"audio/{ext}"
    else:
        target_height = re.sub(r"\D", "", quality) or "720"
        ydl_opts["format"] = (
            f"bestvideo[height<={target_height}]+bestaudio/"
            f"best[height<={target_height}]/"
            f"bestvideo+bestaudio/best"
        )
        if platform["id"] == "youtube":
            ydl_opts["format"] = (
                f"bestvideo[height<={target_height}]+bestaudio/"
                f"best[height<={target_height}]/best"
            )
        ydl_opts["merge_output_format"] = "mp4"
        content_type = "video/mp4"

    video_title = title or "media"
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(download_target_url, download=True)
            if info and info.get("_type") == "playlist" and info.get("entries"):
                entries = list(info["entries"])
                if entries:
                    info = entries[0]
            video_title = (info or {}).get("title") or video_title
    except Exception as e:
        # Rescue fallback if user directly called /download without /info cache populated
        if platform["id"] == "twitter" and not fb:
            fx = _fetch_fxtwitter_tweet(url)
            fb_new = _cache_get(_FALLBACK_STREAMS, url)
            if fx and fb_new and fb_new.get("mp4_variants") and media_type == "video":
                cleanup_temp_path(out_template)
                return download_media_file(url, media_type, quality, title=fx["title"], progress_callback=progress_callback)

        if platform["id"] == "reddit" and not fb:
            rd = _fetch_reddit_pullpush(url)
            fb_new = _cache_get(_FALLBACK_STREAMS, url)
            if rd and fb_new and fb_new.get("ytdlp_url"):
                cleanup_temp_path(out_template)
                return download_media_file(url, media_type, quality, title=rd["title"], progress_callback=progress_callback)

        cleanup_temp_path(out_template)
        logger.error(f"yt-dlp download failed [{platform['name']}]: {e}")
        raise ValueError(f"Download from {platform['name']} failed: {str(e)}")

    files = [f for f in os.listdir(temp_dir) if not f.endswith((".part", ".ytdl"))]
    if not files:
        cleanup_temp_path(out_template)
        raise ValueError("Download completed but output file could not be found.")

    actual_file = os.path.join(temp_dir, files[0])
    actual_ext = os.path.splitext(files[0])[1].lstrip(".") or ("mp4" if media_type == "video" else "mp3")

    safe_title = re.sub(r'[\\/*?:"<>|]', "_", video_title).strip()[:50] or "media_download"
    platform_tag = platform["id"]
    final_filename = f"{safe_title}_{platform_tag}_{quality}.{actual_ext}"

    _emit_progress(progress_callback, "Complete!", 100.0, downloaded_mb=os.path.getsize(actual_file) / (1024 * 1024))
    return actual_file, final_filename, content_type


# ── Helpers ───────────────────────────────────────────────────

def format_seconds(seconds: int) -> str:
    """Format seconds into HH:MM:SS or MM:SS."""
    if not seconds:
        return "0:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def get_supported_platforms() -> list[dict]:
    """Return list of all supported platforms with metadata for the frontend."""
    return [
        {"id": pid, "name": name, "color": color}
        for pid, name, color, _ in PLATFORM_PATTERNS
    ]
