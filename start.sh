#!/bin/bash
cd "$(dirname "$0")"
PORT=${1:-7979}

# Kill old process on port
fuser -k $PORT/tcp 2>/dev/null
sleep 1

# Kill leftover Playwright browser
ps aux | grep "xianyu_profile.*chrome" | grep -v grep | awk '{print $2}' | xargs kill -9 2>/dev/null

# Start server
export DISPLAY=${DISPLAY:-:0}
cd "$(dirname "$0")"
nohup poetry run python src/run.py --port $PORT > /tmp/xianyu.log 2>&1 &
echo "🚀 Starting on port $PORT..."

# Wait for server
for i in $(seq 1 60); do
  sleep 1
  code=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:$PORT/xianyu/status 2>/dev/null)
  if [ "$code" = "200" ]; then
    echo "✅ Server ready after ${i}s"
    break
  fi
  [ $((i % 10)) -eq 0 ] && echo "   waiting... (${i}s)"
done

# Start Xianyu browser
result=$(curl -s -X POST http://localhost:$PORT/xianyu/start 2>/dev/null)
echo "$result" | python3 -c "import sys,json; d=json.load(sys.stdin); print('✅ Logged in' if d.get('logged_in') else '📱 QR sent to Telegram')" 2>/dev/null