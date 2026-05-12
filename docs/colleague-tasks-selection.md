# AI 选品模块 — jvlang0211 任务清单

> 2EU55 起草，2026-05-09。任何疑问群里讨论。
> 所有新建文件路径都在你的专属域，无需协调。
> 共享文件 `services/crawler_service.py` 如需改动，改前在群里说一声。

---

## 零、背景：这个模块做什么的

用户在前端选择「平台 + 性别 + 年龄段 + 选品策略」4 个条件，系统自动从 8 个数据源抓商品、去重、8 维评分 + AI 分析，输出 top 20 个候选。用户挑中后加入"待铺货池"，对接现有铺货流程。

你负责的部分：**爬虫层** — 让 8 个平台能搜到童装商品并返回结构化数据。

### 当前状态（我已完成）

- 后端 API + 数据库 6 张表 ✅
- 前端完整 UI（任务创建 → 进度轮询 → 候选卡片 → 深度分析弹窗 → 待铺货池）✅
- 调度器 dispatcher.py（云端组并发 + Agent 组串行）✅
- 数据清洗 normalizer.py ✅
- 8 维规则评分 scorer.py ✅
- LLM 路由 + 5 种策略 prompt ✅
- **云端爬虫目前是 mock 数据**（`_mock_crawl` 返回 10 条假数据）
- **Agent RPC 还未对接** — 调度器会调 `do_{platform}_search`，但 agent_main.py 的 RPC_METHODS 里还没有这些方法

### 已实现的爬虫（可参考）

| 爬虫 | 文件 | 状态 |
|------|------|------|
| 3e3e | `crawler/3e3e.py` | 已有搜索+详情，需扩展 |
| 天猫 | `crawler/tmall_crawler.py` | 已有详情抓取，需加搜索 |
| 淘宝 | `crawler/taobaoasyncio.py` | 同上 |

### 你需要新建的

| 爬虫 | 文件 | 登录模块 |
|------|------|----------|
| 1688 | `crawler/alibaba_1688.py` | `login/alibaba_1688_login.py` |
| 拼多多 | `crawler/pinduoduo.py` | `login/pinduoduo_login.py` |
| 抖音/抖店 | `crawler/douyin.py` | 复用 `login/doudian_login.py` |
| 小红书 | `crawler/xiaohongshu.py` | 复用 `login/xhs_note_login.py` |
| 蝉妈妈 | `crawler/chanmama.py` | 复用现有蝉妈妈登录态 |

### 你需要扩展的

- `crawler/3e3e.py` — 加 `search_for_selection` / `fetch_detail` / `fetch_top_chart` / `fetch_new_arrivals`
- `crawler/tmall_crawler.py` — 加 `search_by_keyword` + 销量字段
- `crawler/taobaoasyncio.py` — 同上
- `agent_main.py` — 加 5 个 `do_{platform}_search` RPC handler + 5 个 `do_{platform}_fetch_detail` RPC handler

---

## 一、统一接口约定

为了让调度器（`services/selection/dispatcher.py`）能统一对接所有平台，每个爬虫模块都暴露以下标准接口：

```python
# ========== 每个 crawler 模块必须实现这 3 个 async 函数 ==========

async def search_for_selection(
    keyword: str | None,
    category: str,             # 童装大类：套装/连衣裙/外套/T恤/裤装/哈衣/鞋袜/配饰
    age_range: str,            # "0-3" / "4-8" / "9-14"
    gender: str,               # "male" / "female" / "unisex"
    season: str,               # "春" / "夏" / "秋" / "冬" / "四季"
    limit: int = 50,
) -> list[dict]:
    """
    选品场景的搜索抓取。返回原始字段的 dict 数组。
    限速、登录态、错误处理都在内部完成。
    返回每条至少含以下字段（缺的填空字符串或 None）：
        source, source_item_id, source_url, title, main_image_url,
        cost_price 或 sale_price, season（可选）, age_range（可选）,
        shop_name, raw_payload（原始 JSON 字符串）
    """

async def fetch_detail(source_item_id: str) -> dict:
    """补抓详情页（用户挑入待铺货池后，数据不全时调用）。
    返回尽可能完整的字段，特别是 sku_image_urls、detail_image_urls、
    safety_class、material、style。"""

async def fetch_top_chart(
    category: str,
    age_range: str = "all",
    top_n: int = 30
) -> list[dict]:
    """每日榜单/飙升榜抓取（被定时任务调用）。返回格式同 search_for_selection。"""
```

### CandidateRaw 完整字段参考

每个返回的 dict 可以包含以下字段（对应 `selection_candidates` 表），能多填就多填：

