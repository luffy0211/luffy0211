# CODE MAP — Jvlang 商品分发系统

> 维护状态：部分过期，仅作历史架构参考。
>
> 本文件最后系统整理时间为 2026-05-13。当前仓库的路由、模型、Agent RPC、平台监控和已验证保护链路已经继续演进，具体数量和文件列表可能与本文不一致。
>
> 当前主线理解请优先查看：
> - `README.md`
> - `AGENTS.md`
> - `CLAUDE.md`
> - `docs/codebase-recon-report.md`
> - `backend/main.py`
> - `backend/jvlang/router.py`
> - `backend/jvlang/models.py`
>
> 修改具体功能前，以当前源码、测试和近期 Git 历史为准。

> 最后更新：2026-05-13 | 已完成三轮代码整理

---

## 一、总体架构：三层一总线

```
┌──────────────────────────────────────────────────────────────┐
│                      用户 (浏览器)                             │
│                  https://jvlangai.com                         │
└──────────────────────────┬───────────────────────────────────┘
                           │ HTTP/SSE/WebSocket
                           ▼
┌──────────────────────────────────────────────────────────────┐
│              BACKEND (FastAPI @ ECS 47.118.16.115)            │
│  main.py → router.py → 15 个子路由 → services → database      │
│                      ↓ WebSocket                              │
│              agent_registry.py (Agent 连接池)                  │
└──────────────────────────┬───────────────────────────────────┘
                           │ WebSocket (JSON-RPC)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│            AGENT (jvlang-agent.exe @ 本地 Windows)             │
│  agent_main.py → 9个RPC方法 → crawler/uploader/login          │
│              Playwright 操控 Edge 浏览器                        │
└──────────────────────────────────────────────────────────────┘
```

**核心逻辑**：用户在 Web 前端下发任务 → 后端存 DB、通过 WebSocket 向 Agent 发 JSON-RPC 指令 → Agent 在本地用 Playwright 操控浏览器完成爬虫/上架/登录 → 结果回写后端 DB、OSS 存储图片。

---

## 二、后端完整代码地图

### 2.1 入口层（2 个文件）

```
backend/
├── main.py                          ← uvicorn 入口 (uvicorn main:app)
└── jvlang/
    ├── start.py                     ← 开发用启动器
    └── router.py                    ← 聚合 15 个子路由, 挂载到 /api/jvlang
```

**`backend/main.py`** — FastAPI 应用工厂。启动时依次：init_db() 建表+migration → 启动 APScheduler → 注册风控定时任务 → `mount("/api/jvlang", router)`。

**`jvlang/router.py`** — 路由聚合器。将 15 个子 router 统一挂载：

| 前缀 | 模块 | 功能 |
|------|------|------|
| `/auth` | `routers/auth` | 注册/登录/验证/刷新/JWT |
| `/dashboard` | `routers/dashboard` | 统计卡片+活动时间线 |
| `/products` | `routers/products` | 商品 CRUD + 图片服务 |
| `/tasks` | `routers/tasks` | 采集/上架/导出任务 CRUD |
| `/platforms` | `routers/platforms` | 平台列表+登录/登出触发 |
| `/agent` | `routers/agent` | Agent WS + SSE事件 + 版本 |
| `/devices` | `routers/devices` | 设备配对(6位码注册/绑定) |
| `/users` | `routers/users` | 管理员用户管理 |
| `/notes` | `routers/notes` | 小红书笔记发布+历史 |
| `/shop-accounts` | `routers/shop_accounts` | 多账号管理 |
| `/pricing` | `routers/pricing` | 定价规则 CRUD |
| `/ai` | `routers/ai` | AI标题优化 |
| `/selection` | `routers/selection` | 3e3e 选品任务 CRUD |
| `/notify` | `routers/notify` | SSE 通知流 |
| `/kpi` | `routers/kpi` | 效率/营收/平台健康 KPI |
| `/monitor` | `routers/monitor` | 风控审计/日批/热品/下架 |

---

### 2.2 数据模型层（2 个文件）

```
jvlang/
├── database.py                      ← SQLAlchemy 异步引擎 + init_db + migration
└── models.py                        ← 15 个 ORM 模型
```

