# 3e3e Scrapling HTTP 模式迁移计划

## 一、现状分析

当前 `txt33.py` 已经是**混合模式**（半 HTTP + 半浏览器）：

| 阶段 | 当前方式 | 单次耗时 | 资源占用 |
|------|---------|---------|---------|
| 列表页遍历 | `requests` + BeautifulSoup | ~0.5s/页 | 可忽略 |
| 详情页抓取 | **Playwright 浏览器** | 3-6s/个 | ~500MB/浏览器 |
| 图片/视频下载 | `requests` | 视图片数 | 可忽略 |

**瓶颈在详情页**——235个商品用4个tab并行，约需 `235/4*5s ≈ 5分钟`。

## 二、关键发现：详情页数据全部在 HTML 里

详情页是**服务端渲染（SSR）**，所有字段都在 HTML 源码中：

| 数据 | 来源 | 提取方式 |
|------|------|---------|
| 标题 | `.product-details h5` | CSS 选择器 |
| 价格 | `.product-price-info strong i` | CSS 选择器 |
| 商品 ID | `.product-collect-btn` 的 `monitor-productid` 属性 | CSS 选择器 |
| 主图 | `.small-img-list img` 的 `data-url` 属性 | CSS 选择器 |
| SKU图 | `ul.sku-wrap img` 的 `src`/`data-url` | CSS 选择器 |
| 视频 | `#video-flv` 的 `src` 属性 | CSS 选择器 |
| 颜色 | `.sku-warp-li` 的 `data-color` 属性 | CSS 选择器 |
| 尺码 | `.sku-size` 文本 | CSS 选择器 |
| 属性 | `.details-attribute-item` 文本 | CSS 选择器 |
| 店铺 | `.supplier-name a` + `.desc` | CSS 选择器 |
| **SKU结构化数据** | `var productSpec = JSON.parse(...)` | **正则提取 JSON** |

**不需要 JS 渲染**，纯 HTTP GET + HTML 解析就能拿到所有数据。

## 三、迁移方案

### 整体架构

```
Scrapling AsyncFetcher
├── 列表页（HTTP GET + BeautifulSoup 解析）
│   ├── 分页遍历（同现在）
│   └── 收集商品链接
│
├── 详情页（Scrapling AsyncFetcher 并发 20-50）
│   ├── HTTP GET 详情页 HTML
│   ├── BeautifulSoup/lxml 解析 DOM
│   ├── 正则提取 productSpec JSON
│   └── 返回结构化数据
│
├── 图片/视频下载（Scrapling AsyncFetcher 或 aiohttp 并发）
│   └── 异步下载到本地
│
└── 筛选 + 保存 JSON
```

### 技术选型对比

| 组件 | 当前 | 迁移后 | 理由 |
|------|------|--------|------|
| 列表页 HTTP | `requests.Session` | `Scrapling FetcherSession` | TLS 指纹伪装，防反爬 |
| 详情页解析 | Playwright 浏览器 | `Scrapling AsyncFetcher` + lxml | HTML 里全量数据，无需浏览器 |
| 并发模型 | asyncio + 浏览器 tab (4-6个) | `asyncio.gather` + HTTP (20-50并发) | 纯 HTTP 无内存瓶颈 |
| Cookie 管理 | 手动 `requests.Session` | `FetcherSession` 自动管理 | 减少样板代码 |
| 重试/容错 | 浏览器重载 | HTTP 重试 3 次 | 更快更简单 |

### 迁移后的并发模型

```python
from scrapling import AsyncFetcher

async def fetch_detail(url: str, fetcher: AsyncFetcher) -> dict:
    resp = await fetcher.get(url)
    html = resp.text
    # 解析 HTML 提取所有字段（同现在的 CSS 选择器逻辑）
    return parse_detail_html(html)

# 主流程
async def main():
    links = await fetch_list_links()  # HTTP 遍历列表
    fetcher = AsyncFetcher(impersonate='chrome')
    # 50并发抓详情
    tasks = [fetch_detail(link['url'], fetcher) for link in links]
    results = await asyncio.gather(*tasks)
```

