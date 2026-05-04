---
name: ecom-deploy
description: |
  构建前端并部署 Jvlang 到公网 jvlangai.com (ECS 47.118.16.115)。
  触发词: "部署" / "deploy" / "构建" / "build" / "重启" / "上线" / "ecs" / "传上去"
---

# 部署到公网

## 0. 部署前检查

```bash
# 检查工作区是否有未提交的改动（有则提醒先提交）
git status --short

# 检查 SSH 密钥是否存在
ls -la C:/Users/Administrator/.ssh/ZS.pem || ls -la ~/.ssh/ZS.pem

# 检查 ECS 是否可达
ssh -i C:/Users/Administrator/.ssh/ZS.pem -o ConnectTimeout=5 root@47.118.16.115 "echo ECS_OK"
```

SSH 密钥路径优先级：`C:/Users/Administrator/.ssh/ZS.pem` → `~/.ssh/ZS.pem`

如果有未提交改动，提醒用户先 `/git-sync` 同步到 GitHub 再部署。

## 1. 本地构建前端

```bash
cd frontend && npm run build
```

构建成功标志：输出 `✓ Generating static pages` 且无 error。

**常见构建失败及修复：**

| 错误 | 修复 |
|------|------|
| `toast.warning is not a function` | 改为 `toast.error`（Sonner 无 warning 方法） |
| `Property 'X' does not exist` | 检查 import 是否遗漏，类型定义是否匹配 |
| `Module not found` | `cd frontend && npm install` |

构建失败则停止部署，修复后重新构建。

## 2. 打包（从项目根目录执行）

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
tar --exclude='.git' \
    --exclude='__pycache__' --exclude='*.pyc' \
    --exclude='node_modules' --exclude='.next' \
    --exclude='frontend/node_modules' --exclude='frontend/.next' \
    --exclude='outputs' --exclude='uploads' \
    --exclude='*.db' --exclude='*.db-journal' --exclude='*.db-wal' \
    --exclude='.env' --exclude='.playwright-mcp' \
    --exclude='*.tar.gz' --exclude='*.zip' \
    -czf /tmp/ecom-deploy.tar.gz .
```

> 必须在项目根目录执行。如果当前在 `backend/`，先 `cd ..`。

## 3. 上传到 ECS

```bash
scp -i C:/Users/Administrator/.ssh/ZS.pem /tmp/ecom-deploy.tar.gz root@47.118.16.115:/tmp/
```

无输出 = 成功。

## 4. ECS 上部署

> SSH 多行命令容易因引号嵌套导致 exit code 7。建议分步执行：

### 4a. 解压 + 改权限

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "cd /opt/ecom-image-optimizer && tar -xzf /tmp/ecom-deploy.tar.gz --overwrite && chown -R ecom:ecom /opt/ecom-image-optimizer/"
```

### 4b. 安装新依赖

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "cd /opt/ecom-image-optimizer/backend && .venv/bin/pip install -r requirements.prod.txt 2>&1"
```

### 4c. 数据库迁移

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 'cd /opt/ecom-image-optimizer/backend && .venv/bin/python -c "
import asyncio
from jvlang.database import engine, Base
async def m():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
asyncio.run(m())
"'
```

### 4d. 重启 + 健康检查

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "systemctl restart ecom-backend && sleep 2 && curl -s http://127.0.0.1:8001/api/health"
```

期望输出：`{"status":"ok","uptime_seconds":...}`

如果返回空或 502，检查日志：

```bash
ssh -i C:/Users/Administrator/.ssh/ZS.pem root@47.118.16.115 "systemctl status ecom-backend --no-pager -l"
```

常见启动失败：
| 错误 | 修复 |
|------|------|
| `ModuleNotFoundError: No module named 'slowapi'` | 重新执行 4b 装依赖 |
| `ModuleNotFoundError: No module named 'resend'` | 同上 |
| `can't open file 'main.py'` | 检查 ECS 上 `/opt/ecom-image-optimizer/backend/` 是否存在 |

## 5. 公网验证

```bash
curl -s https://jvlangai.com/api/health
```

应返回 `{"status":"ok","service":"jvlang-distribution","uptime_seconds":...}`

如果 502/连接超时，等 5 秒重试（Nginx 可能缓存了旧 upstream）：

```bash
sleep 5 && curl -s https://jvlangai.com/api/health
```

## 6. 清理

```bash
rm /tmp/ecom-deploy.tar.gz
```

## 注意事项

- 部署过程中后端有 2-3 秒中断（systemctl restart）
- `jvlang/data.db` 不会被打包（已排除），服务器数据库不会被覆盖
- `.env` 不会被打包，服务器上的环境变量不会丢失
- 新旧用户密码兼容：brypt 新格式和旧 PBKDF2 格式同时支持
- 如果前次部署导致 502，`systemctl restart ecom-backend` 通常能恢复