**`database.py`** 核心：
- 引擎：`sqlite+aiosqlite:///../data.db`
- `init_db()` → `create_all()` → `_migrate_db()` (加缺失列) → `_migrate_luffy_users()` → seed Platform 表
- `get_db()` — FastAPI Depends，yield AsyncSession
- 首个注册用户自动 admin

**`models.py`** 15 张表（完整列表）：

| 表名 | 模型 | 核心字段 |
|------|------|---------|
| `jvlang_users` | `User` | username, password_hash, email, role, lockout |
| `device_pairs` | `DevicePair` | code, agent_id, agent_token, user_id, bound |
| `products` | `Product` | title, price, style, color, material, main_images, oss_image_urls, source, status |
| `tasks` | `Task` | type(crawl/upload/tracking-export/after-sale-query), status, schedule_type, cron_expr, config_json |
| `task_items` | `TaskItem` | task_id, product_id, platform, url, status, error_msg |
| `platforms` | `Platform` | name, code, login_active |
| `shop_accounts` | `ShopAccount` | user_id, platform_code, account_name |
| `pricing_rules` | `PricingRule` | platform_code, profit_rate, fee_rate, return_rate, shipping_cost |
| `pending_registrations` | `PendingRegistration` | username, email, password_hash, verification_code |
| `selection_tasks` | `SelectionTask` | status, progress_pct, result_json |
| `selection_candidates` | `SelectionCandidate` | 20+字段：source, cost_price, season, sales_7d |
| `selection_scores` | `SelectionScore` | 8维打分 + ai_reasoning |
| `selection_trends` | `SelectionTrend` | snapshot_date, sales_data |
| `selection_picks` | `SelectionPick` | user 选定要分发的候选品 |
| `childwear_taxonomy` | `ChildwearTaxonomy` | category, season, age_range, safety_class |
| `sales_snapshots` | `SalesSnapshot` | sales_7d, sales_30d, stock |

---

### 2.3 服务层（18 个文件）

```
jvlang/services/
├── crawler_service.py          ← URL → 来源识别 + 单URL采集调度
├── uploader_service.py         ← 上架编排：构建item_dict → 按平台分组 → 调用上传器
├── task_executor.py            ← 后台任务执行引擎 (_run_crawl/_run_upload/_run_tracking)
├── scheduler_service.py        ← APScheduler 封装 (schedule_once/schedule_cron)
├── note_pipeline.py            ← 小红书笔记 3 步管线 (准备→AI生成→Agent发布)
├── notify_service.py           ← 双通道通知：SSE 订阅 + 飞书 Webhook
├── pricing.py                  ← 按尺码固定定价 (90cm→19.9, 100cm→29.9, 110-140→39.9)
├── content_publisher.py        ← 内容发布 (抖店+拼多多, ffmpeg图转视频)
├── content_scheduler.py        ← 内容排期 (黄金时段, 跨平台错开2h)
├── risk_monitor.py             ← 风控：登录态/频率/验证码/店铺上限检查
├── sales_monitor.py            ← 销量抓取+快照持久化 (抖店已实现, 小红书/拼多多骨架)
├── hot_product_service.py      ← 热品识别 (7天>=100单) + 通知+排产
├── delist_service.py           ← 下架逻辑 (<100单/7天) + 30天后归档
├── dispatch_fallback.py        ← 3e3e 发货兜底 (TODO)
├── shop_dispatcher.py          ← 多店铺商品池分配
│
└── selection/                  ← AI选品流水线 (12个文件)
    ├── runner.py               ← 选品任务执行器 (Agent RPC -> DB -> OSS)
    ├── dispatcher.py           ← 云端+Agent 并行采集调度
    ├── scorer.py               ← 8维加权打分 + LLM pipeline
    ├── normalizer.py           ← 数据清洗 (价格/季节/安全/年龄)
    ├── llm_pipeline.py         ← LLM 评分流水线
    ├── image_phash.py          ← 图片去重 (感知哈希)
    ├── profit_calc.py          ← 利润计算
    ├── quality_guard.py        ← 质量门槛
    ├── return_risk_calc.py     ← 退货风险计算
    ├── season_calc.py          ← 季节性计算
    ├── pick_handler.py         ← 用户挑选处理
    ├── pick_refetcher.py       ← 挑选品重新抓取
    ├── cache.py / cost_monitor.py / gc.py / trend_collector.py
    └── crawler_orchestrator.py ← (骨架，待实现)
```