## 四、性能预估

| 指标 | 当前 (混合模式) | 迁移后 (纯 HTTP) | 提升 |
|------|---------------|-----------------|------|
| 列表页 60页遍历 | ~30s | ~10s (提高并发) | 3x |
| 详情页 235个 | ~5分钟 (4 tab) | ~15秒 (50并发) | **20x** |
| 图片下载 | ~2分钟 | ~30秒 (aiohttp并发) | 4x |
| **总耗时** | **~8分钟** | **~1分钟** | **8x** |
| 内存占用 | ~2GB+ | ~100MB | 20x |

## 五、风险与对策

| 风险 | 概率 | 对策 |
|------|------|------|
| 3e3e 加 Cloudflare | 低 | Scrapling 的 TLS 指纹伪装能过普通反爬；如果上 Turnstile 就回退浏览器模式 |
| 并发过高被封 IP | 中 | 限制并发数 20-30，加随机 delay 0.5-2s |
| 详情页 HTML 结构调整 | 中 | CSS 选择器失效时，用 productSpec JSON 兜底；定期检查 |
| Cookie 登录态失效 | 低 | 同现在，从 `E3E3_STATE_FILE` 加载，失效重新登录 |
| productSpec JSON 不完整 | 低 | 部分字段从 HTML DOM 补充，两者交叉验证 |

## 六、实施步骤建议

### 第1步：验证单页可行性（15分钟）
- 用 `curl` GET 一个详情页 HTML
- 检查所有目标字段是否都在 HTML 里
- 确认 `productSpec` JSON 包含完整 SKU 数据
- **验收标准**：能从 HTML 提取出和现在 Playwright 一致的 title/price/images/attrs/colors/sizes/video/shop

### 第2步：改写解析函数（1小时）
- 把 `fetch_detail_playwright()` 的提取逻辑改为纯 HTML 解析
- 保留所有字段的输出格式不变（确保和 `txt33update.py` 兼容）
- 处理 productSpec JSON 的转义字符（`\/` → `/`）
- **验收标准**：对同一个 URL，新解析器输出和旧解析器输出字段一致

### 第3步：接入 Scrapling 并发（30分钟）
- 替换 `requests.Session` 为 `Scrapling FetcherSession`（列表页）
- 详情页用 `AsyncFetcher` + `asyncio.gather` 并发 30-50
- 图片下载用 `aiohttp` 并发
- **验收标准**：235 个商品在 2 分钟内完成全流程

### 第4步：压测调优（30分钟）
- 找到最佳并发数（从 20 开始逐步提升）
- 加随机 delay 防止被封
- 加失败重试逻辑
- **验收标准**：100% 成功率，无 403/429 错误

### 第5步：上线替换（15分钟）
- 新脚本输出格式与旧脚本完全一致
- 确保 `txt33update.py` 能直接消费新 JSON
- 旧 `txt33.py` 保留作为备份

## 七、不建议改的部分

| 部分 | 原因 |
|------|------|
| 视频下载 | 已是 HTTP `requests.get`，不需要改 |
| 筛选逻辑 | 纯数据操作，与抓取方式无关 |
| JSON 输出格式 | 保持和现在一致，确保 `txt33update.py` 兼容 |
| 登录态管理 | 继续用 Playwright 手动登录 + 保存 cookie |

## 八、总结

**适合迁移的理由**：
1. 详情页 `productSpec` JSON 提供了完整结构化数据，纯 HTTP 就能拿
2. 不需要 JS 渲染——没有反爬验证码、没有动态加载
3. 当前已有一半是 HTTP，迁移成本低
4. 8x 速度提升 + 20x 内存节省

**不建议一步到位**：先保持双模式共存，新脚本叫 `txt33_http.py`，验证通过后再替换。
