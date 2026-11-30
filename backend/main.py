"""
All-in-One Media Downloader — Unified Mini App Server

Hosts:
1. FastAPI High-Speed Media Extraction, Job Progress & Download APIs (/api/downloader/...)
2. Telegram Bot Webhook & Mini App Handler (/api/telegram/webhook)
3. Compiled React 19 Frontend SPA (Single Container / Render.com Ready)
"""

import asyncio
from contextlib import asynccontextmanager
import logging
import os
import re
import time
from typing import Optional
import urllib.parse
import uuid

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from downloader_service import (
    PLATFORM_PATTERNS,
    cleanup_temp_path,
    download_media_file,
    extract_video_info,
)
from telegram_bot import TEMP_SERVED_FILES, bot_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
# Prevent httpx/httpcore INFO logs from printing secret TELEGRAM_BOT_TOKEN URLs in console logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("MiniDownloader")

# In-memory background download job registry for zero-timeout streaming & real-time progress
DOWNLOAD_JOBS: dict[str, dict] = {}
JOB_TTL_SECONDS = 1200


@asynccontextmanager
async def lifespan(app: FastAPI):
    webapp_url = (os.getenv("WEBAPP_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).strip()
    if bot_service.is_configured:
        logger.info("Initializing Telegram Bot integration...")
        await bot_service.init_bot(base_url=webapp_url)
    else:
        logger.info("Running without Telegram bot token (TELEGRAM_BOT_TOKEN not set).")
    yield


app = FastAPI(
    title="All-in-One Media Downloader Mini App",
    description="Universal Media Downloader & Telegram Mini App",
    version="2.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


# ── Request Models ─────────────────────────────────────────────
class DownloaderInfoRequest(BaseModel):
    url: str = Field(..., description="Media URL from any supported platform")


class DownloaderDownloadRequest(BaseModel):
    url: str = Field(..., description="Media URL")
    media_type: str = Field("video", description="'video', 'audio', 'image', or 'album_zip'")
    quality: str = Field("720", description="Resolution (2160, 1080, 720), audio (320, wav), or image (orig)")
    image_url: Optional[str] = Field(None, description="Direct URL of a photo from a multi-image album")
    image_urls: Optional[list[str]] = Field(None, description="List of photo URLs for batch album ZIP packaging")
    title: Optional[str] = Field(None, description="Optional media title for clean filenames")
    telegram_user_id: Optional[int] = Field(None, description="Telegram User ID to send the file directly into chat")


class RefreshWebAppRequest(BaseModel):
    webapp_url: str


# ── Helpers ────────────────────────────────────────────────────
def _prune_old_jobs():
    now = time.time()
    stale_ids = [
        jid for jid, job in list(DOWNLOAD_JOBS.items())
        if now - job.get("created_at", now) > JOB_TTL_SECONDS
    ]
    for jid in stale_ids:
        job = DOWNLOAD_JOBS.pop(jid, None)
        if job and job.get("file_path"):
            if not any(v.get("path") == job["file_path"] for v in TEMP_SERVED_FILES.values()):
                cleanup_temp_path(job["file_path"])


def _sanitize_ascii_filename(filename: str, media_type: str, quality: str) -> str:
    ascii_filename = re.sub(r"[^\x00-\x7F]+", "_", filename).strip("_")
    if not ascii_filename:
        ext = (
            "zip" if media_type == "album_zip"
            else "jpg" if media_type == "image"
            else "mp4" if media_type == "video"
            else "mp3"
        )
        ascii_filename = f"media_download_{quality}.{ext}"
    return ascii_filename


async def _cleanup_file_after_tasks(file_path: str, tg_task: Optional[asyncio.Task] = None):
    """Wait for any background Telegram upload to finish before deleting temporary files."""
    if tg_task:
        try:
            await tg_task
        except Exception:
            pass
    if any(v.get("path") == file_path for v in TEMP_SERVED_FILES.values()):
        return
    cleanup_temp_path(file_path)


def _dispatch_telegram_send(
    telegram_user_id: Optional[int],
    file_path: str,
    ascii_filename: str,
    title: str,
    media_type: str,
) -> Optional[asyncio.Task]:
    if not telegram_user_id or not bot_service.is_configured:
        return None
    task = asyncio.create_task(
        bot_service.send_file_to_chat(
            chat_id=telegram_user_id,
            file_path=file_path,
            filename=ascii_filename,
            title=title,
            media_type="document" if media_type == "album_zip" else media_type,
        )
    )
    task.add_done_callback(
        lambda t: logger.error(f"Chat send task failed: {t.exception()}")
        if t.done() and not t.cancelled() and t.exception() else None
    )
    return task


async def _enforce_channel_membership(telegram_user_id: Optional[int]):
    if telegram_user_id and bot_service.is_configured:
        is_mem = await bot_service.is_channel_member(telegram_user_id)
        if not is_mem:
            raise HTTPException(
                status_code=403,
                detail=f"Channel Membership Required: Please join {bot_service.required_channel} to unlock downloads.",
            )


# ── API Routes ─────────────────────────────────────────────────
@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "All-in-One Downloader Mini App",
        "version": "2.2.0",
        "telegram_bot": bot_service.is_configured,
    }


@app.get("/api/downloader/platforms")
async def get_platforms():
    return [
        {"id": pid, "name": name, "color": color, "domains": domains}
        for pid, name, color, domains in PLATFORM_PATTERNS
    ]


@app.get("/api/telegram/check-membership")
async def check_user_membership(user_id: int):
    """Checks whether the user has joined the required Telegram channel (@toolboxkit)."""
    is_member = await bot_service.is_channel_member(user_id)
    return {
        "is_member": is_member,
        "channel": bot_service.required_channel,
        "channel_url": bot_service.required_channel_url,
    }


@app.post("/api/telegram/refresh-url")
async def refresh_webapp_url(payload: RefreshWebAppRequest, request: Request):
    """Allow local Cloudflare tunnel launcher to update live WebApp URL without restarting backend."""
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="Forbidden")
    clean = payload.webapp_url.strip().rstrip("/")
    if clean.startswith("https://"):
        bot_service.webapp_url = clean
    return {"ok": True, "webapp_url": bot_service.webapp_url}


@app.get("/api/downloader/direct/{file_token}")
async def serve_direct_file(file_token: str):
    """Direct streaming endpoint for large files that exceed Telegram bot upload limits."""
    item = TEMP_SERVED_FILES.get(file_token)
    if not item or not os.path.exists(item["path"]):
        raise HTTPException(status_code=404, detail="Download file has expired or is not available.")

    file_path = item["path"]
    filename = item["name"]
    encoded_filename = urllib.parse.quote(filename)

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"; filename*=UTF-8\'\'{encoded_filename}',
        },
    )


