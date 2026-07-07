# Codex 开发协作技巧

> 这份文档整理了本项目里最常用、最安全的 Codex 使用方式。目标是让 Codex 帮你开发、排查、发布，但不失控、不误改线上数据。

## 1. 每次任务先定边界

推荐把任务整理成四部分：

```text
目标：
范围：
限制：
验证：
```

如果你一开始说不清楚，可以让 Codex 先补：

```text
我描述得不完整，你先帮我整理成：
- 目标
- 范围
- 限制
- 验证

先不要执行，等我审核确认。
```

审核重点：

- 有没有包含危险写操作。
- 范围是不是太大。
- 验证方式能不能证明任务完成。

## 2. 开始前先读项目规则

本项目已有项目级规则和脚本。每次重要任务可以要求：

```text
开始前先读 AGENTS.md / CLAUDE.md，确认 git 身份和工作树，再制定简短计划。
```

Codex 应先做：

```powershell
git config user.name
git status --short --branch
```

涉及线上或 ECS 时，再跑：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\status.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\verify-deploy.ps1 -RemoteHost root@47.118.16.115 -RemoteKey C:/Users/Administrator/.ssh/ZS.pem -RemotePort 8001
```

## 3. 低风险直接做，高风险先问

推荐话术：

```text
低风险只读检查可以直接做。
涉及写数据、改数据库、重启 ECS、发布、提交/推送 GitHub，先问我。
```

高风险包括：

- `UPDATE` / `DELETE` 数据库。
- 创建、删除、发布、取消真实任务。
- 修改 `.env`、数据库、token、登录态。
- 重启 ECS 服务。
- Git push、merge、force push。
- 覆盖或删除文件。

## 4. 完成必须可验证

不要只接受“已完成”。要求 Codex 最后列出：

```text
1. 改了什么
2. 跑了哪些验证命令
3. 验证结果是什么
4. 还有哪些没验证或残余风险
```

这能逼 Codex 说明边界，而不是把没测过的东西说成没问题。

## 5. 安全处理 Git

涉及提交、推送、同步时，推荐固定流程：

```text
涉及 Git 操作时：
1. 先执行 git status --short --branch
2. 说明当前分支、HEAD、origin/main、是否有未提交改动
3. 不要直接推 main
4. 新建分支提交
5. 只暂存本次任务相关文件
6. 推分支开 PR
7. 等 CI 通过后再合并
8. 合并后切回 origin/main 并验证
9. 不要 reset --hard，不要 checkout -- 覆盖文件
```

提交前必须运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check-secrets.ps1 -All
```

禁止默认使用：

- `git reset --hard`
- `git checkout -- <file>`
- `git clean -fd`
- `git push --force`

## 6. 安全部署 ECS

发布优先使用固定脚本，不要临时拼 SSH/SCP 长命令：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs.ps1
```

线上已有用户使用时，优先使用单 ECS 蓝绿发布，避免直接重启后端：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs-bluegreen.ps1
```

只同步代码/静态文件，不装依赖、不跑 DB、不重启：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\deploy-ecs.ps1 -SkipBuild -SkipBackendDeps -SkipDbMigration -NoRestart
```

关键规则：

- 只能从已合并且 CI 通过的 `origin/main` 部署。
- 如果 `deploy-ecs.ps1` 拒绝执行，不要绕过，先说明原因。
- 不上传 `.env`、`*.db`、token、state、node_modules、venv、日志。
- 部署后必须运行健康检查。

## 7. 线上排查默认只读

线上排查推荐话术：

```text
只读排查。
不创建、不删除、不发布、不取消任务。
不改数据库、不改 ECS 配置、不重启服务。
不打印 token、密码、cookie、Authorization。
如果你认为必须做写操作，先停下来说明原因和风险，等我确认。
```

API 只读冒烟：

```powershell
$env:ECOM_SMOKE_USER="2EU5"
$env:ECOM_SMOKE_PASSWORD="<临时提供>"
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-prod.ps1
```

敏感信息只能临时使用：

- 不写入文件。
- 不提交。
- 不打印 token / 密码 / cookie / Authorization。
- 不放进 PR 描述或 commit message。

## 8. 大任务先拆优先级

不要直接说“优化一下”。推荐：

```text
先不要改代码。
请把这个目标拆成 3-5 个优先级任务，每个任务说明：
- 目标
- 为什么现在做
- 影响范围
- 风险
- 验证方式
最后推荐最应该先做的 1 个。
```

然后只让 Codex 做第一个，避免一次改太大。

## 9. 代码审查要找风险

让 Codex review 时，使用代码审查模式：

```text
请按代码审查模式 review 这个改动。
优先找：
- bug
- 线上风险
- 数据损坏风险
- 鉴权/权限问题
- 并发问题
- 缺失的验证或测试

