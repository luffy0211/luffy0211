# uploader-self-heal

给 Jvlang 项目里 `process_single_item(page, item, index)` 形态的 Playwright 自动化加 step 级 checkpoint + AI 自愈 + 飞书报警。

---

## 这个 skill 干什么（一句话）

让 6 个 uploader 文件每一步都可监控，selector 类失败时让 DeepSeek 出新选择器试一次，验证两次才进缓存，全程审计日志 + 飞书通知。

## 覆盖范围

**会改这 6 个文件**:
- `backend/jvlang/uploader/doudian_uploader.py`
- `backend/jvlang/uploader/qianniu_uploader.py`
- `backend/jvlang/uploader/xiaohongshu_uploader.py`
- `backend/jvlang/uploader/shipinhao_uploader.py`（5 处 `page.evaluate` 不覆盖）
- `backend/jvlang/uploader/pinduoduo_uploader.py`
- `backend/jvlang/agent_scripts/txt33update.py`

**会新建这 2 个文件**（一次性，幂等）:
- `backend/jvlang/utils/checkpoint.py`
- `backend/jvlang/services/ai_selector_repair.py`

**不会动**: `crawler/` `login/` `agent_rpc/` `WX.py` `xhs_note_publisher.py` `services/` `utils/browser.py`。架构不同，硬套会坏。

---

## 怎么调用

### 首次安装（一次）

把 skill 的 SKILL.md 镜像到本地 `~/.claude/skills/`，让 Claude 的 Skill 工具能找到：

```bash
mkdir -p ~/.claude/skills/uploader-self-heal
cp -r skills/uploader-self-heal/* ~/.claude/skills/uploader-self-heal/
```

跟现有 `ecom-deploy` / `ecom-status` 一样的双拷贝模式。

### 在项目根目录调用

```
/uploader-self-heal             # dry-run，扫描 6 个文件输出"会改哪些"
/uploader-self-heal --apply     # 真写文件
/uploader-self-heal --target=pinduoduo --apply
/uploader-self-heal --target=doudian
```

### 直接跑脚本（不走 Skill 工具）

```bash
cd /c/Users/Administrator/Desktop/ecom-image-optimizer

# 1. 备份
git checkout -b backup/before-self-heal-$(date +%Y%m%d)
git checkout main

# 2. dry-run 扫描
PYTHONIOENCODING=utf-8 python skills/uploader-self-heal/scripts/analyze_uploader.py --target=all

# 3. 装两个模板（一次性）
cp skills/uploader-self-heal/templates/checkpoint_lib.py backend/jvlang/utils/checkpoint.py
cp skills/uploader-self-heal/templates/ai_repair_lib.py backend/jvlang/services/ai_selector_repair.py

# 4. 实际插桩（先建议 --target=pinduoduo 试一个）
PYTHONIOENCODING=utf-8 python skills/uploader-self-heal/scripts/inject_checkpoint.py --target=pinduoduo --apply

# 5. 验证
PYTHONIOENCODING=utf-8 python skills/uploader-self-heal/scripts/verify_changes.py --target=pinduoduo
```

---

## 跑完必须做的 4 件事

1. **`git diff` 人工过一遍** — checkpoint 块缩进、intent 文案是否合理
2. **跑一个真实任务验证** — 建议先选 pinduoduo（最简单）
3. **看监控有没有正常落盘**:
   ```bash
   tail -f backend/jvlang/state/uploader_metrics.jsonl
   ```
4. **满意后才 commit**:
   ```bash
   git add backend/jvlang/uploader/ backend/jvlang/agent_scripts/txt33update.py \
           backend/jvlang/utils/checkpoint.py backend/jvlang/services/ai_selector_repair.py
   git commit -m "feat: add step-level checkpoint + AI self-repair to uploaders"
   ```

skill **不会自动 commit**——这是有意的，让你看完 diff 自己决定。

---

## 出问题怎么回滚

```bash
git checkout HEAD -- backend/jvlang/uploader/ backend/jvlang/agent_scripts/txt33update.py
rm -f backend/jvlang/utils/checkpoint.py backend/jvlang/services/ai_selector_repair.py
```

或者直接切回备份分支：

```bash
git checkout backup/before-self-heal-<timestamp>
```

回滚干净，不留痕迹。已经在端到端测试中验证过。

---

## 已知限制

| 限制 | 说明 |
|------|------|
| **shipinhao 5 处 page.evaluate 不会被插桩** | JS 字符串裸跑在浏览器进程里，Python 侧拦截不到 |
| **AI 修复不处理网络/登录态/风控** | 只处理 selector 类（TimeoutError + "locator"/"selector" 关键词） |
| **AI 自愈不会 live re-execute 当前步骤** | 新 selector 落 candidate，下一次任务命中同 step 时 uploader 必须主动 `get_cached_selector(...)` 才能用上。无侵入版本就是这样——本期为主线设计 |
| **DeepSeek 配额** | 默认每平台每天 50 次自愈，失败率 < 70% 自动停用 24 小时 |
| **首次跑 inject 没装模板会报 ImportError** | 必须先 cp 两个 templates 到位，verify 会检查并提示 |

---

## 运行时监控落盘

| 文件 | 内容 |
|------|------|
| `backend/jvlang/state/uploader_metrics.jsonl` | 每步 ok/failed/repaired/cancelled，含耗时 |
| `backend/jvlang/state/selector_cache.json` | candidate / verified / expired 状态机 |
| `backend/jvlang/state/ai_repair_audit.jsonl` | AI 修复每次决策（含 reasoning，可对客户解释） |
| `backend/jvlang/state/ai_repair_quota.json` | 每平台每天用量计数 |
| `backend/jvlang/state/ai_repair_cooldown.json` | 触发 cooldown 的平台和到期时间 |

state/ 目录脚本会自动 mkdir，不需要手建。

---

## 飞书报警

复用 `backend/jvlang/services/notify_service.py` 的 `send()`，需要环境变量:

```
FEISHU_WEBHOOK_URL=...    # 必需，否则飞书静默失败
NOTIFY_FEISHU=true        # 默认 true
```

报警类型:
- **warning** — selector 类错误，AI 正在尝试修复
- **error** — 非 selector 类（网络/登录），不会被自愈
- **error** — AI 修复因配额或 cooldown 被阻断

---

## 调参（环境变量）

| 变量 | 默认 | 说明 |
|------|-----|------|
| `AI_REPAIR_DAILY_CAP` | 50 | 单平台单天 AI 修复上限 |
| `AI_REPAIR_SUCCESS_THRESHOLD` | 0.7 | 成功率低于此值触发 cooldown |
| `AI_REPAIR_WINDOW` | 50 | 成功率统计窗口（最近 N 次） |
| `AI_REPAIR_COOLDOWN_HOURS` | 24 | cooldown 时长 |
| `AI_REPAIR_ARIA_MAX_CHARS` | 8000 | 喂给 LLM 的 ARIA 树最大字符 |
| `AI_REPAIR_MIN_CONFIDENCE` | 0.6 | LLM 给的置信度低于此值不写 candidate |

---

## 依赖

- Python ≥ 3.10（contextvars + asynccontextmanager）
- 项目已有的 `notify_service` + `llm_router`（DeepSeek-chat 通过 `role="copywriter"`）
- `DEEPSEEK_API_KEY` 环境变量
