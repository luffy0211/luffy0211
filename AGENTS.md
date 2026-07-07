# Jvlang 商品分发 — Agent Guidelines

> 面向国内童装垂直品类的商品采集与多平台分发系统。

## 当前目录约定

- 当前唯一日常开发目录是 `C:\Users\Administrator\Desktop\ecom-latest-protected-agent`（WSL: `/mnt/c/Users/Administrator/Desktop/ecom-latest-protected-agent`）。
- 桌面上的 `ecom-image-optimizer` 是当前 worktree 依赖的 Git 主仓库本体/历史入口，不作为日常开发目录，也不要直接删除。
- 桌面上的 `playwright-`、`luffy-upstream`、`ecom-worktrees/lane-*` 是旧 clone / 旧 worktree，除非用户明确指定，否则不要在这些目录里开发或提交。
- 桌面目录使用规则见 `C:\Users\Administrator\Desktop\JVLANG项目目录使用规则.md`。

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
    └── lib/api/                # Jvlang API 客户端模块
```

## 认证

- HMAC-SHA256 token，无 PyJWT 依赖
- `/api/jvlang/auth/login` → Bearer token → `Authorization` header
- 前端 token 存在 localStorage，`frontend/src/lib/api/client.ts` 自动附加

## API 速查

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/jvlang/auth/login` | 登录 |
| POST | `/api/jvlang/auth/register` | 注册 |
| GET | `/api/jvlang/auth/me` | 当前用户 |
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

## Codex 迁移约定

- 本文件是 Codex 的项目级入口；`CLAUDE.md` 保留历史背景和文件所有权规则。
- 每次准备改文件前先执行 `git config user.name`，按 `CLAUDE.md` 里的 2EU55 / jvlang0211 责任边界操作。
- 优先使用 `scripts/` 里的固定脚本替代临时拼长命令：
  - `.\scripts\status.ps1`：项目状态、后端健康、Agent、数据库、Git 状态。
  - `.\scripts\check-secrets.ps1`：提交/推送前检查保护文件和明显密钥。
  - `.\scripts\verify-deploy.ps1`：部署后健康检查，可传 `-RemoteHost` 检查 ECS。
  - `.\scripts\deploy-ecs.ps1`：从已合并的 `origin/main` 构建、打包、上传并验证 ECS。
  - `.\scripts\deploy-ecs-bluegreen.ps1`：推荐的单 ECS 蓝绿发布脚本，使用 8001/8002 双端口、Nginx 平滑切流和运行中任务保护。
  - `.\scripts\smoke-prod.ps1`：线上登录后的只读 API 冒烟测试。
  - `.\scripts\sync-codex-skills.ps1`：把仓库 `skills/` 同步到 `~/.codex/skills/`。
- 仓库内的 Claude skills 保留在 `skills/`，Codex 处理对应任务时先读相应 `SKILL.md`：
  - `skills/ecom-debug/SKILL.md`：诊断 Agent、登录态、数据库、后端服务问题。
  - `skills/ecom-status/SKILL.md`：快速查看项目状态。
  - `skills/ecom-deploy/SKILL.md`：部署、发版、重启服务。
  - `skills/ecom-tunnel/SKILL.md`：cpolar / 公网隧道。
  - `skills/git-sync/SKILL.md`：Git 同步协作。
  - `skills/uploader-self-heal/SKILL.md`：给 uploader 注入 checkpoint + AI selector 自愈。
- Claude hooks 不会自动迁移到 Codex；对应的人工规则见 `docs/CODEX_SETUP.md`。
- Codex 日常提示模板、风险控制和协作技巧见 `docs/CODEX_TIPS.md`。
- MCP 需要在 Codex 环境单独配置；原 Claude 侧提示过的重点能力是 Playwright、GitHub、Context7/文档查询、Sequential Thinking、Exa/Web 搜索。

## Codex 工作流

### 开始任务前