要求：
- 先列问题，按严重程度排序
- 每个问题给出文件和行号
- 不要先总结优点
- 如果没发现问题，明确说没发现，并说明残余风险
- 先不要改代码
```

## 10. 学代码要问调用链

想理解功能时，不要只问“这段代码什么意思”。推荐：

```text
帮我解释 XXX 功能。
不要改代码。
按这个结构：
1. 业务目标
2. 入口
3. 调用链：前端 → API 客户端 → 后端路由 → service → DB/Agent
4. 核心数据结构
5. 关键分支
6. 风险点
7. 如果我要改，应该从哪里下手
```

## 11. 复杂功能先做方案对比

复杂功能不要一上来实现，先比较方案：

```text
我要做 XXX。
先不要写代码。
请给我 2-3 个实现方案，对比：
- 改动范围
- 优点
- 缺点
- 风险
- 验证方式
最后推荐一个方案并说明原因。
```

确认方案后再执行。

## 12. 线上 Bug 先复现再修

线上 bug 推荐排查流程：

```text
线上出现 XXX。
先不要改代码。
请按排查流程：
1. 复现症状
2. 查页面/API/日志
3. 定位调用链
4. 判断最可能根因
5. 给修复方案和验证方案
6. 等我确认后再改
```

判断排查是否靠谱，看它有没有：

- 真实复现证据。
- 页面/API/日志状态。
- 前端组件、后端路由、数据字段的调用链。
- 临时绕过和根因修复的区别。

## 13. 数据库任务要先只读

线上真实数据库路径：

```text
backend/data.db
```

`backend/jvlang/data.db` 是旧路径/遗留空文件。

涉及数据库时，先说：

```text
涉及数据库，先不要修改。
请先：
1. 确认本地和 ECS 实际 DB 路径
2. 只读查看表结构和关键记录数量
3. 说明要不要迁移
4. 如果需要写入或改表，先给备份方案和回滚方案
5. 等我确认后再执行
```

任何写操作前必须有：

- 备份方案。
- 回滚方案。
- 明确 SQL 或脚本。
- 验证方案。

## 14. Agent / Playwright / RPC 要确认所有权

高风险目录：

```text
backend/jvlang/agent_main.py
backend/jvlang/agent_rpc/
backend/jvlang/crawler/
backend/jvlang/uploader/
backend/jvlang/login/
backend/jvlang/utils/browser.py
```

推荐话术：

```text
涉及 Agent / Playwright / RPC。
先不要改代码。
请先：
1. 读 AGENTS.md 和 CLAUDE.md，确认文件所有权
2. 判断哪些文件能改、哪些不能改
3. 说明调用链：前端/后端接口 → Agent registry → Agent RPC → Playwright 脚本
4. 说明风险：登录态、浏览器窗口、线程/WS、超时、重试、数据写入
5. 给出最小改动方案和验证方案
6. 等我确认后再改
```

服务端跨线程 WebSocket 调用必须走：

```python
agent_registry.call()
```

不要直接 `conn.call()`。

## 15. 重复操作沉淀成脚本

重复两次以上的操作，应考虑放进 `scripts/`。

推荐要求：

```text
这个操作以后会重复用。
请优先做成 scripts/ 下的脚本，并更新对应 skill/doc。
脚本要支持参数、dry-run、错误退出、不要打印敏感信息。
```

好脚本应该具备：

- 参数化。
- `-DryRun`。
- `$ErrorActionPreference = "Stop"`。
- 检查 `$LASTEXITCODE`。
- 不打印敏感值。
- 输出 `[ok]` / `[fail]` / `[info]`。
- 更新 `AGENTS.md`、`docs/CODEX_SETUP.md` 或对应 skill。

## 16. 前端不能只 build

前端任务推荐验证：

```text
不只 build；必须用浏览器验证页面、登录态、console/pageerror、关键 API、桌面/移动布局。
```

最低验证：

- `npm run build`
- 登录后打开真实页面。
- 检查 console error / pageerror。
- 检查关键 API 是否 200。
- 看页面是否显示真实数据，而不是只看到登录页。

## 17. 后端/API 要说明接口契约

做后端/API 改动时，先要求：

```text
先说明：
- 新增/修改哪些接口
- 鉴权方式是什么
- 是否按当前用户隔离数据
- 会不会影响现有前端调用
- 会不会影响 Agent RPC
- 数据库是否需要迁移
- 验证要跑哪些测试/API 请求
```

重点检查：

- 受保护接口是否使用 `get_current_user`。
- 查询/更新/删除是否按 `user_id` 隔离。
- 是否会阻塞 async event loop。
- 是否影响 Agent RPC。
- 前端 API 调用是否同步。

## 18. 判断 Codex 靠不靠谱

看四个词：

```text
证据、验证、边界、风险
```

可以追问：

```text
你这个结论的证据是什么？
请区分：
- 已验证事实
- 推测
- 未验证项
- 下一步验证方式
```

靠谱回答通常有：

- 具体文件、接口、命令。
- 真实验证结果。
- 明确未验证项。
- 残余风险。

## 19. 任务完成后给一个下一步

本项目规则要求 Codex 在任务完成后给一个下一步最优建议，但默认不执行。

推荐固定话术：

```text
任务完成后，请只给一个下一步最优建议。
说明：
- 目标
- 为什么现在做
- 范围
- 风险
- 验证方式

先问我要不要做，不要自动执行。
```

## 20. 日常万能模板

不确定怎么说时，直接用这段：

```text
我描述得不完整，你先帮我整理目标、范围、限制、验证，等我确认后再执行。

开始前先读 AGENTS.md / CLAUDE.md，确认 git 身份和工作树，再制定简短计划。

低风险只读检查可以直接做；涉及写数据、改数据库、重启 ECS、发布、提交/推送 GitHub，先问我。

完成后列出改动摘要、验证命令、验证结果、未验证项和残余风险。

任务完成后只给一个下一步最优建议，说明目标、原因、范围、风险、验证方式，先问我要不要做。
```

日常记住 5 个关键词：

```text
边界、规则、风险、验证、下一步
```