| 字段 | 类型 | 说明 | 优先级 |
|------|------|------|--------|
| `source` | str | 平台标识，如 "3e3e" | **必须** |
| `source_item_id` | str | 平台内唯一 ID | **必须** |
| `source_url` | str | 商品链接 | **必须** |
| `title` | str | 商品标题 | **必须** |
| `main_image_url` | str | 主图 URL | **必须** |
| `cost_price` | float | 货源价（批发/拿货价） | **高** |
| `sale_price` | float | 售价 | **高** |
| `sku_image_urls` | list[str] | SKU 图片列表 | 中 |
| `detail_image_urls` | list[str] | 详情图列表 | 中 |
| `season` | str | "春"/"夏"/"秋"/"冬" | 中 |
| `age_range` | str | "0-3"/"4-8"/"9-14" | 中 |
| `gender` | str | "male"/"female"/"unisex" | 中 |
| `style` | str | 风格（韩版/休闲/...） | 低 |
| `material` | str | 材质成分 | 低 |
| `safety_class` | str | GB31701 等级 "A"/"B"/"C" | 中 |
| `safety_label` | bool | 是否有安全标 | 低 |
| `shop_name` | str | 店铺名 | **必须** |
| `shop_age_years` | int | 开店年数 | 低 |
| `shop_fans` | int | 粉丝数 | 低 |
| `is_factory` | bool | 是否实力工厂 | 低 |
| `industry_belt` | str | 产业带（湖州织里/广州/中山） | 低 |
| `region` | str | 发货地 | 低 |
| `sales_30d` | int | 月销量 | 高 |
| `sales_7d` | int | 周销量 | 中 |
| `review_count` | int | 评论数 | 低 |
| `rating_avg` | float | 评分 | 低 |
| `associated_creators` | int | 关联达人 | 低 |
| `associated_videos` | int | 关联视频 | 低 |
| `keyword_search_index` | float | 搜索指数 | 低 |
| `online_products` | int | 同款在线商品数 | 低 |
| `listing_date` | str | 上架日期 ISO 格式 | 低 |
| `raw_payload` | str | 原始返回 JSON 字符串 | **必须** |

---

## 二、按平台任务详解

### 1. 3e3e（扩展）— 优先级最高

**文件**：`backend/jvlang/crawler/3e3e.py`

需新增 4 个函数：

#### 1a. `search_for_selection(keyword, category, age_range, gender, season, limit)`
- 入口：`m.3e3e.cn/wechat/search` 移动端搜索接口
- 列表页有 SSR 注入数据（`<script>__NUXT__`），优先解析这里
- 用 curl_cffi 模拟 Chrome 指纹（你 requirements 已有）
- **限速 30 req/min**（避免触发 IP 封）

#### 1b. `fetch_detail(source_item_id)`
- 抓 `www.3e3e.cn/item/{id}` 详情页
- 提取：所有 SKU 图、详情图、面料、季节、年龄段、**GB31701 安全标**（正则匹配详情文本中 "GB31701" / "安全等级" / "A类" / "B类" / "C类"）
- 产业带映射（商家所在地 → 湖州/中山/广州）
- 是否实力工厂（平台标签）

#### 1c. `fetch_top_chart(category, age_range, top_n)`
- 抓平台飙升榜和热销榜

#### 1d. `fetch_new_arrivals(hours_back=24)`
- 最近 24 小时新上架商品（用于「新品策略」）

---

### 2. 1688（新建）

**文件**：`backend/jvlang/crawler/alibaba_1688.py`
**登录**：`backend/jvlang/login/alibaba_1688_login.py`

关键点：
- 1688 与淘宝同集团，cookie 互通。`alibaba_1688_login.py` 可以直接尝试加载 `taobao_login.py` 的 storage_state.json，cookie 域 `.alibaba.com` 和 `.1688.com` 重叠
- 详情页有 mtop 接口 `mtop.1688.shop.offer.detail.get`，要走 `page.evaluate` 调用页面内 mtop runtime（**不要自己实现签名**）
- 童装类目入口：`muying.1688.com/tongzhuang`
- 选品中心：`s.1688.com/selloffer/offer_search.htm?keywords=童装套装`
- 每日 TOP 榜：`page.1688.com/shtml/clothing/toplist.html`（无需登录，但只能看 TOP 50）

需实现的 3 个接口同第一节。

---

### 3. 淘宝 / 天猫（扩展现有）

**文件**：
- `backend/jvlang/crawler/tmall_crawler.py`
- `backend/jvlang/crawler/taobaoasyncio.py`

