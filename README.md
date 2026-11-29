# 📱 All-in-One Media Downloader — Telegram Mini App

A standalone, mobile-first Universal Media Downloader built as a Telegram Mini App. Downloads media from **1000+ platforms** including YouTube (4K), Instagram (Reels + Carousels), TikTok (watermark-free), Pinterest, Twitter/X, Reddit, Bluesky, SoundCloud, TeraBox and more.

**Bot:** [@loadrip_bot](https://t.me/loadrip_bot) · **Channel:** [@toolboxkit](https://t.me/toolboxkit)

---

## ⚡ Highlights

- **Telegram Mini App** — Opens inside Telegram as a native-feeling web app
- **1000+ Platforms** — YouTube, Instagram, TikTok, Pinterest, Twitter/X, Reddit, Bluesky, SoundCloud, TeraBox, Threads, Vimeo, Dailymotion, Twitch, Bilibili & more
- **4K Video** — Up to 2160p UHD @ 60fps with FFmpeg muxing
- **320kbps Audio** — Studio-grade MP3 & lossless WAV extraction
- **Photo Albums** — Instagram carousels, Pinterest boards, multi-image posts as ZIP
- **Watermark-Free** — TikTok & Reels in original quality
- **Async Downloads** — Background jobs with real-time progress bars
- **Channel Membership Enforcement** — Users must join @toolboxkit to use the bot
- **Auto Bot Connection** — Sets webhook, commands, profile & menu button on deploy

---

## 🚀 Deploy to Render.com (Recommended)

### One-Click Blueprint Deploy

1. Push this repo to GitHub (e.g. `anknity/AllLoader`)
2. Go to [Render Dashboard](https://dashboard.render.com) → **New** → **Blueprint**
3. Connect your GitHub repo — Render reads `render.yaml` automatically
4. Set the required environment variables in the Render dashboard:

| Variable | Required | Example |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | ✅ Yes | `8345041658:AAHAmR5g...` |
| `WEBAPP_URL` | ✅ Yes | `https://allloader.onrender.com` |
| `TERABOX_COOKIE` | ❌ Optional | _(for private TeraBox files)_ |

5. Click **Apply** — Render builds the Docker image and deploys
6. On startup, the bot automatically:
   - Registers the Telegram webhook at `{WEBAPP_URL}/api/telegram/webhook`
   - Sets the Mini App menu button in Telegram
   - Configures bot commands, description & avatar

### Auto-Redeploy

Every `git push` to `main` triggers an automatic redeploy on Render.

### Free Tier Notes

- Render free tier spins down after **15 minutes** of inactivity
- First request after spin-down takes ~30-60 seconds (cold start)
- Telegram retries webhook deliveries, so messages aren't lost
- For always-on, upgrade to Render's **Starter** plan (\$7/month)

---

## 🛠️ Local Development

### Prerequisites

- Python 3.11+, Node.js 20+, FFmpeg installed
- A Telegram bot token from [@BotFather](https://t.me/BotFather)

### Setup

```bash
# Clone
git clone https://github.com/anknity/AllLoader.git
cd AllLoader

# Backend
cd backend
python -m venv venv
venv\Scripts\activate   # Windows
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

### Run Locally

```bash
# Terminal 1 — Backend (port 8001)
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8001 --reload

# Terminal 2 — Frontend (port 5174, proxies API to 8001)
cd frontend
npm run dev
```

Or use the launcher script:
```bash
start_mini_downloader.bat
```

For Telegram testing with a public URL, use Cloudflare Tunnel:
```bash
python start_cloudflare_tunnel.py
```

---

## 📁 Project Structure

```
AllLoader/
├── backend/
│   ├── main.py                  # FastAPI server + Telegram webhook
│   ├── telegram_bot.py          # Bot engine (@loadrip_bot)
│   ├── downloader_service.py    # yt-dlp + curl-cffi extraction engine
│   ├── requirements.txt         # Python dependencies
│   └── static/                  # Production frontend build (auto-generated)
├── frontend/
│   ├── src/App.tsx              # React 19 Mini App UI
│   ├── vite.config.ts           # Vite config with API proxy
│   └── package.json
├── Dockerfile                   # Multi-stage Docker build
├── render.yaml                  # Render.com Blueprint (IaC)
├── .env.example                 # Environment variable template
├── start_mini_downloader.bat    # Local dev launcher
└── start_cloudflare_tunnel.py   # Tunnel for local Telegram testing
```

---

## 🔧 Architecture

```
User → Telegram → Webhook → FastAPI → yt-dlp/curl-cffi → Download → Send to Chat
         ↕                     ↕
    Mini App UI ←── React SPA ←── Static Files (same container)
```

- **Single container** serves both the API and the compiled frontend
- On startup, `init_bot()` auto-registers the Telegram webhook using `WEBAPP_URL`
- Channel membership check enforced on every download (must join @toolboxkit)
- Async download jobs with real-time progress polling prevent gateway timeouts

---

## 📄 License

MIT
