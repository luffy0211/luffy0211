# ── 文件所有权：AI 必须在操作文件前遵守 ──

## Step 1 — 确认身份
每次会话开始时，用 `git config user.name` 确认你是谁。你的行为由你的身份决定。

## Step 2 — 按身份遵守规则

### 如果你是 2EU55：
**你的专属域（自由编辑，不需协调）：**
- `frontend/src/` 全部前端页面、组件、lib
- `frontend/*.json` `frontend/*.mjs` `frontend/*.ts` 前端配置
- `backend/main.py` FastAPI 入口
- `backend/jvlang/router.py` 路由注册
- `backend/jvlang/routers/` 全部 API 端点
- `backend/jvlang/agent_registry.py` 服务端 Agent WebSocket 管理
- `backend/jvlang/models.py` 数据库模型
- `backend/jvlang/database.py` 数据库引擎与迁移
- `backend/jvlang/limiter.py` 限流器
- `backend/jvlang/ai/` AI 模块
- `backend/jvlang/services/` 业务逻辑（**除 crawler_service.py 外**）
- `backend/jvlang/utils/image.py` `utils/excel.py` `utils/logger.py`
- `skills/` 全部 skills
- `scripts/` Codex/部署/验证辅助脚本
- `.github/` `docs/` `README.md` `JOURNAL.md`

**同事的域（不要修改，有问题让他改）：**
- `backend/jvlang/crawler/` Playwright 爬虫
- `backend/jvlang/uploader/` Playwright 上传器
- `backend/jvlang/login/` Playwright 登录流程
- `backend/jvlang/agent_main.py` 本地 Agent RPC 处理

**共享文件（改之前必须在群里说一声）：**
- `backend/jvlang/config.py`
- `backend/jvlang/services/crawler_service.py`
- `backend/jvlang/utils/browser.py`

### 如果你是 jvlang0211：
**你的专属域（自由编辑，不需协调）：**
- `backend/jvlang/crawler/` 全部爬虫
- `backend/jvlang/uploader/` 全部上传器
- `backend/jvlang/login/` 全部登录流程
- `backend/jvlang/agent_main.py` Agent 主程序

**同事的域（不要修改，有问题让他改）：**
- `frontend/src/` 全部前端
- `frontend/*.json` `frontend/*.mjs` `frontend/*.ts`
- `backend/main.py`
- `backend/jvlang/router.py`
- `backend/jvlang/routers/` 全部 API 端点
- `backend/jvlang/agent_registry.py`
- `backend/jvlang/models.py`
- `backend/jvlang/database.py`
- `backend/jvlang/limiter.py`
- `backend/jvlang/ai/`
- `backend/jvlang/services/`（**除 crawler_service.py 外，那个是共享的**）
- `backend/jvlang/utils/image.py` `utils/excel.py` `utils/logger.py`
- `skills/` `.github/`

**共享文件（改之前必须在群里说一声）：**
- `backend/jvlang/config.py`
- `backend/jvlang/services/crawler_service.py`
- `backend/jvlang/utils/browser.py`

## Step 3 — 每次写文件前检查
- 如果文件在你的专属域 → 直接改
- 如果是共享文件 → 确认你已经通知了对方，然后改
- 如果是同事的域 → **STOP。不要改。让同事处理。** 如果实在需要（紧急 bug），先在群里说明原因再改

## Step 4 — 任务完成后的下一步建议
- 完成本次任务并验证通过后，AI 必须主动规划一个“下一步最优解”，但默认只询问，不擅自执行。
- 下一步只给一个最优动作，说明：目标、原因、范围、风险、验证方式。
- 如果用户回复“继续”“按最优解来”“全部做”，才开始执行下一步。
- 如果当前任务还没通过验证、CI 失败、ECS 不健康、线上冒烟失败，先继续修当前任务，不要把未完成事项当成下一步建议。

## 保护文件（永不提交，也尽量不要手动改）
`.env` `frontend/.env.local` `*.db` `backend/jvlang/state/*.json` `backend/.secret_key` `.secret_key` `.jvlang_token.json`

## 高危区域（修改前必须确认生产环境配置）
- `backend/jvlang/routers/auth.py` — 注册/登录/邮件发送，改邮件通道必须同步更新 ECS 环境变量

## 合并冲突规则（极其重要 — 已有事故）

**铁律：永远不要用 `git checkout --theirs` 或 `--ours` 整文件覆盖。**