- 先读本文件和 `CLAUDE.md`，再判断是否需要读对应 `skills/*/SKILL.md`。
- 准备改文件前先执行 `git config user.name` 和 `git status --short --branch`。
- 如果工作树已有无关改动或未跟踪文件，不要回滚、覆盖或格式化它们；只处理本次任务涉及的文件。
- 涉及 ECS、发布、线上状态时，优先运行 `.\scripts\status.ps1` 和 `.\scripts\verify-deploy.ps1` 建立现状。
- 涉及发布/部署/更新 exe 或热更新模块时，部署前必须先 `git fetch origin --prune`，检查 GitHub 上同事是否有新提交、未合入分支或 PR；先把双方改动对齐并验证，再构建、上传 OSS、同步 ECS，避免本地和同事同时更新 exe/模块造成覆盖。
- 需要 GitHub 同步时默认走分支 PR；不要直接推 `main`，不要 force push。
- 仅更新 `AGENTS.md`/docs 中“已验证保护链路”锁定记录时，属于低风险文档变更：本地 `git diff --check` 通过后可快速提交、开 PR、合并，不主动等待 CI；如果 GitHub 分支保护强制要求检查，再等待或处理。

### 已验证保护链路

- 当前小红书登录/上架链路已在 Agent 模块 `2.0.151` 验证通过；当前小红书笔记发布链路已在 `2026-06-07` 用户实测通过；当前小红书笔记热度监控链路已在 `2026-06-07` 用户实测通过；当前 3e3e 采集链路已在 Agent 模块 `2.0.147+` 验证通过；当前抖音/抖店上架链路已在 `2026-06-07` 用户实测通过；当前拼多多上架链路已在 `2026-06-07` 用户实测通过；当前视频号上架链路已在 `2026-06-07` 用户实测通过；当前抖音/抖店图文发布链路已在 `2026-06-07` 用户实测通过，完成后必须关闭任务浏览器；当前小红书与抖音/抖店销量监控链路已在 `2026-06-07` 用户实测通过。
- 稳定参考标签：`stable-xhs-3e3e-2026-06-06`。
- 除非用户明确要求，禁止顺手改动以下链路：
  - 小红书：`backend/jvlang/login/xiaohongshu_login.py`、`backend/jvlang/uploader/xiaohongshu_uploader.py`、`backend/jvlang/agent_rpc/rpc_upload_batch.py` 中 `platform_code == "xhs"` 的登录态/profile/上传路由逻辑。
  - 小红书笔记发布：`backend/jvlang/login/xhs_note_login.py`、`backend/jvlang/uploader/xhs_note_publisher.py`、`backend/jvlang/agent_rpc/rpc_publish_note.py`、`backend/jvlang/agent_rpc/rpc_publish_content.py`、`backend/jvlang/routers/notes.py` 中 `platform in {"xhs", "xhs_note", "xiaohongshu"}` 且 `capability == "content"` 的登录态、图片选择、文案质检、发布路由和发布按钮逻辑。
  - 小红书笔记热度监控：`backend/jvlang/agent_rpc/rpc_content_monitor.py`、`backend/jvlang/agent_scripts/xhs_note_monitor.py`、`backend/jvlang/crawler/scrape_xhs_creator_notes.py`、`backend/jvlang/services/xhs_note_monitor_service.py`、`backend/jvlang/services/xhs_note_metrics_store.py`、`backend/jvlang/services/xhs_note_contract.py`、`backend/jvlang/services/content_monitor_service.py`、`backend/jvlang/routers/xhs_note_monitor.py`、`backend/jvlang/routers/content_monitor.py`、`backend/jvlang/routers/platform_monitor.py` 中 `xhs`/`xhs_note` 的笔记热度抓取、双来源合并、标题匹配、ContentSnapshot 同步、阈值判定和监控展示逻辑。
  - 3e3e：`backend/jvlang/login/e3e3_login.py`、`backend/jvlang/crawler/3e3e.py`、`backend/jvlang/agent_rpc/rpc_3e3e_selection.py`、`backend/jvlang/agent_rpc/rpc_get_login_status.py` 中 3e3e cookie/SSO/采集 preflight 逻辑。
  - 抖音/抖店：`backend/jvlang/uploader/doudian_uploader.py`、`backend/jvlang/agent_scripts/txt33update.py`、`backend/jvlang/agent_rpc/rpc_upload_batch.py` 中 `platform_code == "doudian"` 的上架、提交后商品 ID 提取、商品列表 fallback 逻辑，以及 `backend/jvlang/services/task_executor.py` 中抖店单品 RPC 拆分逻辑。
  - 拼多多上架：`backend/jvlang/login/pinduoduo_login.py`、`backend/jvlang/uploader/pinduoduo_uploader.py`、`backend/jvlang/agent_rpc/rpc_upload_batch.py` 中 `platform_code == "pdd"` 的登录态、属性填充、提交确认、商品 ID 提取和失败判定逻辑。
  - 视频号上架：`backend/jvlang/login/shipinhao_login.py`、`backend/jvlang/uploader/shipinhao_uploader.py`、`backend/jvlang/agent_rpc/rpc_upload_batch.py` 中 `platform_code == "shipinhao"` 的登录态、图片限制、规格/价格/库存填充、提交确认、商品 ID 提取和失败判定逻辑。
  - 抖音/抖店图文发布：`backend/jvlang/uploader/doudian_image_text_publisher_v2.py`、`backend/jvlang/agent_rpc/rpc_publish_content.py` 中 `platform == "doudian"` 的图文发布路由、隔离浏览器关闭、挂车商品和音乐选择逻辑。
  - 小红书/抖店销量监控：`backend/jvlang/services/sales_monitor.py`、`backend/jvlang/routers/platform_monitor.py`、`backend/jvlang/agent_rpc/rpc_xhs_monitor.py`、`backend/jvlang/agent_rpc/rpc_doudian_monitor.py`、`backend/jvlang/crawler/doudian_product_crawler.py` 中小红书和抖店的商品列表抓取、账号登录态路由、ProductListing 匹配、SalesSnapshot 写入、忽略/恢复和监控调试入口逻辑。
