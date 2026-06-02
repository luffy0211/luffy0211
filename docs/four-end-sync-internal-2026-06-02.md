# 四端同步内部决策文档 - 2026-06-02

## 背景

这份文档给我们自己看，用来决定当前本地、GitHub、ECS、Agent 模块，以及同事本地工作区之间怎么对齐。

当前有两个不同的本地工作区：

- 我们当前工作区：`C:\Users\Administrator\Desktop\ecom-image-optimizer`
- 同事审计文档里的工作区：`D:\zsh`

同事的审计结论只适用于他的 `D:\zsh`。我们当前工作区仍然是 `main...origin/main [ahead 1, behind 3]`，不能直接套用他文档里的“本地等于 GitHub”结论。

## 当前状态

### 我们当前工作区

```text
branch: main
state: ahead 1 / behind 3
local-only commit: 02ea276 Fix note platform filtering and doudian id capture
dirty files:
  M README.md
  ?? .codex/
  ?? .playwright-cli/
  ?? backend/data.db-shm
  ?? backend/data.db-wal
  ?? docs/note-reference-image-library-plan.md
  ?? docs/project-cleanup-whitelist.md
  ?? docs/project-system-map.md
```

本地提交 `02ea276` 必须保留，包含：

- 抖店上架后 20 秒刷新再抓商品 ID。
- 抖店提交失败时检测必填/校验错误，失败则不误抓旧 ID。
- 新增抖店后续抓 ID 测试脚本。
- 商品 API 返回 `listed_note_platforms`。
- `/jvlang/notes` 按商品已上架的平台显示图文发布平台。

### GitHub

```text
origin/main: 8c53e29 fix: validate qianniu delivery fields
```

GitHub 比我们当前本地多 3 个提交：

```text
8c53e29 fix: validate qianniu delivery fields
674b243 fix: harden qianniu upload flow
ea44e44 fix: harden pinduoduo submit click
```

这些提交必须保留，尤其是千牛/拼多多 uploader 的强化逻辑。

### ECS

ECS 当前是运行正常但代码来源不干净的混合态：

```text
active service: ecom-backend-green
active port: 8002
public health: ok
db: ok
agents: 1
```

ECS 当前包含：

- 我们的抖店 `DoudianSubmitBlockedError` 逻辑。
- 我们的 `listed_note_platforms` 图文平台过滤逻辑。
- 部分旧版/混合版千牛、拼多多代码。

ECS 当前版本状态：

```text
VERSION file: 2.0.63
EXE_VERSION file: 2.0.64
public /agent/version: version 2.0.64
public /agent/version: module_version 2.0.106
```

ECS 不能作为源码基准，只能作为备份和验证对象。

### Agent 模块

当前线上还在广播：

```text
module_version: 2.0.106
```

已知情况：

- `module-2.0.106.zip` 不包含同事最新千牛必填校验。
- `module-2.0.115.zip` 包含同事千牛修复。
- `module-2.0.115.zip` 不包含我们本地 `02ea276` 的抖店抓 ID 和图文过滤改动。

最终合并后应发布新模块版本，例如 `2.0.116` 或更高版本。不要继续广播 `2.0.106`。

## 同步决策

最终源码真相以 GitHub 为准，但要先把我们的本地提交回灌进去：

```text
base: origin/main @ 8c53e29
add:  02ea276 Fix note platform filtering and doudian id capture
```

保留：

- GitHub 上同事的 3 个提交。
- 我们本地 `02ea276`。
- ECS 中已经验证过、且等价于 `02ea276` 的抖店和图文过滤逻辑。

不直接保留：

- ECS 上旧版千牛/拼多多文件整体内容。
- ECS 的 `VERSION=2.0.63`。
- ECS 的 `MODULE_RELEASE.json=2.0.106`。
- ECS 上额外的旧目录、静态产物、日志、截图、缓存和历史脚本。

需要单独评审：

- 同事 `D:\zsh` 里未提交的 `backend/jvlang/uploader/qianniu_uploader.py` 改动。
- 如果同事确认这个 WIP 有价值，只能单独出 patch 或分支，不要直接混进四端同步主线。

## 推荐执行方案

### Step 0: 冻结直接部署

现在不要直接从任何本地目录部署 ECS。

原因：

- 我们当前本地 ahead/behind 分叉。
- 同事本地有未提交千牛 WIP。
- ECS 是混合态。
- 线上有 1 个 Agent 在线。
- 线上 Agent 模块仍是 `2.0.106`。

### Step 1: 在隔离目录生成同步候选版本

