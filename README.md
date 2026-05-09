# 巨浪商品分发 — Jvlang

面向国内童装垂直品类的商品采集、AI 选品与多平台分发系统。从 TMall、淘宝、3e3e、抖音精选联盟等平台采集商品数据，通过 AI 智能选品辅助决策，再经由本地 Playwright Agent 自动上架到微信小店、视频号、小红书、抖店、千牛。

## 架构

```
┌─────────────────────────────────────────────────┐
│              浏览器 (前端)                         │
│     Next.js 16 → 静态导出 → FastAPI 直接服务       │
│     /jvlang  /jvlang/dashboard  /jvlang/products     │
│     /jvlang/selection  /jvlang/accounts  /jvlang/notes │
└──────────────────────┬──────────────────────────┘
                       │ HTTP REST + SSE
┌──────────────────────▼──────────────────────────┐
│           FastAPI 后端 (Python)                    │
│  /api/jvlang/auth  /dashboard  /products  /tasks  │
│  /api/jvlang/platforms  /agent  /devices  /users  │
│  /api/jvlang/selection  /ai  /shop-accounts  /pricing │
│                                                  │
│  AI 模块: LLM 选品流水线 · 标题优化 · 笔记文案      │
│  APScheduler 定时调度 │ SQLite (aiosqlite)        │
│  AgentRegistry WebSocket RPC                     │
└──────────────────────┬──────────────────────────┘
                       │ WebSocket (RPC)
┌──────────────────────▼──────────────────────────┐
│      本地 Agent (jvlang-agent.exe)                 │
│  Playwright 浏览器自动化                           │
│  crawl_url · upload_batch · login · heartbeat    │
│  支持多 Agent 同时连接                              │
└─────────────────────────────────────────────────┘
```

- **前端**：Next.js 16 + React 19 + TypeScript，静态导出，FastAPI 直接 serve
- **后端**：FastAPI + aiosqlite + APScheduler
- **AI 模块**：LLM 路由分发（DeepSeek / Claude 等），选品流水线、标题优化、笔记文案生成、虚拟试穿
- **Agent**：Playwright 驱动的 Windows 桌面程序，WebSocket 长连接，JSON-RPC 双向通信
- **部署**：单进程，FastAPI 同时服务 API 和前端静态文件，无需 Node.js 生产环境

## 支持的平台

| 类型 | 平台 | 说明 |
|------|------|------|
| 采集 | 天猫 TMall | URL 正则匹配，自动识别 |
| 采集 | 淘宝 Taobao | 与天猫共用爬虫，不同 auth state |
| 采集 | 3e3e | 独立爬虫，aiohttp 下载图片 |
| 采集 | 1688 | URL 检测后走天猫爬虫逻辑 |
| 数据源 | 抖音精选联盟 | API 数据采集，商品数据齐全 |
| 上架 | 微信小商店 | Shadow DOM 操作，多 SKU 变体 |
| 上架 | 视频号小店 | Shadow DOM，与微信共用后台 |
| 上架 | 小红书 | 多级类目级联选择器 |
| 上架 | 抖店 | AI 标题生成、预售模式、材质解析 |
| 上架 | 千牛卖家中心 | 拟人化输入防检测 |

## 项目结构

```
ecom-image-optimizer/
├── backend/
│   ├── main.py                  # FastAPI 入口，lifespan 初始化 DB + 调度器
│   ├── requirements.prod.txt    # 生产依赖
│   └── jvlang/
│       ├── router.py            # 统一路由 /api/jvlang
│       ├── models.py            # 15 个 SQLAlchemy 模型
│       ├── database.py          # aiosqlite + 表创建 + 种子数据
│       ├── config.py            # 全局配置、选择器、路径、上传映射
│       ├── agent_registry.py    # WebSocket Agent 注册中心 + RPC 调度
│       ├── agent_main.py        # 本地 Agent 入口（PyInstaller → exe）
│       ├── limiter.py           # 限流器
│       ├── routers/             # 14 个路由模块
│       │   ├── auth.py          #   登录/注册/刷新 (PBKDF2 + HMAC token)
│       │   ├── dashboard.py     #   仪表盘统计
│       │   ├── products.py      #   商品 CRUD
│       │   ├── platforms.py     #   平台列表 + 登录触发
│       │   ├── tasks.py         #   任务 CRUD + 调度 (immediate/once/cron)
│       │   ├── agent.py         #   Agent WS + SSE 事件推送
│       │   ├── devices.py       #   设备配对 (6 位码绑定)
│       │   ├── users.py         #   用户管理 (admin)
│       │   ├── selection.py     #   AI 选品任务与结果
│       │   ├── ai.py            #   AI 能力接口 (标题/文案/虚拟试穿)
│       │   ├── shop_accounts.py #   店铺账号管理
│       │   ├── pricing.py       #   定价规则
│       │   └── notes.py         #   笔记管理
│       ├── services/            # 业务逻辑
│       │   ├── crawler_service.py    # URL 识别 → 分发爬虫
│       │   ├── uploader_service.py   # 上架编排 + 参数映射
│       │   ├── task_executor.py      # 任务执行引擎（异步线程）
│       │   ├── scheduler_service.py  # APScheduler 封装
│       │   ├── note_pipeline.py      # 笔记生成流水线
│       │   └── selection/            # 选品服务
│       ├── ai/                  # AI 模块
│       │   ├── llm_router.py         # 多模型路由分发
│       │   ├── title_optimizer.py    # AI 标题优化
│       │   ├── note_copywriter.py    # 笔记文案生成
│       │   ├── scene_composer.py     # 场景图合成
│       │   ├── virtual_tryon.py      # 虚拟试穿
│       │   ├── api_client.py         # LLM API 客户端
│       │   └── prompts/              # Prompt 模板
│       │       └── selection/        # 选品策略 prompts (trend/blue_ocean/profit/season/new_arrival)
│       ├── crawler/             # 采集器
│       │   ├── tmall_crawler.py      # 天猫/淘宝
│       │   └── 3e3e.py               # 3e3e
│       ├── uploader/            # 上架器
│       │   ├── weixin_uploader.py     # 微信小商店 (Shadow DOM)
│       │   ├── shipinhao_uploader.py  # 视频号小店
│       │   ├── xiaohongshu_uploader.py # 小红书
│       │   ├── doudian_uploader.py    # 抖店 (材质解析 + AI标题)
│       │   └── qianniu_uploader.py    # 千牛 (拟人输入)
│       ├── login/               # 各平台登录态管理 (Playwright auth state)
│       └── utils/               # browser · excel · image · logger
├── frontend/
│   └── src/
│       ├── app/jvlang/           # 页面: dashboard, products, platforms, tasks,
│       │                          #   selection, accounts, notes, login, users
│       ├── components/jvlang/    # UI 组件 (20+ 组件)
│       └── lib/jvlang-api.ts     # API 客户端 (TypeScript)
├── skills/                      # Claude Code 自定义技能
├── docs/                        # 项目文档
└── CLAUDE.md                    # Claude 项目指引
```

