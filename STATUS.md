# 项目进展与后续规划

> 维护状态：历史快照，非当前主线权威状态。
>
> 本文件记录的是旧 `ecom-image-optimizer` 详情页生成器阶段的信息，不能代表当前 `ecom-latest-protected-agent` / Jvlang 商品分发系统的真实架构、版本或待办。
>
> 当前主线请优先查看：
> - `README.md`
> - `AGENTS.md`
> - `CLAUDE.md`
> - `docs/codebase-recon-report.md`
> - 当前源码与近期 Git 历史

> 最后更新:2026-04-24
> 项目:`ecom-image-optimizer` — 叮当次元袋式童装 AI 电商详情页工具

---

## 一、项目定位(当前版本)

把原本"SKU 换装 + 跳舞视频"工具**重写**为一个对话式 AI 童装详情页生成器:

```
上传童装图 → AI 反推商品信息(JSON) → Agent 对话补齐需求
→ 生成 3 套风格方案 A/B/C → 用户选方案 → 并发生成多楼层图
→ Qwen-VL 质检 / OCR 自动回流 → Pillow 拼长图 → 下载
```

**垂直聚焦**:童装(0–14 岁),所有 prompt 模板 / Agent 话术都围绕童装场景。

**模型分工**:
- 图像生成 `gpt-image-2`(DMX 代理,`curl_cffi` + chrome120 绕 TLS)
- 对话/规划/翻译 `qwen-plus-latest`(百炼 OpenAI 兼容)
- 反推/质检/OCR `qwen3-vl-plus`(或 SiliconFlow Qwen3-VL-32B)

---

## 二、已完成(P0 + P1 全部)

### 后端 `backend/`
- **新架构**:`services_v2/` + `routers_v2/` 并行挂载,老服务保留但不使用
- **SQLite + SQLModel**:`Task / Floor / Variant / Message` 持久化,任务状态机 `collecting → planning → confirmed → generating → done`
- **DMX 图像服务** (`services_v2/image_service.py`):
  - 支持 `/images/generations` + `/images/edits`(多参考图 multipart)
  - **流式 `partial_image_b64`** 事件 → 写入 preview Variant(前端轮询可见),最终写真图时清理 preview
- **Qwen 视觉** (`services_v2/qwen_vision.py`):
  - `describe()` 反推童装 JSON,自动识别 `input_type`: `flat / mannequin / model`
  - `check_quality()` 一次返回 `{clarity, text_errors, subject_consistency, kidswear_safety, overall_score}`
  - `check_text_errors()` 专项 OCR(仅 loose 楼层,海报/文案)
- **Prompt Builder** (`services_v2/prompt_builder.py`):
  - `_INPUT_TYPE_HINTS` 按输入类型给不同英文指令(人台保留版型/袖长/下摆;真人模特整件衣服 100% 保留只换脸/姿势)
  - `retry_feedback` 注入下轮 prompt 做自愈
- **Agent Orchestrator** (`services_v2/agent_orchestrator.py`):
  - `kickoff_intro` 主动第一条识别 + 信息清单
  - `chat_stream` SSE 流式对话
  - `generate_plans` / `adjust_plans`(基于某方案微调重生成)
  - `confirm_plan` / `narrate_floor_plan` / `narrate_generation_summary`
- **生成服务** (`services_v2/generate_service.py`):
  - 并发生楼层,QC 不通过最多 2 次回流,取最高分 variant 置为 current
  - 流式 partial 写 preview → 最终清理
- **路由**:
  - `/api/agent/chat` SSE / `/api/agent/plan` / `/api/agent/plan/adjust` / `/api/agent/confirm`
  - `/api/tasks` CRUD + `/api/tasks/{id}/floors/reorder` + `/api/tasks/{id}/longimage`
  - `/api/generate/all` / `/api/generate/regenerate` / `/api/generate/edit`

### 前端 `frontend/`
- **三栏布局**(参考叮当):Sidebar 任务列表 / 中央 AgentChat / 右侧 FloorGallery
- **AgentChat** (`components/agent/AgentChat.tsx`):流式气泡、ReactMarkdown、3 方案卡片、"🎛️ 调整"按钮做方案微调、智能触发("继续"自动生成方案)
- **FloorGallery** (`components/gallery/FloorGallery.tsx`):
  - `@dnd-kit` 拖拽排序(乐观更新 + 失败回滚)
  - 方向键 `←/→` 切换楼层历史版本
  - "长图预览"Modal,URL 带时间戳防缓存
- **全局轮询** (`app/page.tsx`):任务存在 `generating / planning` 时每 15s 刷新
- **Sidebar** 状态徽章:`generating` 时显示 Loader2 旋转图标
- **API 层** (`lib/api.ts`):新增 `reorderFloors / adjustPlans`

