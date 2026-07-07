# Agent 模块热更新系统 — 设计文档

**版本**: 1.0
**日期**: 2026-05-23
**状态**: 待用户审核

---

## 一、问题定义

### 现状

Agent EXE (85MB PyInstaller onefile) 包含全部代码。每次修改任何 crawler/uploader/login 
代码都需要：
1. 重建 85MB EXE（PyInstaller，2-4 分钟）
2. 上传到 OSS（公网 3-5 秒 / ECS 内网 1 秒）
3. 更新 ECS VERSION 文件
4. 所有客户端启动时下载 85MB 新 EXE → 替换 → 重启

**痛点**：改一行代码也要走完整流程。客户频繁下载 85MB 体验差。开发和部署都慢。

### 目标

- 修改业务代码后 **30 秒内部署**，客户启动时 **秒级更新**（下载量 < 300KB）
- 现有业务代码 **零改动**
- 不改变任意现有功能
- 仅当新增 PyPI 依赖时才需重建完整 EXE（预估 3-6 月一次）

---

## 二、方案概述

**模块热更新**：Agent EXE 退化为"运行时壳"（Python + Playwright + WebSocket + 基础工具），
所有业务代码（crawler/uploader/login/agent_rpc/config）从 ECS 下载到本地目录，
Python 通过 `sys.path.insert(0, module_dir)` 优先加载本地最新版本。

这是 **Electron asar 热更新 / RPA runtime + 云流程 / VS Code extensions** 模式在 Python 
桌面应用上的应用。

---

## 三、模块分层

### 基础层（EXE 内置，3-6 月更新一次）

```
agent_main.py              WebSocket 连接 + RPC 分发 + 模块下载逻辑
utils/browser.py           BrowserSession（进程级单例）
utils/logger.py            日志
utils/excel.py             Excel 读写
utils/image.py             图片工具
VERSION                    EXE 版本号
```

### 热加载层（ECS 下载，任意频率更新）

```
config.py                  平台 URL、选择器、Excel 列映射、环境配置
agent_rpc/                 RPC handler（rpc_upload_batch, rpc_crawl_url, ...）
uploader/                  6 个平台上架器（weixin, shipinhao, xhs, doudian, qianniu, pinduoduo）
crawler/                   爬虫（tmall, 3e3e, doudian, ...）
login/                     各平台登录流程
jvlang/services/           crawler_service, uploader_service, pricing（Agent 端使用的）
jvlang/ai/                 image_utils（裁剪等）
agent_scripts/             txt33 等辅助脚本
```

### 分层原则

**频繁改的出去，极少改的留下。** 基础层只放满足以下所有条件的文件：
1. 被几乎所有其他模块依赖（browser, logger）
2. 内容高度稳定（上次改动在 3 个月以前）
3. 不包含平台特定的业务逻辑

---

## 四、启动加载流程

```
Agent 启动 (main)
  │
  ├─ 1. _read_version_at_startup() → EXE_VERSION
  ├─ 2. import 基础模块（browser, logger 等）  ← 此时 import config 走 EXE 内置 fallback
  ├─ 3. 浏览器预热（BrowserSession.get()）
  ├─ 4. 设备配对 / token 验证
  ├─ 5. WebSocket 连接 ECS
  ├─ 6. GET /api/jvlang/agent/version
  │     → 返回 { version, download_url, module_version, module_url, module_sha256, min_exe_version }
  ├─ 7. 检查 EXE 版本更新（已有逻辑，不变）
  │     └─ 需要更新 → 下载新 EXE → updater.bat → 退出（现有流程）
  ├─ 8. 检查模块版本更新
  │     ├─ module_version <= 本地缓存版本 → 跳过，用缓存
  │     ├─ EXE_VERSION < min_exe_version → 跳过，用缓存（日志告警）
  │     └─ 需要更新 → 下载 module.zip
  │           ├─ 校验 SHA256
  │           │   ├─ 匹配 → 解压到 %LOCALAPPDATA%/Jvlang/modules/v{version}/
  │           │   └─ 不匹配 → 重试 1 次 → 仍失败 → 用缓存旧版本 + 上报错误
  │           └─ 更新 manifest.json → {"active_version": "1.1.63"}
  ├─ 9. 注册 HotReloadFinder 到 sys.meta_path[0]  ← 关键步骤（见"Import Hook"章）
  ├─ 10. from agent_rpc import RPC_METHODS  ← 此时 import 热加载版本
  └─ 11. ws_loop()  ← 正常 RPC 等待
```

### 关键约束

步骤 9 必须在步骤 10 之前。步骤 2 已经 import 了基础层模块，但不会 import 业务模块。
`agent_main.py` 当前第 216 行 `from agent_rpc import RPC_METHODS` 需要移到步骤 9 之后。

**不能只用 `sys.path.insert(0, ...)`**。PyInstaller 的 FrozenImporter 在 `sys.meta_path` 中，
优先级高于 `sys.path` 的 PathFinder。如果 `jvlang.config` 等模块已被 FrozenImporter 收录，
热加载目录中的新版文件永远不会被加载。必须用自定义 import hook。

---

## 五-A、Import Hook 机制（核心）

### 为什么不能用 sys.path

PyInstaller onefile EXE 通过 `FrozenImporter`（注册在 `sys.meta_path` 中）加载内置模块。
Python 3 的 import 顺序是：`sys.meta_path` → `sys.path`。
FrozenImporter 优先级永远高于 sys.path 中的 PathFinder。

如果 `jvlang.config` 已被 FrozenImporter 收录（因为 EXE 内置了 config.py），
即使热加载目录在 sys.path 最前面，Python 也会先用 FrozenImporter 加载旧版本。

### 解决方案：HotReloadFinder

在 `sys.meta_path` 最前面插入自定义 finder，拦截 import 请求，
对热加载目录中存在的模块优先从文件系统加载。