推荐用干净 worktree，不直接在当前脏工作区 rebase：

```powershell
$target = "$env:USERPROFILE\.codex\tmp\ecom-sync\reconcile-four-ends-20260602"
if (Test-Path $target) { git worktree remove --force $target }
git fetch origin main
git worktree add -b sync/reconcile-four-ends-20260602 $target origin/main
cd $target
git cherry-pick 02ea276
```

说明：

- `origin/main` 保留同事 3 个 GitHub 提交。
- `cherry-pick 02ea276` 回灌我们本地抖店和图文过滤修复。
- 我们已做过隔离预检，文本层面可以自动合并。

### Step 2: 核对关键标记

```powershell
Select-String -Path backend\jvlang\agent_rpc\rpc_upload_batch.py -Pattern "DoudianSubmitBlockedError"
Select-String -Path backend\jvlang\routers\products.py -Pattern "listed_note_platforms"
Select-String -Path frontend\src\app\jvlang\notes\page.tsx -Pattern "listed_note_platforms"
Select-String -Path backend\jvlang\uploader\qianniu_uploader.py -Pattern "read_delivery_errors|物流服务必填项未完整填写"
```

预期：

- 抖店失败检测存在。
- 图文平台过滤字段存在。
- 千牛必填校验存在。

### Step 3: 验证

```powershell
python -m py_compile `
  backend/jvlang/agent_rpc/rpc_upload_batch.py `
  backend/jvlang/routers/products.py `
  backend/jvlang/uploader/qianniu_uploader.py `
  backend/jvlang/uploader/pinduoduo_uploader.py `
  backend/jvlang/agent_scripts/txt33update.py `
  backend/jvlang/agent_scripts/test_doudian_post_submit_id.py

.\scripts\check-secrets.ps1 -All

cd frontend
npm run build
cd ..
```

如果隔离 worktree 没有 `node_modules`，前端 build 可以在主工作区清理同步后再跑，或者在隔离 worktree 内先安装依赖。

### Step 4: 推同步分支，不直接推 main

```powershell
git push origin sync/reconcile-four-ends-20260602
```

然后让同事 review 这个分支。

### Step 5: 同事 WIP 单独处理

同事的 `qianniu_uploader.py` 本地 WIP 不进入主同步分支。

处理方式：

1. 同事先导出 patch。
2. 我们确认是否保留。
3. 如果保留，单独开 `sync/coworker-qianniu-wip-20260602` 或后续 PR。

这样可以避免千牛高风险 uploader 变成不可追溯的混合文件。

### Step 6: 合并 GitHub 后再部署 ECS

同步分支 review 通过并合并后，再部署 ECS。

优先蓝绿发布：

```powershell
.\scripts\deploy-ecs-bluegreen.ps1 -StopOldAfterSwitch
```

部署后验证：

```powershell
.\scripts\verify-deploy.ps1 -RemoteHost root@47.118.16.115 -RemoteKey $env:USERPROFILE\.ssh\ZS.pem -RemotePort 8001
.\scripts\verify-deploy.ps1 -RemoteHost root@47.118.16.115 -RemoteKey $env:USERPROFILE\.ssh\ZS.pem -RemotePort 8002
Invoke-WebRequest -Uri https://jvlangai.com/api/jvlang/agent/version -UseBasicParsing | Select-Object -ExpandProperty Content
```

期望：

```json
{"version":"2.0.64","module_version":"2.0.116"}
```

如果仍然返回 `module_version: 2.0.106`，说明 Agent 模块发布或 ECS `MODULE_RELEASE.json` 没对齐。

## 风险点

- 不要从 ECS 整文件回灌 `qianniu_uploader.py` 或 `pinduoduo_uploader.py`。
- 不要把同事 `D:\zsh` 的未提交千牛 WIP 直接合入主同步。
- 不要提交 `.playwright-cli`、db-wal、日志、VSIX、output、graphify 目录。
- 不要直接 force push 或 reset main。
- 不要用普通部署覆盖当前 ECS 混合态，必须先让 GitHub 成为源码真相。

## 最终目标

最终四端应对齐为：

```text
GitHub main:
  contains origin/main 8c53e29 + our 02ea276

our local:
  clean, equal to GitHub main or sync branch

coworker local:
  clean, equal to GitHub main
  qianniu WIP kept as separate patch/branch if needed

ECS:
  deployed from clean GitHub commit
  active service healthy
  /agent/version returns correct module version

Agent module:
  new module package includes both coworker uploader fixes and our doudian/id changes
```
