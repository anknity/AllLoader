import os
import re
import subprocess
import httpx
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_ENV_PATH = os.path.join(BASE_DIR, "backend", ".env")
ROOT_ENV_PATH = os.path.join(BASE_DIR, ".env")

# Load env cleanly from backend/.env then root .env
load_dotenv(BACKEND_ENV_PATH)
load_dotenv(ROOT_ENV_PATH)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def _upsert_env_var(env_path: str, key: str, value: str):
    """Update or insert a single key=value line inside an .env file without wiping other variables."""
    lines = []
    if os.path.isfile(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()

    updated = False
    new_lines = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}")

    with open(env_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")


def main():
    cloudflared_path = os.path.join(BASE_DIR, "cloudflared.exe")
    print(f"Starting Cloudflare tunnel with {cloudflared_path} to http://127.0.0.1:8001 ...")

    proc = subprocess.Popen(
        [cloudflared_path, "tunnel", "--url", "http://127.0.0.1:8001"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    url_regex = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")

    for line in iter(proc.stdout.readline, ""):
        print(line, end="")
        match = url_regex.search(line)
        if match:
            tunnel_url = match.group(0)
            print("\n" + "=" * 60)
            print(f"🚀 CLOUDFLARE TUNNEL ONLINE: {tunnel_url}")
            print("=" * 60 + "\n")

            with open(os.path.join(BASE_DIR, "tunnel_url.txt"), "w", encoding="utf-8") as f:
                f.write(tunnel_url)

            # Update .env files preserving existing keys (like TERABOX_COOKIE)
            _upsert_env_var(BACKEND_ENV_PATH, "WEBAPP_URL", tunnel_url)
            _upsert_env_var(ROOT_ENV_PATH, "WEBAPP_URL", tunnel_url)

            # Notify running local backend so inline buttons update live
            try:
                httpx.post(
                    "http://127.0.0.1:8001/api/telegram/refresh-url",
                    json={"webapp_url": tunnel_url},
                    timeout=5.0,
                )
            except Exception:
                pass

            if not BOT_TOKEN:
                print("⚠️ TELEGRAM_BOT_TOKEN not configured; skipped MenuButton & Webhook registration.")
                continue

            # Update Telegram Bot persistent Menu Button
            try:
                res = httpx.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/setChatMenuButton",
                    json={
                        "menu_button": {
                            "type": "web_app",
                            "text": "⚡ Downloader",
                            "web_app": {"url": tunnel_url},
                        }
                    },
                    timeout=15.0,
                ).json()
                print("Set Telegram Menu Button response:", res)
            except Exception as e:
                print("Failed to set menu button:", e)

            # Register Webhook so bot chat works immediately
            try:
                wb_res = httpx.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook",
                    json={
                        "url": f"{tunnel_url}/api/telegram/webhook",
                        "drop_pending_updates": True,
                        "allowed_updates": ["message", "callback_query"],
                    },
                    timeout=15.0,
                ).json()
                print("Set Telegram Webhook response:", wb_res)
            except Exception as e:
                print("Failed to set webhook:", e)

    proc.wait()


if __name__ == "__main__":
    main()
