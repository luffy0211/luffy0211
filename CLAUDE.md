# CLAUDE.md — ecom-image-optimizer

> 📖 完整项目梳理见 [PROJECT_OVERVIEW.md](./PROJECT_OVERVIEW.md) —— 架构、前后端、任务流、视频 Pipeline、Luffy 商品分发、部署、配置、半成品/陷阱全在这里。本文件保留作为 Claude Code 的工作约束清单。

## 项目定位

这是一个面向电商图片生产的 AI 工作台，当前主线不是旧版“上传后直接点几个传统接口”，而是：

1. 创建任务
2. 自动反推商品信息 / 参考图结构
3. Agent 对话补齐需求
4. 生成 3 套方案
5. 用户确认方案
6. 规划楼层 prompts
7. 异步批量生成
8. 对单楼层做重生 / 精修 / 选当前版本

支持的任务类型：
- `hero`：主图
- `detail`：详情页
- `replica`：高还原复刻

图像生成当前统一走 **OpenAI-compatible image API / `gpt-image-2`**，不再把 Gemini 当作主路径。

## 当前真实架构

### 前端
- Next.js 16 + React 19 + TypeScript
- 静态导出，构建产物在 `frontend/out/`
- Zustand 管理任务、对话、生成状态
- 与后端通过 `/api/*` 通信

### 后端
- FastAPI 作为统一 API 层
- `backend/routers_v2/` 是当前主业务路由
- `backend/services_v2/` 是当前主业务实现
- SQLModel 持久化任务、楼层、变体、消息、模特档案

### 运行时主链路
- `routers_v2/tasks.py`：任务创建、复制、导出、切换变体、楼层排序
- `routers_v2/agent.py`：Agent 对话、方案生成、方案微调、方案确认
- `routers_v2/generate.py`：楼层规划、异步启动生成、重生、精修、查看变体
- `services_v2/image_service.py`：图像生成能力，模型默认 `gpt-image-2`
- `services_v2/qwen_vision.py`：商品图/参考图理解
- `services_v2/agent_orchestrator.py`：对话和方案编排
- `services_v2/generate_service.py`：楼层 prompt 构建、生成、QC/重试

## 当前任务流

### 1. 创建任务
入口：`POST /api/tasks`

创建任务时会：
- 记录任务类型、标题、上传图、设置项
- 自动挂载默认模特档案（如果有）
- 状态初始化为 `collecting`
- 如果上传了 SKU 图，会调用视觉模型反推 `product_info`
- 如果上传了参考图，会调用参考图拆解，把结果写入 `settings.reference_analysis`

对 `hero` 任务，如果参考图分析成功，会自动推断：
- `hero_mode=template_reference`
- `hero_text_level`
- `hero_model_requirement`
- `hero_visual_taboo`
- `hero_template_summary`

### 2. Agent 开场与补信息
任务创建后会主动触发 kickoff，对用户发第一条引导消息。

入口：`POST /api/agent/chat`

作用：
- 围绕当前任务持续对话
- 收集缺失约束
- 帮用户整理主图/详情页需求
- 为方案生成准备结构化输入

### 3. 方案生成 / 微调 / 确认
相关接口：
- `POST /api/agent/plan`
- `POST /api/agent/plan/adjust`
- `POST /api/agent/confirm`

真实行为：
- `plan` 会返回 3 套方案；如果信息不足，则返回 `ready=false`
- `plan/adjust` 基于某个候选方案做定向微调
- `confirm` 选定最终方案，并推动后续楼层生成流程

### 4. 楼层规划
入口：`POST /api/generate/plan-floors`

作用：
- 根据任务类型、商品信息、方案、模特信息、参考图分析结果，生成每一层的中文 prompt
- `hero` / `detail` / `replica` 的楼层结构不同
- 结果写入 `Floor` 表，后续生成和重生都基于这些楼层 prompt

### 5. 异步启动生成
入口：`POST /api/generate/start`

