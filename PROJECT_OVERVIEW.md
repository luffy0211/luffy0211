# 巨浪童装 AI · ecom-image-optimizer 项目总览

> 最近一次整理:2026-04-27
> 公网域名:https://jvlangai.com
> 主仓:`C:\Users\Administrator\Desktop\ecom-image-optimizer`
> 服务器:`root@47.118.16.115 → /opt/ecom-image-optimizer`

---

## 0. 一句话定位

面向童装电商的 **AI 图片/视频工作台**。两条业务线、一套账号:

1. **图片优化(主线)**:把"商品 SKU 图 + 用户卖点"端到端跑成一整套电商素材 —— **详情页楼层**、**主图**、**高还原复刻**、**单条短视频**。流程是:用户上传 → AI 反推商品信息 → Agent 对话补需求 → 生成 3 套方案 → 用户选定 → 自动规划楼层 prompts → 异步并发生成 → 单楼层重生/精修。
2. **商品分发(Luffy 子站)**:浏览器自动化的"采集 + 上架"工具。从天猫/淘宝/3e3e 抓取商品信息 → 入库 → 按计划分发到微信小店/视频号/小红书/抖店。是个独立子模块,只共享进程和飞书通知。

只做内部使用,通过**邀请码注册**控量,目前 10-30 个内部账号规模。

---

## 1. 技术栈速览

| 层 | 选型 | 说明 |
|---|---|---|
| 前端 | **Next.js 16.2.2** + React 19.2.4 + TypeScript 5 | 静态导出 (`output: "export"`),产物 `frontend/out/` |
| 样式 | **Tailwind 4** + shadcn 4.2 + 自定义 `dd-*` 类 | 紫粉品牌渐变 #4158d0→#756aff→#c850c0 |
| 状态 | Zustand 5.0(persist) | 仅持久化 `currentTaskId` |
| 富交互 | @base-ui/react、@dnd-kit(楼层拖拽)、react-dropzone、react-markdown、sonner、lucide | |
| 后端 | FastAPI + SQLModel + SQLite(WAL) | 单进程 uvicorn,Asia/Shanghai |
| 异步任务 | `asyncio.create_task` + Semaphore 限流 | 无 Celery,纯进程内 |
| 调度 | APScheduler(Asia/Shanghai)| Luffy 子模块用 |
| 浏览器自动化 | Playwright(Edge channel) | Luffy 用 |
| LLM | Qwen3-30B-A3B(对话)+ Qwen3-VL-32B(视觉),走硅基流动/百炼兼容 OpenAI 接口 | 前端别名 "巨浪 R1" |
| 图像生成 | DMX `gpt-image-2`(OpenAI 兼容) | 前端别名 "巨浪 V1" |
| 视频生成 | 火山引擎 Ark Seedance 2.0 (`doubao-seedance-2-0-260128`)| |
| 后台 | starlette-admin(挂 `/admin`) | owner-only |
| 通知 | 飞书自定义机器人 webhook | |
| 部署 | Nginx(443/80)+ systemd(uvicorn 单进程 :8001)+ Let's Encrypt | 2GB ECS,MemoryMax=1200M |

---

## 2. 整体架构

```
┌────────────────────── 浏览器 ──────────────────────┐
│  Next.js SPA(frontend/out)                       │
│  /  /ecom  /luffy/{,dashboard,products,platforms} │
└────────────────────────┬──────────────────────────┘
                         │ /api/*
                         ▼
┌──────────────────── Nginx 443 ────────────────────┐
│  static → /opt/.../frontend/out                    │
│  /api /uploads /outputs /assets → 127.0.0.1:8001   │
└────────────────────────┬──────────────────────────┘
                         ▼
┌────────────── FastAPI(uvicorn :8001)──────────────┐
│  routers_v2/                                       │
│   ├ auth         邀请码注册 + token 会话           │
│   ├ admin_users  owner-only 用户/邀请码管理        │
│   ├ tasks        Task CRUD + 导出/长图/打包        │
│   ├ agent        SSE 流式对话 + 方案 + 确认        │
│   ├ generate     楼层规划 + 启动生成 + 重生 + 精修 │
│   ├ video        Seedance 单段视频(Phase 1)       │
│   ├ model_profiles 模特库                          │
│   └ probe        服务自检                          │
│  routers/upload, metrics                           │
│  luffy/router    商品分发(独立子模块)            │
│  /admin starlette-admin(SessionMiddleware)        │
│                                                    │
│  services_v2/                                      │
│   ├ qwen_chat    Qwen3-30B 对话/JSON              │
│   ├ qwen_vision  Qwen3-VL 反推/拆解/质检/复盘     │
│   ├ image_service gpt-image-2,curl_cffi/requests │
│   ├ seedance_service 火山 Seedance 2.0           │
│   ├ video_service 视频任务编排(Phase 1)          │
│   ├ generate_service 楼层并发 + retry cascade    │
│   ├ agent_orchestrator Agent 状态机              │
│   ├ prompt_builder 全部大段 prompt 常量          │
│   ├ auth_service PBKDF2 + token + 邀请码          │
│   └ compose      长图垂直拼接                     │
└────────────────────────┬──────────────────────────┘
                         ▼
┌────────── SQLite(WAL)+ 文件存储 ──────────┐
│  backend/data/app.db    主库              │
│  backend/luffy/data.db  Luffy 独立库      │
│  backend/uploads/{skus,models,backgrounds,…}│
│  backend/outputs/gen_*.png                │
│  backend/assets/{dances,fonts,music}      │
└─────────────────────────────────────────┘
```

---

## 3. 后端

### 3.1 启动 / 生命周期(`backend/main.py`)

