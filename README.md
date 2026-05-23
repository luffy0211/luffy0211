# Jvlang — 童装垂直品类·多平台商品分发系统

面向国内童装品牌方的商品采集、AI 选品与多平台分发工具。从 TMall/淘宝/1688/3e3e/抖音精选联盟采集商品，经 AI 辅助决策后，由本地 Playwright Agent 自动上架到微信小店、视频号、小红书、抖店、千牛。

**定位**：中型童装品牌方的 AI 化升级方案，先服务自家工厂+店铺+直播，再扩展到同行定制陪跑，最后 SaaS 化。

## 架构（v2.0 热更新）

```
┌────────────────────────────────────────────────────────────┐
│  浏览器 (前端)                                                │
│  Next.js 16 + React 19 → 静态导出 → FastAPI 直接 serve        │
│  /jvlang  /dashboard  /products  /selection  /accounts  ...  │
└──────────────────────┬─────────────────────────────────────┘
                       │ HTTP REST + SSE
┌──────────────────────▼─────────────────────────────────────┐
│  ECS 服务器 (jvlangai.com)                                    │
│                                                              │
│  FastAPI 后端          MODULE_RELEASE.json                    │
│  /api/jvlang/*          └─ module_version + SHA256 + URL     │
│                                                              │
│  ┌─────────────────────────────────────────┐                │
│  │ Agent Registry (WebSocket 注册中心)       │                │
│  │  ┌───────┐  ┌───────┐  ┌───────┐       │                │
│  │  │Agent 1│  │Agent 2│  │Agent N│       │                │
│  │  └───┬───┘  └───┬───┘  └───┬───┘       │                │
│  │      │           │           │            │                │
│  │  JSON-RPC over WebSocket                 │                │
│  └──────┼───────────┼───────────┼───────────┘                │
│         │           │           │                              │
│  ┌──────▼───────────▼───────────▼───────────┐                │
│  │ OSS 存储                                  │                │
│  │  jvlang-agent.exe (45MB, 基线包)          │                │
│  │  modules/module-X.Y.Z.zip (125KB, 热更新) │                │
│  └──────────────────────────────────────────┘                │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ 客户本地 Windows PC                                            │
│                                                               │
│  jvlang-agent.exe (PyInstaller, ~45MB)                        │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 基线层 (内置, 极少更新, 3-6个月一次)                       │ │
│  │  agent_main.py  hot_reload.py  utils/  playwright         │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ 热更新层 (启动时从 OSS 下载, ~125KB zip)                   │ │
│  │  config.py  agent_rpc/  uploader/  crawler/              │ │
│  │  login/     services/   ai/          agent_scripts/      │ │
│  ├─────────────────────────────────────────────────────────┤ │
│  │ HotReloadFinder (sys.meta_path[0], 在 FrozenImporter 前)  │ │
│  │ ↳ import 拦截 → 优先从热更新目录加载 .py                  │ │
│  │ ↳ 未命中 → 回退到 FrozenImporter (基线层)                  │ │
│  └─────────────────────────────────────────────────────────┘ │
│                                                               │
│  启动流程:                                                     │
│  1. 启动 EXE (基线代码)                                       │
│  2. 连接 ECS, 拉取 MODULE_RELEASE.json                        │
│  3. SHA256 对比本地 manifest → 不一致则下载新模块 zip          │
│  4. 解压到 %LOCALAPPDATA%/Jvlang/modules/X.Y.Z/               │
│  5. 注册 HotReloadFinder 到 sys.meta_path[0]                  │
│  6. 崩溃保护: 连续 3 次启动失败 → 自动回退到上一个正常版本      │
│  7. 正常运行 → 30 秒后 confirm_alive() 重置崩溃计数器           │
└──────────────────────────────────────────────────────────────┘
```

**关键变化（v2.0 vs v1.x）**：
- **改业务代码不再需要重建 EXE**。改完 crawler/uploader/login → `python build_modules.py` → 125KB zip 上传 OSS → 客户端下次启动自动下载（秒级）
- EXE 重建仅限基线层变更（agent_main.py / hot_reload.py / utils/ / 新增 PyPI 依赖），3-6 月一次
- 双通道隔离：stable（生产）与 beta（测试），互不影响

