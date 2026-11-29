# ========================================================
# All-in-One Downloader Mini App — Unified Dockerfile
# Render.com / Container Deployment (with Deno + bgutil POT)
# ========================================================

# Stage 1: Build React 19 Frontend
FROM node:20-slim AS frontend-builder
WORKDIR /build

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./
RUN npm run build

# Stage 1b: Prebuilt Deno + bgutil PO Token Provider (YouTube datacenter bypass)
FROM brainicism/bgutil-ytdlp-pot-provider:2.0.2-deno AS bgutil-provider

# Stage 2: Production Python Backend + Static Host + Deno + FFmpeg
FROM python:3.11-slim-bookworm
WORKDIR /app

# Install system dependencies:
# - ffmpeg: Required by yt-dlp for video merging (4K/1080p video + audio) & audio conversion (MP3/WAV)
# - curl & ca-certificates: Required for secure HTTPS extraction & health checks
# - gcc, g++, libssl-dev, libcurl4-openssl-dev: Required for building curl-cffi if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    ca-certificates \
    gcc \
    g++ \
    libssl-dev \
    libcurl4-openssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy Deno binary (for yt-dlp EJS JS challenge solver) & pre-cached bgutil PO Token server
COPY --from=bgutil-provider /usr/bin/deno /usr/local/bin/deno
COPY --from=bgutil-provider /app /opt/bgutil

# Install python dependencies (includes yt-dlp[default] + bgutil-ytdlp-pot-provider)
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Remove build toolchain to shrink image
RUN apt-get purge -y gcc g++ && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# Copy backend application code
COPY backend/ ./

# Ensure LF line endings and execute permission on entrypoint script
RUN sed -i 's/\r$//' /app/start_server.sh && chmod +x /app/start_server.sh

# Copy compiled frontend SPA from Stage 1 into static mount
COPY --from=frontend-builder /build/dist ./static

# Ensure temp directory exists
RUN mkdir -p /tmp/viralscope_downloads

# Environment configuration
ENV PYTHONUNBUFFERED=1 \
    DENO_DIR=/opt/bgutil/.cache/deno \
    DENO_NO_PROMPT=1 \
    DENO_NO_UPDATE_CHECK=1

EXPOSE 10000

# Launch bgutil POT sidecar + unified FastAPI/Telegram server
CMD ["/bin/sh", "/app/start_server.sh"]
