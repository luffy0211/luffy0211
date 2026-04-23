# CLAUDE.md — 电商 SKU 图片 & 视频 AI 工具

## 项目概述

AI 驱动的电商服装内容生产平台。上传服装 SKU 图，自动生成模特上身图、场景主图、白底图、文字模板，并支持 AI 跳舞视频生成。

- **仓库**: `2EU55/ecom-image-optimizer`
- **运行环境**: Windows + NVIDIA RTX 5090D GPU
- **部署方式**: 本地运行 + cpolar 公网隧道

## 技术栈

| 层 | 技术 | 版本 |
|---|------|------|
| 后端框架 | FastAPI + uvicorn | 0.115 |
| 图片处理 | Pillow + BiRefNet (PyTorch) | Pillow 11, PyTorch 2.11+cu130 |
| AI 图片生成 | Gemini API (Nano Banana Pro) | — |
| AI 视频生成 | Seedance 2.0 (MuAPI) | — |
| 前端框架 | Next.js (静态导出) + React | Next.js 16.2, React 19 |
| UI 组件 | shadcn/ui + Tailwind CSS | shadcn 4, Tailwind 4 |
| 状态管理 | Zustand (persist) | 5.x |
| 通知 | 飞书 Webhook | — |

## 架构

```
用户浏览器 (Next.js 静态导出 → frontend/out/)
    │
    ├─ 本地: FastAPI :8000 直接服务前端 + API
    │
    └─ 公网: cpolar 隧道 → proxy_server.py :8000 → FastAPI :8001
                           (前端静态文件)       (后端 API)

FastAPI 后端
    ├── routers/           # 路由层 (upload, remove_bg, try_on, jimeng, compose, text_template, dance_video, metrics)
    ├── services/          # 业务层 (gemini, rembg, jimeng, seedance, image_compose, scene_splitter, notification)
    ├── models/            # Pydantic schema (dance_schemas)
    ├── utils/             # 工具 (logging_utils, image_utils)
    ├── uploads/           # 用户上传文件 (运行时, 7天自动清理)
    ├── outputs/           # 生成结果文件 (运行时, 7天自动清理)
    └── assets/            # 舞蹈模板 (dances/) + 配乐 (music/)
```

## 开发命令

```bash
# 后端启动 (本地开发, 单服务)
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 后端启动 (cpolar 公网模式, 走 proxy)
cd backend
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
# 另一个终端:
python proxy_server.py   # :8000 前端静态 + API 反代到 :8001

# 前端开发
cd frontend
npm run dev              # :3000 开发热更新

# 前端构建 (生产)
cd frontend
npm run build            # 输出到 frontend/out/, 由后端静态服务

# 一键启动 (PowerShell)
.\start_all.ps1          # 启动后端 :8001 + proxy :8000

# cpolar 公网隧道
cpolar http 8000
python get_tunnel.py     # 获取 cpolar 公网 URL
```

## 环境变量

`.env` 放在项目根目录，`backend/.env` 也会被加载（优先）。

```bash
# 必需 - Gemini API (图片生成: 虚拟试穿/场景合成/白底图/文字模板)
GEMINI_API_KEY=xxx
GEMINI_BASE_URL=https://your-api-endpoint.com
GEMINI_MODEL=your_model_name

# 可选 - Seedance 2.0 (跳舞视频)
MUAPI_API_KEY=xxx

# 可选 - 飞书机器人 (异常告警)
FEISHU_WEBHOOK_URL=xxx

# 可选 - CORS
CORS_ORIGINS=*            # 多个用逗号分隔

# 可选 - 公网地址 (cpolar)
PUBLIC_BASE_URL=https://xxx.cpolar.top
```

前端环境: `frontend/.env.local` 中设置 `NEXT_PUBLIC_API_URL` (开发时指向后端, 生产时不设即用 `window.location.origin`)。

## API 端点速查