```python
import importlib.abc
import importlib.machinery
import os
import sys

class HotReloadFinder(importlib.abc.MetaPathFinder):
    """在 FrozenImporter 之前拦截 import，优先从热加载目录加载模块。"""

    def __init__(self, module_dir: str):
        self._dir = module_dir
        # 热加载目录中有对应文件的模块名集合（用于快速判断）
        self._known: set[str] = set()
        self._index(module_dir)

    def _index(self, root: str, prefix: str = ""):
        """扫描热加载目录，建立可加载模块索引"""
        for name in os.listdir(root):
            if name == "__pycache__":
                continue
            path = os.path.join(root, name)
            if name.endswith(".py") and os.path.isfile(path):
                modname = name[:-3]
                full = f"{prefix}{modname}" if prefix else modname
                self._known.add(full)
            elif os.path.isdir(path):
                has_init = os.path.isfile(os.path.join(path, "__init__.py"))
                if has_init:
                    # 常规包：注册 + 递归
                    full = f"{prefix}{name}" if prefix else name
                    self._known.add(full)
                    self._index(path, f"{full}.")
                else:
                    # 命名空间包（如 jvlang/ 不含 __init__.py）：
                    # 不注册自身，但递归扫描子目录（子包/模块会被注册）
                    new_prefix = f"{prefix}{name}." if prefix else f"{name}."
                    self._index(path, new_prefix)

    def find_spec(self, fullname: str, path, target=None):
        # 快速路径：不在热加载目录中 → 交给 FrozenImporter 等
        if fullname not in self._known:
            return None

        # 已在 sys.modules → 不重复加载
        if fullname in sys.modules:
            return None

        # 定位文件
        parts = fullname.split(".")
        py_path = os.path.join(self._dir, *parts) + ".py"
        pkg_init = os.path.join(self._dir, *parts, "__init__.py")

        if os.path.isfile(py_path):
            loader = importlib.machinery.SourceFileLoader(fullname, py_path)
            return importlib.machinery.ModuleSpec(fullname, loader)
        elif os.path.isfile(pkg_init):
            loader = importlib.machinery.SourceFileLoader(fullname, pkg_init)
            pkg_dir = os.path.dirname(pkg_init)
            return importlib.machinery.ModuleSpec(
                fullname, loader, submodule_search_locations=[pkg_dir]
            )

        return None  # 不在热加载目录 → 让其他 importer 处理
```

### 注册时机

```python
# agent_main.py 的 main() 函数中，在模块下载完成后：
module_dir = await ensure_modules_loaded()
if module_dir:
    sys.meta_path.insert(0, HotReloadFinder(module_dir))
    logger.info(f"[hot-reload] HotReloadFinder 已注册: {module_dir}")
else:
    logger.info("[hot-reload] 无热加载模块，使用 EXE 内置版本")
```

### 工作流程示例

以 `from jvlang.config import BROWSER_CHANNEL` 为例：

1. Python 调用 `sys.meta_path[0]` → HotReloadFinder
2. HotReloadFinder 检查 `fullname='jvlang.config'` 是否在 `_known` 中
3. 在（热加载目录有 jvlang/config.py）→ 返回 SourceFileLoader 加载的 ModuleSpec
4. Python 用它加载热加载版本 → 完成 ✅

以 `from jvlang.utils.browser import launch_browser` 为例：

1. Python 调用 `sys.meta_path[0]` → HotReloadFinder
2. `fullname='jvlang.utils.browser'` 不在 `_known`（browser.py 不在热加载目录）
3. 返回 None
4. Python 继续尝试 `sys.meta_path[1]` → FrozenImporter
5. FrozenImporter 找到 `jvlang.utils.browser`（内置）→ 加载 ✅

### 命名空间包兼容性

热加载目录中 `jvlang/` 目录**不包含 `__init__.py`**，使其成为命名空间包。
这样 Python 可以合并热加载层的 `jvlang.services` / `jvlang.ai` / `jvlang.config`
和 FrozenImporter 提供的 `jvlang.utils` / `jvlang.database`。

`HotReloadFinder` 的 `_index()` 方法会递归扫描所有包含 `__init__.py` 的子目录，
但不要求根目录 `jvlang/` 有 `__init__.py`。

---

## 五-B、热加载模块目录结构

```
%LOCALAPPDATA%/Jvlang/modules/
├── manifest.json              ← {"active_version": "1.1.63", "previous_versions": ["1.1.62"]}
├── v1.1.62/                   ← 保留上一个版本（回滚用）
│   ├── config.py
│   ├── agent_rpc/
│   ├── uploader/
│   ├── crawler/
│   ├── login/
│   ├── agent_scripts/
│   └── jvlang/
│       ├── __init__.py
│       ├── config.py          ← 与根 config.py 内容相同（兼容两种 import 路径）
│       ├── services/
│       │   ├── __init__.py
│       │   ├── crawler_service.py
│       │   └── pricing.py
│       └── ai/
│           ├── __init__.py
│           └── image_utils.py
└── v1.1.63/
    └── （同上结构）
```

### 为什么 `jvlang/config.py` 和根 `config.py` 都要有

现有代码中两种 import 方式并存：
- `import config` / `from config import ...`（login/、rpc_upload_batch.py）
- `from jvlang.config import ...`（uploader/ 等）

热加载模块目录的根路径在 `sys.path` 中，`config.py` 在根目录满足前者；
`jvlang/config.py` 满足后者。打包脚本会自动复制生成，不是手动维护两份。

---

## 六、API 设计

### GET /api/jvlang/agent/version（扩展现有端点）

现有返回：
```json
{
  "version": "1.1.62",
  "download_url": "https://...oss.../jvlang-agent.exe"
}
```

扩展后（新增 3 个可选字段，老 EXE 忽略）：
```json
{
  "version": "2.0.0",
  "download_url": "https://...oss.../jvlang-agent.exe",
  "module_version": "1.1.63",
  "module_url": "https://...oss.../modules/module-1.1.63.zip",
  "module_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "min_exe_version": "2.0.0"
}
```