## 目录结构

```
ecom-image-optimizer/
│
├── backend/                          # 后端 + Agent 代码
│   ├── main.py                       # FastAPI 入口, lifespan 初始化
│   ├── requirements.prod.txt         # 生产依赖
│   ├── data.db                       # 图片服务数据库 (独立)
│   ├── uploads/                      # 用户上传文件 (背景/模特图)
│   │   ├── backgrounds/
│   │   ├── models/
│   │   └── skus/
│   │
│   └── jvlang/                       # ★ 核心模块
│       ├── VERSION                   # Agent 版本号
│       ├── config.py                 # 全局配置 (路径/选择器/登录态映射)
│       ├── database.py               # aiosqlite + 表创建 + 种子数据
│       ├── models.py                 # 15个 SQLAlchemy 数据模型
│       ├── router.py                 # 统一路由 /api/jvlang
│       ├── agent_registry.py         # WS Agent 注册中心 + RPC 调度
│       ├── agent_main.py             # ★ Agent 入口 (PyInstaller→exe)
│       ├── hot_reload.py             # ★ 模块热更新 (HotReloadFinder + 下载 + 崩溃保护)
│       ├── limiter.py                # 限流器
│       ├── start.py                  # dev 模式启动脚本
│       ├── start_agent.bat           # Windows agent 启动脚本
│       ├── build_agent.bat/ps1       # PyInstaller 打包脚本
│       ├── jvlang-agent.spec         # PyInstaller spec
│       ├── sync_token.py             # 多设备 JWT token 同步
│       │
│       ├── routers/                  # API 端点 (17个模块)
│       │   ├── auth.py               #   注册/登录/刷新 (PBKDF2 + HMAC token)
│       │   ├── dashboard.py          #   仪表盘统计
│       │   ├── products.py           #   商品 CRUD + 图片服务
│       │   ├── platforms.py          #   平台列表 + 登录触发
│       │   ├── tasks.py              #   任务 CRUD + 调度
│       │   ├── agent.py              #   Agent WS + 版本API + SSE
│       │   ├── devices.py            #   设备配对 (6位码绑定)
│       │   ├── users.py              #   用户管理 (admin)
│       │   ├── selection.py          #   AI 选品任务与结果
│       │   ├── ai.py                 #   AI 能力接口
│       │   ├── shop_accounts.py      #   店铺账号管理
│       │   ├── pricing.py            #   定价规则
│       │   ├── notes.py              #   笔记管理
│       │   ├── kpi.py                #   KPI 数据
│       │   ├── monitor.py            #   风控监控
│       │   └── notify.py             #   通知推送
│       │
│       ├── agent_rpc/                # Agent 端 RPC 处理器 (热更新层)
│       │   ├── __init__.py           #   RPC_METHODS 注册表
│       │   ├── rpc_crawl_url.py      #   采集商品
│       │   ├── rpc_upload_batch.py   #   上架商品
│       │   ├── rpc_login.py          #   平台登录
│       │   ├── rpc_get_login_status.py # 登录态检测
│       │   ├── rpc_logout.py         #   登出
│       │   ├── rpc_3e3e_selection.py #   3e3e 选品
│       │   ├── rpc_publish_note.py   #   发布笔记
│       │   ├── rpc_tracking_export.py #  物流导出
│       │   ├── rpc_after_sale_query.py # 售后查询
│       │   └── rpc_doudian_monitor.py  # 抖店监控
│       │
│       ├── crawler/                  # 商品采集器 (热更新层)
│       │   ├── tmall_crawler.py      #   天猫/淘宝/1688 通用爬虫
│       │   ├── 3e3e.py               #   3e3e 独立爬虫
│       │   └── doudian_product_crawler.py # 抖店商品爬虫
│       │
│       ├── uploader/                 # 平台上传器 (热更新层)
│       │   ├── weixin_uploader.py    #   微信小商店 (Shadow DOM)
│       │   ├── shipinhao_uploader.py #   视频号小店
│       │   ├── xiaohongshu_uploader.py # 小红书
│       │   ├── doudian_uploader.py   #   抖店 (材质解析+AI标题)
│       │   ├── qianniu_uploader.py   #   千牛卖家中心
│       │   ├── pinduoduo_uploader.py #   拼多多
│       │   └── xhs_note_publisher.py #   小红书笔记发布
│       │
│       ├── login/                    # 登录态管理 (热更新层)
│       │   ├── taobao_login.py       #   淘宝/天猫
│       │   ├── shipinhao_login.py    #   视频号 (独立state)
│       │   ├── xiaohongshu_login.py  #   小红书
│       │   ├── doudian_login.py      #   抖店
│       │   ├── qianniu_login.py      #   千牛
│       │   ├── e3e3_login.py         #   3e3e
│       │   ├── pinduoduo_login.py    #   拼多多
│       │   └── xhs_note_login.py     #   小红书笔记端
│       │
│       ├── services/                 # 业务逻辑 (服务端)
│       │   ├── crawler_service.py    #   URL识别→分发爬虫
│       │   ├── uploader_service.py   #   上架编排+参数映射
│       │   ├── task_executor.py      #   任务执行引擎
│       │   ├── scheduler_service.py  #   APScheduler 封装
│       │   ├── note_pipeline.py      #   笔记生成流水线
│       │   ├── pricing.py            #   定价规则引擎
│       │   ├── product_factory.py    #   商品工厂
│       │   ├── product_matcher.py    #   商品匹配
│       │   ├── risk_monitor.py       #   风控监控
│       │   ├── sales_monitor.py      #   销售监控
│       │   ├── delist_service.py     #   下架服务
│       │   ├── hot_product_service.py #  爆品服务
│       │   ├── notify_service.py     #   通知服务
│       │   ├── content_publisher.py  #   内容发布
│       │   ├── content_scheduler.py  #   内容调度
│       │   ├── dispatch_fallback.py  #   分发回退
│       │   └── selection/            #   选品服务 (normalizer + runner)
│       │
│       ├── ai/                       # AI 模块 (热更新层)
│       │   ├── llm_router.py         #   多模型路由分发
│       │   ├── title_optimizer.py    #   AI 标题优化
│       │   ├── note_copywriter.py    #   笔记文案生成
│       │   ├── scene_composer.py     #   场景图合成
│       │   ├── virtual_tryon.py      #   虚拟试穿
│       │   ├── api_client.py         #   LLM API 客户端
│       │   ├── image_utils.py        #   图片工具
│       │   └── prompts/selection/    #   选品prompt (5种策略)
│       │
│       ├── agent_scripts/            # Agent 侧独立脚本
│       │   ├── txt33.py              #   千牛售后批量退款
│       │   └── test_qianniu_upload.py #  千牛上架测试
│       │
│       ├── utils/                    # 工具 (基线层, 打包进EXE)
│       │   ├── browser.py            #   Playwright 浏览器管理
│       │   ├── logger.py             #   日志
│       │   ├── excel.py              #   Excel 读写
│       │   └── image.py              #   图片处理/上传
│       │
│       ├── anti_detect/              # 反检测脚本
│       ├── state/                    # 登录态 Playwright state JSON
│       ├── tests/                    # 20+ 测试文件
│       ├── dist/                     # PyInstaller 产物
│       └── logs/                     # Agent 日志
│
├── frontend/                         # 前端 (Next.js 16 静态导出)
│   └── src/
│       ├── app/
│       │   ├── layout.tsx            #   根 layout
│       │   └── jvlang/               #   Jvlang 页面
│       │       ├── page.tsx          #     任务管理首页
│       │       ├── layout.tsx        #     Jvlang layout (导航+鉴权)
│       │       ├── dashboard/        #     仪表盘
│       │       ├── products/         #     商品管理
│       │       ├── platforms/        #     平台管理
│       │       ├── selection/        #     AI 选品 (列表+详情)
│       │       ├── workflow/         #     工作流 (采集/选品/审核/上架)
│       │       ├── accounts/         #     店铺账号
│       │       ├── notes/            #     笔记管理
│       │       ├── kpi/              #     KPI 看板
│       │       ├── monitor/          #     风控监控
│       │       ├── login/            #     登录页
│       │       ├── notifications/    #     通知中心
│       │       └── users/            #     用户管理 (admin)
│       ├── components/jvlang/        #   30+ UI 组件
│       │   ├── Dashboard.tsx         #     仪表盘
│       │   ├── Products.tsx          #     商品列表
│       │   ├── TasksPage.tsx         #     任务管理
│       │   ├── CrawlPanel.tsx        #     采集面板
│       │   ├── UploadPanel.tsx       #     上架面板
│       │   ├── PlatformLoginBar.tsx  #     平台登录态
│       │   ├── Platforms.tsx         #     平台管理
│       │   ├── Accounts.tsx          #     店铺账号
│       │   ├── Notes.tsx             #     笔记管理
│       │   ├── TaskTable.tsx         #     任务表格
│       │   ├── KpiDashboard.tsx      #     KPI 看板
│       │   ├── MonitorPanel.tsx      #     风控面板
│       │   ├── AfterSalesPanel.tsx   #     售后面板
│       │   ├── Users.tsx             #     用户管理
│       │   ├── LoginForm.tsx         #     登录表单
│       │   ├── NotificationCenter.tsx #    通知中心
│       │   ├── selection/            #     选品组件
│       │   └── workflow/             #     工作流组件
│       └── lib/
│           ├── jvlang-api.ts         #     API 客户端 (TypeScript)
│           ├── task-utils.tsx        #     任务工具函数
│           ├── toast.ts              #     Toast 通知
│           ├── hooks.ts              #     通用 hooks
│           └── utils.ts              #     通用工具
│
├── build_modules.py                  # ★ 模块热更新打包+部署脚本
├── VERSION                           # 当前版本号 (2.0.0)
├── MODULE_RELEASE.json               # stable 通道模块元数据
├── MODULE_RELEASE_BETA.json          # beta 通道模块元数据
│
├── docs/                             # 项目文档
│   ├── architecture-v2.md            #   v2 架构详细设计
│   ├── 战略蓝图.md                   #   商业战略文档
│   ├── superpowers/specs/            #   设计文档
│   └── superpowers/plans/            #   实现计划
│
├── .githooks/                        # Git hooks
│   └── pre-commit                    # 文件所有权检查
│
├── .github/
│   ├── CODEOWNERS                    # 代码所有者
│   └── workflows/main.yml            # GitHub Actions
│
├── CLAUDE.md                         # Claude Code 项目指引 (含所有权规则)
├── AGENTS.md                         # Next.js 提示 (给其他 AI)
├── COLLAB.md                         # 协作开发指南
├── JOURNAL.md                        # 开发日志
├── AUDIT.md                          # 安全/代码审计清单
└── STATUS.md                         # 系统状态速查
```