按顺序:
1. 加载 `backend/.env`(优先)+ 项目根 `.env`(`main.py:17-18`)
2. `services_v2/db.py:init_db()` —— 创表 → `_migrate_task_columns()` 自动 `ALTER TABLE ADD COLUMN`(只加不删)→ `_ensure_default_admin()` 兜底建管理员账号
3. `luffy/database.py:init_db()` 异步建表 + 默认 7 个分发平台
4. `luffy/scheduler_service.scheduler.start()` 启动 APScheduler
5. **僵尸任务回滚**(`main.py:63-98`):上一次进程在 `generating` 阶段被杀死的 Task,**video 类型直接 → failed**(无确认/开始两段流程),其它 → `confirmed`(用户可重点),并清理仅有空 `image_url` 的 preview/marker variant
6. `_cleanup_old_files(OUTPUT_DIR/UPLOAD_DIR, max_age_days=7)`(`main.py:120`)启动时一次性清 7 天前文件 —— **没有运行期周期清理**,长跑实例靠重启触发
7. 校验 `OPENAI_API_KEY`、`QWEN_API_KEY/DASHSCOPE_API_KEY`,缺则打 warning

CORS:`main.py:147-155`,`CORS_ORIGINS` 逗号分隔,默认 `*`,`allow_credentials=False`(因为带 credentials 时不能用 `*`)。

全局异常处理:`main.py:158-187`,`_scrub_secrets()` 脱敏 `Bearer xxx`、`sk-xxxx`、`'authorization': 'xxx'`,截到 500 字,然后推飞书 + 返回 `{detail, type}`。

静态挂载:`/uploads`、`/outputs`、`/assets` 三处 StaticFiles,前端 `frontend/out` SPA 走 `catch-all`,**必须最后注册**(`main.py:243`)。`/_next/`、`/fonts/` 单独 mount。

### 3.2 数据库(`backend/services_v2/db.py`)

主库 SQLite + WAL,`busy_timeout=5s`,`foreign_keys=ON`。

| 表 | 关键字段 |
|---|---|
| `useraccount` | id / username(unique) / password_hash(PBKDF2-SHA256 120k) / display_name / role(`user`\|`owner`) / is_active |
| `authsession` | token(unique,32 byte urlsafe) / expires_at(30 天) / user_id |
| `invitecode` | code(8 字符 token_urlsafe(6))/ created_by_id / used_by_id / used_at / expires_at |
| `modelprofile` | name / reference_image_ids(JSON 数组)/ persona_prompt / gender / age_group / style_tags / is_default |
| `task` | type(`hero`\|`detail`\|`replica`\|`video`)/ status(`collecting→planning→confirmed→generating→done/failed`)/ product_info(JSON)/ plans_json(3 套方案)/ plan_selected(`A/B/C`)/ upload_ids(JSON)/ settings(JSON,含 hero_*、reference_analysis、video_*)/ model_profile_snapshot(JSON,任务创建时模特配置快照) |
| `floor` | order / name(主图/核心卖点/面料细节…)/ prompt(尾部带 `\n[META]prompt_mode=…;risk_score=…`)/ aspect_ratio / resolution / preserve(`strict`\|`outfit`\|`loose`)/ **media_type(`image`\|`video`)/ duration_sec / scene_brief**(后三个为视频预留) |
| `variant` | image_url("" 表示失败 marker / preview)/ is_current / quality_score / quality_json(QC + review + attempt_trace + prompt_mode + risk_score)/ **video_url / duration_sec / audio_url**(视频专用) |
| `message` | role(user/assistant/system/tool)/ content / meta(JSON,含 readiness/plans/dynamic_suggestions) |

迁移:`_add_column_if_missing(table, column, ddl)`(`db.py:138-144`)用 `inspect()` 拿现有列,缺则 ALTER ADD,**不删列**。`_migrate_task_columns()` 在每次 `init_db()` 调用时跑一次,确保线上库永远向前兼容。

默认账号:`ECOM_ADMIN_USERNAME`(默认 `admin`)/ `ECOM_ADMIN_PASSWORD`(默认 `admin123`)/ role=`owner`,启动时如不存在则创建。**生产务必在 `.env` 改密码**。

### 3.3 Auth / 邀请码 / Admin

- **`routers_v2/auth.py`**:`/api/auth/{register,login,logout,me}`。`register` 必须带 `invite_code`,即注册即返回 token。
- **`routers_v2/admin_users.py`**:`/api/admin/*`,仅 `role==owner`。`POST /invite-codes` 生成 `secrets.token_urlsafe(6)` 邀请码;`GET /invite-codes`、`GET /users`、`PATCH /users/{id}` 改 active/role/password。
- **`services_v2/auth_service.py`**:
  - `hash_password` PBKDF2-SHA256 120k 迭代 + 16 字节 salt
  - `register_with_invite()` 同事务校验+消费邀请码
  - `create_session()` 生成 token,30 天 TTL
  - `get_current_user()` 是大多数 v2 路由的 `Depends`,从 `Authorization: Bearer <token>` 头解析
- **starlette-admin 后台**:`backend/admin_panel.py` 挂载 `/admin`,SessionMiddleware,只允许 `role==owner` 登录。两个 ModelView:`UserAccount`(只看不删不建)+ `InviteCode`(可建,自动生成 code 和 created_by_id)。

### 3.4 LLM / 视觉 / 图像服务

#### `services_v2/qwen_chat.py`(对话)
- Base url:`QWEN_BASE_URL` → `DASHSCOPE_BASE_URL` → 默认硅基流动 `https://api.siliconflow.cn/v1`
- Model:`QWEN_CHAT_MODEL` 默认 `Qwen/Qwen3-30B-A3B-Instruct-2507`(前端展示别名"巨浪 R1")
- 三个函数:`chat()` 非流式 / `chat_stream()` SSE / `chat_json()` 强制 JSON 输出

