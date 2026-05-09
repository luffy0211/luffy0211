# AI 选品模块 — jvlang0211 任务清单

> 本文件由 2EU55 起草，记录 AI 选品模块需要 jvlang0211 完成的爬虫扩展与 Agent RPC 改动。
> 任何疑问群里讨论。所有新建文件路径都在你（jvlang0211）的专属域，无需协调。
> 共享文件 `services/crawler_service.py` 如需改动，改前在群里说一声。

## 一、统一接口约定

每个爬虫模块暴露以下标准接口：

```python
async def search_for_selection(keyword, category, age_range, gender, season, limit=50) -> list[dict]:
    """返回 CandidateRaw 字段的 dict 数组"""

async def fetch_detail(source_item_id: str) -> dict:
    """补抓详情页"""

async def fetch_top_chart(category: str, age_range: str = "all", top_n: int = 30) -> list[dict]:
    """每日榜单/飙升榜抓取"""
```

CandidateRaw 必须字段: source, source_item_id, source_url, title, main_image_url, cost_price 或 sale_price, season, age_range, shop_name, raw_payload

## 二、按平台任务详解

### 1. 3e3e（扩展现有 crawler/3e3e.py）
- search_for_selection() — 移动端搜索接口 m.3e3e.cn/wechat/search
- fetch_detail() — www.3e3e.cn/item/{id} 详情页
- fetch_top_chart() — 平台飙升榜和热销榜
- 重点提取: GB31701安全等级、产业带映射、实力工厂标

### 2. 1688（新建 crawler/alibaba_1688.py + login/alibaba_1688_login.py）
- 复用淘宝 cookie 域互通
- 详情页 mtop 接口用 page.evaluate 调用

### 3. 淘宝/天猫（扩展 crawler/tmall_crawler.py + crawler/taobaoasyncio.py）
- search_by_keyword() + fetch_with_sales_metrics()
- 只走本地 Agent

### 4. 拼多多（新建 crawler/pinduoduo.py + login/pinduoduo_login.py）
- H5 站 mobile.yangkeduo.com + anti_content 注入
- 只走本地 Agent

### 5. 抖音/抖店（新建 crawler/douyin.py）
- 抖店选品广场 + a-bogus 注入
- 必须用商家账号登录

### 6. 小红书（新建 crawler/xiaohongshu.py）
- 笔记搜索 + 互动数据 + x-s 注入

### 7. 蝉妈妈（新建 crawler/chanmama.py）
- 免登录榜单 + 云端 Playwright

### 8. Agent RPC 扩展（修改 agent_main.py）
- 新增 5 个 RPC handler: do_taobao_search, do_tmall_search, do_pdd_search, do_douyin_search, do_xhs_search
- 5 个详情补抓 handler

## 三、优先级

3e3e（最稳）> 1688（产业带数据）> 抖音（趋势数据）> 淘宝/天猫（终端验证）> 小红书 > 蝉妈妈 > 拼多多（最难）

## 四、验收标准

每个爬虫交付时跑:
```
cd backend
python -m jvlang.crawler.<source> --keyword "童装套装" --category 套装 --age 4-8 --gender unisex --season 夏 --limit 50
```
数据完整度（10字段中至少7个有值）>= 80% 视为通过。
