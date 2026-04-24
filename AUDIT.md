# 项目全面审计清单 (2026-04-25)

三份 agent 审计:后端 / 前端 / 运维。按优先级逐批修复,每批完成勾选。

---

## 🔴 P0-安全 (9项) — 第 1 批

- [ ] **#1** 路径遍历:`upload_ids` / `v.image_url` 未校验 → `_resolve_path()` 白名单
  - `routers_v2/tasks.py:89,286,326` / `generate.py:91,117` / `generate_service.py:232`
- [ ] **#2** 500 返回 `str(exc)` 会泄露 `Authorization: Bearer sk-…` → 剥 token
  - `main.py:108-124`
- [ ] **#3** 僵尸清理 `select(Variant).where(image_url=="")` 范围过大 → 只筛 stuck task 的 floors
  - `main.py:48-54`
- [ ] **#4** `/tasks/X/variant/Y/current` 不校验 Y 归 X → join Floor 断言 task_id
  - `routers_v2/tasks.py:198-209`
- [ ] **#5** bg task fire-and-forget 无异常处理 → `add_done_callback` + 失败写 status
  - `routers_v2/generate.py:73`
- [ ] **#8** SSH root 直连 → `PermitRootLogin prohibit-password`
- [ ] **#9** Nginx 缺 HSTS/X-Frame/X-Content-Type/Referrer → 加 4 行 header

## 🔴 P0-前端 (3项) — 第 2 批

- [ ] **#5f** 流式消息被父刷新覆盖 → 只按 task.id 重置,不按 length
  - `AgentChat.tsx:24-26`
- [ ] **#6f** handleSend 读 stale task/plans 闭包 → fetch getTask() 再判断
  - `AgentChat.tsx:82-99`
- [ ] **#7f** `URL.createObjectURL` 渲染中调用泄露 → useMemo + revoke 清理
  - `TaskForm.tsx:142,217`
- [ ] **#3f** FloorCard 键盘监听与 input 焦点冲突 + 多卡同时响应 → bail if input, scope to card
  - `FloorGallery.tsx:339-347`
- [ ] **#4f** TaskForm submit 无 dup-guard → useRef submitting
- [ ] **#5fr** agentChat 重试会重复 onDelta → resume 时清最后一条 assistant

## 🟠 P1-运维 (7项) — 第 3 批

- [ ] **#4o** `/var/backups/ecom/` 空 → 立跑 + 改 cron.daily
- [ ] **#5o** `deploy-to-server.sh` 已本地化 ✅ (已完成)
- [ ] **#6o** 前端原子替换有 404 窗口 → 软链 releases/<ts> → current
- [ ] **#7o** certbot lock 残留 → 清 + dry-run 验过
- [ ] **#8o** journald 无上限 → SystemMaxUse=200M
- [ ] **#9o** DMX 额度负值持续失败 → 前端明确提示 insufficient_user_quota
- [ ] **#3o** Nginx default_server 404 → `ssl_reject_handshake on;`

## 🟠 P1-后端 (8项) — 第 4 批

- [ ] **#6b** SQLite 无 WAL,并发写易锁 → `PRAGMA journal_mode=WAL`
- [ ] **#7b** Qwen 大图阻塞事件循环 → `asyncio.to_thread` + 下采样
- [ ] **#8b/9b** list_tasks / get_task 全表扫 → SQL 下推 + 按 task_id 过滤
- [ ] **#10b** CORS `*` + 无 auth → API key guard 依赖
- [ ] **#11b** regenerate/edit 把额外 prompt commit 到 floor,累积膨胀
- [ ] **#12b** `_post_files` 的 `dir()` 检查 hack + fh 提前关闭 → 改 bytes 读入
- [ ] **#13b** `split("```")` 解析脆弱 → 正则 `\{.*\}` 提取
- [ ] **#16b** DASHSCOPE_API_KEY 实际打 SiliconFlow → 改为 QWEN_API_KEY 避免误用

## 🟡 P2 (13项) — 最后统一扫

- FloorGallery 失败态/正在跑/空态样式
- alert/prompt 全替换为 toast
- ErrorBoundary reset
- TS `any` 收紧
- 持久化 currentTaskId 404 处理
- accessibility (alt/role/lang)
- Next.js 16 font-face 挪到 globals
- fetchJson 加 timeout + ApiError 类
- ReactMarkdown 流式期间跳过
- fail2ban nginx jail
- Nginx gzip_vary + rate limit
- `_call_stream_sync` 线程不可取消
- `_cleanup_old_files` 未递归

---

## 执行 log (实时更新)

- 2026-04-25 启动全面修复