#### `services_v2/qwen_vision.py`(视觉)
- Model:`QWEN_VISION_MODEL` 默认 `Qwen/Qwen3-VL-32B-Instruct`
- 图像缩到长边 1600,JPEG 85,base64 data URL
- 6 个核心能力:
  - `describe_product()` 多图反推童装 JSON(类目/年龄/材质/卖点/prompt_en…)
  - `describe_reference()` 参考图结构化拆解 → `composition / typography / hero_template{ text_slots, primary_edit_slots, …}`
  - `merge_truth()` 用户对话 > 表单 > AI 三优先级合成
  - `check_quality()` 返回 clarity/text_errors/subject_consistency/kidswear_safety/overall_score(>=6 即 pass)
  - `check_text_errors()` 海报 OCR 错别字检查
  - `review_generation()` 带 dimensions / strengths / issues / suggestions[*].action.prompt_patch 的复盘点评 → 直接喂下一轮 retry

#### `services_v2/image_service.py`(图像生成)
- 端点:DMX `https://www.dmxapi.com/v1`,model 默认 `gpt-image-2`(前端别名"巨浪 V1")
- **双 backend**:`.cn` 镜像走标准 `requests`,其它走 `curl_cffi` chrome120 impersonate(过 Cloudflare)
- 流式 partial(`partial_image_b64`)边落盘边回调,失败自动降级非流式
- `reference_images` 非空 → `/images/edits`(保 SKU 样式),否则 `/images/generations`
- 并发信号量:`_sem = asyncio.Semaphore(IMAGE_CONCURRENCY=3)`,这是楼层并发的真正限流点
- `probe_models()` 轻量探活打 `/v1/models`(用于 `/api/generate/start` 的 preflight)

### 3.5 路由速查

#### v2 主力路由

| 前缀 | 文件 | 端点 |
|---|---|---|
| `/api/auth` | `auth.py` | login / register / logout / me |
| `/api/admin` | `admin_users.py` | invite-codes / users (owner-only) |
| `/api/tasks` | `tasks.py` | list / create / get / patch / delete / copy / variant 切换 / floors 重排 / **export** / **download** / **longimage** |
| `/api/agent` | `agent.py` | **chat(SSE)** / plan / plan/adjust / confirm |
| `/api/generate` | `generate.py` | plan-floors / start(带 preflight) / all / regenerate / edit / floor variants |
| `/api/video` | `video.py` | generate / status/{id} / templates |
| `/api/model-profiles` | `model_profiles.py` | CRUD |
| `/api/probe` | `probe.py` | status / image / chat / vision / pipeline |

#### v1 遗留

`routers/upload.py` (`/api/upload`,带 category 白名单和 10MB 限制)、`routers/metrics.py`(`/api/metrics` 性能统计)。

#### 子模块

`luffy/router.py` 挂在 `/api/luffy`(见 §6)。
starlette-admin 挂在 `/admin`(见 §3.3)。

---

## 4. 前端

### 4.1 工程结构

```
frontend/
├ next.config.ts        output:"export", images.unoptimized:true, remotePatterns 允许 jvlangai/localhost
├ src/
│  ├ app/
│  │  ├ layout.tsx      RootLayout: GlobalSidebar + ErrorBoundary + Toaster + ZCOOL 字体
│  │  ├ page.tsx        / 工作台 Hero 落地页(纯营销)
│  │  ├ ecom/page.tsx   /ecom 主业务三栏(321 行,核心)
│  │  ├ luffy/{page,layout,dashboard,platforms,products}.tsx
│  │  └ globals.css     597 行,品牌色 + dd-* 类
│  ├ components/
│  │  ├ layout/         GlobalSidebar / TopBar / Sidebar
│  │  ├ task/           TaskForm
│  │  ├ agent/          AgentChat
│  │  ├ gallery/        FloorGallery / VideoPanel
│  │  ├ model/          ModelLibrary
│  │  ├ luffy/          Tasks / Dashboard / Products / Platforms
│  │  └ ui/             shadcn 11 个原始组件
│  ├ lib/               api.ts(主) / luffy-api.ts(子站独立) / store.ts(zustand)
│  ├ types/             index.ts (Task/Floor/Variant/Plan/SuggestionItem/DynamicReview)
│  └ __tests__/         vitest 轻覆盖
├ AGENTS.md             ⚠️ "This is NOT the Next.js you know" — 改前先查 node_modules/next/dist/docs/
└ CLAUDE.md             仅 @AGENTS.md 引用
```

### 4.2 主页面布局(`/ecom`)

```
┌────────────────────── 顶 ────────────────────────┐
│ TopBar(我的模特库 │ 巨浪 V1/R1 │ 用户手册 │ 咨询)│
├──────────────────────────────────────────────────┤
│ 账号条(当前账号 / 退出)                          │
├─ Sidebar 300 ─┬──────── main(flex-1)─────────────┤
│ + 新增任务    │ 中间 440           │ 右侧 flex-1  │
│ 任务列表      │ TaskForm/AgentChat │ FloorGallery │
│ 搜索 + 过滤   │  (按 showForm)     │  (画廊/导出) │
│              │                    │              │
│  视频任务整片改用 VideoPanel(独立 mode='new'/'view')│
│  模特库点开后整片改用 ModelLibrary               │
└──────────────┴────────────────────┴──────────────┘
```

关键判断:
```ts
const showForm     = showNewForm || !currentTask;
const isVideoNew   = showForm && pendingType === "video";
const isVideoView  = !showForm && currentTask?.type === "video";
```

### 4.3 状态管理(`lib/store.ts`)

```ts
interface AppState {
  currentTaskId: number | null;        // 持久化
  tasks: Task[];                        // 不持久化
  currentTask: Task | null;             // 不持久化
  currentUser: UserAccount | null;      // 不持久化(每次 me() 重校验)
  // 各种 setter / upsertTask / removeTask
}
```
persist key `kidswear-app-v1`,`partialize` **只**留 `currentTaskId`。`currentUser` 在 GlobalSidebar 和 ecom/page.tsx 共享(否则 GlobalSidebar 在 RootLayout 拿不到 user)。

### 4.4 关键组件