字段说明：
- `module_version`：热加载模块版本号（semver）
- `module_url`：模块 zip 的 OSS 下载地址
- `module_sha256`：SHA256 哈希，Agent 下载后校验
- `min_exe_version`：此模块要求的最低 EXE 版本。Agent EXE 版本低于此值时拒绝加载，继续用缓存旧模块

### 版本管理文件

ECS 上新增文件 `MODULE_RELEASE.json`（仓库根目录）：
```json
{
  "module_version": "1.1.63",
  "module_url": "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/modules/module-1.1.63.zip",
  "module_sha256": "e3b0c44...",
  "min_exe_version": "2.0.0"
}
```

`/agent/version` 端点读取此文件并合并到响应中。

### 灰度发布与测试隔离（Update Channel）

为防止测试版 EXE 意外推送给所有生产客户端，引入 **update channel** 机制：

**Agent 端**（新增 5 行）：

```python
# agent_main.py
UPDATE_CHANNEL = os.getenv("JVLANG_UPDATE_CHANNEL", "stable")

# check_for_update() 中：
channel_param = f"?channel={UPDATE_CHANNEL}" if UPDATE_CHANNEL != "stable" else ""
resp = await http_request("GET", f"/agent/version{channel_param}")
```

`JVLANG_UPDATE_CHANNEL` 可设在 `.env` 文件中，EXE 启动时自动加载：
```bash
# .env（测试用）
JVLANG_UPDATE_CHANNEL=beta
```

**ECS 端**（扩展现有端点）：

```python
@router.get("/version")
async def agent_version(channel: str = "stable"):
    if channel == "beta":
        version = _read_version("VERSION_BETA")
        download_url = os.getenv("AGENT_BETA_DOWNLOAD_URL", "")
    else:
        version = _read_version("VERSION")
        download_url = os.getenv("AGENT_DOWNLOAD_URL", "...")
    # ... 同样处理 module_version / module_url
```

**发布流程**：

```
测试阶段:
  ECS:
    VERSION       = 1.1.62   ← 生产客户端看到的
    VERSION_BETA  = 2.0.0    ← 测试客户端看到的
    AGENT_DOWNLOAD_URL       = jvlang-agent.exe (旧版)
    AGENT_BETA_DOWNLOAD_URL  = jvlang-agent-v2.0.0-beta.exe

  开发者机器:
    .env: JVLANG_UPDATE_CHANNEL=beta
    → Agent 调用 /agent/version?channel=beta
    → 拿到 2.0.0 → 自动更新到测试版

  生产客户:
    不设 JVLANG_UPDATE_CHANNEL（默认 stable）
    → Agent 调用 /agent/version
    → 拿到 1.1.62 → 无更新

测试完成，全量发布:
  1. 上传正式 2.0.0 EXE 到 jvlang-agent.exe（替换旧版）
  2. VERSION 改为 2.0.0
  3. VERSION_BETA 可删或保留给下一轮测试
  4. 所有生产客户端下次启动看到 2.0.0 → 自动更新
```

**向后兼容**：老 EXE（1.x）不传 `?channel=` 参数 → API 默认 `channel=stable` → 拿到 VERSION 文件的值 → 行为完全不变。

---

## 七、跨层 Import 兼容性分析（经 HotReloadFinder）

### Hot-load → Base（HotReloadFinder 不拦截，FrozenImporter 加载）

```python
# uploader/shipinhao_uploader.py（热加载层）
from jvlang.utils.browser import launch_browser, create_context  # → 基础层
from jvlang.utils.logger import setup_logger                      # → 基础层
```

`jvlang.utils.browser` 不在热加载目录 → HotReloadFinder 返回 None →
FrozenImporter 找到内置模块 → 加载 ✅

### Hot-load → Hot-load（HotReloadFinder 拦截）

```python
# agent_rpc/rpc_upload_batch.py（热加载层）
from config import BROWSER_CHANNEL, get_state_file     # → 热加载层 config.py
import importlib
mod = importlib.import_module("uploader.shipinhao_uploader")  # → importlib 也走 sys.meta_path，HotReloadFinder 拦截 ✅
```

`config` 在热加载目录 → HotReloadFinder 拦截 → 加载热加载版本 ✅

### Base → Hot-load（仅 browser.py 早于 HotReloadFinder 注册）

```python
# utils/browser.py（基础层，在 HotReloadFinder 注册前 import）
try:
    from jvlang.config import AGENT_EDGE_PROFILE_DIR, AGENT_BROWSER_MODE
except ImportError:
    try:
        from config import AGENT_EDGE_PROFILE_DIR, AGENT_BROWSER_MODE
    except ImportError:
        AGENT_EDGE_PROFILE_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ...), "Jvlang", "edge-profile")
        AGENT_BROWSER_MODE = "auto"  # 硬编码 fallback
```

browser.py 已有完整 try/except/fallback 链。在 HotReloadFinder 注册前执行，
使用硬编码 fallback。AGENT_EDGE_PROFILE_DIR 和 AGENT_BROWSER_MODE 极少变动 ✅

### `importlib.import_module` 动态加载（同样走 sys.meta_path）

```python
# agent_rpc/rpc_upload_batch.py
mod = importlib.import_module("uploader.shipinhao_uploader")
```

`importlib.import_module` 内部同样调用 `sys.meta_path` → HotReloadFinder 拦截 ✅

---

## 八、容错矩阵

