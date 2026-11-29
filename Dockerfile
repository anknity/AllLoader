# ========================================================
# All-in-One Downloader Mini App — Unified Dockerfile
# Render.com / Container Deployment
# ========================================================

# Stage 1: Build React 19 Frontend
FROM node:20-slim AS frontend-builder
WORKDIR /build

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./
RUN npm run build

# Stage 2: Production Python Backend + Static Host
FROM python:3.11-slim
WORKDIR /app

# Install system dependencies:
# - ffmpeg: Required by yt-dlp for video merging (4K/1080p video + audio) & audio conversion (MP3/WAV)
# - curl & ca-certificates: Required for secure HTTPS extraction & health checks
# - gcc, g++, libssl-dev, libcurl4-openssl-dev: Required for building curl-cffi from source
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    ca-certificates \
    gcc \
    g++ \
    libssl-dev \
    libcurl4-openssl-dev \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Remove build toolchain to shrink image
RUN apt-get purge -y gcc g++ && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# Copy backend application code
COPY backend/ ./

# Copy compiled frontend SPA from Stage 1 into static mount
COPY --from=frontend-builder /build/dist ./static

# Ensure temp directory exists
RUN mkdir -p /tmp/viralscope_downloads

# Environment configuration
# Render injects PORT dynamically (default 10000); do NOT hardcode the port
ENV PYTHONUNBUFFERED=1

# Render uses dynamic PORT — expose is informational only
EXPOSE 10000

# Launch unified server — $PORT is injected by Render at runtime
CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}"]