- **TaskForm**(`components/task/TaskForm.tsx`,441 行):新建任务,3 个 tab(详情/主图/复刻),必填商品名 + 商品图(1-10 张),复刻和主图必须传参考图。模特三按钮"自动默认 / 不使用 / 仅平铺图"。**`{false && …}` 包了一段死代码"主图专属策略"块**。
- **AgentChat**(`components/agent/AgentChat.tsx`,387 行):流式 SSE 对话 + 方案卡片(选它一键 confirm + planFloors + startGeneration)+ SuggestionCards。
- **Sidebar**(`components/layout/Sidebar.tsx`):任务列表 + 类型徽章(主/详/刻/频)+ 状态胶囊。`favOnly` checkbox 是半成品(未真过滤)。
- **FloorGallery**(`components/gallery/FloorGallery.tsx`,563 行):楼层卡片网格 + dnd-kit 拖拽排序 + 重生/精修 + 键盘左右箭头切变体 + 长图预览 + JSON 导出 + ZIP 下载 + ReviewPanel(展示 DynamicReview,"按建议修改"/"按建议重生"按钮)。
- **VideoPanel**(`components/gallery/VideoPanel.tsx`,427 行):`mode='new'` 表单 / `mode='view'` 任务详情 + 视频播放。
- **ModelLibrary**(`components/model/ModelLibrary.tsx`):模特库 CRUD,左表单右网格。

### 4.5 API 客户端(`lib/api.ts`)

- `apiUrl()` 关键工程细节:**自动重写 127.0.0.1/localhost 为当前 origin**,修复 DB 存绝对地址在公网导致的 Mixed Content
- `ApiError.friendly` getter:配额/429/504/5xx 智能映射成中文文案
- `agentChat` 手写 SSE:fetch + ReadableStream + `data:` 行解析,看到 `[DONE]` 终止;指数退避 3 次,4xx/abort/已收到内容**不重试**
- 函数分块:auth / model-profiles / tasks / agent / generate / video / upload

子站 `lib/luffy-api.ts`(122 行)是**完全独立**的 client:`/api/luffy` base、不带 auth header、不复用 ApiError、独立类型定义。

### 4.6 设计语言

紫粉品牌渐变贯穿:
- **主按钮** `.dd-btn-primary` / `.dd-button` —— 高 40 圆胶囊 + 品牌渐变
- **卡片** `.dd-card`(毛玻璃)/ `.dd-plan-card`(选中加紫边)/ `.dd-floor-card`
- **聊天** `.dd-chat-bubble-user`(渐变白字)/ `.dd-chat-bubble-ai`(白底紫边)
- **徽章** 主图金 #fabe51,详情橙 #f57616,完成绿 #10b981,失败红 #ef4444

业务实际几乎不用 shadcn,而是大量直接 `dd-*` className。

### 4.7 登录态守卫

`/ecom` 页面挂载即调 `api.me()`,三态渲染:`!authChecked` 显示 loader → `!user` 显示登录/注册卡片(同页 state 切换,**非独立路由**)→ 已登录显示主布局。注册必须填邀请码。`refreshCurrentTask` 对 404/403 自动清空 stale `currentTaskId`,401 静默(等 auth 完成后重试)。

---

## 5. 任务流(主图 / 详情 / 复刻)

### 5.1 通用流程

```
1. 创建任务 POST /api/tasks
   → product_info 反推 (qwen_vision.describe_product)
   → 若有 reference_ids,拆解参考图 (describe_reference) 写入 settings.reference_analysis
   → hero 任务自动推断 hero_mode='template_reference' + hero_text_level/model/taboo
   → kickoff_intro 主动发开场白

2. Agent 对话 POST /api/agent/chat (SSE)
   → check_readiness 反复确认信息完整度
   → 用户随时可以让 Agent 直接生成方案

3. 方案生成/调整/确认
   → POST /api/agent/plan      (3 套方案,readiness 不通过会先反问)
   → POST /api/agent/plan/adjust  (基于已选方案微调)
   → POST /api/agent/confirm    (plan_selected = A/B/C, status=confirmed)

4. 楼层规划 POST /api/generate/plan-floors
   → merge_truth 把表单+chat+反推合三为一
   → build_floor_prompts 按 task_type 选模板
   → 每楼层算 risk_score,初始 prompt_mode (normal/compressed/textless_safe/ultra_safe)
   → 元数据以 [META] 形式持久化到 floor.prompt 末尾
   → narrate_floor_plan 输出叮当风格 markdown 楼层说明

5. 异步启动 POST /api/generate/start
   → preflight (image_service.probe_models)
   → 通过则 background generate_all_floors
   → asyncio.gather + Semaphore(3) 并发
   → 每楼层 _generate_one_floor_safe 包硬超时 900s + 失败 marker variant

6. 单楼层操作
   → POST /api/generate/regenerate  (基于当前 prompt 再生一版,extra_prompt 可临时附加)
   → POST /api/generate/edit        (对已有 variant 发"修改要求"产新 variant)
   → PATCH /api/tasks/{id}/variant/{vid}/current  (切换当前展示版本)
   → GET /api/generate/floor/{floor_id}/variants  (历史版本)

7. 完成后导出
   → GET /api/tasks/{id}/export    完整 JSON
   → GET /api/tasks/{id}/download  当前 variant 打 ZIP
   → GET /api/tasks/{id}/longimage 等比缩放垂直拼成长图 JPEG
```

### 5.2 QC 闭环(质量门)

每楼层最多 2 次 retry(总 3 次),关键点:

- `qwen_vision.check_quality()` overall_score >= 6 即 pass;`preserve=='loose'` 时叠加 `check_text_errors` 海报 OCR 错字检查
- 非最终次同步跑 `review_generation` 拿带 prompt_patch 的复盘;最终次的 review 走 `_background_review` 异步写回(不阻塞用户)
- `_classify_generation_failure()` 把异常文本/qc 字段映射成:`safety_rejection / provider_instability_or_timeout / text_render_failure / subject_drift_or_qc_fail / unknown`
- `_next_prompt_mode()` cascade:
  - safety:`normal → compressed → textless_safe → ultra_safe`(逐档去文字、去儿童脸)
  - timeout:仅升一档
  - 其它:stay