需新增：
- `search_by_keyword(keyword, age_range, gender, page=1) -> list[dict]` — 天猫和淘宝 C 店各一个
- 在现有详情抓取基础上加 **月销量、累计评论、评分、收藏数**

只走本地 Agent，已登录的 storage_state 沿用。

---

### 4. 拼多多（新建）— 最难，放最后

**文件**：
- `backend/jvlang/crawler/pinduoduo.py`
- `backend/jvlang/login/pinduoduo_login.py`

只走本地 Agent。

推荐实现方案：
1. Playwright 拉起 H5 站 `mobile.yangkeduo.com`，先扫码登录
2. 进入搜索页，让浏览器自然生成 `anti_content`
3. 在每个 API 调用前用 `page.evaluate('window.anti_content')` 取 token
4. 把 token 注入到 `apiv4.yangkeduo.com/api/...` 的 fetch 请求里

参考开源：https://github.com/onetwo1/pinduoduo

**接受失败率 30%+**。失败的 candidate 直接丢弃，由调度器决定要不要补其它平台。

---

### 5. 抖音/抖店（新建）

**文件**：`backend/jvlang/crawler/douyin.py`

只走本地 Agent。必须用商家账号登录（用户已有抖店商家号），复用 `login/doudian_login.py`。

入口：
- 抖店选品广场：`selection.jinritemai.com/index?productCategoryCode=xxx`（童装类目 code 需运行时探测）
- 抖音商城：`haohuo.jinritemai.com`

签名：**a-bogus 不要自己逆向**，调 `page.evaluate('window.byted_acrawler.sign(...)')` 让浏览器自己签。

---

### 6. 小红书（新建）

**文件**：`backend/jvlang/crawler/xiaohongshu.py`

只走本地 Agent。复用 `login/xhs_note_login.py`。

签名：**x-s 同样调 `page.evaluate('window._webmsxyw(...)')` 让浏览器自己签**。

抓取目标：
- 笔记搜索结果（含商品笔记）
- 笔记详情：标题、图片、互动数据（点赞/收藏/评论）、绑定商品 ID

---

### 7. 蝉妈妈免费数据（新建）

**文件**：`backend/jvlang/crawler/chanmama.py`

云端 Playwright（不需要本地 Agent）。复用现有蝉妈妈登录态。

抓取目标：
- 免登录榜单：`www.chanmama.com/promotionRank/`（童装类目）
- 已登录的：行业大盘趋势图

**严格限速：5 req/min** 单 IP。

---

## 三、Agent RPC 扩展

**文件**：`backend/jvlang/agent_main.py`

### 需要新增的 RPC handler（共 10 个）

搜索类（5 个）：
```python
async def do_taobao_search(params: dict) -> list[dict]:
    # 调 crawler/taobaoasyncio.py 的 search_by_keyword
    ...

async def do_tmall_search(params: dict) -> list[dict]:
    # 调 crawler/tmall_crawler.py 的 search_by_keyword
    ...

async def do_pdd_search(params: dict) -> list[dict]:
    # 调 crawler/pinduoduo.py 的 search_for_selection
    ...

async def do_douyin_search(params: dict) -> list[dict]:
    # 调 crawler/douyin.py 的 search_for_selection
    ...

async def do_xhs_search(params: dict) -> list[dict]:
    # 调 crawler/xiaohongshu.py 的 search_for_selection
    ...
```

详情补抓类（5 个）：
```python
async def do_taobao_fetch_detail(params: dict) -> dict: ...
async def do_tmall_fetch_detail(params: dict) -> dict: ...
async def do_pdd_fetch_detail(params: dict) -> dict: ...
async def do_douyin_fetch_detail(params: dict) -> dict: ...
async def do_xhs_fetch_detail(params: dict) -> dict: ...
```

### 注册到 RPC_METHODS

在 `agent_main.py` 底部的 `RPC_METHODS` dict 里加：
```python
RPC_METHODS: dict[str, callable] = {
    # ... 现有的 ...
    "do_taobao_search": do_taobao_search,
    "do_tmall_search": do_tmall_search,
    "do_pdd_search": do_pdd_search,
    "do_douyin_search": do_douyin_search,
    "do_xhs_search": do_xhs_search,
    "do_taobao_fetch_detail": do_taobao_fetch_detail,
    "do_tmall_fetch_detail": do_tmall_fetch_detail,
    "do_pdd_fetch_detail": do_pdd_fetch_detail,
    "do_douyin_fetch_detail": do_douyin_fetch_detail,
    "do_xhs_fetch_detail": do_xhs_fetch_detail,
}
```

### RPC 调用链路