## 平台覆盖

### 采集 (Crawler)

| 平台 | 文件 | 认证 | 特点 |
|------|------|------|------|
| 天猫 TMall | `crawler/tmall_crawler.py` | taobao_state.json | URL 正则自动识别 |
| 淘宝 Taobao | 同上 | 同上 | 共用爬虫逻辑 |
| 1688 | 同上 | - | URL 检测后走天猫爬虫 |
| 3e3e | `crawler/3e3e.py` | 3e3e_state.json | 独立爬虫, aiohttp 下载图片, 预筛选省磁盘 70% |
| 抖音精选联盟 | `crawler/doudian_product_crawler.py` | doudian_state.json | API + 浏览器混合采集 |

### 上架 (Uploader)

| 平台 | 文件 | 认证 | 特点 |
|------|------|------|------|
| 微信小商店 | `uploader/weixin_uploader.py` | weixin_state.json | Shadow DOM 操作, 多SKU变体 |
| 视频号小店 | `uploader/shipinhao_uploader.py` | shipinhao_state.json | Shadow DOM, Ctrl+G 创建规格, 多选年龄 |
| 小红书 | `uploader/xiaohongshu_uploader.py` | xiaohongshu_state.json | 多级类目级联选择器 |
| 抖店 | `uploader/doudian_uploader.py` | doudian_state.json | AI 标题生成, 预售模式, 材质成分解析 |
| 千牛 | `uploader/qianniu_uploader.py` | qianniu_state.json | 拟人化输入防检测, 滑块验证码 |
| 拼多多 | `uploader/pinduoduo_uploader.py` | pinduoduo_state.json | - |
| 小红书笔记 | `uploader/xhs_note_publisher.py` | xhs_note_state.json | 图文笔记发布 |

