---
name: ecom-deploy
description: |
  一键构建和部署 ecom-image-optimizer 项目。
  触发词: "部署" / "deploy" / "构建" / "build" / "重启" / "restart"
metadata:
  openclaw:
    emoji: "🚀"
---

# 一键部署

## 概述
构建前端静态文件并重启后端服务。

## 执行步骤
1. 构建前端: `cd frontend && npm run build` → 输出到 `frontend/out/`
2. 停止旧后端进程 (如果存在)
3. 启动后端: `cd backend && uvicorn main:app --host 0.0.0.0 --port 8000`
4. 验证: `curl http://localhost:8000/api/health`

## 可选参数
- `--skip-frontend`: 跳过前端构建，只重启后端
- `--proxy`: 使用代理模式 (后端:8001 + proxy:8000)
- `--port <port>`: 指定后端端口 (默认 8000)

## 注意
- 前端构建需要 Node.js 20+
- 后端需要 Python 3.11+ 和 GPU 环境
- 公网访问使用现有 ECS/Nginx 正式域名，不再依赖隧道服务
