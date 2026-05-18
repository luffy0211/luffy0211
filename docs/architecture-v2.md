# Jvlang Agent 架构改造方案 v2

> 目标：将 EXE 从"业务逻辑容器"退化为"浏览器运行时 + 脚本引擎"，让业务代码可热更新，消除每次改爬虫/上传器就要重编 48MB EXE 的瓶颈。

---

## 一、问题陈述

### 现状

```
EXE 打包 (jvlang-agent.spec):
  ├── Python 运行时 + stdlib          ~15MB   (永不改)
  ├── playwright + aiohttp + ...      ~25MB   (极少改)
  ├── utils/browser.py + config.py    ~50KB   (偶尔改)
  └── 业务逻辑 ─────────────────────  ~300KB  (每次迭代都改 ✗)
      ├── crawler/tmall_crawler.py
      ├── crawler/doudian_product_crawler.py
      ├── uploader/doudian_uploader.py
      ├── uploader/xhs_note_publisher.py
      ├── login/taobao_login.py
      ├── login/weixin_login.py
      ├── agent_scripts/txt33.py
      ├── agent_scripts/txt33update.py
      ├── agent_rpc/rpc_3e3e_selection.py
      ├── agent_rpc/rpc_crawl_url.py
      ├── agent_rpc/rpc_upload_batch.py
      ├── agent_rpc/rpc_login.py
      ├── agent_rpc/rpc_get_login_status.py
      ├── agent_rpc/rpc_logout.py
      ├── agent_rpc/rpc_publish_note.py
      ├── agent_rpc/rpc_tracking_export.py
      ├── agent_rpc/rpc_after_sale_query.py
      ├── agent_rpc/rpc_doudian_monitor.py
      ├── ai/image_utils.py
      └── ai/note_copywriter.py
```

改一行爬虫 → 重编 48MB EXE → 上传 OSS → 用户下载。每次部署 3-5 分钟 + 用户侧等待。

### 核心矛盾

**EXE 里 99% 是不变的东西，0.6% 是需要频繁变化的业务逻辑。但它们是打包在一起的。**

---

## 二、目标架构

```
┌──────────────────────────────────────────────────────────────┐
│  ECS 服务器                                                   │
│                                                              │
│  ┌─────────────────────────────────────┐                    │
│  │ Script Bundle 管理                    │                    │
│  │ • crawler/    • uploader/            │                    │
│  │ • login/      • agent_rpc/           │                    │
│  │ • ai/         • agent_scripts/       │                    │
│  │   每次修改 → 自动生成 scripts_v{N}.zip │                    │
│  │   上传 OSS                           │                    │
│  └──────────────┬──────────────────────┘                    │
│                 │                                            │
│  ┌──────────────┴──────────────────────┐                    │
│  │ 分发器 (agent_registry.py 新增)       │                    │
│  │ • 握手对比版本号                      │                    │
│  │ • 按需下发 bundle zip                 │                    │
│  │ • 灰度发布 (agent 子集)               │                    │
│  │ • 版本回滚                            │                    │
│  └──────────────┬──────────────────────┘                    │
│                 │                                            │
│  ┌──────────────┴──────────────────────┐                    │
│  │ 任务执行 (task_executor.py)           │                    │
│  │ • 根据 task 类型拼装 RPC 请求          │                    │
│  │ • 包含 method + params + script_hash  │                    │
│  └──────────────────────────────────────┘                    │
│                                                              │
└──────────────────────┬───────────────────────────────────────┘
                       │ WebSocket
                       │ ① 握手: 上报 bundle_versions + playwright_version
                       │ ② 收到新 scripts.zip → 解压缓存
                       │ ③ RPC: {method, params, expected_bundle_hash}
                       │ ④ 结果: {result} / {error}
                       ▼
┌──────────────────────────────────────────────────────────────┐
│ 用户本地 — jvlang-agent.exe (永久固定,永不重建)                 │
│                                                              │
│  ┌──────────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │ WebSocket 连接    │  │ 脚本引擎      │  │ 浏览器管理     │  │
│  │ • 配对码          │  │ • 下载 bundle │  │ • launch      │  │
│  │ • 心跳            │  │ • 版本对比    │  │ • create_ctx  │  │
│  │ • 重连            │  │ • 本地缓存    │  │ • state mgmt  │  │
│  │ • 自更新 (EXE)    │  │ • import 执行  │  │ • popups      │  │
│  └──────────────────┘  └──────────────┘  └───────────────┘  │
│                                                              │
│  ┌──────────────────┐  ┌──────────────┐                     │
│  │ 基础设施 API       │  │ 脚本缓存目录   │                     │
│  │ agent_runtime 模块 │  │ scripts/      │                     │
│  │ • browser.py      │  │   v42/        │                     │
│  │ • config.py       │  │   v43/        │ ← 当前              │
│  │ • logger.py       │  │   manifest.json│                    │
│  └──────────────────┘  └──────────────┘                     │
│                                                              │
│  不包含: crawler/ uploader/ login/ ai/ agent_scripts/        │
│          agent_rpc/ — 全部从 ECS 拉取                         │
│                                                              │
│  保留: playwright, aiohttp, websockets, async/await 运行时    │
│        浏览器驱动, 状态文件管理, 图片/Excel 工具                │
└──────────────────────────────────────────────────────────────┘
```