### 登录态管理

每个平台独立 Playwright auth state 文件（`state/*.json`），支持多账号（按 `平台码_账号名_state.json` 命名）。前端触发登录后，Agent 端开独立浏览器窗口让用户手动登录，完成后保存 state。state 文件包含 mtime 增量注入到 Cookie，定期检测登录态有效性。

## 数据库模型

| 模型 | 表名 | 核心字段 |
|------|------|---------|
| User | jvlang_users | username, password_hash (PBKDF2-SHA256, 10万次迭代), role (admin/user) |
| Product | products | title, price, sale_price, sale_title, url, style, color, season, material, fabric, safety_level, height, gender, main_images, sku_images, oss_image_urls, source, status |
| Task | tasks | type (crawl/upload), status, schedule_type (immediate/once/cron), cron_expr, config_json, result_json |
| TaskItem | task_items | task_id→Task, product_id→Product, platform, url, status, error_msg |
| Platform | platforms | name, code, login_active, last_login |
| DevicePair | device_pairs | code (6位配对码), agent_id, agent_token (48位hex), machine_name, bound, token_consumed, claim_attempts, code_expires_at |
| ShopAccount | shop_accounts | platform, shop_name, account_info, login_state, agent_id |
| PricingRule | pricing_rules | name, platform, rule_type, markup_config |
| SelectionTask | selection_tasks | strategy, status, source, filters, total_candidates |
| SelectionCandidate | selection_candidates | product info, source, scores, picked |
| SelectionScore | selection_scores | strategy-based scoring dimensions |
| SelectionTrend | selection_trends | external trend data |
| SelectionPick | selection_picks | picked products, notes |
| ChildwearTaxonomy | childwear_taxonomy | category tree, age/gender mappings |
| PendingRegistration | pending_registrations | registration approval workflow |