## 数据模型

| 模型 | 表 | 核心字段 |
|------|-----|---------|
| User | jvlang_users | username, password_hash, role (admin/user) |
| Product | products | title, price, url, style, color, season, material, fabric, safety_level, height, gender, main_images, sku_images, source, status |
| Task | tasks | type (crawl/upload), status, schedule_type (immediate/once/cron), config_json, result_json |
| TaskItem | task_items | task_id, product_id, platform, url, status, error_msg |
| Platform | platforms | name, code, login_active, last_login |
| DevicePair | device_pairs | code (6 位配对码), agent_id, agent_token, bound |
| ShopAccount | shop_accounts | platform, shop_name, account_info, login_state, agent_id |
| PricingRule | pricing_rules | name, platform, rule_type, markup_config |
| SelectionTask | selection_tasks | strategy, status, source, filters, total_candidates |
| SelectionCandidate | selection_candidates | product info, source, scores, picked |
| SelectionScore | selection_scores | score dimensions by strategy |
| SelectionTrend | selection_trends | trend data from external sources |
| SelectionPick | selection_picks | picked products, notes |
| ChildwearTaxonomy | childwear_taxonomy | category tree, age/gender mappings |
| PendingRegistration | pending_registrations | registration approval workflow |

## AI 选品模块

基于 LLM 的多策略商品筛选系统，支持 5 种选品策略：

| 策略 | 说明 |
|------|------|
| 趋势选品 | 基于抖音/电商平台热搜趋势，抓取潜力爆款 |
| 蓝海选品 | 识别竞争低、需求高的品类机会 |
| 利润优先 | 按利润率、客单价筛选高价值商品 |
| 季节适配 | 结合季节和天气数据，推荐应季商品 |
| 新品发掘 | 追踪近期上架、销量快速增长的新品 |

流程：选择策略 → LLM 生成选品计划 → 数据采集（API + Playwright） → 多维度打分 → 人工筛选 → 一键上架。

## 认证体系

**Web UI**：PBKDF2-SHA256 密码哈希（10 万次迭代），HMAC-SHA256 签名 Token，access_token 7 天有效，refresh_token 30 天有效。首个注册用户自动成为 admin。

**Agent**：设备配对码 → 用户在前端 claim → 生成 48 位 hex token → Agent 通过 WebSocket 持有该 token 通信。支持多 Agent 同时连接。

## 任务系统

- **即时任务**：创建后立即在后台线程执行
- **一次性定时**：指定时间执行
- **Cron 周期**：5 字段 cron 表达式，APScheduler 驱动
- **取消**：可取消 pending/running 任务
- **进度推送**：Agent 通过 WebSocket 推送事件 → SSE → 前端实时更新

## 本地开发

```bash
# 后端
cd backend
pip install -r requirements.prod.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 前端
cd frontend
npm install
npm run dev          # http://127.0.0.1:3200

# 前端需要配置 API 地址指向后端
echo "NEXT_PUBLIC_API_URL=http://127.0.0.1:8000" > frontend/.env.local
```

## 部署

生产模式下 FastAPI 直接服务前端静态文件：

```bash
cd frontend && npm run build    # 输出到 frontend/out/
cd ../backend
uvicorn main:app --host 0.0.0.0 --port 8000
# 访问 http://localhost:8000 即是完整应用
```

Agent 打包：

```bash
cd backend/jvlang
build_agent.bat    # PyInstaller → jvlang-agent.exe
```

## 环境变量

| 变量 | 说明 | 默认 |
|------|------|------|
| CORS_ORIGINS | CORS 允许的来源 | * |
| FEISHU_WEBHOOK_URL | 飞书通知 Webhook | - |
| PUBLIC_BASE_URL | 公网地址 | - |
| JVLANG_AGENT_TOKEN | Agent 回退 token | dev-jvlang-agent-token |