**服务层依赖关系**（关键链路）：

```
task_executor --> agent_registry (RPC调用Agent)
              --> crawler_service / uploader_service
scheduler_service --> task_executor
notify_service --> httpx (飞书)
risk_monitor --> scheduler_service + notify_service
hot_product_service --> notify_service + content_scheduler
sales_monitor --> models + utils.browser
selection/runner --> agent_registry + database + oss_upload + normalizer
selection/dispatcher --> agent_registry + scorer
```

---

### 2.4 爬虫模块（2 个文件）

```
jvlang/crawler/
├── tmall_crawler.py           ← TMall/淘宝 Playwright 爬虫
└── 3e3e.py                    ← 3e3e 同步 Playwright 爬虫
```

- **`tmall_crawler.py`**：`run_crawler()` 批量爬，`crawl_single_product()` 单商品爬，`extract_params()` 提取参数。`crawler_service.py` 复用其 `extract_params` 消除重复代码。
- **`3e3e.py`**：`crawl_3e3e_product(url)` + `login_and_save_state()` + `download_images()` + `write_to_excel()`

---

### 2.5 上传器模块（7 个文件）

```
jvlang/uploader/
├── WX.py                      ← 微信小店 (Shadow DOM, Excel解析)
├── doudian_uploader.py        ← 抖店 (登录检查, 图片上传, 表单填写)
├── xiaohongshu_uploader.py    ← 小红书 (select-files-wrapper)
├── pinduoduo_uploader.py      ← 拼多多 (限速: 20/天, 30-60s延迟, 引用apply_pricing)
├── qianniu_uploader.py        ← 千牛/淘宝卖家 (human_type() 反检测打字)
├── shipinhao_uploader.py      ← 视频号小店 (Shadow DOM JS求值)
└── xhs_note_publisher.py      ← 小红书笔记发布 (3:4裁切, EXIF注入, creator.xiaohongshu.com)
```

**统一接口**：每个上传器 export `process_single_item(page, item_dict, idx)`，由 `uploader_service.py` 统一调用。

---

### 2.6 登录模块（8 个文件）

```
jvlang/login/
├── taobao_login.py            ← login.taobao.com
├── doudian_login.py           ← fxg.jinritemai.com
├── xiaohongshu_login.py       ← ark.xiaohongshu.com
├── xhs_note_login.py          ← creator.xiaohongshu.com
├── pinduoduo_login.py         ← mms.pinduoduo.com
├── qianniu_login.py           ← item.upload.taobao.com
├── shipinhao_login.py         ← channels.weixin.qq.com
└── e3e3_login.py              ← www.3e3e.cn
```

**统一接口**：每个 login 模块 export `login_and_save_state(account_name=None)`，启动浏览器->导航到登录页->等待用户扫码->保存 `storage_state` JSON。支持多账号（独立 state 文件）。

---

### 2.7 AI 模块（6 个文件 + 5 个 prompt）

```
jvlang/ai/
├── __init__.py                ← re-export 所有 AI 能力
├── api_client.py              ← OpenAI 兼容 API (urllib): chat() + chat_vision() + parse_json()
├── llm_router.py              ← 多模型路由器 (Doubao/DeepSeek/Qwen-VL, 自动fallback)
├── title_optimizer.py         ← 视觉标题优化 (按平台风格: 小红书种草/抖音口语/微信朴实/千牛SEO)
├── note_copywriter.py         ← 小红书笔记生成 (店主人设, few-shot, 违禁词过滤)
├── scene_composer.py          ← AI 场景合成 (15种pose库)
├── virtual_tryon.py           ← AI 虚拟试穿
├── image_utils.py             ← 图片裁切 (crop_to_3x4 1080x1440)
└── prompts/selection/         ← 选品策略 Prompt
    ├── common.py / blue_ocean.py / new_arrival.py / profit.py / season.py / trend.py
```