- `_retry_feedback_for_failure()` 生成英文降敏 fix 指令,叠加 `Qwen建议: <prompt_patch>` 喂下一轮
- 「建议微调」二次迭代:pass 已通过但 review_score<8 且有 high priority patch → 多跑一次精修
- 参考图按模式分级:`textless_safe / ultra_safe` 只用 SKU 图、丢弃模特图(避免儿童脸触发安全分类器)

### 5.3 三种类型差异

#### 主图 hero(`prompt_builder.py:HERO_FLOORS` 5 张)
首图 / 穿着效果 / 核心卖点 / 细节质感 / 氛围信任。

特殊处理:
- 用户传参考图 → 自动 `hero_mode='template_reference'`,`_hero_template_context` + `_hero_text_slots_block` 把 `text_slots[*]` 翻译成给 gpt-image-2 的 TEXT SLOTS 渲染指令
- 装饰英文长字符替换为通用 `fashion new style` 防语义错位
- 专属 `quality="high"` 调用
- 套装套穿双面板、剪影/抠图技法
- `hero_flatlay_mode=='only'` → 走 `FLATLAY_ONLY_FLOORS` 5 张全无模特平铺/挂拍

主图当前优化重点:
- 首图完整展示 + 短卖点 + 背景不空
- 二图模板布局跟随 + 动作变化 + 可读标签
- 三图保持自然摄影感卖点图,不轻易破坏成功路径

#### 详情页 detail(`DETAIL_FLOORS` 8 楼层)
首屏钩子 / 面料证据 / 场景说服 / 尺码决策 / 结构细节 / 穿搭承接 / 信任补充 / 购买承接。

特殊处理:
- 严守 `preserve` 等级:`strict`(SKU 严格保真)/ `outfit`(衣服一致,人/场景可变)/ `loose`(自由发挥,海报型)
- 尺码楼层 `_parse_size_range` 从用户原话提取档位写入

#### 高还原复刻 replica
和 detail 共用 `PLAN_REFERENCE_PROMPT`,2 套方案:高还原复刻 + 品质简约。`_localize` 把"楼层"改写成"复刻帧"。

---

## 6. Agent 编排

`backend/services_v2/agent_orchestrator.py` 是状态机 + Qwen 流式驱动器。关键节点:

| 函数 | 触发时机 | 输出 |
|---|---|---|
| `kickoff_intro` | 任务创建后 | 第一条识别 + 信息清单。template_reference hero 走专属版式,引导改"右上角两行中文" |
| `check_readiness` | `generate_plans` 前 | `{ready, completeness, confirmed, missing}`。后置守卫:用户提到过的材质强制移出 missing;visual_taboo / selling_points / scene / platform_style 永不阻塞 ready |
| `generate_plans` | 用户点"生成方案" | 3 套方案(template hero 是 2 套文字方案)+ dynamic_suggestions(4 条以内,markdown 表格) |
| `adjust_plans` | 选某方案后微调 | 重出 3 套(A 微调 / B 大变体 / C 完全另起) |
| `confirm_plan` | 确认方案 | `plan_selected=…, status=confirmed`,推进流程 |
| `narrate_floor_plan` | 楼层入库后 | N 行楼层说明 markdown |
| `narrate_generation_summary` | 生成完成 | "已完成 X 主图 / Y 详情页"汇总 |

流式 SSE:`/api/agent/chat` 路由层把 `chat_stream` yield 的 delta 包成 `data: {"delta":"..."}\n\n`,异常 `event: error\ndata: ...`,完成 `event: done\ndata: [DONE]`。

所有大段 system prompt 集中在 `prompt_builder.py` 顶部常量(1100+ 行单文件):`AGENT_SYSTEM_PROMPT` / `PLAN_*` 系列 / `FLOOR_PLAN_PROMPT` / `GENERATION_SUMMARY_PROMPT` / `SUGGESTION_SCHEMA_PROMPT` / `READINESS_CHECK_PROMPT` / `build_image_prompt_en` 拼最终给 gpt-image-2 的英文 prompt。

---

## 7. 视频 Pipeline

### 7.1 当前状态(Phase 1 完成 — 2026-04-27)

代码:`services_v2/video_service.py` + `services_v2/seedance_service.py` + `routers_v2/video.py` + `frontend/src/components/gallery/VideoPanel.tsx`。

行为:
- 上传商品图 + 描述 + 比例(9:16/16:9/4:3/3:4/1:1)+ 时长(5/10s)+ 画质(basic=720p / high=1080p)→ POST `/api/video/generate`
- 后端创建 Task(`type='video'`, `status='generating'`)+ Floor(`media_type='video'`, order=0)→ `asyncio.create_task` 后台跑 Seedance 提交+轮询 → 成功写 Variant(video_url)+ `Task.status='done'`,失败写 marker variant + `Task.status='failed'`
- 视频任务接入主任务流:Sidebar 可见、过滤器可筛、刷新不丢、按 owner_user_id 隔离
- 僵尸恢复:`generating` 状态的视频任务在进程重启时直接 → `failed`(不像图片回 `confirmed`,因为视频没有"确认 → 开始"两段)

字段对齐:前端 `aspect_ratio`/`quality` ↔ 后端 `ratio`/`resolution`(后端 Pydantic 模型同时兼容旧字段)。状态字符串统一用项目 `Task.status`(generating/done/failed),不再透传 Seedance 原生 `succeeded/running`。

### 7.2 计划

详细计划见 `C:\Users\Administrator\.claude\plans\shimmying-twirling-flamingo.md`。