| 场景 | Agent 行为 | 用户感知 |
|------|-----------|---------|
| 首次启动（无任何缓存） | 使用 EXE 内置模块 | 正常启动，功能与旧版一致 |
| 缓存最新，与 ECS 一致 | 直接用缓存，0 下载 | 正常启动 |
| ECS 有新版本，下载成功 | 解压 → 激活 → 使用新模块 | 正常启动 + 新功能生效 |
| 下载失败（网络问题） | 告警日志，使用本地缓存旧版本 | 正常启动，功能为上次版本 |
| SHA256 校验不匹配 | 丢弃 → 重试 1 次 → 仍失败用旧版本 | 正常启动 + 上报错误到 ECS |
| 新模块 import 报错 | 捕获异常，回退 EXE 内置模块 | 正常启动 + traceback 上报 ECS |
| 完全离线 | 使用本地缓存 | 正常启动 |
| ECS 模块被回滚 | 下次启动检测到版本号变小 → 下载旧版本 zip | 下次启动恢复正常 |
| EXE 版本过低 | 拒绝加载新模块，用缓存版本 | 正常启动 + 日志提示"请升级基础程序" |

**核心原则：任何情况下 Agent 都能正常启动和运行。** 最坏情况是使用 EXE 内置的旧模块。

---

## 九、安全设计

三层防护：

1. **HTTPS 传输**：所有通信走 nginx HTTPS（已有）
2. **API 返回 SHA256**：hash 通过 HTTPS 传输，中间人无法在不破解 TLS 的情况下篡改
3. **Agent 本地校验**：下载后计算文件 SHA256，与 API 返回的 hash 严格比对，不匹配则丢弃

对独立开发者场景足够。如果未来需要更高安全级别（如防 ECS 被攻破后下发恶意代码），
可增加 Ed25519 代码签名（模块构建时签名 → Agent 验证签名），但这超出了当前需求。

---

## 十、开发工作流

### 改业务代码（新流程，30 秒）

```bash
# 1. 修改代码
vim backend/jvlang/uploader/shipinhao_uploader.py

# 2. 提交
git add . && git commit -m "fix(shipinhao): ..." && git push

# 3. 一键部署模块（新脚本 build_modules.py）
python build_modules.py
# → 打包 module-1.1.63.zip (~200KB)
# → 计算 SHA256
# → 上传到 OSS (modules/module-1.1.63.zip)
# → 更新 ECS MODULE_RELEASE.json (module_version = 1.1.63)
# → 输出: "模块 v1.1.63 已部署，客户端下次启动生效"
```

### 改基础代码（和现在一样，3-6 月一次）

```bash
cd backend/jvlang && build_agent.bat   # 构建 EXE
cd ../.. && python upload_agent.py      # 上传 OSS
# 更新 ECS VERSION 文件
```

---

## 十一、build_modules.py 详细设计

### 11.1 输入

| 参数 | 来源 | 默认值 | 说明 |
|------|------|--------|------|
| version | `--version X.Y.Z` 或 VERSION 文件 | VERSION 文件内容 | 模块版本号 |
| source_dir | `--source` 或自动检测 | `backend/jvlang/` | 源码根目录 |
| channel | `--channel` | `stable` | beta 版本上传到不同 OSS 路径 |

### 11.2 文件收集规则

```
纳入模块 zip 的源文件:
  backend/jvlang/config.py
  backend/jvlang/agent_rpc/*.py          (含 __init__.py)
  backend/jvlang/uploader/*.py           (含 __init__.py)
  backend/jvlang/crawler/*.py            (含 __init__.py)
  backend/jvlang/login/*.py              (含 __init__.py)
  backend/jvlang/services/crawler_service.py
  backend/jvlang/services/uploader_service.py
  backend/jvlang/services/pricing.py
  backend/jvlang/ai/image_utils.py
  backend/jvlang/agent_scripts/txt33.py
  backend/jvlang/agent_scripts/txt33update.py  (如果存在)

排除（基础层，不进 zip）:
  backend/jvlang/utils/*.py
  backend/jvlang/agent_main.py
  backend/jvlang/VERSION
```

### 11.3 打包步骤

```
1. 版本号解析
   - 如果 --version 指定 → 使用指定版本
   - 否则读取 repo_root/VERSION → 使用该版本号
   - 校验 semver 格式 (X.Y.Z)

2. 创建临时构建目录
   build_dir = tempfile.mkdtemp(prefix="module-build-")

3. 复制文件到构建目录（双重路径）
   a. 根级别（for `import config` / `from uploader.xxx import ...`）:
      copy config.py → build_dir/config.py
      copy agent_rpc/  → build_dir/agent_rpc/     (含 __init__.py)
      copy uploader/   → build_dir/uploader/       (含 __init__.py)
      copy crawler/    → build_dir/crawler/        (含 __init__.py)
      copy login/      → build_dir/login/          (含 __init__.py)
      copy agent_scripts/ → build_dir/agent_scripts/
   
   b. jvlang 子目录（for `from jvlang.config import ...` / `from jvlang.services.xxx import ...`）:
      mkdir build_dir/jvlang/
      copy config.py → build_dir/jvlang/config.py         ← 与根 config.py 相同
      mkdir build_dir/jvlang/services/
      copy services/crawler_service.py → build_dir/jvlang/services/
      copy services/uploader_service.py → build_dir/jvlang/services/
      copy services/pricing.py → build_dir/jvlang/services/
      touch build_dir/jvlang/services/__init__.py
      mkdir build_dir/jvlang/ai/
      copy ai/image_utils.py → build_dir/jvlang/ai/
      touch build_dir/jvlang/ai/__init__.py
      注意: build_dir/jvlang/ 不创建 __init__.py（命名空间包）

4. 完整性校验
   - 扫描 build_dir 中所有 .py 文件的 import 语句
   - 验证每个 import 的目标模块：
     a. 在 build_dir 中存在 → OK
     b. 在基础层中存在（预定义列表）→ OK
     c. 都不存在 → 报错，阻止打包
   - 验证 jvlang/ 目录不含 __init__.py

5. 打包
   zip_path = f"dist/module-{version}.zip"
   shutil.make_archive(zip_path, 'zip', build_dir)

6. 计算 SHA256
   sha256 = hashlib.sha256(open(zip_path, 'rb').read()).hexdigest()

7. 上传 OSS
   target = f"modules/module-{version}.zip"
   bucket.put_object_from_file(target, zip_path)

8. 更新 ECS MODULE_RELEASE.json
   - 如果 channel == "beta":
     更新 MODULE_RELEASE_BETA.json
   - 否则:
     更新 MODULE_RELEASE.json (stable)
   
   更新方式: 通过 SSH 写入 ECS 上的文件，或通过内部 API

9. 清理
   shutil.rmtree(build_dir)
   打印: "模块 v{version} 已部署 (channel={channel}), {size}KB, sha256={sha256[:12]}..."
```