---

## 三、协议设计

### 3.1 握手（连接建立后首次交互）

```
Agent → Server:
{
  "kind": "handshake",
  "agent_version": "2.0.0",          // EXE 自身版本
  "playwright_version": "1.45.0",
  "python_version": "3.11.9",
  "os": "win32",
  "cached_bundles": {                 // 本地已有的脚本包
    "scripts": "abc123def",           // SHA-256 hash
    "fallback": "999888777"           // 出厂预置
  }
}

Server → Agent:
{
  "kind": "handshake_ack",
  "ok": true,
  "required_bundle": {                // 如果没有变化,这个为 null
    "name": "scripts",
    "version": 47,
    "hash": "def456abc",
    "url": "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/scripts_v47.zip",
    "size": 51200                     // ~50KB, 便于显示进度
  },
  "server_time": "2026-05-14T10:00:00Z"
}
```

### 3.2 RPC 执行（替代当前 method/params 模式）

```
Server → Agent:
{
  "req_id": 42,
  "method": "crawl_url",
  "params": {
    "url": "https://detail.tmall.com/...",
    "source": "tmall"
  },
  "script_hash": "def456abc"          // 校验 bundle 版本
}

Agent → Server:
{
  "req_id": 42,
  "result": {
    "title": "xxx",
    "price": "99.00",
    "main_images": "C:\\...",
    ...
  }
}
```

### 3.3 Bundle 下载进度

```
Agent → Server:
{
  "kind": "event",
  "event": "bundle_download_progress",
  "data": {"pct": 45}
}
```

---

## 四、Script Bundle 格式

### 4.1 目录结构

