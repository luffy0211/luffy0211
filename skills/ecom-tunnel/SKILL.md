---
name: ecom-tunnel
description: |
  管理 cpolar 公网隧道，获取隧道地址并更新环境变量。
  触发词: "隧道" / "tunnel" / "cpolar" / "公网" / "外网访问"
metadata:
  openclaw:
    emoji: "🌐"
---

# cpolar 隧道管理

## 概述
启动 cpolar 隧道、获取公网 URL 并自动更新 `.env` 中的 `PUBLIC_BASE_URL`。

## 前置条件
- cpolar 已安装并登录 (`cpolar authtoken <token>`)
- 后端已在 `:8000` 运行

## 执行
```bash
node scripts/tunnel.js [start|status|url]
```

### 子命令
- `start` - 启动 cpolar 隧道并获取公网 URL
- `status` - 查看当前隧道状态
- `url` - 仅获取当前公网 URL

## 注意事项
- cpolar 免费版隧道 URL 每次重启会变
- 免费版有上传大小限制 (~1MB)，前端已做图片压缩
- 需要更新前端 `.env.local` 的 `NEXT_PUBLIC_API_URL` 并重新构建