数据库：SQLite (aiosqlite)，支持 WAL 模式。路径：`backend/jvlang/data.db`。

## API 完整列表

所有 Jvlang 接口都在 `/api/jvlang/*` 下：

### 认证
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /auth/register | 注册 |
| POST | /auth/login | 登录 |
| POST | /auth/refresh | 刷新 token |
| GET | /auth/me | 当前用户信息 |

### 仪表盘
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /dashboard/stats | 核心指标统计 |
| GET | /dashboard/activities | 近期活动 |

### 商品
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /products | 商品列表 (分页+筛选) |
| GET | /products/{id} | 商品详情 |
| POST | /products/batch-delete | 批量删除 |
| GET | /products/image/{path} | 商品图片服务 |

### 平台
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /platforms | 平台列表+登录状态 |
| POST | /platforms/{id}/login | 触发平台登录 (→Agent) |

### 任务
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /tasks | 任务列表 |
| POST | /tasks | 创建任务 (采集/上架) |
| POST | /tasks/{id}/cancel | 取消任务 |
| DELETE | /tasks/{id} | 删除任务 |

### Agent
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /agent/version?channel=stable\|beta | Agent 版本+模块信息 |
| GET | /agent/status | Agent 在线状态 |
| WS | /agent/ws/{agent_id} | Agent WebSocket (JSON-RPC) |
| GET | /agent/events/{device_code} | SSE 事件流 |

### 设备
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /devices/claim | 认领设备 (6位码) |
| GET | /devices/pair-status/{code} | 查询配对状态 |

### AI
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /ai/optimize-title | AI 标题优化 |
| POST | /ai/apply-title | 应用优化标题 |
| POST | /ai/generate-note | 生成笔记文案 |
| POST | /ai/scene-compose | 场景图合成 |
| POST | /ai/virtual-tryon | 虚拟试穿 |

### 选品
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /selection/tasks | 创建选品任务 |
| GET | /selection/tasks | 选品任务列表 |
| GET | /selection/tasks/{id} | 任务详情+候选 |
| PATCH | /selection/tasks/{id} | 更新任务状态 |
| POST | /selection/candidates/{id}/pick | 挑选候选 |
| POST | /selection/candidates/{id}/rate | 评分 |