```
scripts_v47.zip:
  ├── manifest.json          ← 版本元数据
  ├── config.py              ← 业务相关配置
  ├── crawler/
  │   ├── __init__.py
  │   ├── tmall_crawler.py
  │   ├── taobaoasyncio.py
  │   └── doudian_product_crawler.py
  ├── uploader/
  │   ├── __init__.py
  │   ├── doudian_uploader.py
  │   ├── weixin_uploader.py
  │   ├── shipinhao_uploader.py
  │   ├── xiaohongshu_uploader.py
  │   ├── qianniu_uploader.py
  │   ├── pinduoduo_uploader.py
  │   └── xhs_note_publisher.py
  ├── login/
  │   ├── __init__.py
  │   ├── taobao_login.py
  │   ├── weixin_login.py
  │   ├── shipinhao_login.py
  │   ├── doudian_login.py
  │   ├── qianniu_login.py
  │   ├── e3e3_login.py
  │   ├── xiaohongshu_login.py
  │   ├── xhs_note_login.py
  │   └── pinduoduo_login.py
  ├── agent_scripts/
  │   ├── __init__.py
  │   ├── txt33.py
  │   └── txt33update.py
  ├── ai/
  │   ├── __init__.py
  │   ├── image_utils.py
  │   └── note_copywriter.py
  └── handlers/
      ├── __init__.py            ← RPC_METHODS dict
      ├── crawl_url.py
      ├── selection.py
      ├── upload_batch.py
      ├── login.py
      ├── get_login_status.py
      ├── logout.py
      ├── publish_note.py
      ├── tracking_export.py
      ├── after_sale_query.py
      └── doudian_monitor.py
```

### 4.2 manifest.json

```json
{
  "name": "scripts",
  "version": 47,
  "hash": "def456abc",
  "created": "2026-05-14T10:00:00Z",
  "min_agent_version": "2.0.0",
  "min_playwright_version": "1.45.0",
  "files": {
    "crawler/tmall_crawler.py": "sha256-hash1",
    "uploader/doudian_uploader.py": "sha256-hash2"
  },
  "rpc_methods": [
    "crawl_url",
    "selection",
    "upload_batch",
    "login",
    "get_login_status",
    "logout",
    "publish_note",
    "tracking_export",
    "after_sale_query",
    "doudian_monitor"
  ]
}
```

### 4.3 生成机制

ECS 上 `scripts/` 目录每次 git push / 手动触发 → 生成新版本号 → zip + hash → 上传 OSS → 更新 `bundle_versions` 表。

```
后台脚本 (cron / webhook):
  1. 扫描 scripts/ 文件树 → 计算整体 SHA-256
  2. 对比上次 hash，无变化则跳过
  3. 有变化 → version++ → 打包 zip → 上传 OSS
  4. 写入数据库: bundle_versions(version, hash, oss_url, created_at)
```

---

## 五、EXE 内饰

### 5.1 保留（内置，永不重建）

| 模块 | 说明 |
|---|---|
| Python 3.11 + 标准库 | 运行时 |
| playwright (含 Chromium driver) | 浏览器自动化 |
| aiohttp, websockets | 网络通信 |
| `agent_runtime/browser.py` | 浏览器启动、context 创建、popup 处理、状态管理 |
| `agent_runtime/config.py` | 路径配置（IMAGE_ROOT, STATE_DIR 等），可被环境变量覆盖 |
| `agent_runtime/logger.py` | 日志 |
| `agent_runtime/script_engine.py` | **新增**：bundle 下载、缓存、import、执行 |
| `agent_main.py` | 精简版：配对 + WS + RPC 分发 + 自更新 |

### 5.2 删除（从 EXE 移到 ECS bundle）

- `crawler/` 全部
- `uploader/` 全部
- `login/` 全部
- `agent_scripts/` 全部
- `agent_rpc/` 全部
- `ai/` 全部
- `jvlang/services/crawler_service.py`
- `jvlang/services/uploader_service.py`
- `sqlalchemy` + `aiosqlite`（EXE 不再直接操作数据库）

### 5.3 script_engine.py 核心接口

```python
class ScriptEngine:
    def __init__(self, cache_dir: str, oss_base_url: str):
        ...
    
    async def ensure_bundle(self, required_hash: str, download_url: str = None) -> bool:
        """确保指定 hash 的 bundle 已缓存。如缺失则下载。返回是否成功。"""
    
    def get_handler(self, method: str):
        """返回 RPC handler 函数。从已缓存的 bundle 中 import。"""
    
    def get_active_hash(self) -> str | None:
        """当前已激活的 bundle hash。"""
```

### 5.4 执行流程