**模型配置**：
- 主模型：`doubao-1-5-pro-32k-250115`
- 验证模型：`deepseek-chat`
- 视觉模型：`qwen3-vl-plus`
- API 基座：SiliconFlow

---

### 2.8 Agent 系统（2 个核心文件）

```
jvlang/
├── agent_main.py              ← 桌面 Agent (PyInstaller -> jvlang-agent.exe)
├── agent_registry.py          ← 服务端 Agent 注册中心
├── agent_scripts/             ← Agent 专属脚本 (PyInstaller 打包)
│   ├── txt33.py               ← 3e3e 批量列表+详情爬虫
│   └── txt33update.py         ← 3e3e 上架变体 (importlib 动态加载)
└── jvlang-agent.spec          ← PyInstaller 打包配置
```

**`agent_main.py`** — 运行在 Windows 桌面的 Agent 程序：

**启动流程**：读 VERSION -> 加载 .env -> 设备配对(6位码) -> WebSocket 长连接 -> 等待 RPC 调用

**9 个 RPC 方法**：

| 方法 | Handler | 功能 |
|------|---------|------|
| `crawl_url` | `rpc_crawl_url` | 爬取单个商品 URL |
| `3e3e_selection` | `rpc_3e3e_selection` | 3e3e 批量选品 (最多800个, 10并发) |
| `upload_batch` | `rpc_upload_batch` | 批量上架到指定平台 |
| `login` | `rpc_login` | 启动平台登录 |
| `get_login_status` | `rpc_get_login_status` | 检查各平台 state 文件是否存在 |
| `tracking_export` | `rpc_tracking_export` | 抖店物流单号导出 |
| `after_sale_query` | `rpc_after_sale_query` | 抖店售后工作台查询 |
| `logout` | `rpc_logout` | 删除 state 文件 |
| `publish_note` | `rpc_publish_note` | 小红书笔记发布 |

**自动更新**：检查 `/agent/version` -> 下载新 exe -> 写 `updater.bat` -> 替换自身

**`agent_registry.py`** — 运行在 ECS 服务端的 Agent 管理器：

- `AgentConnection`：每个 Agent 一个实例，持有 WebSocket + pending futures + request_id
- `AgentRegistry`：agent_id -> AgentConnection 字典，`call()` 发 JSON-RPC 并等 Future
- `event_bus`：Agent 推送事件 -> 按 user_id 分发到 SSE subscribers

---

### 2.9 工具层（5 个文件）

```
jvlang/utils/
├── browser.py                 ← Playwright 浏览器单例 (BrowserSession)
├── image.py                   ← 图片下载/裁切 (download_images_batch)
├── excel.py                   ← Excel 读写 (read_urls/read_upload_data/write_product_data)
├── logger.py                  ← 日志 (console + file, 容错 PermissionError)
├── oss_upload.py              ← 阿里云 OSS (upload_first_image, cleanup_old_images)
```

**`browser.py`** 是底层依赖——几乎所有 crawler/uploader/login 都引用它。`BrowserSession` 管理持久化 Edge profile (`%LOCALAPPDATA%\Jvlang\edge-profile`)。

---

### 2.10 后端完整依赖图

```
                         main.py
                           │
                    jvlang/router.py
                    (挂载 16 个子路由)
                           │
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                  ▼
   routers/auth      routers/tasks      routers/products
   routers/agent     routers/selection  ...共16个
         │                 │                  │
         └─────────────────┼─────────────────┘
                           ▼
                    services/ 层
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                  ▼
  task_executor    crawler_service   uploader_service
  note_pipeline    notify_service    pricing
  selection/*      scheduler_service  risk_monitor
         │                 │                  │
         └─────────────────┼─────────────────┘
                           ▼
                   agent_registry.py
                   (向 Agent 发 JSON-RPC)
╔══════════════════════════════════════════════════════╗
                           │ WebSocket
                           ▼
                    agent_main.py
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                  ▼
   crawler/           uploader/           login/
   (tmall, 3e3e)      (6个平台)           (8个平台)
         │                 │                  │
         └─────────────────┼─────────────────┘
                           ▼
                   utils/browser.py
                   (Playwright Edge 单例)
```