- 必须改这些链路时，先说明改动原因、影响范围和回滚点；发热更新前至少做对应快速回归：
  - 小红书：登录后必须识别 `https://ark.xiaohongshu.com/app-item/list/shelf?from=ark-login` 或商品管理页，并跑 1 个真实上架任务。
  - 小红书笔记发布：必须跑 1 个真实笔记发布任务，确认创作者中心登录态可用、图片上传成功、标题/正文/标签填充正确、发布成功或停留审查模式时状态明确。
  - 小红书笔记热度监控：必须跑 1 次真实小红书笔记热度抓取，确认千帆/创作者中心至少一个来源返回笔记数据，`xhs_note_metrics` 能按店铺和标题合并，已发布内容能匹配并写入 ContentSnapshot，前端监控页能看到对应热度数据。
  - 3e3e：必须验证登录态 cookie preflight，并跑 1 个真实采集任务。
  - 抖音/抖店：必须跑 1 个真实上架任务，确认提交成功、没有必填属性阻断，并能回写/提取平台商品 ID 或保持明确失败日志。
  - 拼多多上架：必须跑 1 个真实上架任务，确认登录态可用、商品属性/图片/规格填充正常、提交成功，并能回写/提取平台商品 ID 或保持明确失败日志。
  - 视频号上架：必须跑 1 个真实上架任务，确认登录态可用、图片数量/规格/价格/库存填充正常、提交成功，并能回写/提取平台商品 ID 或保持明确失败日志。
  - 抖音/抖店图文发布：必须跑 1 个真实图文发布任务，确认发布成功且任务完成后浏览器窗口关闭。
  - 小红书/抖店销量监控：必须分别跑 1 次小红书和抖店真实销量快照，确认能抓到平台商品、匹配本系统 ProductListing，并写入对应 SalesSnapshot。
