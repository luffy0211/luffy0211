#!/bin/bash
# ecom-deploy: 一键构建部署
set -e

PROJECT_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
SKIP_FRONTEND=false
USE_PROXY=false
PORT=8000

for arg in "$@"; do
  case $arg in
    --skip-frontend) SKIP_FRONTEND=true ;;
    --proxy) USE_PROXY=true ;;
    --port=*) PORT="${arg#*=}" ;;
  esac
done

echo "🚀 [ecom-deploy] 开始部署..."
echo "   项目目录: $PROJECT_ROOT"

# Step 1: 构建前端
if [ "$SKIP_FRONTEND" = false ]; then
  echo ""
  echo "📦 [1/4] 构建前端..."
  cd "$PROJECT_ROOT/frontend"
  if [ ! -d "node_modules" ]; then
    echo "   安装依赖..."
    npm install
  fi
  npm run build
  if [ -d "out" ]; then
    echo "   ✅ 前端构建成功 (frontend/out/)"
  else
    echo "   ❌ 前端构建失败!"
    exit 1
  fi
else
  echo ""
  echo "⏭️  [1/4] 跳过前端构建"
fi

# Step 2: 停止旧进程
echo ""
echo "🔄 [2/4] 停止旧进程..."
cd "$PROJECT_ROOT"

# Kill uvicorn on target port
if command -v taskkill &>/dev/null; then
  # Windows
  PID=$(netstat -ano 2>/dev/null | grep ":${PORT} " | grep LISTENING | awk '{print $NF}' | head -1)
  if [ -n "$PID" ] && [ "$PID" != "0" ]; then
    taskkill //F //PID "$PID" 2>/dev/null && echo "   停止旧进程 (PID: $PID)" || true
  fi
  if [ "$USE_PROXY" = true ]; then
    PID8001=$(netstat -ano 2>/dev/null | grep ":8001 " | grep LISTENING | awk '{print $NF}' | head -1)
    if [ -n "$PID8001" ] && [ "$PID8001" != "0" ]; then
      taskkill //F //PID "$PID8001" 2>/dev/null && echo "   停止旧后端 (PID: $PID8001)" || true
    fi
  fi
else
  # Linux/Mac
  kill $(lsof -ti:$PORT) 2>/dev/null && echo "   停止旧进程 (:$PORT)" || true
  if [ "$USE_PROXY" = true ]; then
    kill $(lsof -ti:8001) 2>/dev/null && echo "   停止旧后端 (:8001)" || true
  fi
fi
echo "   ✅ 旧进程已清理"

# Step 3: 启动后端
echo ""
echo "🖥️  [3/4] 启动后端..."
cd "$PROJECT_ROOT/backend"

if [ "$USE_PROXY" = true ]; then
  echo "   代理模式: 后端:8001 + proxy:8000"
  python -m uvicorn main:app --host 0.0.0.0 --port 8001 &
  sleep 3
  cd "$PROJECT_ROOT"
  python proxy_server.py &
  sleep 2
else
  echo "   单服务模式: 后端:$PORT"
  python -m uvicorn main:app --host 0.0.0.0 --port $PORT &
  sleep 3
fi

# Step 4: 验证
echo ""
echo "✅ [4/4] 验证服务..."
HEALTH=$(curl -s --connect-timeout 5 http://localhost:$PORT/api/health 2>/dev/null)
if [ -n "$HEALTH" ]; then
  echo "   ✅ 服务正常运行!"
  echo "$HEALTH" | node -e "
    const d=require('fs').readFileSync(0,'utf8');
    try {
      const j=JSON.parse(d);
      console.log('   GPU: '+(j.gpu_available?j.gpu_name:'不可用'));
      console.log('   Gemini: '+(j.gemini_configured?'已配置':'未配置'));
      console.log('   Seedance: '+(j.seedance_configured?'已配置':'未配置'));
    } catch(e) {}
  " 2>/dev/null
else
  echo "   ⚠️ 服务可能还在启动中，请稍等..."
fi

echo ""
echo "🎉 部署完成! 访问 http://localhost:$PORT"