### 开发体验
- **项目级自动调用矩阵**(本次新增):
  - `CLAUDE.md` 顶部加"🤖 自动调用矩阵(强制规则)"
  - `.claude/settings.local.json` 加 5 类 hooks:UserPromptSubmit 关键词提示 / PreToolUse 前端守卫 / PostToolUse 手写命令提醒 + 构建提醒 / SessionStart 清单
  - 白名单放行 `Bash(bash skills/*)` / `Bash(node skills/*)`
- 已有 skills:`ecom-status / ecom-deploy / ecom-tunnel / ecom-debug / ecom-image`

---

## 三、下次继续优先做什么(按优先级)

### P0 — 未端到端验证(必须先做)
1. **跑一遍完整链路**:上传童装图 → 反推 → 对话 → 生成方案 → 选方案 → 生成 4 楼层 → 长图下载
   - 观察:流式 partial 是否正确显形?QC 回流是否触发?OCR 专项是否在 loose 楼层生效?方案"调整"按钮是否能重生成?
   - 工具:直接打开前端 / `skills/ecom-debug`
2. **输入类型识别准确率**:分别用"平铺图 / 人台图 / 真人模特图"各跑一次,看 `describe()` 返回的 `input_type` 是否准
3. **方案微调跑一次**:选 A 方案 → 点"🎛️ 调整" → 输入"配色换马卡龙" → 验证新 3 方案确实围绕反馈改

### P1 — 体验与稳定性
1. **Outputs 自动清理**:现在 `outputs/` 无限增长,加 7 天 TTL 清理任务(参考旧 `uploads/` 清理逻辑)
2. **Upload 限流/大小校验**:公网 cpolar 免费版 ~1MB,前端 `compressImage` 已做但后端应有兜底
3. **SSE 断线重连**:`lib/api.ts` 的 `agentChat` 现在断了不会重连,长对话易丢 token
4. **任务导出 JSON**:便于出问题时复现,`GET /api/tasks/{id}/export` 返回完整 Task+Messages+Plans+Floors
5. **飞书告警接入 v2**:生成失败 / QC 连续 2 次不通过 → 发飞书(复用 `services/notification_service.py`)
6. **成本追踪**:每次 DMX 调用记录 `size / model / 费用`,写 SQLite `CostLog` 表,首页顶栏显示今日花费

### P2 — 能力扩展
1. **BiRefNet 蒙版保护**:真人模特输入时,抠出衣服区域生成 mask,调 `/images/edits` 带 mask 做"只换模特/背景,衣服 100% 保留"
2. **批量模式**:一次上传 10 个 SKU,共享同一方案批量生成(并发控制在 3)
3. **模板市场**:把当前 `prompt_builder` 的楼层模板抽成 JSON,前端可选"双十一大促风 / 新生儿软萌风 / 户外游乐风"
4. **A/B 对比导出**:同一 SKU 用 2 个方案各生成一份长图,并排对比 PNG

### P3 — 长期
- 用户认证(如果从单用户工具扩展到多用户)
- 任务队列(Celery/RQ)替代 asyncio.gather,避免单进程阻塞
- Docker 化部署,摆脱 Windows 本地依赖

---

## 四、关键配置提醒

### 环境变量(`.env`)
```
OPENAI_BASE_URL=<DMX 代理>
OPENAI_API_KEY=<代理 Key>
OPENAI_IMAGE_MODEL=gpt-image-2
DASHSCOPE_API_KEY=<百炼 Key>
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_CHAT_MODEL=qwen-plus-latest
QWEN_VISION_MODEL=qwen3-vl-plus
```

### 启动命令
```bash
# 后端
cd backend && python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 前端 dev
cd frontend && npm run dev

# 一键部署(走 skill)
bash skills/ecom-deploy/scripts/deploy.sh
```

### 下次进入时快速上手
1. 看本文件
2. 跑 `node skills/ecom-status/scripts/status.js` 看后端
3. `git log --oneline -20` 看最近改动
4. 有 UI 问题用 playwright 截图;有库疑问先 context7

---

## 五、已知风险/坑

- **DMX gpt-image-2 TLS**:必须用 `curl_cffi + chrome120 impersonate`,普通 httpx/openai-python 会被 Cloudflare 拦
- **Qwen JSON mode**:大段 prompt 时偶尔返回带 ```json 包裹,`_clean_markdown` 已兜底但仍要警惕
- **cpolar 上传**:免费版 ~1MB,童装图必须压缩后上传
- **Next.js 16**:静态导出 `output: "export"`,不可用 API Routes,所有后端逻辑必须走 `:8000`
- **Windows 环境**:Git Bash 下 `npx` 要 `cmd /c` 包装(全局 CLAUDE.md 已写)

---

## 六、仓库

- GitHub:`2EU55/ecom-image-optimizer`(master 分支)
- 主计划文件:`C:\Users\Administrator\.claude\plans\encapsulated-dancing-river.md`