@app.post("/api/downloader/info")
async def api_info(request: DownloaderInfoRequest):
    clean_url = request.url.strip()
    if not clean_url:
        raise HTTPException(status_code=400, detail="Please provide a valid media URL.")

    try:
        return await asyncio.to_thread(extract_video_info, clean_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Downloader info error for {clean_url}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to process media link: {str(e)}")


async def _run_download_job(job_id: str, request: DownloaderDownloadRequest):
    job = DOWNLOAD_JOBS.get(job_id)
    if not job:
        return

    def _on_progress(info: dict):
        if job_id in DOWNLOAD_JOBS:
            DOWNLOAD_JOBS[job_id].update({
                "stage": info.get("stage", "Downloading..."),
                "percent": info.get("percent", 0.0),
                "speed_text": info.get("speed_text", ""),
                "downloaded_mb": info.get("downloaded_mb", 0.0),
                "total_mb": info.get("total_mb", 0.0),
                "eta_seconds": info.get("eta_seconds"),
            })

    try:
        file_path, filename, content_type = await asyncio.to_thread(
            download_media_file,
            url=request.url.strip(),
            media_type=request.media_type,
            quality=request.quality,
            image_url=request.image_url,
            image_urls=request.image_urls,
            title=request.title or "",
            progress_callback=_on_progress,
        )
        size_mb = round(os.path.getsize(file_path) / (1024 * 1024), 2) if os.path.exists(file_path) else 0.0
        job.update({
            "status": "completed",
            "stage": "Ready to save!",
            "percent": 100.0,
            "file_path": file_path,
            "filename": filename,
            "content_type": content_type,
            "size_mb": size_mb,
        })
    except Exception as e:
        logger.error(f"Background job {job_id} failed for {request.url}: {e}")
        job.update({
            "status": "failed",
            "stage": "Failed",
            "error": str(e),
        })


@app.post("/api/downloader/jobs")
async def api_create_download_job(request: DownloaderDownloadRequest):
    """Start an asynchronous download job with live progress polling (prevents gateway timeouts)."""
    clean_url = request.url.strip()
    if not clean_url:
        raise HTTPException(status_code=400, detail="Missing URL parameter.")

    await _enforce_channel_membership(request.telegram_user_id)
    _prune_old_jobs()

    job_id = uuid.uuid4().hex[:16]
    DOWNLOAD_JOBS[job_id] = {
        "job_id": job_id,
        "status": "processing",
        "stage": "Initializing stream...",
        "percent": 2.0,
        "speed_text": "",
        "downloaded_mb": 0.0,
        "total_mb": 0.0,
        "eta_seconds": None,
        "file_path": "",
        "filename": "",
        "content_type": "application/octet-stream",
        "size_mb": 0.0,
        "error": None,
        "media_type": request.media_type,
        "quality": request.quality,
        "telegram_user_id": request.telegram_user_id,
        "sent_to_chat": False,
        "created_at": time.time(),
    }

    asyncio.create_task(_run_download_job(job_id, request))
    return {"job_id": job_id}


@app.get("/api/downloader/jobs/{job_id}")
async def api_get_download_job_status(job_id: str):
    """Poll real-time download progress for a background download job."""
    job = DOWNLOAD_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found or expired.")
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "stage": job["stage"],
        "percent": job["percent"],
        "speed_text": job["speed_text"],
        "downloaded_mb": job["downloaded_mb"],
        "total_mb": job["total_mb"],
        "eta_seconds": job["eta_seconds"],
        "filename": job["filename"],
        "size_mb": job["size_mb"],
        "content_type": job["content_type"],
        "error": job["error"],
    }


