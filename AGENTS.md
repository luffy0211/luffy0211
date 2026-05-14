# Jvlang 商品分发 — Agent Guidelines

> 面向国内童装垂直品类的商品采集与多平台分发系统。

## 架构

```
backend/
├── main.py                    # FastAPI 入口，只挂 jvlang_router
├── jvlang/
│   ├── router.py              # 主路由 /api/jvlang
│   ├── database.py            # aiosqlite 异步引擎
│   ├── models.py              # User, Product, Task, TaskItem, Platform
│   ├── agent_registry.py      # WebSocket RPC Agent 注册中心
│   ├── agent_main.py          # 本地 Agent（PyInstaller 打包为 exe）
│   ├── routers/               # auth, dashboard, products, platforms, tasks, agent, devices, users
│   ├── services/              # crawler_service, uploader_service, task_executor, scheduler
│   ├── crawler/               # tmall, taobao, e3e3 爬虫
│   ├── uploader/              # weixin, shipinhao, xiaohongshu, doudian, qianniu 上传器
│   ├── login/                 # 各平台 Playwright 登录态（taobao, weixin, xiaohongshu, etc.）
│   └── utils/                 # browser, excel, image, logger
frontend/
└── src/
    ├── app/jvlang/             # 页面（dashboard, products, platforms, login, users）
    ├── components/jvlang/      # Jvlang UI 组件
    └── lib/jvlang-api.ts       # Jvlang API 客户端
```

## 认证

- HMAC-SHA256 token，无 PyJWT 依赖
- `/api/jvlang/login` → Bearer token → `Authorization` header
- 前端 token 存在 localStorage，`jvlang-api.ts` 自动附加

## API 速查

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/jvlang/login` | 登录 |
| POST | `/api/jvlang/register` | 注册 |
| GET | `/api/jvlang/me` | 当前用户 |
| GET | `/api/jvlang/products` | 商品列表 |
| GET | `/api/jvlang/platforms` | 平台列表 |
| POST | `/api/jvlang/tasks` | 创建任务 |
| GET | `/api/jvlang/dashboard/stats` | 仪表盘 |
| POST | `/api/jvlang/selection/tasks` | AI 选品 |
| POST | `/api/jvlang/ai/optimize-title` | AI 标题优化 |
| GET | `/api/jvlang/monitor/*` | 风控监控 |
| GET | `/api/jvlang/kpi/*` | KPI 数据 |

完整 API 见 `CLAUDE.md`。

## 开发命令

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000

cd frontend
npm run dev
npm run build    # 静态导出到 out/
```

## Agent 打包

```bash
cd backend/jvlang
build_agent.bat    # PyInstaller → jvlang-agent.exe
```

## 代码规则

- 新逻辑放 `backend/jvlang/services/`，新路由放 `backend/jvlang/routers/`
- Python 用 async/await，不阻塞 event loop
- 跨线程 WS 调用必须走 `agent_registry.call()`，不能直接 `conn.call()`
- 前端 API 调用集中在 `frontend/src/lib/jvlang-api.ts`
- 不硬编码密钥、不在日志泄露 token