```python
# agent_main.py 的 _handle_rpc 变为:
async def _handle_rpc(ws, req_id, method, params, script_hash):
    # 1. 确保脚本包已缓存
    ok = await engine.ensure_bundle(script_hash)
    if not ok:
        await ws.send(json.dumps({"req_id": req_id, "error": "bundle not available"}))
        return
    
    # 2. 获取 handler
    handler = engine.get_handler(method)
    if not handler:
        await ws.send(json.dumps({"req_id": req_id, "error": f"unknown method: {method}"}))
        return
    
    # 3. 执行
    try:
        result = await handler(params)
        await ws.send(json.dumps({"req_id": req_id, "result": result}))
    except Exception as e:
        await ws.send(json.dumps({"req_id": req_id, "error": str(e)[:500]}))
```

---

## 六、ECS 侧改造

### 6.1 新增组件

| 组件 | 位置 | 说明 |
|---|---|---|
| `scripts/` 源目录 | `backend/jvlang/scripts/` | 业务逻辑源码（原 `crawler/` `uploader/` 等的副本或软链接） |
| Bundle 构建器 | `backend/jvlang/services/bundle_builder.py` | 目录→zip→hash→OSS 上传 |
| Bundle 分发器 | `backend/jvlang/services/bundle_distributor.py` | 握手比对，返回是否需要更新 |
| 版本管理 | 数据库表 `bundle_versions` | version, hash, oss_url, created_at |

### 6.2 `bundle_versions` 表

```sql
CREATE TABLE bundle_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bundle_name TEXT NOT NULL DEFAULT 'scripts',
    version INTEGER NOT NULL,
    hash TEXT NOT NULL UNIQUE,
    oss_url TEXT NOT NULL,
    size_bytes INTEGER DEFAULT 0,
    min_agent_version TEXT DEFAULT '2.0.0',
    active INTEGER DEFAULT 1,     -- 是否当前推荐版本
    rollout_pct INTEGER DEFAULT 100, -- 灰度百分比
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 6.3 `_handle_handshake` 流程

```python
async def _handle_handshake(ws, agent_id, payload):
    cached = payload.get("cached_bundles", {})
    
    # 查询当前推荐 bundle
    active = await db.get_active_bundle("scripts")
    
    if active.hash == cached.get("scripts"):
        # Agent 已有最新版，无需更新
        await ws.send_json({"kind": "handshake_ack", "ok": True, "required_bundle": None})
    else:
        # 需要更新
        await ws.send_json({
            "kind": "handshake_ack",
            "ok": True,
            "required_bundle": {
                "name": "scripts",
                "version": active.version,
                "hash": active.hash,
                "url": active.oss_url,
                "size": active.size_bytes,
            }
        })
```

### 6.4 灰度发布

```python
# bundle_versions 表支持 rollout_pct 字段
# agent_registry 按 agent_id hash 分配版本

def should_get_rollout(agent_id: str, pct: int) -> bool:
    """确定性分组：同一 agent 始终在同一组"""
    h = hashlib.md5(agent_id.encode()).hexdigest()
    return int(h[:4], 16) % 100 < pct