---

## 三、前端完整代码地图

### 3.1 路由页面树（14 个页面）

```
src/app/
├── layout.tsx                    ← 根 Layout (metadata + ErrorBoundary + Toaster)
├── globals.css                   ← 605行: Tailwind 4 + shadcn/ui主题 + 叮当风CSS体系
│
└── jvlang/
    ├── layout.tsx                ← Jvlang 壳 Layout (auth guard + 顶部导航栏)
    ├── page.tsx                  ← /jvlang 主页 (TasksPage: 5个Tab)
    │
    ├── dashboard/page.tsx        ← /jvlang/dashboard
    ├── accounts/page.tsx         ← /jvlang/accounts
    ├── workflow/page.tsx         ← /jvlang/workflow (70行编排 + 4个Step组件)
    ├── kpi/page.tsx              ← /jvlang/kpi
    ├── monitor/page.tsx          ← /jvlang/monitor
    ├── notifications/page.tsx    ← /jvlang/notifications
    ├── login/page.tsx            ← /jvlang/login (独立登录页)
    ├── platforms/page.tsx        ← /jvlang/platforms (设备管理)
    ├── products/page.tsx         ← /jvlang/products
    ├── users/page.tsx            ← /jvlang/users (管理员)
    ├── notes/page.tsx            ← /jvlang/notes
    │
    └── selection/
        ├── page.tsx              ← /jvlang/selection (选品任务列表)
        └── [taskId]/
            ├── page.tsx          ← /jvlang/selection/[taskId]
            └── detail.tsx        ← 详情组件
```

### 3.2 组件清单（16 个页面组件 + 4 个 workflow Step + 1 个 selection 子组件）

```
src/components/
├── ErrorBoundary.tsx              ← React Error Boundary (全局兜底)

└── jvlang/
    ├── TasksPage.tsx              ← 主页: 5 Tab 切换 (选品/采集/上架/售后/发布)
    ├── LoginForm.tsx              ← 登录/注册/验证/忘记密码 多态表单
    ├── Dashboard.tsx              ← 统计卡片 + 活动时间线
    ├── TaskTable.tsx              ← 通用任务表格 (checkbox, 展开子项, 自动轮询)
    ├── CrawlPanel.tsx             ← 采集面板 (URL输入 + TaskTable + PlatformLoginBar)
    ├── UploadPanel.tsx            ← 上架面板 (Products组件 + TaskTable + PlatformLoginBar)
    ├── AfterSalesPanel.tsx        ← 售后面板 (物流导出 + 退款查询 + 店铺管理)
    ├── Products.tsx               ← 商品表格 (搜索/过滤/批量操作/发布/定价/AI标题)
    ├── Platforms.tsx              ← 设备管理 (Agent状态 + 配对码 + 下载)
    ├── Accounts.tsx               ← 多平台店铺账号管理 (登录/登出/QR轮询)
    ├── Notes.tsx                  ← 小红书笔记发布 (登录 + 表单 + 发布/预览 + 历史)
    ├── MonitorPanel.tsx           ← 风控面板 (审计 + 日批 + 热品 + 下架候选)
    ├── KpiDashboard.tsx           ← KPI 仪表盘 (效率/营收/平台健康)
    ├── NotificationCenter.tsx     ← 通知中心 (SSE + 暂停/恢复 + 5种事件类型)
    ├── Users.tsx                  ← 用户管理 (admin)
    ├── PlatformLoginBar.tsx       ← 横向平台登录状态条 (Agent状态 + QR登录)
    │
    ├── workflow/
    │   ├── StepSelection.tsx      ← 选品步骤 (从 page.tsx 提取)
    │   ├── StepReview.tsx         ← 审核步骤 (含内联 ProductDetailModal)
    │   ├── StepUpload.tsx         ← 上架步骤 (抖店)
    │   └── StepMonitor.tsx        ← 监控步骤 (热品/下架/在售)
    │
    └── selection/
        └── SelectionPanel.tsx     ← 3e3e 选品任务列表 (关联 PlatformLoginBar)
```

### 3.3 前端 lib 层（5 个文件）

