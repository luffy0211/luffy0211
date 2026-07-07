# Codex Setup for Jvlang

这份文档记录从 Claude Code 迁移到 Codex 后需要保留的项目级配置。实际开发时以根目录 `AGENTS.md` 为入口，`CLAUDE.md` 作为历史规则和所有权边界参考。

## 已迁移到 Codex 项目说明

- 项目架构、API 入口、认证方式、开发命令：见 `AGENTS.md`。
- 文件所有权、保护文件、合并冲突规则：保留在 `CLAUDE.md`，Codex 改文件前也要遵守。
- Codex 日常协作技巧、提示模板和风险控制：见 `docs/CODEX_TIPS.md`。
- Claude 项目 skills：保留在仓库 `skills/` 目录，Codex 遇到对应任务时先读相关 `SKILL.md`。

## Claude hooks 的 Codex 对应规则

Claude 的 `.claude/settings.local.json` 里有很多自动 hooks。Codex 不会自动执行这些 hooks，所以迁移为人工/流程规则：

| Claude hook | Codex 中怎么做 |
|---|---|
| SessionStart 项目状态摘要 | 需要状态时运行 `.\scripts\status.ps1`，或使用 `skills/ecom-status/SKILL.md`。 |
| UserPromptSubmit 场景提示 | 由 `AGENTS.md` 的 skill 列表和本文件触发：部署读 `ecom-deploy`，诊断读 `ecom-debug`，隧道读 `ecom-tunnel`，uploader 自愈读 `uploader-self-heal`。 |
| PreToolUse 前端提醒 | 改 Next.js / React 相关代码前，优先查本项目 `frontend/AGENTS.md` 和 `node_modules/next/dist/docs/`。 |
| PostToolUse Python 编译 | Python 文件改完后运行 `python -m py_compile <file>`。 |
| git commit/push 泄密检查 | 提交前运行 `.\scripts\check-secrets.ps1`，不提交 `.env`、token、secret、数据库、登录态。 |
| 部署后 verify | 部署相关操作后读 `skills/ecom-deploy/SKILL.md`，并运行 `.\scripts\verify-deploy.ps1`。 |

## 推荐 MCP / Connector

这些能力需要在 Codex 环境单独配置，Claude 的 MCP 配置不会自动生效：

- GitHub：PR、Issue、CI、发布分支管理。
- Playwright：前端 UI 验证、截图、浏览器交互复现。
- Context7 或官方文档查询：Next.js、React、FastAPI、Playwright 等库的当前文档。
- Sequential Thinking：复杂架构/方案拆解，可选。
- Exa 或 Web 搜索：外部资料查询，可选。

## 本仓库 skills 使用方式

Codex 当前不会自动把仓库 `skills/` 当作全局 skill 注册表。已提供同步脚本：

```powershell
.\scripts\sync-codex-skills.ps1
```

同步后，`~/.codex/skills/` 中会有同名全局 skills。使用方式是：当任务命中下面场景时，先打开对应文件阅读，再按里面的步骤执行。

| 场景 | 文件 |
|---|---|
| 系统诊断、Agent 断连、登录态、数据库错误 | `skills/ecom-debug/SKILL.md` |
| 查看项目运行状态 | `skills/ecom-status/SKILL.md` |
| 部署、上线、重启、发版 | `skills/ecom-deploy/SKILL.md` |
| cpolar / 公网隧道 | `skills/ecom-tunnel/SKILL.md` |
| Git 同步协作 | `skills/git-sync/SKILL.md` |
| uploader checkpoint + AI 自愈 | `skills/uploader-self-heal/SKILL.md` |

如需再次注册成 Codex 全局 skills，重复运行 `.\scripts\sync-codex-skills.ps1`。脚本会先备份已有全局 skill，再用仓库版本覆盖。

## Codex 工作流脚本

| 脚本 | 用途 |
|---|---|
| `scripts/status.ps1` | 项目状态、Git、前端构建、后端健康、Agent、数据库。 |
| `scripts/check-secrets.ps1` | 提交/推送前检查保护文件和明显密钥。 |
| `scripts/verify-deploy.ps1` | 部署后本地/远程健康检查。 |
| `scripts/deploy-ecs.ps1` | 从已合并的 `origin/main` 构建、打包、上传、迁移、重启并验证 ECS。 |
| `scripts/deploy-ecs-bluegreen.ps1` | 推荐的单 ECS 蓝绿发布：8001/8002 双端口、Nginx 平滑切流、运行中任务保护、支持回滚。 |
| `scripts/smoke-prod.ps1` | 使用账号密码做线上只读冒烟测试，不打印 token/密码。 |
| `scripts/sync-codex-skills.ps1` | 同步仓库 skills 到 `~/.codex/skills/`。 |

## 保护文件

不要手动改、不要提交：

```text
.env
frontend/.env.local
*.db
backend/jvlang/state/*.json
backend/.secret_key
.secret_key
.jvlang_token.json
```

## 常用本地验证

```bash
# 后端服务
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 前端开发
cd frontend
npm run dev

# 前端生产构建
cd frontend
npm run build

# Agent 打包
cd backend/jvlang
build_agent.bat
```
