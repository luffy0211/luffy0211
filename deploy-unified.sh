#!/usr/bin/env bash
# 统一前端部署脚本（单 Next.js 应用）
# jvlangai.com/ → ecom-image-optimizer/frontend (包含 portal + ecom + luffy 页面)
set -euo pipefail

SERVER="root@47.118.16.115"
SSH_KEY="$HOME/.ssh/ZS.pem"
DOMAIN="jvlangai.com"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ECOM_DIR="$SCRIPT_DIR"
LUFFY_DIR="$(dirname "$SCRIPT_DIR")/luffy0211"

SSH="ssh -i $SSH_KEY -o StrictHostKeyChecking=no"
SCP="scp -i $SSH_KEY -o StrictHostKeyChecking=no"

# ── 打包 luffy-agent.zip ─────────────────────────────────
echo "==> [1/4] 打包 luffy-agent.zip"
LUFFY_AGENT_ZIP="$LUFFY_DIR/luffy-agent.zip"
python -c "
import zipfile, os, sys
src = sys.argv[1]
out = sys.argv[2]
skip = {'__pycache__', '.venv', 'state', 'data', 'node_modules', '.git', 'web'}
include_roots = ['install_windows.bat', 'uninstall_windows.bat', 'start.py', 'config.py', 'server', 'utils', 'login', 'uploader', 'crawler']
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zf:
    for root_item in include_roots:
        full = os.path.join(src, root_item)
        if not os.path.exists(full):
            continue
        if os.path.isfile(full):
            zf.write(full, root_item)
        else:
            for dirpath, dirnames, filenames in os.walk(full):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for fn in filenames:
                    if fn.endswith('.pyc'):
                        continue
                    abs_path = os.path.join(dirpath, fn)
                    rel_path = os.path.relpath(abs_path, src)
                    zf.write(abs_path, rel_path)
print(f'luffy-agent.zip: {os.path.getsize(out)//1024}KB')
" "$LUFFY_DIR" "$LUFFY_AGENT_ZIP"
echo "  ✓ luffy-agent.zip 已生成"

# ── 构建统一前端 ──────────────────────────────────────────
echo ""
echo "==> [2/4] 构建统一前端 (Next.js)"
( cd "$ECOM_DIR/frontend" && NEXT_PUBLIC_API_URL= npm run build )

# ── 服务器目录初始化 ──────────────────────────────────────
echo ""
echo "==> [3/4] 上传并部署到服务器"

$SSH "$SERVER" bash <<'INIT'
set -e
mkdir -p /opt/ecom-image-optimizer/frontend/out.new
mkdir -p /opt/luffy0211/downloads
echo "  ✓ 服务器目录就绪"
INIT

# 上传前端
echo "  → 上传前端 out/"
tar czf - -C "$ECOM_DIR/frontend" out | $SSH "$SERVER" "
  set -e
  rm -rf /opt/ecom-image-optimizer/frontend/out.new
  mkdir -p /opt/ecom-image-optimizer/frontend/out.new
  tar xzf - -C /opt/ecom-image-optimizer/frontend/out.new
  rm -rf /opt/ecom-image-optimizer/frontend/out
  mv /opt/ecom-image-optimizer/frontend/out.new/out /opt/ecom-image-optimizer/frontend/out
  rmdir /opt/ecom-image-optimizer/frontend/out.new 2>/dev/null || true
  echo '  ✓ 前端已更新'
"

# 上传 luffy-agent.zip
echo "  → 上传 luffy-agent.zip"
$SCP "$LUFFY_AGENT_ZIP" "$SERVER:/opt/luffy0211/downloads/luffy-agent.zip" >/dev/null
echo "  ✓ luffy-agent.zip 已上传 → https://$DOMAIN/downloads/luffy-agent.zip"

# 上传 ecom 后端代码
echo "  → 上传 ecom 后端代码"
tar czf /tmp/ecom-backend.tar.gz \
  --exclude='.git' \
  --exclude='frontend' \
  --exclude='backend/.venv' \
  --exclude='backend/uploads/*' \
  --exclude='backend/outputs/*' \
  --exclude='backend/data/*' \
  --exclude='*.pyc' \
  --exclude='__pycache__' \
  -C "$ECOM_DIR" backend deploy skills 2>/dev/null || true

$SCP /tmp/ecom-backend.tar.gz "$SERVER:/tmp/ecom-backend.tar.gz" >/dev/null
$SSH "$SERVER" bash <<'EOF'
set -e
tar xzf /tmp/ecom-backend.tar.gz -C /opt/ecom-image-optimizer
chown -R ecom:ecom /opt/ecom-image-optimizer/backend /opt/ecom-image-optimizer/deploy 2>/dev/null || true
rm /tmp/ecom-backend.tar.gz
echo "  ✓ 后端代码已更新"
EOF

# 上传并应用 nginx 配置
echo "  → 上传 nginx.conf"
$SCP "$ECOM_DIR/deploy/nginx.conf" "$SERVER:/etc/nginx/sites-available/ecom" >/dev/null
$SSH "$SERVER" bash <<'EOF'
set -e
[ -L /etc/nginx/sites-enabled/ecom ] || ln -s /etc/nginx/sites-available/ecom /etc/nginx/sites-enabled/ecom
nginx -t
certbot --nginx -d jvlangai.com --non-interactive --agree-tos --email admin@jvlangai.com 2>/dev/null || \
  echo "  ⚠ certbot 跳过（证书已是最新或未安装）"
nginx -s reload
echo "  ✓ nginx 已重载"
EOF

# 重启 ecom 后端
echo "  → 重启 ecom-backend"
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

# ── 健康检查 ─────────────────────────────────────────────
echo ""
echo "==> [4/4] 健康检查"
sleep 2

if curl -sf "https://$DOMAIN/api/health" >/dev/null; then
  echo "  ✅ API:      https://$DOMAIN/api/health"
else
  echo "  ❌ API 健康检查失败"
  $SSH "$SERVER" "journalctl -u ecom-backend -n 20 --no-pager"
  exit 1
fi

for path in "/" "/ecom" "/luffy" "/luffy/dashboard" "/luffy/products" "/luffy/platforms"; do
  CODE=$(curl -o /dev/null -s -w "%{http_code}" "https://$DOMAIN$path")
  if [ "$CODE" = "200" ]; then
    echo "  ✅ https://$DOMAIN$path ($CODE)"
  else
    echo "  ⚠ https://$DOMAIN$path 返回 $CODE"
  fi
done

echo ""
echo "==> 完成！"
echo "  访问入口:  https://$DOMAIN"
echo "  图片优化:  https://$DOMAIN/ecom"
echo "  商品分发:  https://$DOMAIN/luffy"
echo "  本地代理下载: https://$DOMAIN/downloads/luffy-agent.zip"