| 路由 | 方法 | 用途 |
|------|------|------|
| `/api/upload` | POST | 上传图片 (query: category=skus/models/backgrounds) |
| `/api/remove-bg` | POST | BiRefNet 去背景 |
| `/api/try-on` | POST | Gemini 虚拟试穿 |
| `/api/jimeng/compose` | POST | Gemini 场景合成 |
| `/api/jimeng/white` | POST | Gemini 白底图 |
| `/api/jimeng/sku-white` | POST | SKU 白底图 |
| `/api/jimeng/hero-main` | POST | 主图生成 |
| `/api/text-template/generate` | POST | AI 文字模板生成 |
| `/api/text-template/list` | GET | 52 种预设模板列表 |
| `/api/text-template/apply` | POST | 应用模板到主图 |
| `/api/dance/generate` | POST | 提交跳舞视频任务 |
| `/api/dance/status/{task_id}` | GET | 查询视频任务状态 |
| `/api/dance/templates` | GET | 舞蹈模板列表 |
| `/api/dance/music` | GET | 配乐列表 |
| `/api/health` | GET | 健康检查 + GPU/API 状态 |
| `/api/metrics` | GET | 性能指标 |

## 编码规范

### Python 后端
- **异步**: I/O 操作全部用 `async/await`
- **路由模式**: `routers/xxx.py` 定义路由 → `services/xxx_service.py` 实现逻辑
- **注册路由**: 在 `main.py` 的 `app.include_router()` 区域添加, **必须在 catch-all 前端路由之前**
- **文件路径**: 用 `os.path.join()`, 安全校验用 `_resolve_path()`
- **API 响应**: 单文件返回 `{"id": str, "url": str}`, 批量操作含 `batch_id`
- **日志**: 启动阶段用 `print("[startup] ...")`, 运行时用 `logger.info/warning/error`
- **错误处理**: 全局异常处理器自动捕获 + 飞书通知
- **导入顺序**: stdlib → third-party → local, 之间空行分隔

### TypeScript 前端
- **⚠️ Next.js 16 有破坏性变更**: 修改前务必查阅 `node_modules/next/dist/docs/`
- **静态导出**: `next.config.ts` 设置 `output: "export"`, 不支持 SSR/API Routes
- **组件**: 函数式组件 + TypeScript, 无 class 组件
- **状态管理**: 图片优化用 `lib/store.ts`, 跳舞视频用 `lib/dance-store.ts` (均 Zustand + persist)
- **API 调用**: 统一在 `lib/api.ts`, 自动用 `window.location.origin` 作为 base URL
- **图片压缩**: `api.ts` 内置 `compressImage()`, 上传前自动压缩到 2MB 以内
- **类型**: 核心类型在 `types/index.ts`, API 响应类型在 `types/api.ts`
- **样式**: Tailwind CSS 4 utility classes, UI 组件用 shadcn/ui

### 通用
- 不加多余注释, 只在复杂逻辑处注释
- API Key 绝不硬编码, 从 `.env` 加载
- 不修改 `frontend/src/components/ui/` 下的 shadcn 组件 (除非必要)

## 核心业务流程

### 图片处理流水线
```
SKU 上传 → 虚拟试穿 (Gemini) → 场景合成 (Gemini) → 白底图 (BiRefNet/Gemini)
                                                   → 文字模板 (Gemini, 可选)
                                                   → ZIP 打包下载
```

### 跳舞视频流程
```
换装图 + 舞蹈模板 + 配乐 → Seedance 2.0 API → 异步轮询 (每5秒) → 视频下载
```

## 部署注意事项

### 本地单服务模式
- 后端 `:8000` 同时服务 API + 前端静态文件 (`frontend/out/`)
- 前端需先 `npm run build`

### cpolar 公网模式
- `proxy_server.py` `:8000` 做前端静态 + API 反代到 `:8001`
- cpolar 映射 `:8000` 到公网
- CORS 需配置 cpolar 域名 (或设为 `*`)
- cpolar 对**上传文件大小有限制** (免费版 ~1MB), 前端已做图片压缩
- 大文件上传 (如场景图) 可能失败, 需注意 cpolar 限制

