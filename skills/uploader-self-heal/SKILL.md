---
name: uploader-self-heal
description: |
  给 Jvlang 项目里 process_single_item 形态的 Playwright 自动化插入 step 级 checkpoint + AI 自愈中间件 + 飞书报警。
  覆盖范围：5 个 uploader（doudian/qianniu/xiaohongshu/shipinhao/pinduoduo）+ agent_scripts/txt33update.py 共 6 个文件。
  不动 crawler / login / agent_rpc（架构不同，硬套会坏）。
  用户说"加自愈"/"插桩 uploader"/"uploader self-heal"/"self-heal"/"给 uploader 加 AI 自愈"时触发。
---

# uploader-self-heal — Uploader 步骤化插桩 + AI 自愈

## 这个 skill 干什么

给项目里 `process_single_item(page, item, index)` 形态的自动化文件，**自动**完成：

1. 用 AST 找到每个步骤（`await some_func(page, ...)` 形式）
2. 给每个步骤包一层 `async with checkpoint(platform=..., step=..., intent=...)`
3. 步骤失败时：
   - selector 类错误 → 调 LLM（DeepSeek-chat，复用 `llm_router.py`）出新 selector → 二次验证 → 落盘
   - 其他错误（网络/登录/风控）→ 飞书报警 + 原失败行为
4. 同步注入 `utils/checkpoint.py` 和 `services/ai_selector_repair.py` 两个新模块

跑完之后，业务代码挂了就有飞书报警；selector 类挂了 AI 自动修一次，验证两次才进缓存。

## 不做的事

- 不动 `backend/jvlang/login/*`（人工扫码流程，AI 帮不上）
- 不动 `backend/jvlang/agent_rpc/*`（单次 RPC，重试单元是整个 RPC）
- 不动 `backend/jvlang/crawler/*`（分页循环，需要单独 skill）
- 不动 `uploader/WX.py` 和 `uploader/xhs_note_publisher.py`（单函数巨型 body）
- 不动 `shipinhao_uploader.py` 里的 5 处 `page.evaluate`（AI 触达不到）
- 不自动 commit（推给用户看 diff 后自己决定）

## 触发词与对应行为

| 用户说 | 默认执行 |
|--------|---------|
| **"加自愈" / "插桩 uploader" / "uploader self-heal" / "给 uploader 加 AI 自愈"** | dry-run 模式，扫描全部 6 个文件，输出"会改哪些"报告 |
| **"加自愈 --apply"** | 真正写文件 |
| **"--target=pinduoduo"** | 只处理 pinduoduo |
| **"--target=all"** | 全部 6 个文件 |
| **"--skip-templates"** | 跳过 `templates/*.py` 复制（已注入过时用） |

---

## 6 步运行手册

### 步骤 0. 前置检查

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer

# 必须在干净的工作树或者只有非 uploader 改动
git status backend/jvlang/uploader/ backend/jvlang/agent_scripts/txt33update.py

# 备份分支（强烈建议）
git checkout -b backup/before-self-heal-$(date +%Y%m%d-%H%M%S)
git checkout main  # 回主分支干活
```

如果 `git status` 显示 uploader 目录有未提交改动，**停下来**——先让用户决定要不要先 commit 或 stash。

### 步骤 1. dry-run 扫描

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer
.venv/Scripts/python.exe skills/uploader-self-heal/scripts/analyze_uploader.py --target=all
```

输出 JSON 报告，每个文件给：
- `entry_function` 位置
- `wrappable_steps` 数量 + 每步的 `intent` / `line` / `call_name`
- `skipped` 项（helper / page method / evaluate）
- `warnings`（注释序号重复、giant if 块等）

**人工检查报告**，确认目标文件无误后再继续。

### 步骤 2. 注入 checkpoint 库（首次）

```bash
cp skills/uploader-self-heal/templates/checkpoint_lib.py backend/jvlang/utils/checkpoint.py
```