```
src/lib/
├── jvlang-api.ts                 ← 核心 API 层 (467行)
│   ├── apiUrl() + req<T>() + auth 自动刷新
│   ├── 15 个 TypeScript 类型 (Product, Task, UserInfo)
│   └── 40+ 个 API 函数
├── utils.ts                      ← cn() 工具 (clsx + tailwind-merge)
├── hooks.ts                      ← useCheckboxSelection() + usePolling()
├── toast.ts                      ← Sonner toast 封装
└── task-utils.tsx                ← statusBadge() 状态徽章
```

**组件->API 依赖**：所有组件都 import `@/lib/jvlang-api`，没有例外。

### 3.4 前端设计系统：叮当风 CSS

`globals.css` 定义了完整的自定义设计系统（叮当风 CSS）：

- **主色**：`--dd-primary: #4158d0`, `--dd-secondary: #c850c0`, `--dd-accent: #756aff`
- **渐变色**：`linear-gradient(135deg, #4158d0, #756aff 48%, #c850c0)`
- **30+ 工具类**：`dd-btn-primary`, `dd-button`, `dd-card`, `dd-input`, `dd-table`, `dd-modal`, `dd-tabs`, `dd-badge-*`, `dd-sidebar-item`, `dd-floor-card`, `dd-chat-bubble-*` 等
- **字体**：ZCOOL KuaiLe (站酷快乐体)

---

## 四、根目录文件速查

### 4.1 文档（10 个）

| 文件 | 内容 |
|------|------|
| `CLAUDE.md` | 项目主配置：文件所有权规则 + 架构 + API速查 + 开发命令 |
| `AGENTS.md` | Agent 架构简介 |
| `README.md` | 项目 README：完整系统描述 |
| `STATUS.md` | 项目状态 (2026-04-24)：P0/P1/P2 优先级 |
| `AUDIT.md` | 安全审计清单 (36项，均未勾选) |
| `COLLAB.md` | 两人协作指南 |
| `DRIFT_REDUCTION.md` | 图片生成漂移减少策略 |
| `OPTIMIZATION_SUMMARY.md` | 性能优化汇总 |
| `JOURNAL.md` | 自动会话日记 (Stop hook 写入) |
| `CODE_MAP.md` | **本文档** |

### 4.2 业务文档（docs/）

| 文件 | 内容 |
|------|------|
| `docs/战略蓝图.md` | 战略定位：中型童装品牌 AI 升级方案，不做 SaaS |
| `docs/童装运营SOP.md` | 六阶段闭环：选品->上架->内容->监控->决策(保留/下架) |
| `docs/计划书.md` | 技术方案：飞书->调度中心->爬虫/上传器->各平台 |
| `docs/colleague-tasks-selection.md` | jvlang0211 的选品模块任务清单 |

### 4.3 工具脚本

| 文件 | 作用 |
|------|------|
| `upload_agent.py` | 上传 jvlang-agent.exe 到 OSS |
| `start_agent_local.bat` | 本地启动 Agent 脚本 |
| `logs.ps1` | 查看远程日志的 PowerShell |

### 4.4 Skills（5 个自定义技能）

| Skill | 触发词 | 功能 |
|-------|--------|------|
| `ecom-status` | 状态/status/健康检查 | 系统健康检查 |
| `ecom-deploy` | 发布/上线/部署 | 完整部署流水线 (git->build->OSS->ECS) |
| `ecom-tunnel` | 隧道/tunnel/cpolar | cpolar 公网隧道管理 |
| `ecom-debug` | 诊断/debug/排查 | 常见问题诊断 |
| `git-sync` | 同步/sync/推送 | 安全 git 同步 (stash->pull->pop->push) |

### 4.5 .githooks/

