---
name: ecom-deploy
description: |
  完整发布流水线：拉代码 → 构建前端 → 构建 exe → 上传 OSS → 部署 ECS。
  用户说"发布"/"上线"/"更新"/"部署"时走完整流水线。
  用户说"只部署前端"/"只部署 ECS"时跳过 exe 步骤。
  用户说"构建 exe"/"打包 agent"/"上传 exe"时只做 exe 构建+上传。
---

# 完整发布流水线

## 触发词与对应流程

| 用户说 | 执行步骤 |
|--------|---------|
| **"发布" / "上线" / "更新" / "部署" / "全部部署"** | 0→1→2→3→4→5→6（全流程） |
| **"只部署前端" / "只部署 ECS"** | 0→1→2→4→5→6（跳过 exe） |
| **"构建 agent" / "打包 exe" / "构建 exe"** | 0→3a→3b（只构建 exe） |
| **"上传 exe" / "上传 agent"** | 0→3c（只上传 OSS） |
| **"构建并上传 exe"** | 0→3a→3b→3c |

---

## 0. 拉取最新代码

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer

# 认证（如果 token 过期）
gh auth status 2>&1 | grep -q "Active account: true" || gh auth login

# 拉取
git pull origin main
```

如果有冲突：
```bash
git stash push -m "auto-stash before deploy"
git pull origin main
git stash drop  # 或 git stash pop 保留本地改动
```

---

## 1. 本地构建前端

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer/frontend && npm run build
```

构建成功标志：输出 `✓ Generating static pages` 且无 error。

**常见构建失败及修复：**

| 错误 | 修复 |
|------|------|
| `toast.warning is not a function` | 改为 `toast.error`（Sonner 无 warning 方法） |
| `Property 'X' does not exist on type` | 检查类型定义是否遗漏字段 |
| `Module not found` | `cd frontend && npm install` |

构建失败则停止，修复后重试。

---

## 2. 打包代码（tar 上传 ECS）

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
tar -czf /tmp/ecom-deploy.tar.gz \
    --exclude='.git' \
    --exclude='.claude' \
    --exclude='.venv' --exclude='venv' \
    --exclude='node_modules' --exclude='.next' \
    --exclude='dist' --exclude='build' \
    --exclude='__pycache__' --exclude='*.pyc' --exclude='*.py[cod]' \
    --exclude='*.egg-info' --exclude='*.exe' \
    --exclude='outputs' --exclude='uploads' --exclude='data' \
    --exclude='logs' --exclude='state' --exclude='archive' \
    --exclude='*.db' --exclude='*.db-journal' --exclude='*.db-wal' \
    --exclude='.env' --exclude='.secret_key' \
    --exclude='.playwright-mcp' --exclude='.vscode' --exclude='.idea' \
    --exclude='*.tar.gz' --exclude='*.zip' \
    --exclude='*.swp' --exclude='*.swo' \
    --exclude='.DS_Store' --exclude='Thumbs.db' \
    .
```

打包后检查大小（应 < 15MB）：
```bash
ls -lh /tmp/ecom-deploy.tar.gz
```

---

## 3. 构建 Agent EXE + 上传 OSS

### 3a. 环境准备（一次性）

```bash
pip install crcmod-plus  # C 扩展 CRC64，上传速度从 0.4MB/s → 72MB/s
```

### 3b. Bump 版本号

```bash
cat VERSION && echo "1.0.7" > VERSION  # 递增
```

### 3c. 构建 EXE

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer/backend/jvlang
VER=$(cat ../../VERSION)
cat > version.py << PYEOF
VERSION = "$VER"
BUILD_TIME = "$(date +%Y-%m-%dT%H:%M:%S)"
PYEOF

rm -rf build dist/jvlang-agent.exe 2>/dev/null
python -m PyInstaller \
    --onefile --name jvlang-agent --console --noconfirm --clean \
    --hidden-import playwright --hidden-import playwright.async_api \
    --hidden-import websockets --hidden-import aiohttp --hidden-import openpyxl \
    --hidden-import config --hidden-import utils --hidden-import utils.browser \
    --hidden-import utils.excel --hidden-import utils.image --hidden-import utils.logger \
    --hidden-import login --hidden-import login.taobao_login --hidden-import login.weixin_login \
    --hidden-import login.shipinhao_login --hidden-import login.doudian_login \
    --hidden-import login.qianniu_login --hidden-import login.e3e3_login \
    --hidden-import login.xiaohongshu_login --hidden-import login.xhs_note_login \
    --hidden-import crawler --hidden-import crawler.tmall_crawler \
    --hidden-import uploader --hidden-import uploader.weixin_uploader \
    --hidden-import uploader.shipinhao_uploader --hidden-import uploader.doudian_uploader \
    --hidden-import uploader.xiaohongshu_uploader --hidden-import uploader.qianniu_uploader \
    --hidden-import uploader.xhs_note_publisher \
    --hidden-import jvlang.services.crawler_service --hidden-import jvlang.services.uploader_service \
    --hidden-import jvlang.ai.image_utils \
    --add-data "config.py;." --add-data "utils;utils" --add-data "login;login" \
    --add-data "crawler;crawler" --add-data "uploader;uploader" \
    --add-data "services;jvlang\services" --add-data "ai;jvlang\ai" \
    --add-data "state;state" \
    agent_main.py 2>&1

cp dist/jvlang-agent.exe ../../dist/jvlang-agent.exe
ls -lh ../../dist/jvlang-agent.exe
```