### 其他
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /shop-accounts | 店铺账号管理 |
| GET | /pricing | 定价规则 |
| GET | /notes | 笔记管理 |
| GET | /notify/* | 通知推送 |
| GET | /kpi/* | KPI 数据 |
| GET | /monitor/* | 风控监控 |
| GET | /users | 用户管理 (admin) |

## Agent 系统

### WebSocket RPC 协议

Agent 启动后向 ECS `/api/jvlang/agent/ws/{agent_id}` 建立 WebSocket 长连接。服务端通过 `AgentRegistry.call(agent_id, method, params)` 下发 RPC 调用，Agent 本地执行 Playwright 后返回结果。

```
云端 (ECS)                         本地 (Agent)
    │                                  │
    │  POST /api/jvlang/tasks           │
    │  → 创建上架任务                     │
    │  → TaskExecutor 选中 agent_id      │
    │                                  │
    │  agent_registry.call(             │
    │    agent_id, "upload_batch",     │
    │    {product, platform, ...}     │
    │  )                               │
    │─────────────────────────────────→│
    │  {"req_id":1, "method":          │
    │   "upload_batch", "params":{}}   │
    │                                  │──→ Playwright 浏览器自动化
    │                                  │    打开平台 → 登录态注入 →
    │                                  │    填表单 → 上传图片 →
    │                                  │    提交 → 截图
    │                                  │←── 完成
    │←─────────────────────────────────│
    │  {"req_id":1, "result":          │
    │   {"success": true, "url": "..."}}│
    │                                  │
```

### 支持的 RPC 方法

| method | 说明 | 超时 |
|--------|------|------|
| crawl_url | 采集商品URL | 300s |
| upload_batch | 批量上架商品 | 600s |
| login | 平台登录 | 300s |
| get_login_status | 查询登录态 | 30s |
| logout | 登出 | 30s |
| 3e3e_selection | 3e3e 选品 | 600s |
| tracking_export | 物流导出 | 120s |
| after_sale_query | 售后查询 | 60s |
| publish_note | 发布笔记 | 300s |
| doudian_monitor | 抖店监控 | 120s |

### 设备配对流程

1. Agent 启动 → 生成 6 位随机配对码 → WS 发送 register 消息
2. 用户在前端输入配对码 → 调用 `/devices/claim` → 服务端生成 48 位 hex token
3. Agent 收到 token → token_consumed 标记已消费 → 后续 WS 通信持 token 鉴权

## 模块热更新系统 (v2.0)

### 关键文件

- `hot_reload.py` — HotReloadFinder + manifest 管理 + 下载 + 崩溃保护 + 磁盘清理
- `agent_main.py` — 集成入口 (加载模块 → 注册 Finder → 崩溃检测 → 30s 健康确认)
- `routers/agent.py` — `agent_version()` 返回 module_version/module_sha256/module_url/min_exe_version
- `build_modules.py` — 打包 + SHA256 + OSS 上传 + ECS 同步
- `MODULE_RELEASE.json` — stable 通道模块元数据
- `MODULE_RELEASE_BETA.json` — beta 通道模块元数据

### 基线层 vs 热更新层

**基线层**（打包进 EXE，3-6月更新一次）：
- `agent_main.py`, `hot_reload.py`
- `utils/browser.py`, `utils/logger.py`, `utils/excel.py`, `utils/image.py`
- 所有 PyPI 依赖 (playwright, aiohttp, websockets, sqlalchemy, openpyxl, etc.)

**热更新层**（每次改动都部署，125KB zip）：
- `config.py`
- `agent_rpc/*` — 所有 RPC 处理器
- `uploader/*` — 所有上传器
- `crawler/*` — 所有爬虫
- `login/*` — 所有登录流程
- `services/crawler_service.py`, `services/uploader_service.py`, `services/pricing.py`
- `ai/image_utils.py`
- `agent_scripts/txt33.py`

### 崩溃保护

manifest.json 记录每个版本的 crash_count：
- 每次启动：`record_startup()` → crash_count++
- 正常运行 30 秒后：`confirm_alive()` → crash_count = 0
- 3 次连续崩溃：`check_crash_loop()` → 自动回退到上一个正常版本 + 清除崩溃版本缓存
- 回退后依然崩溃 → 回退到基线版本（EXE 内置代码）

### 热更新发布命令速查

```bash
# 改了一个 uploader → 30秒上线
python build_modules.py

# 测试用 (不影响生产客户)
python build_modules.py --channel beta

# 仅验证不部署
python build_modules.py --check-only

# 完整发布流程 (ECS 同步 + 模块)
# 步骤 0→1→2→M1→M2→4→5→6 (见 ecom-deploy skill)
```

## AI 模块

基于 LLM 的多模型路由系统，支持 Claude / DeepSeek / Qwen 等模型：

| 能力 | 文件 | 说明 |
|------|------|------|
| LLM 路由 | `ai/llm_router.py` | 多模型分发, 按场景选最优模型 |
| 标题优化 | `ai/title_optimizer.py` | 原标题→AI优化→人工确认→应用 |
| 笔记文案 | `ai/note_copywriter.py` | 商品→小红书/抖音风格笔记文案 |
| 场景图合成 | `ai/scene_composer.py` | 商品图+背景+模特→场景图 |
| 虚拟试穿 | `ai/virtual_tryon.py` | 商品图→模特上身效果 |

### 选品策略 (5种)

| 策略 | Prompt 文件 | 说明 |
|------|------------|------|
| 趋势选品 | `prompts/selection/trend.py` | 基于抖音/电商热搜, 抓取潜力爆款 |
| 蓝海选品 | `prompts/selection/blue_ocean.py` | 低竞争高需求品类机会 |
| 利润优先 | `prompts/selection/profit.py` | 利润率+客单价筛选 |
| 季节适配 | `prompts/selection/season.py` | 结合季节和天气推荐应季品 |
| 新品发掘 | `prompts/selection/new_arrival.py` | 近期上架+销量快速增长的新品 |

流程：选择策略 → LLM 生成选品计划 → 数据采集 → 多维度打分 → 人工筛选 → 一键上架。

## 认证体系

**Web UI**：
- PBKDF2-SHA256 密码哈希 (10万次迭代)
- HMAC-SHA256 签名 JWT Token
- access_token 7天 / refresh_token 30天
- 首个注册用户自动成为 admin

**Agent**：
- 设备配对码 (6位数字) + 48位 hex token
- 配对码有效期可配置
- 最多3次 claim 失败后 code 作废
- token_consumed: 取过一次后不可再取

## 开发

```bash
# ─── 后端 ───
cd backend

# 安装依赖
pip install -r requirements.prod.txt

# 启动 (dev 模式, 热重载)
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 数据库: backend/jvlang/data.db (首次启动自动创建)


# ─── 前端 ───
cd frontend

# 安装依赖
npm install

# 开发模式
npm run dev          # http://127.0.0.1:3200

# 配置 API 地址
echo "NEXT_PUBLIC_API_URL=http://127.0.0.1:8000" > .env.local

# 生产构建
npm run build        # 输出到 frontend/out/ → FastAPI 直接 serve


# ─── Agent ───
cd backend/jvlang

# 直接运行 (dev 模式)
python agent_main.py

# 打包 EXE
build_agent.bat      # PyInstaller → dist/jvlang-agent.exe (~45MB)


# ─── 模块热更新 ───
# 改完业务代码后部署
python build_modules.py                    # stable 通道
python build_modules.py --channel beta     # beta 通道
python build_modules.py --dry-run          # 仅打包测试
python build_modules.py --check-only       # 仅验证导入


# ─── 测试 ───
pytest backend/jvlang/tests/ -v
pytest tests/test_hot_reload.py -v
```

## 部署

### 生产架构

```
ECS (jvlangai.com)
├── Nginx → 反向代理
│   ├── /api/*       → uvicorn :8000
│   ├── /jvlang*     → uvicorn :8000 (静态文件)
│   └── /_next/*     → uvicorn :8000 (静态文件)
├── uvicorn: systemd service (ecom-backend)
│   └── 单进程, FastAPI serve 前端静态文件
├── MODULE_RELEASE.json     # Agent 模块元数据
└── MODULE_RELEASE_BETA.json

OSS (jvlangai-downloads)
├── jvlang-agent.exe        # EXE 安装包
└── modules/module-X.Y.Z.zip # 模块热更新包
```

### 发布流水线

| 操作 | 命令 | 耗时 |
|------|------|------|
| **热更新** | `python build_modules.py` | ~30s |
| **ECS 部署** | 步骤 0→1→2→4→5→6 | ~2min |
| **构建 EXE** | `build_agent.bat` + 上传 OSS | ~5min |
| **全量发布** | EXE + 模块 + ECS | ~7min |

详细流程见 ecom-deploy skill (`/ecom-deploy`)。

### 部署后验证

```bash
# 后端健康
curl -s https://jvlangai.com/api/health

# 前端
curl -s -o /dev/null -w '%{http_code}' https://jvlangai.com/jvlang.html

# Agent 版本
curl -s https://jvlangai.com/api/jvlang/agent/version

# 确认单进程
ssh jvlangai-ecs "ps aux | grep uvicorn | grep -v grep | wc -l"    # 必须是 1
```

## 环境变量

| 变量 | 位置 | 说明 | 默认值 |
|------|------|------|--------|
| CORS_ORIGINS | ECS .env | CORS 允许来源 | * |
| FEISHU_WEBHOOK_URL | ECS .env | 飞书通知 Webhook | - |
| PUBLIC_BASE_URL | ECS .env | 公网地址 | - |
| JVLANG_AGENT_TOKEN | ECS .env | Agent 回退 token | dev-jvlang-agent-token |
| OSS_ACCESS_KEY_ID | 本地 .env | OSS 上传凭证 | - |
| OSS_ACCESS_KEY_SECRET | 本地 .env | OSS 上传凭证 | - |
| JVLANG_SERVER_URL | Agent .env | 服务器地址 | https://jvlangai.com |
| JVLANG_UPDATE_CHANNEL | Agent .env | 更新通道 (stable/beta) | stable |
| NEXT_PUBLIC_API_URL | 前端 .env.local | API 地址 | http://127.0.0.1:8000 |

## 项目 Skills

Claude Code 项目级 skills（在对话中使用）：

| Skill | 命令 | 功能 |
|-------|------|------|
| ecom-deploy | `/ecom-deploy` | 完整部署流水线 |
| ecom-status | `/ecom-status` | 系统健康检查 |
| ecom-tunnel | `/ecom-tunnel` | cpolar 公网隧道管理 |
| ecom-debug | `/ecom-debug` | 常见问题诊断 |

## 维护命令速查

```bash
# ≡≡ 系统状态 ≡≡
/ecom-status              # 检查后端/Agent/ECS/OSS 全链路

# ≡≡ 发布部署 ≡≡
python build_modules.py                     # 热更新 (日常最常用)
python build_modules.py --channel beta       # 测试通道
cd frontend && npm run build                 # 构建前端

# ≡≡ 问题排查 ≡≡
/ecom-debug                # 诊断 Agent/登录态/模块/ECS
ssh jvlangai-ecs "systemctl restart ecom-backend"  # 重启后端
rm -r -fo $env:LOCALAPPDATA\Jvlang\modules\   # 重置模块缓存

# ≡≡ Agent 相关 ≡≡
# 查看 Agent 日志: backend/jvlang/logs/
# 查看模块缓存: %LOCALAPPDATA%/Jvlang/modules/
# 查看崩溃记录: %LOCALAPPDATA%/Jvlang/modules/manifest.json

# ≡≡ 数据库 ≡≡
# 数据库文件: backend/jvlang/data.db
sqlite3 backend/jvlang/data.db ".tables"     # 查看所有表
sqlite3 backend/jvlang/data.db ".schema products"  # 查看表结构
```

## 注意事项

- **不要改同事的文件**：crawler/, uploader/, login/, agent_main.py 是 jvlang0211 的域（如需要，先在群里说明）。详细所有权规则见 `CLAUDE.md`
- **保护文件永不提交**：`.env` `*.db` `state/*.json` `.secret_key` `.jvlang_token.json`
- **发布前检查**：VERSION 文件一致 / MODULE_RELEASE.json 正确 / ECS 只有一个 uvicorn 进程
- **合并冲突**：永不整文件覆盖，逐块对比，不确定的先保留
- **EXE 构建**：改基线层才需要重建 EXE，改业务代码只需 `build_modules.py`
- **日志不泄露**：不在日志中打印 token/sk-/password 等敏感值