真实行为：
- 先做图像服务 preflight，只探活 `/v1/models`
- 通过后立即返回，不阻塞前端
- 后台异步执行 `generate_all_floors`
- 如果 preflight 失败，前端应停在错误态，不进入 generating

返回中会带：
- `started`
- `message`
- `preflight.task_risk_score`
- `preflight.high_risk_floors`
- `preflight.adjustments_applied`
- `preflight.safe_mode_enabled`

### 6. 生成后操作
相关接口：
- `POST /api/generate/regenerate`
- `POST /api/generate/edit`
- `GET /api/generate/floor/{floor_id}/variants`
- `PATCH /api/tasks/{task_id}/variant/{variant_id}/current`

语义区别：
- `regenerate`：基于某楼层当前 prompt 再生一版，可临时附加 `extra_prompt`
- `edit`：对某个现有变体发“修改要求”，生成新变体
- `variants`：查看某楼层历史版本
- `current`：把某个变体切成当前展示版本

注意：
- `extra_prompt` 和 `instruction` 只作用于本次生成，不会永久滚进数据库，避免 prompt 越改越脏

## 当前核心数据对象

### Task
关键信息：
- `type`
- `status`
- `upload_ids`
- `settings`
- `product_info`
- `plans_json`
- `plan_selected`
- `model_profile_snapshot`

### Floor
关键信息：
- `order`
- `name`
- `prompt`
- `aspect_ratio`
- `resolution`

### Variant
关键信息：
- `image_url`
- `quality_score`
- `quality_json`
- `is_current`

### Message
作用：
- 存储 Agent 对话历史
- 为任务上下文和方案生成提供连续性

## 当前 API 速查

### 任务
- `GET /api/tasks`
- `POST /api/tasks`
- `GET /api/tasks/{task_id}`
- `PATCH /api/tasks/{task_id}`
- `DELETE /api/tasks/{task_id}`
- `POST /api/tasks/{task_id}/copy`
- `PATCH /api/tasks/{task_id}/floors/reorder`
- `PATCH /api/tasks/{task_id}/variant/{variant_id}/current`
- `GET /api/tasks/{task_id}/export`

### Agent
- `POST /api/agent/chat`
- `POST /api/agent/plan`
- `POST /api/agent/plan/adjust`
- `POST /api/agent/confirm`

### 生成
- `POST /api/generate/plan-floors`
- `POST /api/generate/all`
- `POST /api/generate/start`
- `POST /api/generate/regenerate`
- `POST /api/generate/edit`
- `GET /api/generate/floor/{floor_id}/variants`

### 资源与系统
- `POST /api/upload`
- `GET /api/health`
- `GET /api/metrics`
- Seedance 与资产相关接口仍保留在其他路由中

## 图像生成现状

### 当前事实
- 主图、详情页、复刻图的生成主路径是 `gpt-image-2`
- 配置项是：
  - `OPENAI_API_KEY`
  - `OPENAI_BASE_URL`
  - `OPENAI_IMAGE_MODEL`
- `/api/health` 已返回：
  - `image_configured`
  - `image_model`

### 不要再按旧认知做的事
- 不要把图片主链路写成 Gemini
- 不要再引导用户检查 `GEMINI_API_KEY`
- 不要把旧版 `routers/` / `services/` 当成唯一真相，优先看 `routers_v2/` / `services_v2/`

## hero 主图当前约定

`hero` 任务当前是强依赖参考图结构的。

如果用户上传参考图，系统会：
- 拆解参考图结构
- 自动进入 `template_reference` 思路
- 把文字强度、模特要求、视觉禁忌写进 settings

当前主图优化重点在：
- 主图一：首图完整展示 + 短卖点 + 背景不要空
- 主图二：更强的模板布局跟随 + 动作变化 + 可读标签
- 主图三：保持自然摄影感卖点图，不轻易破坏成功路径