### 前端构建后路径
- `/_next/*` → 静态资源
- `/uploads/*` → 用户上传文件
- `/outputs/*` → 生成结果
- `/assets/dances/*` → 舞蹈模板
- `/assets/music/*` → 配乐

## 已知问题

- cpolar 免费版有上传大小限制, 场景图上传可能失败
- Gemini API 有频率限制和费用
- 大批量处理可能超时 (单 SKU 完整流程 2-3 分钟)
- 无用户认证 (单用户工具)
- GPU (CUDA) 是 BiRefNet 高效运行的前提, CPU 模式慢 3-6 倍
- `docker-compose.yml` 中 Kling 相关变量已弃用

## 性能参考 (RTX 5090D)

| 操作 | GPU | CPU |
|------|-----|-----|
| BiRefNet 去背景 | 5s | 15-30s |
| Gemini 虚拟试穿 | 30-60s | — |
| Gemini 场景合成 | 30-60s | — |
| Gemini 文字模板 | 60-90s | — |
| Seedance 跳舞视频 | 30-90s | — |

## 🤖 自动调用矩阵(强制规则)

> 下表是本项目的**强触发规则**,看到左列的场景/关键词,**必须先调右列的工具**,再动手改代码。这是保证质量和避免重复劳动的硬性约定,不是建议。

| 触发场景 | 必须先调用 | 原因 |
|---|---|---|
| 改前端涉及 Next.js 16 / React 19 / Tailwind 4 / shadcn / Zustand 任何 API | `context7.resolve-library-id` → `query-docs` | Next.js 16 破坏性变更多,训练数据过时 |
| 改后端涉及 FastAPI / SQLModel / openai-python 新特性 | `context7` 查文档 | 避免错用签名 |
| 用户说"前端 UI 有问题 / 按钮不响应 / 样式错位 / 跳转异常" | `playwright`: `browser_navigate` + `browser_snapshot` 先复现 | **不截图不许 fix** |
| "后端是否正常 / GPU 状态 / API 配置" | `node skills/ecom-status/scripts/status.js` | 已封装,别手写 curl |
| "部署 / 重启 / 上线 / 发版" | `bash skills/ecom-deploy/scripts/deploy.sh` | 标准流程 |
| "隧道 / cpolar / 公网地址" | `node skills/ecom-tunnel/scripts/tunnel.js` | |
| "上传失败 / CORS / GPU 报错 / API 打不通" | `node skills/ecom-debug/scripts/debug.js all` | 自动收集证据 |
| 多服务联调 / 架构变更 / 复杂 bug 根因分析(≥3 步推理) | `sequential-thinking.sequentialthinking` | 结构化推理 |
| "提 PR / 建 issue / 看仓库状态 / 搜代码" | `github` MCP 工具 | |
| 用户给 URL 查文档 / 看页面 | 库文档 `context7`;任意网页 `playwright` | |

**硬规则**:
- 修改 Next.js / React 前 **先 context7**,并在回复中给出 libraryId
- 前端 UI bug **先 playwright 截图**,再分析再改
- 部署 / 隧道 / 状态查询 **直接用 skill CLI**,不许手写 uvicorn + curl 组合拳
- skill CLI 不适用时才回退到手写命令

项目内已配置的自动提示 hooks(`.claude/settings.local.json`):
- **UserPromptSubmit**:用户输入匹配关键词(部署/隧道/CORS/Next.js/UI bug)时自动提示对应工具
- **PreToolUse Write/Edit**:改 `frontend/src/**.tsx` 前提示先查 context7
- **PostToolUse Bash**:检测到手写 `uvicorn / npm run build / cpolar` 时提示改用 skill
- **PostToolUse Write/Edit**:改前端核心文件后提示跑构建
- **SessionStart**:列出可用 skills / MCP 清单

---

## MCP 服务使用指南

本项目可利用以下 MCP 服务提升开发效率：