| Phase | 内容 | 关键依赖 |
|---|---|---|
| **Phase 1**(已做) | 修字段 bug + 持久化 + 接入 Task/Floor/Variant + Sidebar | — |
| Phase 2 | LLM 脚本/分镜生成 + DashScope CosyVoice v2 带字级时间戳 TTS + Agent 收集卖点 | DASHSCOPE_API_KEY(已有) |
| Phase 3 | Seedance 多模态参考(`first_frame`/`reference_image`/`reference_video`/`reference_audio`,最多 9 图+3 视频+3 音频)+ 多分镜并发 + cv2 抽帧 + Qwen3-VL 视频质检 + retry cascade | — |
| Phase 4 | FFmpeg 时间戳混剪(concat / xfade / drawtext 字幕 / amix BGM)→ 成片 `outputs/videos/{task_id}/final.mp4` | ffmpeg-python |

---

## 8. 商品分发(Luffy 子模块)

完全独立的子项目,挂载到主 app `/api/luffy`。**数据库独立**(`backend/luffy/data.db`,async SQLAlchemy + aiosqlite),不与主业务交叉。

### 8.1 数据流

```
URL 列表(手动 / 飞书源)
   → 创建 crawl Task(立即 / once / cron)
   → APScheduler 触发
   → Playwright(Edge channel)启动浏览器
   → crawl_tmall / crawl_3e3e 抓取商品+主图+SKU 图
   → Product 入库

Product 列表
   → 创建 upload Task(选目标平台)
   → 按平台分组,每组开一次浏览器复用 context
   → 复用 Playwright 登录态(state file)
   → 上架到微信小店 / 视频号 / 小红书 / 抖店
   → TaskItem 状态(pending/running/success/failed)
```

### 8.2 平台支持

- **采集**:tmall(天猫)、taobao、1688(预留)、3e3e
- **上架**:weixin(微信小店)、shipinhao(视频号,共用 weixin_state.json)、xhs(小红书)、doudian(抖店,fxg.jinritemai.com)
- **仅登录,无上架**:qianniu(千牛)

### 8.3 路由

| 端点 | 功能 |
|---|---|
| `GET /api/luffy/dashboard/stats` | 总商品数 / 今日采集 / 今日上架 / 待办 |
| `GET /api/luffy/dashboard/recent-activities` | 最近 10 条任务 + 错误明细 |
| `GET/DELETE /api/luffy/products` | 列表/批删,支持 search/source/status |
| `GET /api/luffy/platforms` | 实时根据 state file 大小判断 login_active |
| `POST /api/luffy/platforms/{code}/login` | 启动登录浏览器 |
| `GET/POST /api/luffy/tasks` | 列表 / 创建 |
| `POST /api/luffy/tasks/crawl` | 创建采集任务 |
| `POST /api/luffy/tasks/upload` | 创建上架任务 |
| `PUT /api/luffy/tasks/{id}/cancel` | 取消 |

### 8.4 前端

`/luffy` 子站独立 layout,页内 4 tab 导航(任务管理 / 仪表盘 / 商品 / 平台)。组件:`Tasks.tsx`(URL 列表 / 飞书源,立即/定时/cron)、`Dashboard.tsx`、`Products.tsx`、`Platforms.tsx`。API 客户端是**完全独立**的 `lib/luffy-api.ts`(不带 auth header,也不复用 ApiError)。

---

## 9. 部署与运维

### 9.1 三个部署脚本

| 脚本 | 用途 |
|---|---|
| **`deploy-to-server.sh`**(项目根) | 日常代码迭代:本地 build → tar 后端 → scp → 远端 systemctl restart → 健康检查 |
| **`deploy-unified.sh`**(项目根) | 首次/有 nginx 改动:多做了 luffy-agent.zip 打包 + nginx.conf 应用 + certbot + 6 路径 200 自检 |
| **`skills/ecom-deploy/scripts/deploy.sh`** | 本地一键启停,支持 `--skip-frontend / --proxy / --port=8000` |

### 9.2 服务器路径约定

```
/opt/ecom-image-optimizer/
├ backend/
│  ├ .venv/          # 不被覆盖
│  ├ uploads/ outputs/ data/  # 不被覆盖
│  └ requirements.prod.txt
├ deploy/            # 部署配置(systemd unit + nginx.conf)
├ skills/
└ frontend/out/      # 原子替换(out.new → mv → out)

/etc/ecom-image-optimizer/.env       # 服务器 .env(不在仓库)
/etc/nginx/sites-enabled/ecom        # nginx 配置软链
/etc/systemd/system/ecom-backend.service  # systemd unit
/opt/luffy0211/downloads/luffy-agent.zip  # 本地代理 zip(给 Windows 用户下载)
用户:ecom:ecom
```

### 9.3 systemd unit(`deploy/ecom-backend.service`)

```ini
[Service]
User=ecom
WorkingDirectory=/opt/ecom-image-optimizer/backend
EnvironmentFile=/etc/ecom-image-optimizer/.env
ExecStart=/opt/ecom-image-optimizer/backend/.venv/bin/uvicorn main:app \
          --host 127.0.0.1 --port 8001 --workers 1 --proxy-headers \
          --forwarded-allow-ips=127.0.0.1
Restart=on-failure
MemoryMax=1200M       # 2GB ECS 上的 OOM 护栏
TasksMax=256
```

### 9.4 Nginx(`deploy/nginx.conf`)

- 80 → 301 强转 443,Let's Encrypt 证书
- `client_max_body_size 20m`(够 SKU 多图上传)、gzip 开、`/_next/` 永久缓存
- `root /opt/ecom-image-optimizer/frontend/out`
- `/api/ /uploads/ /outputs/` → `127.0.0.1:8001`,`proxy_read_timeout 900s`(图片生成可能 60-180s)
- `/downloads/` alias 到 `/opt/luffy0211/downloads/`(luffy-agent.zip 下载)
- SPA 回退:`rewrite ^/(.+)/$ /$1 last; try_files $uri $uri.html /index.html`(适配 Next.js 静态导出 `luffy.html / luffy/dashboard.html`)

### 9.5 Skills 工具