```
dispatcher.py (ECS 后端)
  → WebSocket → agent_registry.py
    → WebSocket → agent_main.py
      → RPC_METHODS 路由
        → do_{platform}_search(params)
          → crawler/{platform}.py::search_for_selection(...)
            → 返回 list[dict]
```

调度器已经写好了，会通过 `agent.call("do_tmall_search", {"task_id": task_id}, timeout=60)` 调你的 handler。你的 handler 内部提取参数传给爬虫函数，返回 list[dict] 即可。

任务参数（keyword/category/age_range/gender/season）可以从 `task_id` 查 `selection_tasks` 表获取，也可以我们联调时让调度器直接传更多 params。

---

## 四、数据完整度验收标准

每个爬虫交付时跑这条命令，至少返回 30 条候选：

```bash
cd backend
python -m jvlang.crawler.<source> --keyword "童装套装" --category 套装 \
  --age 4-8 --gender unisex --season 夏 --limit 50
```

10 个必须字段（source, source_item_id, source_url, title, main_image_url, cost_price/sale_price, shop_name, raw_payload）中至少 8 个有值，视为通过。

---

## 五、推荐优先级与时间建议

按重要性排序（如果时间紧，从上往下做）：

| 优先级 | 平台 | 原因 |
|--------|------|------|
| **P0** | 3e3e 扩展 | 最稳、数据量最大、贡献 30% 候选 |
| **P0** | 1688 新建 | 产业带一手数据、贡献 20% 候选 |
| **P1** | 抖音/抖店 | 趋势数据、贡献 15% 候选 |
| **P1** | 淘宝/天猫扩展 | 终端验证数据、贡献 15% 候选 |
| **P2** | 小红书 | 互动数据、贡献 5% 候选 |
| **P2** | 蝉妈妈 | 交叉验证、贡献 5% 候选 |
| **P3** | 拼多多 | 反爬最难、贡献 10% 候选、可接受高失败率 |

接口规约已锁定（上面的 CandidateRaw），你可以按自己节奏来。新平台好了招呼我一声，我把 `_mock_crawl` 替换成真实调用。

---

## 六、联调方式

1. 你写完爬虫模块后，本地跑一下上面的验收命令确认数据 OK
2. 在 `agent_main.py` 加好 RPC handler，重启 agent
3. 告诉我哪个平台 ready 了，我在前端创建一个包含该平台的任务跑一次端到端
4. 看 `selection_candidates` 表是否有数据入库，前端是否正常展示

---

任何问题群里说。

---

## 七、运营自动化任务（2026-05-10 追加）

> 以下三个模块从 2EU55 转交给你。都是 Playwright 自动化的活，和爬虫类似。
> 涉及 `services/` 目录的文件，这次作为例外直接改，不用协调。

### 1. 尺码定价 `services/pricing.py`（1 天，无依赖）

把 SOP 里的尺码定档逻辑封装成独立模块，三个 uploader 统一调用。

```python
# services/pricing.py — 接口约定

SIZE_PRICE_MAP = {
    "90":  ("19.9", 0),
    "100": ("29.9", 0),
    "110": ("39.9", 0),
    "120": ("39.9", 0),
    "130": ("39.9", 0),
    "140": ("39.9", 0),
}

def apply_pricing(size: str, platform: str) -> dict:
    """返回 {size, sale_price, platform, commission, presale_days}"""
    ...

def apply_pricing_batch(products: list[dict], platform: str) -> list[dict]:
    """批量定价，返回带 sale_price 的 product 列表"""
    ...
```

验收：`python -m jvlang.services.pricing --size 100 --platform doudian` 输出 `{"sale_price": "29.9", "commission": 6.0, "presale_days": 12}`

### 2. 销量监控 `services/sales_monitor.py`（3-5 天，依赖拼多多 uploader）

每日定时拉取三平台销量，写入 `sales_snapshot` 表。

```
三个平台各一个数据拉取模块：
  - 抖店：开放平台 API（商家维度，合规）
  - 小红书：Playwright 登商家后台抓订单数据
  - 拼多多：Playwright 登商家后台抓订单数据
```

数据模型（在 `models.py` 新增，这次你也直接改）：
```sql
CREATE TABLE sales_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    platform TEXT NOT NULL,        -- "doudian" / "xhs" / "pdd"
    snapshot_date TEXT NOT NULL,   -- "2026-05-10"
    sales_7d INTEGER DEFAULT 0,
    sales_30d INTEGER DEFAULT 0,
    stock INTEGER,
    created_at TEXT DEFAULT (datetime('now')),
    UNIQUE(product_id, platform, snapshot_date)
);
```