```

---

## 七、迁移路径

### 阶段 2A：抽取胶水层（不改 EXE 打包）

1. 从 `agent_main.py` 抽 `agent_runtime/browser.py` + `config.py` + `logger.py`
2. 新增 `agent_runtime/script_engine.py`（下载+缓存+import+执行）
3. 重构 `agent_main.py` 使用 `ScriptEngine` 进行 RPC 分发
4. **此时仍用旧 spec 打包**，但 handler 已通过 engine 加载
5. 在 dev 环境验证：engine 从本地 `scripts/` 目录加载 handler
6. 提交、构建一次新 EXE（这是最后一次业务逻辑变更导致的构建）

### 阶段 2B：上 ECS（这是真正解耦）

1. 创建 `backend/jvlang/scripts/` 目录，软链接 `crawler/` `uploader/` `login/` `agent_scripts/` `ai/` `agent_rpc/`
2. 实现 `bundle_builder.py` + 第一个 zip 包
3. 上传 OSS
4. `_handle_handshake` 下发 bundle
5. Agent 下载 → 缓存 → import → 执行
6. 全链路验证通过

### 阶段 2C：EXE 瘦身

1. 修改 `jvlang-agent.spec`：删除 `crawler/` `uploader/` `login/` `ai/` `agent_scripts/` `agent_rpc/` 的 datas 和 hiddenimports
2. 删除 `sqlalchemy` `aiosqlite` 依赖（EXE 不再碰数据库）
3. 构建最终版 EXE（~35MB，约 -13MB）
4. 更新 `start_agent.bat`，删除模块注入（不再需要）

### 阶段 2D：标准化

1. 灰度发布测试
2. 全量推送
3. 旧 EXE 兼容：握手时不带 `script_hash` 的旧版仍走旧路径（服务器兼容处理）

---

## 八、风险与缓解

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| 网络断开无可用 bundle | 低 | 高 | 本地持久缓存最近 2 个版本；出厂 EXE 预置一个 fallback bundle |
| bundle 版本与 playwright 版本不兼容 | 低 | 中 | manifest 含 min_playwright_version，agent 握手时报版本号，服务器不下发不兼容 bundle |
| zip 下载损坏 | 低 | 中 | SHA-256 校验 + 重试 3 次 |
| EXE 自更新时 bundle 不兼容 | 低 | 高 | EXE 更新先于 bundle，所有 bundle 声明 min_agent_version |
| 旧 EXE 无法使用新 bundle | 中 | 中 | 阶段 2D 兼容逻辑：旧 EXE 不下发 bundle，走旧 RPC 路径 |
| bundle 文件过大 | 极低 | 低 | 当前所有业务代码 ~300KB，zip 后 ~50KB，远小于 EXE |

---

## 九、FAQ

**Q: 和现在的 start_agent.bat 注入有什么区别？**

A: `.bat` 注入仍然需要用户本地有最新代码文件（在 EXE 同目录）。改后 Agent 自动从 OSS 下载，用户零操作。

**Q: agent_rpc 里的 handler 也放 bundle？**

A: 对。handler 是业务逻辑的入口，和 crawler/uploader 一样需要热更。

**Q: 为什么不用 Docker/虚拟机？**

A: 用户是 Windows 台式机，Playwright 需要操控本地 Edge 浏览器 + 读取桌面图片文件 + 维护各平台登录 state 文件。这些必须在用户本地。

**Q: 对现有功能有影响吗？**

A: 零影响。所有 RPC 方法的输入/输出不变，只是代码的物理位置从 EXE 移到了 ECS→Agent 下载缓存。

**Q: 同事的代码（crawler/uploader/login/agent_scripts）也要热更？**

A: 对，全部打包进 bundle。同事改完推代码，ECS 自动生成新版本，无感下发。

---

## 十、实施检查清单

- [ ] 阶段 2A: `agent_runtime/` 抽取 (browser/config/logger/script_engine)
- [ ] 阶段 2A: `agent_main.py` 重构为 ScriptEngine 模式
- [ ] 阶段 2A: 构建并验证新 EXE
- [ ] 阶段 2B: ECS `scripts/` 目录 + `bundle_builder.py`
- [ ] 阶段 2B: `bundle_versions` 表 + `bundle_distributor.py`
- [ ] 阶段 2B: 握手协议实现
- [ ] 阶段 2B: Agent 下载→缓存→执行全链路验证
- [ ] 阶段 2C: EXE spec 瘦身,删除 sqlalchemy 等数据库依赖
- [ ] 阶段 2C: 构建最终版 EXE,更新 `start_agent.bat`
- [ ] 阶段 2D: 灰度测试 → 全量 → 旧版兼容

---

> 状态: 待审核 · 创建: 2026-05-14
