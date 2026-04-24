#!/usr/bin/env bash
# 本地 (Windows Git Bash) 一键推送到云服务器
# 用法:改下面 SERVER / DOMAIN / REMOTE_DIR 后 ./deploy-to-server.sh
set -euo pipefail

# ============ 首次部署前改这里 ============
SERVER="ecom@your-domain.com"        # ssh 目标
DOMAIN="your-domain.com"             # 用于最后健康检查
REMOTE_DIR="/opt/ecom-image-optimizer"
BRANCH="master"
# ==========================================

echo "==> [1/4] 本地构建前端 (frontend/out/)"
( cd frontend && npm run build )

echo "==> [2/4] Git push"
git push origin "$BRANCH"

echo "==> [3/4] 服务器 git pull + 打包传 frontend/out (tar|ssh,不依赖 rsync)"
ssh "$SERVER" "cd $REMOTE_DIR && git pull --ff-only origin $BRANCH"

# 原子替换:先传到临时目录,成功后整体 mv 覆盖
tar czf - -C frontend out | ssh "$SERVER" "
  set -e
  cd $REMOTE_DIR/frontend
  rm -rf out.new
  mkdir out.new
  tar xzf - -C out.new
  rm -rf out
  mv out.new/out out
  rmdir out.new
"

echo "==> [4/4] 装依赖 + 重启后端"
ssh "$SERVER" bash <<'EOF'
set -e
cd /opt/ecom-image-optimizer/backend
source .venv/bin/activate
pip install -q -r requirements.prod.txt
sudo systemctl restart ecom-backend
sleep 3
systemctl is-active ecom-backend
EOF

echo "==> 健康检查"
if curl -sf "https://$DOMAIN/api/health" >/dev/null; then
  echo "✅ https://$DOMAIN 在线"
  curl -s "https://$DOMAIN/api/health"
  echo
else
  echo "❌ 健康检查失败,ssh $SERVER 'journalctl -u ecom-backend -n 50' 看日志"
  exit 1
fi

echo "==> Done."