如果 `backend/jvlang/utils/checkpoint.py` 已存在：跳过，加 `--skip-templates` 参数。

### 步骤 3. 注入 AI 自愈库（首次）

```bash
cp skills/uploader-self-heal/templates/ai_repair_lib.py backend/jvlang/services/ai_selector_repair.py
```

同上，已存在就跳过。

### 步骤 4. 跑 inject 真正改文件

```bash
.venv/Scripts/python.exe skills/uploader-self-heal/scripts/inject_checkpoint.py \
    --target=all --apply
```

不带 `--apply` 是 dry-run，会打印"会改哪些行"但不写文件。

幂等：检测到已注入的 step 会跳过。

### 步骤 5. 验证

```bash
.venv/Scripts/python.exe skills/uploader-self-heal/scripts/verify_changes.py
```

会做：
1. `python -m py_compile` 全部改过的文件
2. `ast.parse` 二次确认语法
3. `grep` checkpoint 块数量对照 analyze 报告
4. 抽样 import smoke test（`from jvlang.uploader.doudian_uploader import process_single_item`）
5. 输出 `git diff --stat` + 后续操作提示

### 步骤 6. 用户决定

skill **不会自动 commit**。verify 通过后用户必须：
1. `git diff backend/jvlang/uploader/` 人工过一遍
2. 跑一个真实上传任务验证（最好选 pinduoduo，最简单）
3. 满意后 `git add` + `git commit -m "feat: add step-level checkpoint + AI self-repair to uploaders"`

---

## 6 个目标文件（已 AST 实测）

| 文件 | 顶层 step | 备注 |
|------|----------|------|
| `backend/jvlang/uploader/doudian_uploader.py` | 11 | 模板代表 |
| `backend/jvlang/uploader/qianniu_uploader.py` | 13 | 含 4 处 helper 应跳过 |
| `backend/jvlang/uploader/xiaohongshu_uploader.py` | 11 | 注释序号有重复 |
| `backend/jvlang/uploader/shipinhao_uploader.py` | 15 | 步骤埋在 `if title or image_files:` 块内 + 5 处 evaluate 跳过 |
| `backend/jvlang/uploader/pinduoduo_uploader.py` | 10 | 最干净，建议第一个跑 |
| `backend/jvlang/agent_scripts/txt33update.py` | ~11 | 同模板 |

---

## 跑完之后

- 监控数据：`backend/jvlang/state/uploader_metrics.jsonl`（运行时自动生成）
- 自愈缓存：`backend/jvlang/state/selector_cache.json`
- 审计日志：`backend/jvlang/state/ai_repair_audit.jsonl`
- 飞书报警：复用 `notify_service.send()`，需要 `FEISHU_WEBHOOK_URL` 环境变量

## 出问题怎么回滚

```bash
# 全部回退
git checkout HEAD -- backend/jvlang/uploader/ backend/jvlang/agent_scripts/txt33update.py
rm backend/jvlang/utils/checkpoint.py backend/jvlang/services/ai_selector_repair.py
```

或者直接切回备份分支：

```bash
git checkout backup/before-self-heal-<timestamp>
```

## 常见踩坑

- **shipinhao 的 5 处 page.evaluate 不会被插桩**——这是已知限制，AI 触达不到 evaluate 内部
- **AI 修复对登录态/网络/风控类失败不生效**——只处理 selector 类（TimeoutError / "locator" 关键词）
- **DeepSeek 配额/费用**：默认每平台每天 50 次自愈上限，失败率 < 70% 自动停用 24 小时
- **首次跑 inject 会因为 import 不到 `jvlang.utils.checkpoint` 报错**——必须先做步骤 2/3 把模板复制到位

## 依赖

- Python ≥ 3.10（contextvars + asynccontextmanager）
- `ast` 标准库
- 项目里已有的 `notify_service` / `llm_router`（DeepSeek-chat 通过 `role="copywriter"`）