### 11.4 import 完整性校验规则

```python
# 基础层已知模块（这些在 EXE 中，不需要在 zip 中）
BASE_MODULES = {
    'utils', 'utils.browser', 'utils.logger', 'utils.excel', 'utils.image',
    'playwright', 'playwright.async_api',
    'aiohttp', 'websockets', 'openpyxl', 'bs4', 'lxml', 'requests',
    'asyncio', 'json', 'os', 'sys', 'time', 'logging', 're', 'pathlib',
    'importlib', 'traceback', 'hashlib', 'subprocess', 'secrets', 'string',
    'platform', 'datetime', 'collections', 'typing', 'io', 'shutil',
    'jvlang.utils', 'jvlang.utils.browser', 'jvlang.utils.logger',
    'jvlang.utils.excel', 'jvlang.utils.image',
}

def validate_imports(build_dir: str) -> list[str]:
    """返回无法解析的 import 列表。空列表 = 通过。"""
    errors = []
    for py_file in glob_all_py_files(build_dir):
        imports = parse_imports(py_file)  # 用 ast 模块解析
        for imp in imports:
            if imp in BASE_MODULES:
                continue
            if module_exists_in_build_dir(build_dir, imp):
                continue
            errors.append(f"{py_file}: cannot resolve import '{imp}'")
    return errors
```

### 11.5 命令行接口

```bash
# 正常部署（stable channel）
python build_modules.py

# 部署到 beta channel（测试）
python build_modules.py --channel beta

# 指定版本号（覆盖 VERSION 文件）
python build_modules.py --version 1.1.64

# 仅打包不部署（本地检查）
python build_modules.py --dry-run

# 仅校验模块完整性
python build_modules.py --check-only
```

---

## 十二、可观测性与健康上报

### 12.1 模块加载状态上报

Agent 在 HotReloadFinder 注册后，通过 WebSocket 向 ECS 上报一次性健康事件：

```json
{
  "kind": "event",
  "event": "module_health",
  "data": {
    "exe_version": "2.0.0",
    "module_version": "1.1.63",
    "status": "ok",
    "load_time_ms": 2340,
    "source": "hot_reload",
    "errors": []
  }
}
```

status 取值：
- `"ok"` — 热加载成功，使用最新模块
- `"fallback_cache"` — 下载失败，使用缓存旧版本
- `"fallback_builtin"` — 下载失败 + 无缓存，使用 EXE 内置模块
- `"degraded"` — 热加载成功但有非致命警告（如某个子模块 import 失败）

### 12.2 ECS 端 Dashboard 查询

`agent.py` 端点新增：

```
GET /api/jvlang/agent/module-health-summary
  → 返回所有 Agent 的模块健康汇总:
  {
    "total_agents": 12,
    "on_latest": 10,
    "on_older": 1,
    "on_builtin_fallback": 1,
    "versions_in_use": {"1.1.63": 10, "1.1.62": 1, "builtin": 1}
  }
```

### 12.3 异常告警

ECS 检测到以下情况应触发告警（初期通过日志 + 飞书通知，后期可接 Prometheus）：

| 条件 | 级别 | 含义 |
|------|------|------|
| 任意 Agent 连续 3 次 `fallback_builtin` | 警告 | 可能模块损坏或网络长期不通 |
| >30% Agent 在旧版本停留 >24h | 提醒 | 客户可能长期不重启 |
| 任意 Agent 的 `degraded` 状态 | 信息 | 非致命错误，累计观察 |

---

## 十三、崩溃循环保护

### 13.1 问题场景

如果新模块有 bug 导致 Agent 启动后崩溃（如 import 时触发无限循环、内存溢出等非预期错误），
Agent 重启后会再次下载相同的模块 → 再次崩溃 → 无限循环。

### 13.2 检测机制

`manifest.json` 记录每次激活的模块版本及其 Crash 计数：

```json
{
  "active_version": "1.1.63",
  "version_history": {
    "1.1.63": {"activated_at": "2026-05-23T15:00:00", "crash_count": 0},
    "1.1.62": {"activated_at": "2026-05-20T10:00:00", "crash_count": 0}
  }
}
```

### 13.3 保护逻辑

Agent 启动时，在 `ensure_modules_loaded()` 之后、注册 HotReloadFinder 之前：

```
1. 读取 manifest.json 中 active_version 的 crash_count
2. 如果 crash_count >= 3:
   - 标记该版本为 "blocked"
   - 自动回退到上一个正常版本 (crash_count = 0 的最新版本)
   - 如果无可用旧版本 → 回退 EXE 内置模块
   - 上报 "module_health" 事件 (status="auto_rollback")
3. 注册一个 "生存确认" 定时器:
   - 注册 HotReloadFinder
   - 等待 30 秒
   - 如果 Agent 还活着 → 将 crash_count 重置为 0，写入 manifest.json
4. 每次启动后，将 active_version 的 crash_count += 1，写入 manifest.json
   注意: 必须在步骤 3 的 30 秒生存确认完成前写入
```

### 13.4 实现细节