### 3d. 上传到 OSS

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
python upload_agent.py
```

本地运行时会自动 SCP 到 ECS → ECS 内网上传 OSS（~11秒: SCP 10s + 上传 1s）。
ECS 上直接运行时走内网 endpoint，1 秒传完。

成功输出：`Done in 1.1s (72.6MB/s)` + `Upload complete!`

---

## 4. 上传代码到 ECS

```bash
scp -i C:/Users/Administrator/.ssh/ZS.pem /tmp/ecom-deploy.tar.gz root@47.118.16.115:/tmp/
```

无输出 = 成功。

---

## 5. ECS 上部署

分步执行：

### 5a. 解压 + 改权限

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "cd /opt/ecom-image-optimizer && tar -xzf /tmp/ecom-deploy.tar.gz --overwrite && chown -R ecom:ecom /opt/ecom-image-optimizer/ && rm /tmp/ecom-deploy.tar.gz"
```

### 5b. 安装新依赖

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "cd /opt/ecom-image-optimizer/backend && .venv/bin/pip install -q -r requirements.prod.txt 2>&1 | tail -3"
```

### 5c. 数据库迁移

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 'cd /opt/ecom-image-optimizer/backend && .venv/bin/python -c "
import asyncio
from jvlang.database import engine, Base
async def m():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print(\"db: ok\")
asyncio.run(m())
"'
```

### 5d. 更新 ECS 上的 VERSION 文件（仅在发了新 EXE 时需要）

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "echo '1.0.6' > /opt/ecom-image-optimizer/VERSION"
```

### 5e. 重启 + 健康检查

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "systemctl restart ecom-backend && sleep 3 && curl -s http://127.0.0.1:8001/api/health"
```

期望输出：`{"status":"ok","uptime_seconds":...}`

如果失败，查看日志：
```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "journalctl -u ecom-backend -n 20 --no-pager"
```

常见问题：
| 错误 | 修复 |
|------|------|
| `ModuleNotFoundError` | 重新执行 5b 装依赖 |
| `can't open file 'main.py'` | 检查 ECS 目录是否完整 |

---

## 6. 验证

```bash
# 公网后端
curl -s https://jvlangai.com/api/health

# 公网前端
curl -s -o /dev/null -w '%{http_code}' https://jvlangai.com/jvlang.html

# Agent 版本（确认自更新链路）
curl -s https://jvlangai.com/api/jvlang/agent/version

# OSS 下载
curl -s -o /dev/null -w '%{http_code} %{size_download}' https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/jvlang-agent.exe
```

全部返回 200 = 成功。

---

## 7. 清理

```bash
rm -f /tmp/ecom-deploy.tar.gz /tmp/ecom-deploy-test.tar.gz
```

---

## 注意事项

- 部署过程中后端有 2-3 秒中断
- `*db` / `.env` / `.venv` 均不会上传，ECS 数据安全
- EXE 默认 VERSION bump 规则：小改动 `1.0.5→1.0.6`，大改动 `1.0→1.1`，破坏性 `1.x→2.0`
- `upload_agent.py` 已优化（CRC 关闭 + 连接池 8 + 3 线程分片），47MB 秒级完成