| Skill | 作用 |
|---|---|
| `ecom-status` | `node skills/ecom-status/scripts/status.js`:后端 uptime / GPU / API 配置 / 性能指标 / 磁盘 / 前端构建 |
| `ecom-debug` | `debug.js all/upload/cors/gpu/api`:健康检查 + uploads 探测 + CORS 验证 + API key 占位检测 |
| `ecom-image` | `run-ecom-image.js`:把飞书指令翻译成后端 REST 调用(图片状态/试穿/场景图/跳舞/视频进度等) |
| `ecom-deploy` | 见上 |

---

## 10. 配置 / 环境变量

### 10.1 必需

| Key | 用途 |
|---|---|
| `OPENAI_API_KEY` | DMX gpt-image-2 鉴权 |
| `QWEN_API_KEY` 或 `DASHSCOPE_API_KEY` | Qwen 对话 + 视觉 |
| `VOLC_API_KEY` | 火山 Seedance(视频功能必需) |

### 10.2 可选

| Key | 默认 | 用途 |
|---|---|---|
| `OPENAI_BASE_URL` | `https://www.dmxapi.com/v1` | DMX 端点;`.cn` 切换 backend |
| `OPENAI_IMAGE_MODEL` | `gpt-image-2` | |
| `IMAGE_CONCURRENCY` | `3` | 楼层并发上限 |
| `QWEN_BASE_URL` / `DASHSCOPE_BASE_URL` | `https://api.siliconflow.cn/v1` | |
| `QWEN_CHAT_MODEL` | `Qwen/Qwen3-30B-A3B-Instruct-2507` | |
| `QWEN_VISION_MODEL` | `Qwen/Qwen3-VL-32B-Instruct` | |
| `VOLC_API_ENDPOINT` | `https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks` | |
| `VOLC_MODEL` | `doubao-seedance-2-0-260128` | |
| `FEISHU_WEBHOOK_URL` | `""` | 不配则飞书静默 |
| `ALERT_FAILURE_RATE_THRESHOLD` / `ALERT_MIN_COUNT` | `0.3` / `5` | 告警阈值 |
| `CORS_ORIGINS` | `*` | 逗号分隔 |
| `ECOM_ADMIN_USERNAME / _PASSWORD / _DISPLAY_NAME` | `admin / admin123 / 管理员` | 启动时若新建则用此 |
| `ADMIN_SECRET_KEY` | 随机 32 字节 | starlette-admin session 签名 |
| `LUFFY_BROWSER_CHANNEL` | `msedge` | Luffy Playwright 浏览器渠道 |
| `PUBLIC_BASE_URL` | — | 仅 skill 检查时用 |

### 10.3 `.env` 加载顺序

```
backend/.env  优先(代码里的密钥)
项目根 .env   兜底
/etc/ecom-image-optimizer/.env   公网生产(systemd EnvironmentFile)
```

### 10.4 requirements 双轨

- `backend/requirements.txt`:本地 GPU 全量版(rembg[gpu] / torch / torchvision / transformers / einops / timm / pillow-avif-plugin)
- `backend/requirements.prod.txt`:云端轻量版(去 GPU/torch/rembg)+ 加 sqlmodel / aiosqlite / apscheduler / curl_cffi / aiodns / starlette-admin / itsdangerous

---

## 11. 文件存储

| 目录 | 用途 |
|---|---|
| `backend/data/app.db` | 主库 SQLite + WAL |
| `backend/luffy/data.db` | Luffy 独立库 |
| `backend/uploads/skus/` | 用户上传商品 SKU 原图 |
| `backend/uploads/models/` | 模特参考图 |
| `backend/uploads/backgrounds/` | 场景背景图 |
| `backend/uploads/references/` | 详情/主图模仿对象 |
| `backend/uploads/dance/` | Seedance 跳舞任务输入 |
| `backend/outputs/gen_*.png` | 图像生成产物 |
| `backend/outputs/audio/{task_id}/` | (Phase 2 预留)TTS 音频 |
| `backend/outputs/segments/{task_id}/` | (Phase 3 预留)视频片段 |
| `backend/outputs/videos/{task_id}/final.mp4` | (Phase 4 预留)最终成片 |
| `backend/assets/dances/*.mp4` | 舞蹈模板素材 |
| `backend/assets/fonts/` | 中文字体(msyhbd/simhei/SmileySans/ZCOOLKuaiLe)|

上传安全:
- `routers/upload.py`:10MB 上限,扩展名白名单 `.jpg/.jpeg/.png/.webp/.gif/.bmp`,MIME 必须 `image/*`,文件名重写为 `uuid4()`
- `backend/utils/path_safety.py`:`safe_join` 用 `realpath` + `commonpath` 严格判 root 下,任何 traversal/`..`/绝对路径/symlink 越界都返回 None。所有读 SKU/参考图/模特图都走它

自动清理:**只在 lifespan 启动时跑一次**,`os.walk` 递归 outputs/uploads,`mtime < now - 7天` 删除,跳过 `.gitkeep`。长跑实例靠 `systemctl restart` 触发清理。

---

## 12. 通知 / 监控

- **飞书 webhook**:`services/notification_service.py`,卡片消息模板 `interactive`,`notify_task_complete/failed/alert/info`。全局异常 handler 每次 5xx 时尝试发一条。`check_failure_rate` 失败率 ≥ 阈值 且 count ≥ 最少数才告警。
- **`/api/health`**:只看本地 env(image_configured / qwen_configured / feishu_configured / seedance_configured),不发外部请求。
- **`/api/metrics`**:`utils/logging_utils.performance_monitor.get_all_stats()`,跨进程不持久。
- **`/api/probe`**:`/status/image/chat/vision/pipeline` 5 端点,`/pipeline` 真跑反推→生图→质检三步串。

---

## 13. 半成品 / 死代码 / 历史包袱

记录这些是为了避免误踩或重复造轮子:

