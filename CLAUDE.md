# ── 文件所有权：AI 必须在操作文件前遵守 ──

## Step 1 — 确认身份
每次会话开始时，用 `git config user.name` 确认你是谁。你的行为由你的身份决定。

## Step 2 — 按身份遵守规则

### 如果你是 2EU55：
**你的专属域（自由编辑，不需协调）：**
- `frontend/src/` 全部前端页面、组件、lib
- `frontend/*.json` `frontend/*.mjs` `frontend/*.ts` 前端配置
- `backend/main.py` FastAPI 入口
- `backend/luffy/router.py` 路由注册
- `backend/luffy/routers/` 全部 API 端点
- `backend/luffy/agent_registry.py` 服务端 Agent WebSocket 管理
- `backend/luffy/models.py` 数据库模型
- `backend/luffy/database.py` 数据库引擎与迁移
- `backend/luffy/limiter.py` 限流器
- `backend/luffy/ai/` AI 模块
- `backend/luffy/services/` 业务逻辑（**除 crawler_service.py 外**）
- `backend/luffy/utils/image.py` `utils/excel.py` `utils/logger.py`
- `skills/` 全部 skills
- `.github/` `docs/` `README.md` `JOURNAL.md`

**同事的域（不要修改，有问题让他改）：**
- `backend/luffy/crawler/` Playwright 爬虫
- `backend/luffy/uploader/` Playwright 上传器
- `backend/luffy/login/` Playwright 登录流程
- `backend/luffy/agent_main.py` 本地 Agent RPC 处理

**共享文件（改之前必须在群里说一声）：**
- `backend/luffy/config.py`
- `backend/luffy/services/crawler_service.py`
- `backend/luffy/utils/browser.py`

### 如果你是 luffy0211：
**你的专属域（自由编辑，不需协调）：**
- `backend/luffy/crawler/` 全部爬虫
- `backend/luffy/uploader/` 全部上传器
- `backend/luffy/login/` 全部登录流程
- `backend/luffy/agent_main.py` Agent 主程序

**同事的域（不要修改，有问题让他改）：**
- `frontend/src/` 全部前端
- `frontend/*.json` `frontend/*.mjs` `frontend/*.ts`
- `backend/main.py`
- `backend/luffy/router.py`
- `backend/luffy/routers/` 全部 API 端点
- `backend/luffy/agent_registry.py`
- `backend/luffy/models.py`
- `backend/luffy/database.py`
- `backend/luffy/limiter.py`
- `backend/luffy/ai/`
- `backend/luffy/services/`（**除 crawler_service.py 外，那个是共享的**）
- `backend/luffy/utils/image.py` `utils/excel.py` `utils/logger.py`
- `skills/` `.github/`

**共享文件（改之前必须在群里说一声）：**
- `backend/luffy/config.py`
- `backend/luffy/services/crawler_service.py`
- `backend/luffy/utils/browser.py`

## Step 3 — 每次写文件前检查
- 如果文件在你的专属域 → 直接改
- 如果是共享文件 → 确认你已经通知了对方，然后改
- 如果是同事的域 → **STOP。不要改。让同事处理。** 如果实在需要（紧急 bug），先在群里说明原因再改

## 保护文件（永不提交，也尽量不要手动改）
`.env` `frontend/.env.local` `*.db` `backend/luffy/state/*.json` `backend/.secret_key` `.secret_key` `.luffy_token.json`

## 高危区域（修改前必须确认生产环境配置）
- `backend/luffy/routers/auth.py` — 注册/登录/邮件发送，改邮件通道必须同步更新 ECS 环境变量

## 合并冲突规则
遇到冲突：不要盲选一边。两个改动都看一遍，能共存就都保留。不确定就问对方。

# ── END 文件所有权 ──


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
