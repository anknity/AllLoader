#!/bin/sh
# Start bgutil PO Token HTTP provider locally for YouTube cloud datacenter resilience
if [ -x /usr/local/bin/deno ] && [ -f /opt/bgutil/src/main.ts ]; then
  echo "Starting bgutil PO Token provider on 127.0.0.1:4416..."
  (cd /opt/bgutil && deno run --allow-env --allow-net \
    --allow-ffi=/opt/bgutil/node_modules \
    --allow-read=/opt/bgutil/node_modules \
    /opt/bgutil/src/main.ts --host 127.0.0.1 --port 4416) \
    >/tmp/bgutil.log 2>&1 &
  sleep 1
fi

# Launch unified FastAPI + Telegram Bot + React Mini App server
exec python -m uvicorn main:app --host 0.0.0.0 --port "${PORT:-10000}"