核心函数：
```python
async def fetch_doudian_sales(product_ids: list[int]) -> list[dict]:
    """抖店开放平台 API，按 product_id 批量查销量"""
    ...

async def fetch_xhs_sales(product_ids: list[int]) -> list[dict]:
    """Playwright 登小红书商家后台，抓订单列表"""
    ...

async def fetch_pdd_sales(product_ids: list[int]) -> list[dict]:
    """Playwright 登拼多多商家后台，抓订单列表"""
    ...

async def daily_snapshot():
    """定时任务入口：遍历所有 listed 状态商品 → 拉三平台销量 → 写入 sales_snapshot"""
    ...
```

风控注意：
- 小红书商家后台操作 ≤ 5 次/小时（含上架+抓订单+下架）
- 拼多多同设备不超过 3 个店铺账号
- 登录态过期自动告警（复用现有 login 模块的 state 文件检测）

验收：手动跑 `python -m jvlang.services.sales_monitor --once`，检查 `sales_snapshot` 表有当天数据写入。

### 3. 下架/制作闭环 `services/delist_service.py` + `services/hot_product_service.py`（3-5 天，依赖 #2）

读 `sales_snapshot` 数据，执行 SOP 第五、六章的下架和爆品制作逻辑。

**下架逻辑**（`delist_service.py`）：
```python
async def find_underperformers() -> list[int]:
    """找出上架满 7 天、三平台累计下单 < 100 的商品"""
    ...

async def delist_product(product_id: int):
    """三平台下架 + 标记 status='delisted' + 记录原因 + 通知"""
    ...
```

**爆品逻辑**（`hot_product_service.py`）：
```python
async def find_hot_products() -> list[int]:
    """找出 7 天内三平台累计下单 >= 100 的商品（不等第 7 天，到了就触发）"""
    ...

async def promote_to_hot(product_id: int):
    """标记 status='hot' + 前端弹窗 + 飞书通知 + 追加内容 + 延长预售"""
    ...
```

每个 uploader 需新增两个方法（你直接在现有 uploader 文件里加）：
```python
async def delist_item(platform_item_id: str) -> bool:
    """下架单个商品"""
    ...

async def extend_presale(platform_item_id: str, new_days: int) -> bool:
    """延长预售天数（爆品触发后用到）"""
    ...
```

定时任务注册到 `scheduler_service.py`（共享文件，改前群里说一声）：
```python
# 每日 08:00 跑一次
scheduler.add_job(daily_snapshot, 'cron', hour=8)
scheduler.add_job(find_underperformers, 'cron', hour=8, minute=30)
scheduler.add_job(find_hot_products, 'cron', hour=8, minute=30)
```

验收：手动创建几条 `sales_snapshot` 测试数据（有的 >=100、有的 <100），跑 `find_underperformers()` 和 `find_hot_products()`，确认返回正确的 product_id 列表。

---

## 八、运营自动化验收标准

| 模块 | 验收方式 | 通过条件 |
|------|---------|---------|
| `pricing.py` | CLI 传 size + platform | 输出正确的 price/commission/presale_days |
| `sales_monitor.py` | `--once` 跑一次 | `sales_snapshot` 表有新数据 |
| `delist_service.py` | Mock 7 天 < 100 的数据 | 返回正确 product_id + 状态变为 delisted |
| `hot_product_service.py` | Mock >= 100 的数据 | 返回正确 product_id + 状态变为 hot |
| uploader 新方法 | 对测试商品调 `delist_item` / `extend_presale` | 平台后台确认下架/预售天数变更 |

---

## 九、更新后的总优先级

| # | 事项 | 预计 | 类型 |
|---|------|------|------|
| 1 | 3e3e 爬虫扩展 | 1-2 周 | 爬虫 |
| 2 | `pricing.py` 尺码定价 | 1 天 | 运营自动化 |
| 3 | `sales_monitor.py` + `SalesSnapshot` | 3-5 天 | 运营自动化 |
| 4 | 下架/制作闭环 | 3-5 天 | 运营自动化 |
| 5 | 1688 新建 | — | 爬虫 |
| 6 | 抖音/抖店 新建 | — | 爬虫 |
| 7 | 淘宝/天猫 扩展 | — | 爬虫 |
| 8 | 小红书 新建 | — | 爬虫 |
| 9 | 蝉妈妈 新建 | — | 爬虫 |
| 10 | 拼多多 新建 | — | 爬虫 |
| 11 | Agent RPC 扩展（10 个 handler） | — | 联调 |

> 运营自动化的三个模块（#2-4）排到爬虫之后还是穿插做，你自己判断。SOP 全文见 `docs/童装运营SOP.md`。
