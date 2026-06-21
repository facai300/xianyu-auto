#!/bin/bash
PORT=${1:-7979}
fuser -k $PORT/tcp 2>/dev/null && echo "✅ Server ($PORT) stopped" || echo "No server on $PORT"
ps aux | grep "xianyu_profile.*chrome" | grep -v grep | awk '{print $2}' | xargs kill -9 2>/dev/null && echo "✅ Browser cleaned up"
