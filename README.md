# Jvlang 商品分发系统

面向国内童装垂直品类的商品采集、AI 选品、多平台上架、内容发布和经营监控系统。核心目标是把“选品 -> 生图/文案 -> 上架 -> 发布笔记 -> 销量/内容反馈”串成闭环，让运营只看关键数据和异常原因。

## 当前状态

- 生产域名：`https://jvlangai.com`
- 后端入口：`backend/main.py`
- 主路由前缀：`/api/jvlang`
- 前端入口：`/jvlang`
- Agent EXE 版本：`2.0.63`
- 热更新模块版本：`2.0.96`
- 当前重点：平台经营监控、小红书笔记发布/热度闭环、下一平台接入验收

## 核心能力

- 商品采集：淘宝/天猫、1688、3e3e 等商品采集与图片下载。
- AI 选品：按策略筛选候选商品，保留评分和审核记录。
- AI 生图/文案：批量生图、参考图、童装文案、小红书笔记文案。
- 多平台上架：小红书、抖店、千牛、视频号、拼多多等平台的本地浏览器自动化。
- 小红书笔记：图文笔记发布、标题保存、商品上架记录绑定、笔记热度采集。
- 平台经营监控：按平台展示销量、上架、内容发布、笔记热度和数据对账。
- 登录态治理：以 `ShopAccount` 为核心，按 `shop_account_id + capability + agent_id` 校验本地 state。
- Agent 热更新：业务模块 zip 从 OSS 发布，Agent 启动时下载到本地模块目录。

## 架构

```text
Browser / Next.js
  -> FastAPI /api/jvlang
  -> Agent Registry over WebSocket
  -> Local Windows Agent
  -> Playwright / Edge / CloakBrowser
  -> Platform backends

OSS
  -> jvlang-agent.exe
  -> modules/module-<version>.zip
```

### 服务端

- `backend/main.py`：FastAPI 入口。
- `backend/jvlang/router.py`：主路由聚合。
- `backend/jvlang/models.py`：SQLAlchemy 模型。
- `backend/jvlang/database.py`：aiosqlite 异步数据库。
- `backend/jvlang/agent_registry.py`：Agent WebSocket 注册与 RPC 调度。
- `backend/jvlang/routers/`：业务 API。
- `backend/jvlang/services/`：服务端业务逻辑。

### Agent

- `backend/jvlang/agent_main.py`：本地 Agent 入口，PyInstaller 打包为 `jvlang-agent.exe`。
- `backend/jvlang/hot_reload.py`：模块热更新、manifest、回滚保护。
- `backend/jvlang/agent_rpc/`：RPC handler。
- `backend/jvlang/uploader/`：各平台上架器。
- `backend/jvlang/login/`：各平台登录流程和 state 管理。
- `backend/jvlang/crawler/`：本地浏览器采集模块。

### 前端

- `frontend/src/app/jvlang/`：页面路由。
- `frontend/src/components/`：业务组件。
- `frontend/src/lib/api/`：API 客户端。
- `frontend/src/hooks/`：React Query hooks。

## 平台监控状态

平台监控验收标准见 [docs/platform-monitor-onboarding-checklist.md](docs/platform-monitor-onboarding-checklist.md)。

| 平台 | 阶段 | 说明 |
| --- | --- | --- |
| 小红书 | S5 | 销量、笔记发布、笔记热度、前端闭环已跑通 |
| 抖店 | S1 | 有店铺账号，当前无抖店上架记录；空数据链路返回 `no_listings` 正常 |
| 拼多多 | S0 | 静态入口 |
| 视频号 | S0 | 静态入口 |
| 千牛 | S0 | 静态入口 |
| 淘宝/天猫 | S0 | 静态入口 |

常用接口：

```text
GET  /api/jvlang/platform-monitor/platforms
GET  /api/jvlang/platform-monitor/overview?platform=xhs&days=14
GET  /api/jvlang/platform-monitor/products?platform=xhs&days=14
GET  /api/jvlang/platform-monitor/contents?platform=xhs&days=14
POST /api/jvlang/platform-monitor/debug/xhs/sales-snapshot
POST /api/jvlang/platform-monitor/debug/doudian/sales-snapshot
POST /api/jvlang/platform-monitor/debug/xhs/content-snapshot
GET  /api/jvlang/platform-monitor/debug/xhs/reconcile
```

## 开发环境

### 后端

```powershell
cd backend
pip install -r requirements.prod.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 前端

```powershell
cd frontend
npm install
npm run dev
```

前端开发端口默认是 `http://127.0.0.1:3200`。

### Agent

```powershell
cd backend\jvlang
python agent_main.py
```

打包 EXE：

```powershell
cd backend\jvlang
.\build_agent.bat
```

## 常用验证命令

提交前基础检查：

```powershell
git config user.name
git status --short --branch
powershell -ExecutionPolicy Bypass -File .\scripts\check-secrets.ps1 -All
```

后端 Python 改动：

```powershell
python -m py_compile backend\jvlang\routers\platform_monitor.py
pytest backend\jvlang\tests\test_platform_monitor_api.py
```

前端改动：

```powershell
cd frontend
npm run build
```

系统状态：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\status.ps1
curl.exe -fsS https://jvlangai.com/api/health
curl.exe -fsS https://jvlangai.com/api/jvlang/agent/version
```

## 发布

日常 ECS 发布优先走蓝绿脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1
```

部署后验证：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-deploy.ps1 `
  -BaseUrl https://jvlangai.com `
  -RemoteHost root@47.118.16.115 `
  -RemoteKey C:/Users/Administrator/.ssh/ZS.pem
```

只发 Agent 热更新模块：

```powershell
python build_modules.py --version 2.0.xx
curl.exe -fsS https://jvlangai.com/api/jvlang/agent/version
```

说明：

- 改 `agent_main.py`、`hot_reload.py`、底层依赖或 PyInstaller 配置时才需要重新打 Agent EXE。
- 改 `agent_rpc/`、`uploader/`、`login/`、`crawler/` 等业务模块时通常只需要发热更新模块。
- 本机 Agent 只在启动时加载新模块；发新模块后需要重启本机 Agent 才能验证。

## 保护规则

- 不提交 `.env`、`*.db`、`state/*.json`、token、secret、OSS 凭证。
- 不覆盖用户未提交文件，尤其是 `docs/note-reference-image-library-plan.md`。
- 不直接推 `main`；默认走分支、PR、squash merge。
- 不在客户使用中随意重启 ECS 后端；需要部署时优先蓝绿发布。
- 不把 collector state 当店铺登录态使用。
- 多店铺任务必须逐步统一到 `shop_account_id + capability`。

## 关键文档

- [AGENTS.md](AGENTS.md)：Codex 项目规则。
- [CLAUDE.md](CLAUDE.md)：历史背景和协作边界。
- [docs/platform-monitor-onboarding-checklist.md](docs/platform-monitor-onboarding-checklist.md)：平台监控接入验收清单。
- [docs/CODEX_SETUP.md](docs/CODEX_SETUP.md)：Codex 本地配置。
- [docs/CODEX_TIPS.md](docs/CODEX_TIPS.md)：日常协作和风险控制。
- [docs/ECS_BLUE_GREEN_DEPLOY.md](docs/ECS_BLUE_GREEN_DEPLOY.md)：蓝绿发布说明。