`pre-commit` hook 三项检查：
1. 拦截敏感文件提交 (.env, *.db, state/*.json, .secret_key)
2. 跨边界文件所有权警告 (2EU55 改 luffy 的文件 或反之)
3. 共享文件编辑提醒 (config.py, crawler_service.py, utils/browser.py)

---

## 五、核心业务流程：环环相扣

### 流程 1：商品采集（Crawl）

```
用户在 CrawlPanel 输入 URL
  -> createCrawlTask()  POST /api/jvlang/tasks
  -> routers/tasks.py  写 Task + TaskItem 到 DB
  -> scheduler_service.py  立即/定时触发
  -> task_executor.py  _run_crawl()
  -> agent_registry.call(agent_id, "crawl_url", {url})
      ═══ WebSocket ═══
  -> agent_main.py  rpc_crawl_url()
  -> crawler_service.crawl_single_url()
      -> 识别来源: detect_source(url) -> tmall/taobao/1688/3e3e
      -> 调用对应 crawler (tmall_crawler 或 3e3e.py)
      -> Playwright 浏览器采集 -> 返回 dict
  <- 结果回传 (JSON-RPC response)
  -> task_executor 写入 Product 行
  -> oss_upload.py  上传图片到 OSS
  -> 更新 TaskItem status = done
```

**涉及文件**：`CrawlPanel.tsx` -> `jvlang-api.ts` -> `routers/tasks.py` -> `services/task_executor.py` -> `agent_registry.py` -> `agent_main.py` -> `services/crawler_service.py` -> `crawler/tmall_crawler.py`(或 `crawler/3e3e.py`) -> `utils/browser.py` -> `utils/oss_upload.py`

### 流程 2：商品上架（Upload）

```
用户在 UploadPanel 或 Products 中选择商品 + 目标平台
  -> createUploadTask()  POST /api/jvlang/tasks
  -> routers/tasks.py  写 Task + TaskItem
  -> task_executor.py  _run_upload()
  -> 按平台分组 items
  -> agent_registry.call(agent_id, "upload_batch", {platform, items})
      ═══ WebSocket ═══
  -> agent_main.py  rpc_upload_batch()
  -> uploader_service.run_upload_batch()
      -> 启动浏览器 (BrowserSession)
      -> 恢复登录态 (storage_state JSON)
      -> 调用平台上传器 process_single_item() 逐个上架
      -> 图片上传、表单填写、提交
  <- 结果回传
  -> 更新 TaskItem status
```

**涉及文件**：`UploadPanel.tsx` / `Products.tsx` -> `jvlang-api.ts` -> `routers/tasks.py` -> `services/task_executor.py` -> `agent_registry.py` -> `agent_main.py` -> `services/uploader_service.py` -> `uploader/WX.py` / `doudian_uploader.py` / `xiaohongshu_uploader.py` / `pinduoduo_uploader.py` / `qianniu_uploader.py` / `shipinhao_uploader.py` -> `utils/browser.py`

### 流程 3：AI 选品（Selection）

```
用户创建选品任务 (SelectionPanel)
  -> createSelectionTask()  POST /api/jvlang/selection
  -> routers/selection.py -> services/selection/runner.py
  -> agent_registry.call(agent_id, "3e3e_selection", {max_items: 800})
      ═══ WebSocket ═══
  -> agent_main.py  rpc_3e3e_selection()
      -> 遍历 3e3e 列表页 (HTTP) -> 提取详情链接
      -> 10 并发 Playwright 抓取详情
      -> 下载图片 -> 返回数据
  <- 大量候选品数据回传
  -> normalizer.py  数据清洗
  -> scorer.py  8维打分 (各策略: trend/blue_ocean/profit/season/new_arrival)
      -> llm_pipeline.py  LLM 评分
      -> image_phash.py  图片去重
      -> profit_calc.py / return_risk_calc.py / season_calc.py
  -> 写入 selection_candidates + selection_scores
  -> 用户审核挑选 (workflow/page.tsx 或 selection/[taskId]/page.tsx)
      -> pick_handler.py  记录 pick
  -> 分发: shop_dispatcher.py  分配到各店铺
```

**涉及文件**：`SelectionPanel.tsx` -> `jvlang-api.ts` -> `routers/selection.py` -> `services/selection/runner.py` -> `agent_registry.py` -> `agent_main.py` -> `agent_scripts/txt33.py` -> `services/selection/normalizer.py` -> `scorer.py` -> `llm_pipeline.py` -> `image_phash.py` -> `profit_calc.py` -> `return_risk_calc.py` -> `season_calc.py` -> `pick_handler.py` -> `shop_dispatcher.py`

### 流程 4：内容发布（Content）

```
商品上架后触发或手动触发
  -> content_scheduler.py  排期 (黄金时段 + 跨平台2h间隔)
  -> content_publisher.py  生成内容 (图文+视频)
      -> ai/note_copywriter.py  生成小红书笔记 (标题+正文+标签)
      -> ai/scene_composer.py  生成场景图
      -> make_video_from_images()  ffmpeg 图转视频
  -> note_pipeline.py  3步管线
      Step1: 准备商品数据+图路径
      Step2: AI 生成内容
      Step3: Agent RPC "publish_note" -> xhs_note_publisher.py
```

**涉及文件**：`Notes.tsx` / `content_scheduler.py` -> `note_pipeline.py` -> `ai/note_copywriter.py` + `ai/scene_composer.py` -> `agent_main.py` -> `uploader/xhs_note_publisher.py` -> `ai/image_utils.py`

### 流程 5：监控与决策（Monitor）

```
scheduler_service  定时触发 (每30min/1h/6h)
  -> risk_monitor.py  登录态/频率/验证码/店铺上限检查
  -> sales_monitor.py  抓取各平台销量 -> 写 SalesSnapshot
  -> hot_product_service.py  扫描 7天>=100单 -> 热品通知+排产
  -> delist_service.py  7天<100单 -> 下架+通知+30天归档
  -> dispatch_fallback.py  检查预售后超时订单 -> 3e3e 兜底
```

**涉及文件**：`services/risk_monitor.py` -> `services/sales_monitor.py` -> `services/hot_product_service.py` -> `services/delist_service.py` -> `services/notify_service.py` -> `MonitorPanel.tsx` / `NotificationCenter.tsx`

---

## 六、文件所有权速查

### 2EU55（你）的域 -- 自由编辑

```
frontend/src/                    (全部前端)
backend/main.py
backend/jvlang/router.py
backend/jvlang/routers/          (15个API路由)
backend/jvlang/agent_registry.py
backend/jvlang/models.py
backend/jvlang/database.py
backend/jvlang/limiter.py
backend/jvlang/ai/               (AI模块)
backend/jvlang/services/         (⚠️ 除 crawler_service.py 外)
backend/jvlang/utils/image.py
backend/jvlang/utils/excel.py
backend/jvlang/utils/logger.py
skills/                          (全部skills)
.github/ docs/ README.md JOURNAL.md
```

### jvlang0211 的域 -- 不要修改

```
backend/jvlang/crawler/          (爬虫)
backend/jvlang/uploader/         (上传器)
backend/jvlang/login/            (登录)
backend/jvlang/agent_main.py    (Agent主程序)
```

### 共享文件 -- 改前确认

```
backend/jvlang/config.py
backend/jvlang/services/crawler_service.py
backend/jvlang/utils/browser.py
```

### 保护文件 -- 永不提交

```
.env  frontend/.env.local  *.db
backend/jvlang/state/*.json
backend/.secret_key  .secret_key  .jvlang_token.json
```

---

## 七、两个额外的代码入口

除了主系统外，还有两个独立入口文件：

**`jvlang/main.py`** — CLI 命令行工具（非 Web 服务）：
```bash
python main.py login <platform>
python main.py crawl <platform>
python main.py upload <platform>
```
直接调用 crawler/uploader/login 模块，不经过 Web -> Agent 链路。

**`jvlang/agent_scripts/`** — Agent 专属脚本包（PyInstaller 打包依赖）：
- `txt33.py`：3e3e 批量列表+详情爬虫（被 agent_main 的 `3e3e_selection` RPC 调用）
- `txt33update.py`：3e3e 上架变体（被 agent_main 通过 importlib 动态加载用于抖店上架）
- `txt1.py`：抖店物流单号导出逻辑（保留，agent_main 已内联该逻辑）

---

*本文档覆盖了项目的全部 120+ 个源文件、15 个数据表、14 个前端页面、21 个组件（含 4 个 workflow Step）、6 个上传器、8 个登录模块、5 个 AI 能力、9 个 Agent RPC 方法。更新时请同步修改本文件。*
