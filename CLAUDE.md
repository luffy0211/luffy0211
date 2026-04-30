# CLAUDE.md — ecom-image-optimizer (Luffy 商品分发)

> 本仓库已聚焦为 Luffy 商品分发系统。图片/视频优化代码已迁至 `~/Desktop/ecom-image-tools/`。

## 项目定位

面向国内童装垂直品类的商品采集与多平台分发系统。通过 Playwright 浏览器自动化，从 TMall、淘宝、3e3e 等平台采集商品，再分发到微信小店、视频号、小红书、抖店等目标平台。

## 架构

### 后端
- FastAPI 独立应用，入口 `backend/main.py`
- 核心模块 `backend/luffy/`：
  - `router.py`：主路由，挂载在 `/api/luffy`
  - `routers/`：API 端点（dashboard, products, platforms, tasks, agent, devices）
  - `crawler/`：网页爬虫（tmall, taobao, 3e3e）
  - `uploader/`：平台上传器（weixin, shipinhao, xiaohongshu, doudian, qianniu）
  - `login/`：平台登录态管理（Playwright auth state）
  - `services/`：爬虫调度、上传编排、任务执行、定时任务
  - `utils/`：浏览器管理、Excel 导入导出、图片工具、日志
  - `models.py`：SQLAlchemy 数据模型（Product, Task, TaskItem, Platform 等）
  - `database.py`：异步 SQLite（aiosqlite）
- 数据库：`backend/luffy/data.db`（独立于图片服务的 `backend/data/app.db`）

### 前端
- Next.js 16 + React 19 + TypeScript，静态导出到 `frontend/out/`
- Luffy 页面在 `frontend/src/app/luffy/`：
  - `page.tsx`：任务管理首页
  - `dashboard/`：仪表盘
  - `products/`：商品管理
  - `platforms/`：平台管理
  - `login/`：登录页
  - `users/`：用户管理（admin）
- Luffy 组件在 `frontend/src/components/luffy/`
- Luffy API 客户端：`frontend/src/lib/luffy-api.ts`（独立 auth token，不共享图片服务的鉴权）

## API 速查

所有接口都在 `/api/luffy/*` 下：

- `GET /api/luffy/health`
- `POST /api/luffy/register`、`POST /api/luffy/login`、`POST /api/luffy/refresh`
- `GET /api/luffy/me`
- `GET /api/luffy/products`、`DELETE /api/luffy/products/batch`
- `GET /api/luffy/platforms`、`POST /api/luffy/platforms`、`POST /api/luffy/platforms/{id}/login`
- `GET /api/luffy/tasks`、`POST /api/luffy/tasks`
- `GET /api/luffy/dashboard/stats`、`GET /api/luffy/dashboard/activities`
- `GET /api/luffy/devices`、`POST /api/luffy/devices`
- `GET /api/luffy/users`、`PATCH /api/luffy/users/{id}`（admin）

## 开发命令

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000

cd frontend
npm run dev   # 开发模式
npm run build # 生产构建
```

## 环境变量

```bash
CORS_ORIGINS=*
# 可选：飞书通知
FEISHU_WEBHOOK_URL=xxx
# 可选：公网地址
PUBLIC_BASE_URL=https://your-domain.com
```

## 代码规则

- 新逻辑放 `backend/luffy/services/`
- 新 API 放 `backend/luffy/routers/`
- Python 用 async/await，I/O 不阻塞
- 前端 API 调用集中在 `frontend/src/lib/luffy-api.ts`
- 不硬编码密钥、不在日志泄露 token