```python
def _record_startup(version: str):
    """启动时调用：记录版本启动尝试"""
    manifest = _read_manifest()
    history = manifest.setdefault("version_history", {})
    entry = history.setdefault(version, {"activated_at": datetime.now().isoformat(), "crash_count": 0})
    entry["crash_count"] += 1
    entry["last_start_attempt"] = datetime.now().isoformat()
    _write_manifest(manifest)

def _confirm_alive(version: str):
    """启动 30 秒后调用：确认 Agent 存活"""
    manifest = _read_manifest()
    entry = manifest.get("version_history", {}).get(version, {})
    entry["crash_count"] = 0
    entry["last_alive_confirmed"] = datetime.now().isoformat()
    _write_manifest(manifest)

def _check_crash_loop(version: str) -> bool:
    """返回 True 表示检测到崩溃循环，应回退"""
    manifest = _read_manifest()
    entry = manifest.get("version_history", {}).get(version, {})
    return entry.get("crash_count", 0) >= 3
```

---

## 十四、磁盘空间管理

### 14.1 空间预估

| 项目 | 大小 | 说明 |
|------|------|------|
| 单个模块版本目录 | ~300-500KB | .py 源文件 + .pyc 缓存 |
| 模块 zip（OSS） | ~100-200KB | 压缩后 |
| EXE（v2.0 含 fallback） | ~85MB | 首版不变 |
| Playwright browsers | ~300MB | 不变（Chromium） |
| Edge user data | ~50-200MB | 不变（BrowserSession profile） |

### 14.2 保留策略

```
modules/
├── v1.1.63/     ← 当前版本 (active)
├── v1.1.62/     ← 上一个版本 (保留，回滚用)
├── v1.1.60/     ← 将被清理 (仅保留最近 2 个)
└── v1.1.59/     ← 将被清理
```

规则：
- **始终保留**：当前活跃版本 + 上 1 个版本
- **自动清理**：启动时删除版本号排第 3 及更早的目录
- **blocked 版本立即删除**：崩溃循环检测标记为 blocked 的版本在下次成功启动后清除
- **手动触发**：`--reset` 参数清除所有模块缓存（和现有行为一致）

### 14.3 磁盘告警

Agent 启动时检查模块目录所在磁盘剩余空间：
- 剩余 < 500MB → 日志警告
- 剩余 < 200MB → 删除所有非活跃版本，保留 1 个；仍不足 → 跳过模块下载，用内置模块

---

## 十五、性能分析

### 15.1 HotReloadFinder 开销

每次 Python import 都会经过 `sys.meta_path` 的全部 finder。HotReloadFinder 在 `sys.meta_path[0]`，
每次 import 都先被调用。

| 操作 | 耗时 | 说明 |
|------|------|------|
| `fullname in self._known` | O(1) ~100ns | Python set 查找 |
| `fullname in sys.modules` | O(1) ~100ns | Python dict 查找 |
| `os.path.isfile` (仅当在 _known 中) | ~1-5μs | 文件系统调用 |
| 不在 _known 中的模块（绝大多数） | **~100ns** | 仅为一次 set 查找 |

**结论**：对不在热加载目录中的模块（99% 的 import），HotReloadFinder 仅消耗约 100ns，
在所有 import 的累计开销可忽略不计（< 1ms 总量）。

### 15.2 模块下载时间

| 场景 | 耗时 | 说明 |
|------|------|------|
| 本地缓存命中（版本相同） | < 10ms | 仅读取 manifest.json 比较版本号 |
| 下载新模块（200KB） | 1-3s | 取决于客户网络 |
| 下载 + 解压 + 注册 | 2-5s | 总计 |

### 15.3 启动时间影响

| 阶段 | 当前 | 改造后 | 差异 |
|------|------|--------|------|
| 浏览器预热 | 10-60s | 10-60s | 不变 |
| 设备配对 | 3-30s | 3-30s | 不变 |
| 模块检查/下载 | 0s | 0-5s | +0~5s |
| 首次 RPC 就绪 | 同上 | 同上 | 几乎不变 |

---

## 十六、FMEA 故障模式与影响分析

### 16.1 完整故障矩阵

| # | 故障模式 | 触发条件 | 局部影响 | 系统影响 | 严重度 | 检测方式 | 缓解措施 |
|---|---------|---------|---------|---------|--------|---------|---------|
| F1 | 模块 zip 下载超时 | 客户网络差，OSS 不可达 | 模块更新失败 | 用缓存或内置模块，功能不变 | 低 | Agent 日志 + module_health 事件 | 30s 超时 + 1 次重试 |
| F2 | SHA256 校验失败 | OSS 文件损坏、传输错误 | 丢弃下载文件 | 用缓存或内置模块，功能不变 | 低 | SHA256 比对 | 重试 1 次 → 告警 → 回退 |
| F3 | 模块解压后 import 失败 | 代码 bug（语法错误、import 不存在） | 该模块无法加载 | 整体回退 EXE 内置模块 | 中 | try/except import agent_rpc | 捕获异常 → 回退 → 上报 traceback |
| F4 | 崩溃循环 | 模块导致 C 扩展崩溃、内存溢出 | Agent 反复重启 | 客户无法使用 | 高 | crash_count 计数器 | 3 次后自动回退到上一个正常版本 |
| F5 | jvlang/__init__.py 误入热加载目录 | 打包脚本 bug | 命名空间包被毒化 | 基础层模块可能无法 import | 中 | 构建脚本校验 + HotReloadFinder 索引检查 | 构建时拦截，不发布 |
| F6 | 热加载模块包含了基础层同名模块 | 打包脚本 bug | HotReloadFinder 拦截了基础模块 | 可能加载错误版本的 browser/logger | 高 | 构建脚本文件列表白名单 | 构建时拦截 |
| F7 | ECS MODULE_RELEASE.json 损坏 | 磁盘故障、人为误操作 | /version 返回空 module_version | 所有 Agent 不更新模块 | 低 | API 层 JSON 解析 try/except | API 返回空 module_version → Agent 跳过 |
| F8 | 磁盘空间耗尽 | 模块版本未清理、客户磁盘满 | 下载失败、解压失败 | 用内置模块，功能正常但降级 | 低 | Agent 磁盘检查 | 自动清理旧版本 + 500MB 阈值告警 |
| F9 | ECS 被攻破，下发恶意模块 | 安全漏洞 | 所有客户端运行恶意代码 | 灾难性 | 极高 | SHA256 校验（HTTPS 通道） | Ed25519 签名（未来增强） |
| F10 | 网络中间人篡改模块 | 客户网络被劫持 | 下载恶意代码 | 灾难性 | 极高 | SHA256 校验 | hash 通过 HTTPS API 获取，篡改可检测 |
| F11 | 热加载模块与基础 EXE API 不兼容 | 模块用了新版 browser API | import 失败或运行时错误 | 功能降级 | 中 | min_exe_version 检查 | 阻止加载不兼容模块 |
| F12 | 多 Agent 共享同一机器 | 虚拟机/终端服务场景 | 两个 Agent 争抢 modules/ 目录 | 文件锁冲突 | 低 | 每个 Agent 独立 manifest（agent_id 隔离） | 暂不支持，未来考虑 |