遇到冲突：
1. 打开冲突文件，逐块看 `<<<<<<<` / `=======` / `>>>>>>>` 标记
2. 两边改动都读懂，能共存就都保留
3. **任何一条改动不确定要不要删 → 保留。宁可多留，不要误删**
4. 不确定含义的改动 → 用 `git log --oneline -5` 看提交历史 → 还是不确定就 `git show <commit>` 看完整 diff
5. 实在判断不了 → 停止，群里问对方，附上冲突内容

**事后自查（merge commit push 前）**：
```bash
# 确认你的 merge 没有意外丢弃对方的改动
git diff 对方最后一个commit..HEAD -- backend/jvlang/agent_main.py
# 只应出现你新增的代码差异，不应出现大段删除（除非是你明确要删的）
```

**2026-05-09 事故记录**：64cd541 这个 merge 选了"远程版本"，把 luffy0211 自己的退款完善 (e01ad50) 和 2EU55 的登录态同步 (c9991c9) 全部覆盖丢失。原因是 AI 未逐块对比，直接选了一边。

# ── END 文件所有权 ──


# CLAUDE.md — Jvlang 商品分发系统

## 项目定位

面向国内童装垂直品类的商品采集与多平台分发系统。通过 Playwright 浏览器自动化，从 TMall、淘宝、3e3e 等平台采集商品，再分发到微信小店、视频号、小红书、抖店等目标平台。

## 架构

### 后端
- FastAPI 独立应用，入口 `backend/main.py`
- 核心模块 `backend/jvlang/`：
  - `router.py`：主路由，挂载在 `/api/jvlang`
  - `routers/`：API 端点（dashboard, products, platforms, tasks, agent, devices）
  - `crawler/`：网页爬虫（tmall, taobao, 3e3e）
  - `uploader/`：平台上传器（weixin, shipinhao, xiaohongshu, doudian, qianniu）
  - `login/`：平台登录态管理（Playwright auth state）
  - `services/`：爬虫调度、上传编排、任务执行、定时任务
  - `utils/`：浏览器管理、Excel 导入导出、图片工具、日志
  - `models.py`：SQLAlchemy 数据模型（Product, Task, TaskItem, Platform 等）
  - `database.py`：异步 SQLite（aiosqlite）
- 数据库：当前实际路径是 `backend/data.db`；`backend/jvlang/data.db` 是旧路径/遗留空文件，不作为运行数据库判断依据

### 前端
- Next.js 16 + React 19 + TypeScript，静态导出到 `frontend/out/`
- Jvlang 页面在 `frontend/src/app/jvlang/`：
  - `page.tsx`：任务管理首页
  - `dashboard/`：仪表盘
  - `products/`：商品管理
  - `platforms/`：平台管理
  - `login/`：登录页
  - `users/`：用户管理（admin）
- Jvlang 组件在 `frontend/src/components/jvlang/`
- Jvlang API 客户端：`frontend/src/lib/api/`（共享鉴权与请求逻辑在 `frontend/src/lib/api/client.ts`）

## API 速查

所有接口都在 `/api/jvlang/*` 下：

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/register` | 注册 |
| POST | `/auth/login` | 登录 |
| POST | `/auth/refresh` | 刷新 token |
| GET | `/auth/me` | 当前用户 |
| GET | `/dashboard/stats` | 仪表盘统计 |
| GET | `/dashboard/activities` | 近期活动 |
| GET | `/products` | 商品列表 |
| DELETE | `/products/batch` | 批量删除 |
| GET | `/platforms` | 平台列表 |
| POST | `/platforms/{id}/login` | 触发平台登录 |
| GET | `/tasks` | 任务列表 |
| POST | `/tasks` | 创建任务 |
| GET | `/devices` | 设备列表 |
| POST | `/selection/tasks` | 创建选品任务 |
| GET | `/selection/tasks` | 选品任务列表 |
| POST | `/ai/optimize-title` | AI 标题优化 |
| POST | `/ai/apply-title` | 应用优化标题 |
| GET | `/kpi/*` | KPI 数据 |
| GET | `/monitor/*` | 风控监控 |
| GET | `/notes` | 笔记管理 |
| GET | `/notify/*` | 通知 |
| GET | `/pricing` | 定价规则 |
| GET | `/shop-accounts` | 多账号管理 |
| GET | `/users` | 用户管理（admin） |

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

- 新逻辑放 `backend/jvlang/services/`
- 新 API 放 `backend/jvlang/routers/`
- Python 用 async/await，I/O 不阻塞
- 前端 API 调用集中在 `frontend/src/lib/api/`
- 不硬编码密钥、不在日志泄露 token
