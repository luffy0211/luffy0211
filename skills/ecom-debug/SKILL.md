---
name: ecom-debug
description: |
  诊断 Jvlang 商品分发系统常见问题：Agent 断连、登录态失效、爬虫异常、数据库错误。
  触发词: "诊断" / "debug" / "排查" / "报错" / "agent连不上" / "登录不了"
---

# 问题诊断

先跑项目状态脚本建立上下文：

```powershell
.\scripts\status.ps1
```

## Agent 连接问题

```bash
# 检查 Agent 在线状态
curl -s http://localhost:8000/api/jvlang/agent/status

# 查看 Agent 日志（Agent 所在机器）
type backend\jvlang\agent.log
```

## 登录态问题

```bash
# 检查 Playwright state 文件
ls -la backend/jvlang/state/

# 重新登录（以小红书为例）
cd backend/jvlang && python login/xiaohongshu_login.py
```

## 数据库问题

```bash
# 检查数据库文件
ls -la backend/jvlang/data.db

# 检查表是否存在
cd backend
python -c "
import asyncio
from jvlang.database import engine
from sqlalchemy import text
async def main():
    async with engine.connect() as conn:
        result = await conn.execute(text(\"SELECT name FROM sqlite_master WHERE type='table'\"))
        print([r[0] for r in result.fetchall()])
asyncio.run(main())
"
```

## 后端服务问题

```bash
# 本地
curl -s http://localhost:8000/api/health
tasklist | grep uvicorn

# 服务器
ssh -i ~/.ssh/ZS.pem root@47.118.16.115 "systemctl status ecom-backend"
```

## 常见问题速查

| 问题 | 检查 |
|------|------|
| 网站打不开 | `ssh root@47.118.16.115 "systemctl is-active ecom-backend"` |
| 502 错误 | `ssh root@47.118.16.115 "systemctl restart ecom-backend"` |
| 前端显示不对 | 重新 `npm run build` 然后部署 |
| 登录不了 | 检查 `jvlang_users` 表是否存在 |
| Agent 连不上 | Agent 的 `JVLANG_SERVER_URL=https://jvlangai.com` |