| 位置 | 现象 | 备注 |
|---|---|---|
| `TaskForm.tsx:233-267` | 整段"主图专属策略"被 `{false && ...}` 包住 | 半成品 |
| `Sidebar.tsx:21,126-128` | `favOnly` checkbox 有 state 但未参与过滤 | 半成品 |
| `KeyboardShortcuts.tsx` | 文件存在但 `/ecom` 未引入 | 历史结构 |
| `NewTaskDialog.tsx` | 文件存在但无人 import | 已被 TaskForm 替代 |
| `TopBar.tsx:27-34` | 用户手册/咨询按钮没挂 onClick | 占位 |
| `frontend/README.md` | 仍是 create-next-app 默认模板 | 没更新 |
| `backend/ecom_v2.db` | 0 字节空文件 | 遗留 |
| `routers/`(v1)| upload + metrics 还在用,其它都迁到 routers_v2 | 不要往 v1 加新东西 |
| `services/notification_service.py` | 老 services 目录,但被多处引用 | 不动 |
| `MUAPI_API_KEY=your_muapi_key_here` | `.env` 里是占位符,代码无引用 | 残留 |
| `routers_v2/video.py /api/video/templates` | 后端实现了,前端 `listDanceTemplates` 导出了,但 VideoPanel 没用 | 等 Phase 3 用 |
| `.env.example` | 内容陈旧,只列 Gemini/VOLC,没写 OPENAI/QWEN | 应补 |

---

## 14. 文档与约束

| 文件 | 作用 |
|---|---|
| `CLAUDE.md`(根) | 项目当前架构权威来源:routers_v2 / services_v2 是主链路,旧 routers / services 已废弃。任务流程、三类型差异、当前事实全在这 |
| `AGENTS.md`(根) | 英文版工程概览,面向其他 AI agent |
| `frontend/AGENTS.md` | ⚠️ "This is NOT the Next.js you know" — 改前先查 `node_modules/next/dist/docs/` |
| `frontend/CLAUDE.md` | 仅 `@AGENTS.md` 引用 |
| `JOURNAL.md` | 由 `.claude/session_journal.sh` 在 Stop hook 自动追加。每条:时间戳、最近 commit、本会话改动文件、未提交改动。限 3000 行 |
| `.claude/settings.local.json` | hooks:**SessionStart**(打项目状态/前端构建/后端健康/JOURNAL 顶 20 行)、**Stop**(写 journal)、**UserPromptSubmit**(关键词 hint)、**PreToolUse**(改前端时提醒查 context7)、**PostToolUse**(`.py` 自动 `py_compile` 校验 / git commit 前扫密钥)。**permissions.allow** 白名单常用命令免提示 |
| `.claude/plans/shimmying-twirling-flamingo.md` | 当前活跃 plan:视频 Pipeline 升级分阶段(Phase 1 已实施) |

---

## 15. 关键约束与陷阱(给后续维护者)

1. **路径以代码为准**:routers_v2 / services_v2 是当前真相,旧 routers/ services/ 不要往里加东西
2. **数据库迁移只能加列不能删列**(`_add_column_if_missing` 模式)。要重命名/删列必须手写 ALTER 或重建
3. **任务并发的真正限流**在 `image_service._sem`(默认 3),不在 task 级
4. **僵尸任务回滚**只针对 `generating` 状态,刷新后 video → failed,其它 → confirmed
5. **frontend/out 是产物**,不要直接 commit;由 deploy 脚本本地 build 后上传
6. **公网部署前端**:必须先 `npm run build` 完整本地产物,再走 `deploy-to-server.sh` 同步,**不要在服务器上 build**(没装 node)
7. **`apiUrl()` 重写 127.0.0.1**:DB 里历史任务存了 `http://127.0.0.1:8000/...` 绝对路径,公网访问会触发 Mixed Content,这个重写不能删
8. **变更 hero/detail/replica 的 prompt** 要看 `prompt_builder.py` + `tests/test_prompt_builder.py`,有快照测
9. **生产密钥**:`/etc/ecom-image-optimizer/.env`,不在仓库
10. **图像主路径是 gpt-image-2**,不是 Gemini。文档里如果看到提 GEMINI_API_KEY 的多半是过期描述
11. **视频任务和图片任务共用 Task 表**,但状态机更短(无 collecting/planning/confirmed,直接 generating → done/failed)
12. **Luffy 子模块独立数据库**,和主业务零耦合,改一边时不要顺手改另一边
13. **starlette-admin 后台**仅限 `role=='owner'`,普通用户登 `/admin` 也会被拒
14. **JOURNAL.md 是会话产物**,看上下文很有用,但不要用它来记长期决策(用 CLAUDE.md / docs)

---

## 16. 接下来可能的优化方向

(只是列举,具体优先级看业务侧需求)

- **视频 Phase 2-4**:LLM 脚本/分镜 + CosyVoice 时间戳 TTS + 多片段并发 + VLM 质检 + FFmpeg 混剪。详见 `.claude/plans/shimmying-twirling-flamingo.md`
- **Agent for video task**:复用 `agent_orchestrator` 的 readiness/plan/confirm 模式,让视频也进 collecting 阶段收集卖点
- **任务复制成视频**:已有详情/主图任务一键派生视频任务(共享 product_info)
- **数据迁移工具**:`_add_column_if_missing` 不够时,引入 alembic 或写自定义 migration runner
- **prompt 拆文件**:`prompt_builder.py` 单文件 1100+ 行,按业务拆 `prompts/{hero,detail,replica,video,agent}.py` 更易维护
- **frontend 死代码清理**:TaskForm 的 `{false && ...}`、Sidebar 的 favOnly、NewTaskDialog 等
- **luffy 集成度**:把"图片生成完 → 自动派单到 luffy 上架"做成一键流程
- **测试覆盖**:目前 vitest 仅 api / store 轻覆盖,后端只有 prompt_builder snapshot 测;关键 retry cascade、QC 闭环、auth 路径值得加测
