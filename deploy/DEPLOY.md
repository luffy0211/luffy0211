# 部署手册 — 2C2G 云服务器一次性初始化

> 运行环境:Ubuntu 22.04 LTS,已备案域名指向本机 IP 的 A 记录已生效。
> 读完整方案:`@C:/Users/Administrator/.claude/plans/enumerated-jumping-hearth.md`。

## Step 0 — DNS 检查

本地 ping 确认域名解析到服务器 IP:

```bash
nslookup your-domain.com
```

---

## Step 1 — 用户 + 基础包 + 时区 + swap

```bash
# 用 root 登录后执行
adduser ecom && usermod -aG sudo ecom
# 之后 ssh ecom@ip 用普通用户,别用 root

sudo timedatectl set-timezone Asia/Shanghai
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl build-essential \
                    python3 python3-venv python3-pip \
                    nginx sqlite3 ufw fail2ban certbot python3-certbot-nginx

# 2GB RAM 易 OOM(尤其 pip install curl_cffi 装预编译包时),务必加 swap
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo 'vm.swappiness=10' | sudo tee -a /etc/sysctl.conf
sudo sysctl -p
```

## Step 2 — 防火墙

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw --force enable
sudo systemctl enable --now fail2ban
```

## Step 3 — 目录结构

```bash
sudo mkdir -p /opt/ecom-image-optimizer /etc/ecom-image-optimizer /var/backups/ecom
sudo chown -R ecom:ecom /opt/ecom-image-optimizer /var/backups/ecom
sudo chmod 750 /etc/ecom-image-optimizer
```

## Step 4 — 拉代码 + 装依赖

```bash
sudo -u ecom git clone https://github.com/2EU55/ecom-image-optimizer.git /opt/ecom-image-optimizer
cd /opt/ecom-image-optimizer/backend
sudo -u ecom python3 -m venv .venv
sudo -u ecom bash -c 'source .venv/bin/activate && pip install -U pip wheel && pip install -r requirements.prod.txt'
```

## Step 5 — 写环境变量(API key、域名等)

把实际值替换 `sk-xxx` 和 `your-domain.com`:

```bash
sudo tee /etc/ecom-image-optimizer/.env > /dev/null <<'EOF'
# DMX (gpt-image-2)
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://www.dmxapi.com/v1
OPENAI_IMAGE_MODEL=gpt-image-2

# DashScope (Qwen)
DASHSCOPE_API_KEY=sk-xxx
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_CHAT_MODEL=qwen-plus-latest
QWEN_VISION_MODEL=qwen3-vl-plus

# 业务
CORS_ORIGINS=https://your-domain.com
PUBLIC_BASE_URL=https://your-domain.com
IMAGE_CONCURRENCY=2

# 可选
FEISHU_WEBHOOK_URL=
EOF
sudo chmod 600 /etc/ecom-image-optimizer/.env
sudo chown ecom:ecom /etc/ecom-image-optimizer/.env
```

## Step 6 — systemd 单元

```bash
sudo cp /opt/ecom-image-optimizer/deploy/ecom-backend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ecom-backend
sleep 3
journalctl -u ecom-backend -n 30 --no-pager
# 期望看到 "[startup] sqlite initialized" / "[startup] DMX 图像密钥已加载"
```

## Step 7 — nginx(先跑 HTTP 再升 HTTPS)

```bash
sudo cp /opt/ecom-image-optimizer/deploy/nginx.conf /etc/nginx/sites-available/ecom
sudo sed -i 's/your-domain.com/实际域名/g' /etc/nginx/sites-available/ecom
sudo ln -s /etc/nginx/sites-available/ecom /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

> **注意**:此时证书还没签,`nginx -t` 会因找不到 ssl_certificate 报错。**先把 443 的 server 块整块注释**(或删掉),跑 Step 8 签证书,certbot 会自动帮你补 443 块。

## Step 8 — Let's Encrypt 证书

```bash
sudo certbot --nginx -d 实际域名 --email 你的邮箱@example.com --agree-tos --redirect
# 确认自动续期已装
sudo systemctl list-timers | grep certbot
# dry-run 一次
sudo certbot renew --dry-run
```

## Step 9 — 前端首次推送(从本地 Windows)

回到 **本地 Git Bash**,确认 ssh 免密(如未配先跑 `ssh-copy-id ecom@实际域名`),然后:

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
# 改脚本顶部 SERVER 变量后:
./deploy-to-server.sh
```

## Step 10 — SQLite 周备份

```bash
sudo tee /etc/cron.weekly/ecom-db-backup > /dev/null <<'EOF'
#!/bin/bash
ts=$(date +%Y%m%d)
sqlite3 /opt/ecom-image-optimizer/backend/data/app.db \
  ".backup /var/backups/ecom/app-$ts.db"
find /var/backups/ecom/ -name 'app-*.db' -mtime +30 -delete
EOF
sudo chmod +x /etc/cron.weekly/ecom-db-backup
```

## Step 11 — 最终验收

```bash
# 服务器
systemctl is-active ecom-backend          # active
sudo nginx -t                              # syntax ok
curl -sf http://127.0.0.1:8001/api/health  # 后端直连健康
```

```bash
# 本地浏览器
https://实际域名/                           # 首页能开
https://实际域名/api/health                 # JSON,3 个 configured 字段为 true
```

手工走一次完整业务链路:新建 hero 任务 → 上传 1 SKU + 1 参考图 → Agent 对话 → A/B 方案 → 选 A → 生成 4 张 → 下载 zip / 导出 JSON。

---

## 日常更新流程(本地 Windows)

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
# 改完代码 / git commit 后
./deploy-to-server.sh
```

脚本会自动:本地 `npm run build` → `git push` → 服务器 `git pull` → tar|ssh 传 `frontend/out/` → `pip install -r requirements.prod.txt` → `systemctl restart ecom-backend` → 健康检查。

---

## 故障排查

| 症状 | 排查 |
|---|---|
| `systemctl status ecom-backend` 显示 failed | `journalctl -u ecom-backend -n 100` 看 traceback |
| 访问域名 502 Bad Gateway | 后端挂了,同上;或 8001 端口没开 |
| 访问 https 报混合内容 | 确认 `CORS_ORIGINS` 和 `PUBLIC_BASE_URL` 都是 https 开头 |
| 上传大文件 413 | nginx `client_max_body_size` 是否 20m |
| 生成一直转圈 | `IMAGE_CONCURRENCY` 设小,或 DMX 端异常;看前端有无红色失败态 |
| 证书过期 | `sudo certbot renew --force-renewal` |

---

## 不在本手册范围

对象存储迁移、负载均衡、容器化、多区域 — 见主计划文件的"不在本轮范围"段。