@app.get("/api/downloader/jobs/{job_id}/file")
async def api_serve_download_job_file(job_id: str, background_tasks: BackgroundTasks):
    """Stream the completed download job file cleanly and trigger optional Telegram chat delivery."""
    job = DOWNLOAD_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found or expired.")
    if job["status"] == "failed":
        raise HTTPException(status_code=400, detail=job.get("error") or "Download failed.")
    if job["status"] != "completed" or not job["file_path"] or not os.path.exists(job["file_path"]):
        raise HTTPException(status_code=409, detail="Download is still processing.")

    file_path = job["file_path"]
    filename = job["filename"]
    content_type = job["content_type"]
    ascii_filename = _sanitize_ascii_filename(filename, job["media_type"], job["quality"])
    encoded_filename = urllib.parse.quote(filename)

    tg_task = None
    if job.get("telegram_user_id") and not job.get("sent_to_chat"):
        job["sent_to_chat"] = True
        tg_task = _dispatch_telegram_send(
            telegram_user_id=job["telegram_user_id"],
            file_path=file_path,
            ascii_filename=ascii_filename,
            title=filename,
            media_type=job["media_type"],
        )

    # Keep file intact briefly if user re-triggers fetch within TTL, otherwise clean after Telegram task + TTL
    if tg_task:
        background_tasks.add_task(_cleanup_file_after_tasks, file_path, tg_task)

    return FileResponse(
        path=file_path,
        filename=ascii_filename,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}',
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@app.post("/api/downloader/download")
async def api_download(request: DownloaderDownloadRequest, background_tasks: BackgroundTasks):
    """Direct single-request download endpoint (non-blocking thread execution + auto cleanup)."""
    clean_url = request.url.strip()
    if not clean_url:
        raise HTTPException(status_code=400, detail="Missing URL parameter.")

    await _enforce_channel_membership(request.telegram_user_id)

    try:
        file_path, filename, content_type = await asyncio.to_thread(
            download_media_file,
            url=clean_url,
            media_type=request.media_type,
            quality=request.quality,
            image_url=request.image_url,
            image_urls=request.image_urls,
            title=request.title or "",
        )

        ascii_filename = _sanitize_ascii_filename(filename, request.media_type, request.quality)
        encoded_filename = urllib.parse.quote(filename)

        tg_task = _dispatch_telegram_send(
            telegram_user_id=request.telegram_user_id,
            file_path=file_path,
            ascii_filename=ascii_filename,
            title=filename,
            media_type=request.media_type,
        )
        background_tasks.add_task(_cleanup_file_after_tasks, file_path, tg_task)

        return FileResponse(
            path=file_path,
            filename=ascii_filename,
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}',
                "Access-Control-Expose-Headers": "Content-Disposition",
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Download execution error for {clean_url}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


# ── Telegram Webhook Handler ───────────────────────────────────
@app.post("/api/telegram/webhook")
async def telegram_webhook(request: Request):
    if not bot_service.is_configured:
        return JSONResponse({"status": "bot_not_configured"}, status_code=200)

    try:
        update = await request.json()
        await bot_service.handle_update(update)
        return {"ok": True}
    except Exception as e:
        logger.error(f"Error handling Telegram webhook update: {e}", exc_info=True)
        return {"ok": False, "error": str(e)}


# ── Static Frontend SPA Serving ────────────────────────────────
static_dirs = [
    os.path.join(os.path.dirname(__file__), "static"),
    os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"),
]

dist_path = None
for s_dir in static_dirs:
    if os.path.isdir(s_dir) and os.path.exists(os.path.join(s_dir, "index.html")):
        dist_path = os.path.abspath(s_dir)
        break

if dist_path:
    logger.info(f"📦 Serving compiled Mini App frontend from: {dist_path}")

    assets_dir = os.path.join(dist_path, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    banners_dir = os.path.join(dist_path, "banners")
    if os.path.isdir(banners_dir):
        app.mount("/banners", StaticFiles(directory=banners_dir), name="banners")

    def _index_response() -> FileResponse:
        return FileResponse(
            os.path.join(dist_path, "index.html"),
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "health":
            raise HTTPException(status_code=404, detail="Not Found")

        clean_rel = full_path.lstrip("/")
        if clean_rel and clean_rel != "index.html":
            target_file = os.path.abspath(os.path.join(dist_path, clean_rel))
            if target_file.startswith(dist_path + os.sep) and os.path.isfile(target_file):
                return FileResponse(target_file)

        return _index_response()
else:
    logger.warning("⚠️ No frontend 'dist' folder found. Serving API-only mode.")

    @app.get("/")
    async def root_fallback():
        return {
            "service": "All-in-One Downloader API",
            "message": "Frontend build not detected. Build with 'npm run build' inside frontend.",
            "health": "/health",
            "docs": "/docs",
        }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8001"))
    logger.info(f"🚀 Starting All-in-One Downloader Mini App on http://0.0.0.0:{port}")
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