- 不允许为修别的平台、前端文案、部署脚本或无关重构而改动以上文件/分支逻辑。

### 并行 Subagents 判断

- 每次开始任务前，先判断是否值得使用并行 subagents；这是默认决策步骤，不需要用户重复提醒。
- 符合以下情况时优先使用并行 subagents：跨目录排查、复杂 bug、代码审查、安全审查、测试缺口分析、性能问题、日志分析、前后端联调、部署/线上异常诊断。
- 以下情况不要启用 subagents：简单问答、单文件小改、明确命令输出、低风险文案修改、或并行写入容易造成冲突的任务。
- 启用 subagents 时，由主 agent 自己拆分角色，例如代码路径侦察、测试/构建验证、风险与回归审查、实现方案评估。
- 子 agent 默认只做只读探索和总结，不直接改文件；所有代码修改由主 agent 汇总结论后统一落地，避免并行写冲突。
- 主 agent 必须等待 subagents 返回，再决定实现方案、文件修改和验证步骤。

### Graphify 本地代码图谱

- 本项目可在本地使用 `graphify-out/` 作为代码图谱辅助，只用于本地理解代码，不提交 GitHub。
- 当任务涉及跨模块定位、调用链、架构理解、影响范围分析时，Codex 应优先使用：
  - `graphify query "<问题>" --budget 2000`
  - `graphify explain "<函数或文件>"`
  - `graphify path "<A>" "<B>"`
- 当 `graphify-out/graph.json` 明显过期时，先运行：
  - `graphify update . --no-cluster`
  - `graphify cluster-only . --no-viz --no-label`
- 不要把 `graphify-out/` 加入提交。

### 完成任务后自动规划下一步

- 每个任务完成后，除非用户明确说“只回答本问题”或“不要建议下一步”，最终回复必须给出一个“下一步最优建议”。
- 下一步建议只给 **一个** 最优动作，包含：目标、为什么现在做、会碰哪些范围、风险、验证方式。
- 默认只询问，不自动执行：用类似“要不要我继续做这一步？”收尾。
- 如果当前任务的验证失败、CI 失败、部署不健康，属于本任务未完成，Codex 应继续修复，不把它包装成“下一步建议”。
- 如果用户说“按最优解来”“全部做”“继续做”，视为授权执行下一步；仍必须遵守保护文件、文件所有权和 Git/部署规则。

## 验证建议

- 需要快速了解当前状态时运行 `.\scripts\status.ps1`。
- 提交或推送前运行 `.\scripts\check-secrets.ps1`。
- 后端 Python 文件改动后，至少运行对应 `python -m py_compile <file>`；涉及 API/数据库时优先跑相关 pytest。
- 前端核心文件改动后运行 `cd frontend && npm run build`。
- 涉及 `frontend/src/lib/api/`、`frontend/src/app/jvlang/` 或核心组件时，优先用浏览器/Playwright 截图复现。
- 涉及部署、版本号、Agent exe、ECS 服务时，先读 `skills/ecom-deploy/SKILL.md`，优先运行 `.\scripts\deploy-ecs.ps1`，部署后运行 `.\scripts\verify-deploy.ps1` 和必要的 `.\scripts\smoke-prod.ps1`。

## Agent 打包

```bash
cd backend/jvlang
build_agent.bat    # PyInstaller → jvlang-agent.exe
```

## 代码规则

- 新逻辑放 `backend/jvlang/services/`，新路由放 `backend/jvlang/routers/`
- Python 用 async/await，不阻塞 event loop
- 跨线程 WS 调用必须走 `agent_registry.call()`，不能直接 `conn.call()`
- 前端 API 调用集中在 `frontend/src/lib/api/`，共享鉴权与请求逻辑放 `frontend/src/lib/api/client.ts`
- 不硬编码密钥、不在日志泄露 token
