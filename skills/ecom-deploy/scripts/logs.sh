#!/bin/bash
# 实时监控 ECS 后端日志（自动重连）
# 用法: bash skills/ecom-deploy/scripts/logs.sh [行数]

HOST="root@47.118.16.115"
KEY="$HOME/.ssh/ZS.pem"
LINES="${1:-80}"   # 默认显示最近 80 行历史

RED='\033[0;31m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'
GREEN='\033[0;32m'; DIM='\033[2m'; RESET='\033[0m'

echo -e "${CYAN}══════════════════════════════════════════${RESET}"
echo -e "${CYAN}  ECS 后端日志监控  →  $HOST${RESET}"
echo -e "${CYAN}  Ctrl+C 退出 | 断线自动重连${RESET}"
echo -e "${CYAN}══════════════════════════════════════════${RESET}"
echo ""

while true; do
  ssh -i "$KEY" \
      -o StrictHostKeyChecking=no \
      -o ConnectTimeout=8 \
      -o ServerAliveInterval=15 \
      -o ServerAliveCountMax=3 \
      -t "$HOST" \
      "journalctl -u ecom-backend -n $LINES -f --no-pager --output=short-iso 2>/dev/null \
        | sed -u \
          -e 's/ERROR/\x1b[31mERROR\x1b[0m/g' \
          -e 's/WARNING\|WARN/\x1b[33mWARN\x1b[0m/g' \
          -e 's/\[floor /\x1b[36m[floor \x1b[0m/g' \
          -e 's/attempt [0-9]/\x1b[33m&\x1b[0m/g' \
          -e 's/succeeded/\x1b[32msucceeded\x1b[0m/g' \
          -e 's/failed/\x1b[31mfailed\x1b[0m/g' \
          -e 's/\[tts\]/\x1b[35m[tts]\x1b[0m/g' \
          -e 's/\[storyboard\]/\x1b[35m[storyboard]\x1b[0m/g' \
          -e 's/\[compose\]/\x1b[35m[compose]\x1b[0m/g'"

  EXIT=$?
  # Ctrl+C (130) → 正常退出，不重连
  [ $EXIT -eq 130 ] && echo -e "\n${DIM}已退出${RESET}" && exit 0
  echo -e "\n${YELLOW}连接断开(exit=$EXIT)，3 秒后重连…${RESET}"
  sleep 3
done
