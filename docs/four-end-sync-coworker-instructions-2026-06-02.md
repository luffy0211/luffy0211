# 给同事的同步操作单 - 2026-06-02

这份文档给同事在 `D:\zsh` 使用。目标是让双方代码先对齐到同一个 GitHub 同步分支，再决定是否合入你本地未提交的千牛 WIP。

## 先确认边界

你那边的审计文档显示：

```text
D:\zsh HEAD == origin/main == 8c53e29
```

但我们这边当前工作区不是这个状态：

```text
C:\Users\Administrator\Desktop\ecom-image-optimizer
main...origin/main [ahead 1, behind 3]
local-only commit: 02ea276 Fix note platform filtering and doudian id capture
```

所以这次同步不能直接从你本地部署，也不能直接用 GitHub 覆盖 ECS。正确方向是：

```text
origin/main @ 8c53e29
  + 我们本地 02ea276
  = 四端同步候选分支
```

## 你那边先不要做的事

请先不要：

- 不要直接部署 ECS。
- 不要 force push。
- 不要整文件覆盖 `backend/jvlang/uploader/qianniu_uploader.py`。
- 不要提交 `.playwright-cli`、日志、db-wal、VSIX、output、graphify、截图、缓存。
- 不要把 ECS 上的旧混合文件直接回灌到 GitHub。

## 你本地 WIP 的处理方式

你当前有一个高风险未提交文件：

```text
M backend/jvlang/uploader/qianniu_uploader.py
```

这个文件属于 uploader 区域，且你本地、GitHub、ECS 三套内容都不同。请先把它导出成 patch，单独给我们评审。

在 `D:\zsh` 执行：

```powershell
git status --short --branch
git diff -- backend/jvlang/uploader/qianniu_uploader.py > qianniu-local-wip-20260602.patch
```

然后把 `qianniu-local-wip-20260602.patch` 发给我们。

如果你想用 Git 分支保存这个 WIP：

```powershell
git switch -c sync/coworker-qianniu-wip-20260602
git add backend/jvlang/uploader/qianniu_uploader.py
git commit -m "wip: adjust qianniu delivery and stock handling"
git push origin sync/coworker-qianniu-wip-20260602
```

注意：这个分支只保存千牛 WIP，不要混入其他未跟踪文件。

## 主同步分支的处理方式

我们这边会生成一个同步候选分支，预计名称：

```text
sync/reconcile-four-ends-20260602
```

这个分支会包含：

- GitHub 当前最新 3 个提交：
  - `8c53e29 fix: validate qianniu delivery fields`
  - `674b243 fix: harden qianniu upload flow`
  - `ea44e44 fix: harden pinduoduo submit click`
- 我们本地提交：
  - `02ea276 Fix note platform filtering and doudian id capture`

你拿到分支后，在 `D:\zsh` 这样 review：

```powershell
git fetch origin sync/reconcile-four-ends-20260602
git switch -c review/four-end-sync-20260602 origin/sync/reconcile-four-ends-20260602
```

核对关键逻辑：

```powershell
Select-String -Path backend\jvlang\agent_rpc\rpc_upload_batch.py -Pattern "DoudianSubmitBlockedError"
Select-String -Path backend\jvlang\routers\products.py -Pattern "listed_note_platforms"
Select-String -Path frontend\src\app\jvlang\notes\page.tsx -Pattern "listed_note_platforms"
Select-String -Path backend\jvlang\uploader\qianniu_uploader.py -Pattern "read_delivery_errors|物流服务必填项未完整填写"
Select-String -Path backend\jvlang\uploader\pinduoduo_uploader.py -Pattern "click_submit_and_wait_pdd"
```

预期：

- 抖店失败校验和 ID 抓取逻辑存在。
- 图文页面只显示商品已上架的平台。
- 千牛必填字段校验存在。
- 拼多多 submit 兜底逻辑存在。

## 你那边的验证命令

在 review 分支里执行：

```powershell
python -m py_compile `
  backend/jvlang/agent_rpc/rpc_upload_batch.py `
  backend/jvlang/routers/products.py `
  backend/jvlang/uploader/qianniu_uploader.py `
  backend/jvlang/uploader/pinduoduo_uploader.py

.\scripts\check-secrets.ps1 -All

cd frontend
npm run build
cd ..
```

如果你本地后端正在运行，也可以只读检查：

```powershell
.\scripts\status.ps1
```

但不要从 `D:\zsh` 直接部署。

## 需要你确认的问题

请你回复这几项：

1. `qianniu-local-wip-20260602.patch` 是否必须保留？
2. 如果必须保留，它解决的是哪个具体失败场景？
3. 这个 WIP 是否已经在线上或本地完整测过？
4. ECS 上除了这 10 个差异文件外，你是否知道还有必须保留的 ECS-only 代码？
5. Agent 模块是否同意在最终合并后从 `2.0.106` 升到新版本，例如 `2.0.116`？

## 最终合并和部署规则

同步候选分支 review 通过后：

1. 先合并到 GitHub。
2. 双方本地都拉到同一个 GitHub commit。
3. 再由我们用蓝绿发布部署 ECS。
4. 部署后验证 `/api/health`、`/api/jvlang/health`、`/api/jvlang/agent/version`。
5. `/agent/version` 不能继续返回 `module_version: 2.0.106`。

期望最终状态：

```text
GitHub main: includes coworker GitHub fixes + our 02ea276
our local: clean and aligned with GitHub
your local: clean and aligned with GitHub
ECS: deployed from clean GitHub commit
Agent module: new version includes both sides' required fixes
```

## 简短结论

你的 `D:\zsh` 先不要部署。你只需要先做两件事：

1. 把 `backend/jvlang/uploader/qianniu_uploader.py` 的本地 WIP 导出 patch 或提交到单独 WIP 分支。
2. 等我们推 `sync/reconcile-four-ends-20260602` 后，review 这个分支，确认千牛/拼多多/抖店/图文逻辑都在。