### 16.2 严重度分级

| 级别 | 定义 | 要求 |
|------|------|------|
| 极高 | 安全漏洞、数据丢失 | 必须消除 |
| 高 | Agent 不可用 | 自动恢复 |
| 中 | 功能降级 | 自动恢复或手动干预 |
| 低 | 不影响核心功能 | 日志记录，累计监控 |

---

## 十七、测试策略

### 17.1 单元测试（不需要 Playwright/浏览器）

| 测试项 | 测试内容 | 覆盖场景 |
|--------|---------|---------|
| HotReloadFinder._index() | 正确索引目录结构中的所有模块 | 正常、空目录、嵌套包 |
| HotReloadFinder.find_spec() | 拦截热加载模块，放行基础模块 | 命中、未命中、重复加载 |
| _parse_version() | semver 比较 | 正常、不等于位数、非数字 |
| SHA256 校验 | 正确/错误 hash | 匹配、不匹配、文件不存在 |
| manifest.json 读写 | 正确序列化/反序列化 | 正常、文件损坏、磁盘满 |
| crash_count 逻辑 | 崩溃循环检测 | 0 次、2 次、3 次、重置 |
| build_modules 文件收集 | 正确包含/排除文件 | 正常、新增文件、删除文件 |
| build_modules 完整性校验 | 检测缺少的 import 依赖 | 正常、缺失依赖 |

### 17.2 集成测试（需要 EXE 或接近 EXE 的环境）

| 测试项 | 测试内容 |
|--------|---------|
| 完整的模块下载→解压→注册流程 | 用本地 HTTP server 模拟 ECS |
| 模块版本号比较与跳过逻辑 | version 相同/不同 |
| 磁盘空间不足时的降级行为 | 模拟磁盘满 |
| 崩溃循环自动回退 | 连续 3 次启动 → 自动回退 |
| 老版本 EXE 与新模块 API 的兼容性 | min_exe_version 拒绝加载 |

### 17.3 端到端测试（需要真实 EXE）

| 测试项 | 测试内容 |
|--------|---------|
| 完整 OTA 更新路径 | 1.x → 2.0 → 热更新模块 → 正常运行 |
| channel=beta 隔离 | beta 机器不触发 stable 更新 |
| channel=stable 全量发布 | stable VERSION 更新后所有客户端升级 |
| 降级回退 | 部署有问题模块 → Agent 自动回退内置版本 |

### 17.4 开发者自测 Checklist（上线前必须通过）

```
□ [ ] 构建 EXE (build_agent.bat) 成功，--check smoke test 通过
□ [ ] 部署模块 (build_modules.py) 成功
□ [ ] 启动新 EXE，观察日志：HotReloadFinder 已注册
□ [ ] 触发一次 RPC（如 login 或 crawl），确认热加载模块正确加载
□ [ ] 部署一个有 bug 的模块（如故意写错 import），确认 Agent 回退内置模块
□ [ ] 部署正确模块，确认 Agent 恢复热加载
□ [ ] 设置 JVLANG_UPDATE_CHANNEL=beta，确认走 beta 通道
□ [ ] 模拟磁盘空间不足，确认降级行为
□ [ ] 老 EXE (1.x) 启动，确认不受新模块影响
□ [ ] 崩溃循环：连续 3 次启动崩溃 → 确认自动回退
```

---

## 十八、迁移 SOP

### 18.1 Phase 1 — 首版合并到 main（不发布 EXE）

```
1. 所有代码合并到 main 分支
2. ECS 部署新 agent.py（扩展 /version 端点，module_* 字段为空/不存在）
3. 验证老 EXE 连接 ECS 正常（/version 返回无 module_* 字段 → 忽略）
4. 首次构建 build_modules.py → 部署 module zip 到 OSS
5. 验证 MODULE_RELEASE.json 已创建
6. 验证 /version 返回 module_* 字段
```

### 18.2 Phase 2 — 本地测试（beta channel）

```
1. 构建 v2.0.0 EXE (build_agent.bat)
2. 上传到 OSS: jvlang-agent-v2.0.0-beta.exe
3. ECS 设置 VERSION_BETA=2.0.0, AGENT_BETA_DOWNLOAD_URL=beta URL
4. 开发者机器: 创建 .env (JVLANG_UPDATE_CHANNEL=beta)
5. 启动 EXE → 观察完整流程:
   a. 检查版本 → 拿到 2.0.0-beta → 自动更新
   b. 新 EXE 启动 → 下载 hot-reload modules
   c. HotReloadFinder 注册
   d. 触发各种 RPC（crawl/upload/login）→ 验证功能正常
6. 修复发现的问题（不需要重建 EXE！模块更新即可验证）
```

### 18.3 Phase 3 — 小范围灰度（可选）

```
1. 给 1-2 个友好客户设置 JVLANG_UPDATE_CHANNEL=beta 的 .env
2. 监控 module_health 事件
3. 运行 1-3 天无问题 → 进入 Phase 4
```

