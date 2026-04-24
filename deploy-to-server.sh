#!/usr/bin/env bash
# 本地 (Windows Git Bash) 一键推送到云服务器
# 前提: 已跑过一次 DEPLOY.md 里的服务器初始化
set -euo pipefail

# ============ 部署目标(已填好,直接能跑) ============
SERVER="root@47.118.16.115"
SSH_KEY="$HOME/.ssh/ZS.pem"
DOMAIN="jvlangai.com"
REMOTE_DIR="/opt/ecom-image-optimizer"
# ==================================================

SSH="ssh -i $SSH_KEY -o StrictHostKeyChecking=no"
SCP="scp -i $SSH_KEY -o StrictHostKeyChecking=no"

echo "==> [1/4] 本地构建前端 (frontend/out/)"
( cd frontend && npm run build )

echo "==> [2/4] 打包后端代码 (排除 venv / 测试数据 / git)"
tar czf /tmp/ecom-code.tar.gz \
  --exclude='.git' \
  --exclude='frontend/node_modules' \
  --exclude='frontend/out' \
  --exclude='frontend/.next' \
  --exclude='backend/.venv' \
  --exclude='backend/uploads/*' \
  --exclude='backend/outputs/*' \
  --exclude='backend/data/*' \
  --exclude='*.pyc' \
  --exclude='__pycache__' \
  backend deploy skills 2>/dev/null || true

echo "==> [3/4] 上传后端代码 + 前端产物 (tar|ssh)"
$SCP /tmp/ecom-code.tar.gz "$SERVER:/tmp/ecom-code.tar.gz" >/dev/null

$SSH "$SERVER" bash <<EOF
set -e
# 解压后端(覆盖,不动 uploads/outputs/data/.venv/.env)
tar xzf /tmp/ecom-code.tar.gz -C $REMOTE_DIR
chown -R ecom:ecom $REMOTE_DIR/backend $REMOTE_DIR/deploy $REMOTE_DIR/skills 2>/dev/null || true
rm /tmp/ecom-code.tar.gz
echo "  backend code updated"
EOF

# 前端 out 原子替换
tar czf - -C frontend out 2>/dev/null | $SSH "$SERVER" "
  set -e
  rm -rf $REMOTE_DIR/frontend/out.new
  mkdir -p $REMOTE_DIR/frontend/out.new
  tar xzf - -C $REMOTE_DIR/frontend/out.new 2>/dev/null
  rm -rf $REMOTE_DIR/frontend/out
  mv $REMOTE_DIR/frontend/out.new/out $REMOTE_DIR/frontend/out
  rmdir $REMOTE_DIR/frontend/out.new 2>/dev/null || true
  chown -R ecom:ecom $REMOTE_DIR/frontend/out
  echo '  frontend out updated'
"

echo "==> [4/4] 装依赖(如有更新) + 重启后端"
$SSH "$SERVER" bash <<'EOF'
set -e
cd /opt/ecom-image-optimizer/backend
sudo -u ecom bash -c '
  source .venv/bin/activate
  pip install -q -r requirements.prod.txt -i https://mirrors.aliyun.com/pypi/simple/
' 2>&1 | tail -2
systemctl restart ecom-backend
sleep 3
systemctl is-active ecom-backend
EOF

echo "==> 健康检查"
if curl -sf "https://$DOMAIN/api/health" >/dev/null; then
  echo "✅ https://$DOMAIN 在线"
  curl -s "https://$DOMAIN/api/health"
  echo
else
  echo "❌ 健康检查失败"
  $SSH "$SERVER" "journalctl -u ecom-backend -n 30 --no-pager"
  exit 1
fi

echo "==> Done."
