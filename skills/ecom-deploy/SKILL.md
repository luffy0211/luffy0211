---
name: ecom-deploy
description: |
  完整发布流水线：拉代码 → 构建前端 → 构建 exe → 上传 OSS → 部署 ECS。
  用户说"发布"/"上线"/"更新"/"部署"时走完整流水线。
  用户说"只部署前端"/"只部署 ECS"时跳过 exe 步骤。
  用户说"构建 exe"/"打包 agent"/"上传 exe"时只做 exe 构建+上传。
---

# 完整发布流水线

## Codex 优先路径

常规 ECS 发布优先运行固定脚本，避免手写长命令：

```powershell
.\scripts\deploy-ecs.ps1
```

线上已有用户或 Agent 正在使用时，优先走蓝绿发布：

```powershell
.\scripts\deploy-ecs-bluegreen.ps1
```

蓝绿发布会检查切流后新端口的 Agent 数；如果切流前有在线 Agent，脚本会停止旧端口来强制 Agent WebSocket 断开并重连到新端口。如果 Agent 没有恢复，会自动启动旧端口、把 Nginx 切回旧端口、停止新端口并失败退出。

第一次使用蓝绿发布前只安装双服务单元，不切流量：

```powershell
.\scripts\deploy-ecs-bluegreen.ps1 -SetupOnly
```

蓝绿回滚：

```powershell
.\scripts\deploy-ecs-bluegreen.ps1 -Rollback
```

确认新版本稳定后需要自动停止旧端口时显式传：

```powershell
.\scripts\deploy-ecs-bluegreen.ps1 -StopOldAfterSwitch
```

常用变体：

```powershell
# 只同步代码/静态文件，不安装依赖、不跑 DB metadata、不重启后端
.\scripts\deploy-ecs.ps1 -SkipBuild -SkipBackendDeps -SkipDbMigration -NoRestart

# 发布后做登录态只读冒烟；密码可通过 ECOM_SMOKE_PASSWORD 环境变量传入
.\scripts\smoke-prod.ps1 -Username 2EU5
```

脚本默认要求当前 `HEAD == origin/main` 且工作树干净；需要先走 PR + CI 合并后再部署。

## 部署前 GitHub 协作同步

每次发布/部署/更新 exe 或热更新模块前，必须先检查 GitHub 上同事是否有更新。目标是一次部署成功，并避免两边同时更新 exe/模块互相覆盖。

固定前置步骤：

```powershell
git config user.name
git status --short --branch
git fetch origin --prune
git log --oneline --decorate --graph --left-right --cherry-pick HEAD...origin/main
git branch -r --sort=-committerdate
```

执行规则：

- 如果 `origin/main` 有新提交，先合并或 rebase 到本地，解决冲突并完成验证后再部署。
- 如果看到同事新推的 `origin/fix/*`、`origin/release/*`、`origin/sync/*` 等分支，先用 `git diff --name-status main..origin/<branch>` 和 `git log --oneline main..origin/<branch>` 判断是否与本次发布相关；相关则先 review/合并/验证，再一起构建发布。
- 如果本地有未提交 WIP，不能直接 `git pull` 覆盖；先说明状态，必要时 stash 或提交到临时分支，再拉取远端。
- 构建 exe、热更新模块和 ECS 部署都必须基于“本地 + GitHub 同事更新已对齐”的代码，不允许只按本地旧代码打包发布。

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

# 拉取前必须先 fetch 并检查同事更新
git fetch origin --prune
git log --oneline --decorate --graph --left-right --cherry-pick HEAD...origin/main
git branch -r --sort=-committerdate

# 确认没有待合入的同事更新后再拉取 main
git pull --ff-only origin main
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

项目根目录只有一个 `VERSION` 文件，服务端 API 和 exe 打包都读它。

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
cat VERSION  # 看当前
echo "1.1.16" > VERSION  # 递增
```

> 规则：小改动 `1.1.15→1.1.16`，大改动 `1.1→1.2`，破坏性 `1.x→2.0`

### 3c. 构建 EXE（走 .spec）

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer/backend/jvlang
rm -rf build dist/jvlang-agent.exe dist/jvlang-agent/ 2>/dev/null
pyinstaller --noconfirm --clean jvlang-agent.spec 2>&1 | tail -10
ls -lh dist/jvlang-agent.exe
```

产物 `dist/jvlang-agent.exe` 约 85M onefile。打包配置全部在 `jvlang-agent.spec`（含 `collect_submodules('playwright')` / `VERSION` 数据文件 / hidden imports 清单），**禁止再用裸 `--onefile ... --hidden-import ...` 命令行**——会绕过 spec 的 Playwright submodule 收集导致冻结态运行缺模块。

### 3c-2. 冒烟测试（构建后必须）

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer/backend/jvlang
./dist/jvlang-agent.exe --check
```

期望输出：
```
jvlang-agent v1.1.16
check: imports... OK
check: PASS
```

非 0 退出码或 `FAIL` → 停止，不要上传。

### 3d. 上传到 OSS

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
python upload_agent.py
```

ECS 上走内网 endpoint (~1s)；本地走公网 endpoint (~3-5s)。不再 SCP 中转。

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

### 5d. 重启 + 健康检查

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

先运行本地/远程健康检查脚本：

```powershell
.\scripts\verify-deploy.ps1 -BaseUrl http://localhost:8000
.\scripts\verify-deploy.ps1 -RemoteHost root@47.118.16.115 -RemoteKey C:/Users/Administrator/.ssh/ZS.pem -RemotePort 8001
```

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
- VERSION bump 规则：小改动 `1.1.15→1.1.16`，大改动 `1.1→1.2`，破坏性 `1.x→2.0`
- `upload_agent.py` 已优化（CRC 关闭），本地自动 SCP 到 ECS 走内网上传 OSS
- 冒烟测试（`--check`）必须在每次构建后执行，确认 exe 能正常启动再上传