### 18.4 Phase 4 — 全量发布

```
1. 上传正式 EXE 为 jvlang-agent.exe（覆盖旧版）
2. ECS: VERSION=2.0.0, AGENT_DOWNLOAD_URL=正式 URL
3. 所有 stable 客户端下次启动 → 检查版本 2.0.0 > 1.x → 自动更新
4. 新 EXE 启动后 → 下载模块 → HotReloadFinder 注册 → 正常运行
5. 监控 module_health 事件，确认所有客户端正常升级
```

### 18.5 紧急回滚

```
如果全量发布后出现严重问题:
1. ECS: VERSION 改回 1.1.62, AGENT_DOWNLOAD_URL 改回旧 EXE URL
2. 已升级到 2.0 的客户端: 下次启动检查版本 → 发现 1.1.62 (NOT 2.0.0) → 不触发更新 → 继续用 2.0
   ⚠️ 注意: 已升级的客户端不会降级到 1.x（因为 1.1.62 < 2.0.0）
3. 如果需要强制降级:
   a. 发布 2.0.1 EXE 修复问题（利用热更新！只改模块代码即可）
   b. 或修改 VERSION 为 2.0.1 触发升级
   c. 极端情况: 发布 1.1.63 EXE（VERSION=1.1.63, 但内容同 1.1.62)+VERSION=1.1.63
      → 已降级的客户端检测到 1.1.63 > 1.1.62 → 下载降级 EXE
      
实际上，由于有热更新系统，绝大多数问题可以通过部署新模块解决，不需要降级 EXE。
```

---

## 十九、EXE 体积变化

| 阶段 | EXE 大小 | 模块 zip | 说明 |
|------|---------|---------|------|
| 当前 1.x | ~85MB | N/A | 含全部 .py + Playwright + 所有依赖 |
| v2.0 首版 | ~85MB | ~200KB | 保留内置 fallback，新增 HotReloadFinder + 下载逻辑 |
| v2.1 精简 | ~45MB | ~200KB | 移除内置热加载模块（稳定后），节省 ~40MB |
| 首次模块下载 | N/A | 200KB | 启动后额外下载 |
| 模块更新 | N/A | 200KB | 仅当版本变化时下载 |

---

## 二十、向后兼容和迁移

| 客户端版本 | ECS /version 返回 | Agent 行为 |
|-----------|------------------|-----------|
| 1.x (老) | version + download_url（无 module_*） | 现有 OTA 行为，不受影响 |
| 2.0 stable | version + download_url + module_* | EXE OTA + 模块热加载 |
| 2.0 beta | 走 channel=beta，返回 beta 版本信息 | EXE OTA（beta 通道）+ 模块热加载 |

过渡期间 ECS 可同时服务 1.x 和 2.0 客户端。1.x 客户端逐步自然升级到 2.0。

---

## 二十一、改造文件清单

| 文件 | 改动量 | 改动类型 | 说明 |
|------|--------|---------|------|
| `backend/jvlang/agent_main.py` | +120 行 | 修改 | HotReloadFinder、模块下载、crash 保护、channel 支持 |
| `backend/jvlang/routers/agent.py` | +40 行 | 修改 | `/version` 扩展 module_* 字段 + `/module-health-summary` |
| `backend/jvlang/jvlang-agent.spec` | 0 行 | 暂不改 | 首版保留内置 fallback |
| `build_modules.py` | 新建 ~200 行 | 新建 | 模块打包/校验/OSS 上传/ECS 更新 |
| `MODULE_RELEASE.json` | 新建 | 新建 | ECS 模块版本元数据 |
| `MODULE_RELEASE_BETA.json` | 新建 | 新建 | ECS beta 模块版本元数据 |
| `tests/test_hot_reload.py` | 新建 ~150 行 | 新建 | HotReloadFinder、manifest、crash 保护单元测试 |
| **所有业务代码** | **0 行** | **不改** | crawler/uploader/login/agent_rpc/config |

---

## 二十二、操作手册 (Runbooks)

### R1: 日常业务代码部署

```bash
# 改代码 → 提交 → 一键部署模块
git add . && git commit -m "fix(xhs): ..." && git push
python build_modules.py
# 输出: Module v1.1.64 deployed (stable), 198KB, sha256=a1b2c3d4...
# 客户端下次启动自动生效
```

### R2: 紧急热修复

```bash
# 同上，但立即通知客户重启 Agent
# 可在前端发送 "请重启 Agent" 的通知
```

### R3: 查看客户端模块健康状态

```bash
curl https://jvlangai.com/api/jvlang/agent/module-health-summary
# → {"total": 12, "on_latest": 11, "on_older": 1, ...}
```

### R4: 回滚模块版本

```bash
# 编辑 ECS 上的 MODULE_RELEASE.json
# 将 module_version 改为上一个正常版本
vim MODULE_RELEASE.json  # → {"module_version": "1.1.62", ...}
# 客户端下次启动自动下载 1.1.62
```

### R5: 发布新基础 EXE（罕见）

```bash
cd backend/jvlang
build_agent.bat              # 构建
cd ../..
python upload_agent.py        # 上传 OSS
# 更新 ECS VERSION 文件
```

### R6: 新客户端首次部署

```bash
# 和现在一样，把 EXE 给客户即可
# 首次启动自动下载最新模块
```

---

## 二十三、暂不做的

- **运行时热重载**（不重启 Agent 动态加载新模块）：Agent 启动时检查即可。未来通过 `reload_modules` RPC 实现。
- **增量模块更新**（只下载变更的文件）：200KB zip 增量 diff 的复杂度不值得。
- **Ed25519 代码签名**：SHA256 + HTTPS 对当前场景足够。如果未来客户规模扩大、有更高安全需求再加。
- **多 Agent 共享同一机器**：当前每个客户一台机器，无此需求。FMEA F12 已记录。