### Context7 (文档查询)
查询 FastAPI / Next.js 16 / Zustand / Tailwind CSS 4 等库的最新文档：
```
resolve-library-id → query-docs
```
**⚠️ 强烈建议**: 修改前端代码前，用 Context7 查询 Next.js 16 最新用法，避免使用已废弃 API。

### Playwright (浏览器自动化)
- 测试前端页面: `browser_navigate → browser_snapshot → browser_click`
- 验证上传功能、CORS 问题
- 截图对比 UI 变更

### GitHub MCP
- 提交代码: `push_files` / `create_pull_request`
- 搜索代码: `search_code`
- 仓库: `2EU55/ecom-image-optimizer`

### Sequential Thinking (结构化推理)
复杂问题诊断时使用，如：
- 多服务联调问题 (前端 → proxy → 后端 → AI API)
- 图片处理流水线异常排查
- 架构变更决策

## 项目 Skills

### ecom-status (📊 系统状态)
```bash
node skills/ecom-status/scripts/status.js
```
一键查看后端状态、GPU、API 配置、性能指标、磁盘使用。

### ecom-deploy (🚀 一键部署)
```bash
bash skills/ecom-deploy/scripts/deploy.sh [--skip-frontend] [--proxy] [--port=8000]
```
构建前端 + 重启后端 + 验证服务。`--proxy` 启用 proxy 模式。

### ecom-tunnel (🌐 隧道管理)
```bash
node skills/ecom-tunnel/scripts/tunnel.js [start|status|url]
```
启动 cpolar 隧道、获取公网 URL、自动更新 `.env`。

### ecom-debug (🔍 问题诊断)
```bash
node skills/ecom-debug/scripts/debug.js [all|upload|cors|gpu|api]
```
自动检测上传失败、CORS 错误、GPU 异常、API 连通性等常见问题。

### ecom-image (🎨 API 控制)
```bash
node skills/ecom-image/scripts/run-ecom-image.js <指令>
```
命令行控制后端 API: `图片状态` / `试穿 <url1> <url2>` / `跳舞 <url> <模板>` 等。

## 项目 Hooks

### SessionStart
- 检测 `frontend/out/` 是否存在（前端是否已构建）
- 检测后端 `:8000` 是否运行，显示 GPU/API 状态
- 显示当前活跃端口

### PostToolUse (Write/Edit)
- Python 文件保存后自动 `py_compile` 语法检查

### PostToolUse (Bash git commit/push)
- 自动扫描暂存区是否有 API Key 泄露

---

## 🧠 编码行为准则(Karpathy 精简版)

> 源自 [forrestchang/andrej-karpathy-skills](https://github.com/forrestchang/andrej-karpathy-skills),只保留本项目最需要的两条。

### Surgical Changes — 手术刀式改动

**只改必须改的,别顺手重构。**

- 不"顺便优化"相邻代码、注释、格式
- 不重构没坏的东西
- 沿用已有风格,即使你更喜欢另一种写法
- 发现无关的死代码,提一下,**不要直接删**
- 你的改动造成的 orphan import/变量/函数,由你清理;预先就存在的死代码留着

**硬检查**:每一行 diff 都能追溯到用户的明确请求。否则回滚那一行。

### Goal-Driven Execution — 目标驱动

**给出可验证的成功判据,然后自循环直到通过。**

把祈使句转成可验证目标:
- "加校验" → "先写一组非法输入的测试,再让它们通过"
- "修 bug" → "先写能复现 bug 的测试,再让它通过"
- "重构 X" → "重构前后测试集都通过"

多步任务先列计划:
```
1. [步骤] → verify: [检查点]
2. [步骤] → verify: [检查点]
```

本项目典型应用:
- QC 回流:判据 `qc.pass == true && overall_score ≥ 7`,不满足自动下一轮
- 方案生成:判据 `len(plans) == 3 && 每个 plan 有 title/style_desc/floor_logic`
- 前端 UI 修复:判据 `playwright.browser_snapshot` 里目标元素存在且可点

**弱判据("能跑就行")必然导致来回返工,强判据才能放手让模型循环。**