涉及 hero 质量时，优先看：
- `backend/services_v2/prompt_builder.py`
- `backend/tests/test_prompt_builder.py`

## 开发命令

### 后端本地开发
```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 前端开发
```bash
cd frontend
npm run dev
```

### 前端生产构建
```bash
cd frontend
npm run build
```

### 状态检查
```bash
node skills/ecom-status/scripts/status.js
```

### 常见问题诊断
```bash
node skills/ecom-debug/scripts/debug.js all
```

### 通过 skill 控制 API
```bash
node skills/ecom-image/scripts/run-ecom-image.js "图片状态"
```

## 部署与联调约定

### 本地模式
- 常见入口是 `:8000`
- 后端可直接服务 `frontend/out`
- 如果改了运行中的功能或 UI，默认要重启/部署并验证

### 公网模式
- 正式域名由 ECS + Nginx 提供
- 常见形态：Nginx 对外，FastAPI 在 `127.0.0.1:8001`
- `/api`、`/uploads`、`/outputs` 由 Nginx 反代

### 当前协作偏好
- 改完运行链路后，主动构建并重启/部署验证
- 发布公网前端时，先同步完整 `frontend`，再远端重建

## 环境变量

项目实际关注这些：

```bash
OPENAI_API_KEY=xxx
OPENAI_BASE_URL=https://your-api-endpoint.com/v1
OPENAI_IMAGE_MODEL=gpt-image-2
MUAPI_API_KEY=xxx
FEISHU_WEBHOOK_URL=xxx
CORS_ORIGINS=*
PUBLIC_BASE_URL=https://jvlangai.com
```

补充：
- 根目录 `.env` 会加载
- `backend/.env` 也会加载，且优先
- 前端开发时可在 `frontend/.env.local` 设置 `NEXT_PUBLIC_API_URL`

## 代码修改规则

### 通用
- 只做和当前任务直接相关的改动
- 不顺手大重构
- 不凭旧文档猜流程，先读当前代码
- 不硬编码 API Key
- 不在日志里泄露密钥、token、上传私图地址

### Python
- 沿用现有风格，不强行 PEP8 洁癖式改写
- I/O 用 async/await
- 启动期日志可 `print`，运行期尽量 `logger`
- 新逻辑优先放到 `services_v2/`
- 新 API 优先挂到 `routers_v2/`

### TypeScript / 前端
- 改 Next.js 16 / React 19 / Zustand / Tailwind 4 前先查文档
- API 调用优先集中在 `frontend/src/lib/`
- 不随意改 `frontend/src/components/ui/` 里的 shadcn 基础组件

## 工具强约束

### 必须优先使用的工具
- 查状态：`node skills/ecom-status/scripts/status.js`
- 查上传/CORS/GPU/API 问题：`node skills/ecom-debug/scripts/debug.js all`
- 控制图片/视频接口：`node skills/ecom-image/scripts/run-ecom-image.js`
- 部署：`bash skills/ecom-deploy/scripts/deploy.sh`

### 前端问题
如果用户说：
- UI 错位
- 按钮没反应
- 页面行为异常

先用 Playwright 复现，再改代码。不要只靠猜。

### 文档/API 变更
如果改的是：
- Next.js 16
- React 19
- Tailwind 4
- Zustand
- FastAPI 新特性
- openai-python 新能力

先查 Context7，再动手。

### 复杂问题
满足以下任一情况时，优先做结构化分析：
- 多服务联调
- 生成链路超过 3 步
- 线上/公网与本地行为不一致
- 需要在架构方案里做取舍

## 重要提醒

- `JOURNAL.md` 常有最近一次会话摘要，接手时值得先看
- 当前仓库里部分历史文档仍可能残留旧流程描述；以代码为准
- 当文档与代码冲突时，永远先信当前代码，再顺手修正文档
- 若改动影响真实生成效果，除了测试，还应尽量做一次实际生成验证
