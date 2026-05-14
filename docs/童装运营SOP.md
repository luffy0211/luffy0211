# 童装运营 SOP — 四步闭环

> 面向自家抖店的自动化运营流程。选品 → 审核 → 上架 → 监控，形成闭环。

## 架构

```
ECS 服务器 (jvlangai.com)           用户本机 (Agent EXE)
─────────────────────────           ──────────────────
FastAPI + SQLite (唯一数据源)  ←→   Playwright 浏览器自动化
                                         │
  前端 (Next.js 静态页面)           采集 / 上架 / 监控抓取
```

- DB 只在 ECS，Agent 不存数据
- 所有浏览器操作通过 WebSocket RPC 委托给 Agent
- 图片在 Agent 本机，ECS 只存首图 OSS URL

---

## 总览

```
选品 ──→ 审核 ──→ 上架 ──→ 监控 ──┬── 7日 ≥ 100 单 → 爆品
                                   └── 7日 < 100 单 → 下架候选
```

| 阶段 | 页面 | 状态 |
|------|------|------|
| 选品 | workflow → 第一步 | ✅ 已验证 |
| 审核 | workflow → 第二步 | ✅ 已验证 |
| 上架 | workflow → 第三步 | ✅ 已验证 |
| 监控 | workflow → 第四步 | ✅ 代码就绪，待端到端测试 |

---

## 一、选品

### 规则

- 数据源：3e3e（www.3e3e.cn），类目女童
- 筛选：自动过滤男童、尺码超 140cm
- 每批上限 200 件，过滤后约 30 件
- 图片下载到 Agent 本机，首图传 OSS

### 操作

1. 打开 `/jvlang/workflow`
2. 第一步「选品」→ 点击「新建 3e3e 选品」
3. 等待进度条跑完（约 2-3 分钟）
4. 完成后显示 "N 件商品"，点击「去审核」

### 技术链路

```
前端 POST /selection/tasks
  → SelectionTask(status=pending)
  → runner.py → Agent RPC "3e3e_selection"
  → Agent: HTTP 列表 + 4 worker Playwright 详情
  → 返回 {products: [...]}
  → runner 写 Product 到 ECS DB + OSS 首图
```

---

## 二、审核

### 操作

1. 第二步「审核」→ 自动加载最近完成的选品结果
2. 每张卡片显示首图 + 标题 + 价格 + 尺码
3. 勾选要上架的商品，点「详情」看完整属性
4. 确认后点「确认选品」→ 进入上架步骤

### 数据流

```
GET /selection/tasks/{id}/products
  → 读 SelectionTask.result_json → product_ids
  → 查 Product 表返回列表
  → 勾选结果存 sessionStorage
```

---

## 三、上架

### 规则

- 目标平台：抖店
- 尺码固定：90, 100, 110, 120, 130, 140
- 定价：批量售价 39 元，SKU 价 19/29 元
- 库存：10 件/尺码
- 预售：15 天
- 联盟达人带货：开启，佣金 20%
- 材质成分：从采集属性自动填入
- 主图：从 Agent 本机文件夹读取上传
- 标题：抖店 AI 自动生成

### 操作

1. 第三步「上架」→ 确认待上架商品列表
2. 选择抖店账号
3. 点击「一键上架到抖店」
4. Agent 打开浏览器自动填表，填完后等 5 分钟人工检查
5. 5 分钟后自动点击提交

### 技术链路

```
POST /tasks/upload {product_ids, platforms:["doudian"]}
  → Task + TaskItem 创建
  → task_executor → Agent RPC "upload_batch"
  → Agent Playwright:
      上传主图 → AI 标题 → 预售 → 尺码 90-140
      → 规格图 → 颜色 → 属性 → 材质成分
      → 价格/库存 → 联盟佣金 → 提交
  → 成功后:
      product.status = "listed"
      product.sale_title = 使用的标题
```

---

## 四、监控

### 规则

- 每日 02:00 自动执行
- Agent 打开抖店商品列表，抓取所有在售商品
- 用 `sale_title` 精确匹配 DB 商品（非本系统的自动过滤）
- 写入 `SalesSnapshot`（每商品每平台每日一条）
- 7 日累计 ≥ 100 单 → 爆品
- 7 日累计 < 100 单且上架满 7 天 → 下架候选

### 查看

1. 第四步「监控」→ 三个 Tab：在售 / 爆品 / 下架候选
2. 支持搜索、分页、自动刷新

### 技术链路

```
每日 02:00 crontab:
  take_all_snapshots()
    → 查 Product(status="listed") → 取 sale_title
    → Agent RPC "doudian_monitor"
    → Agent 打开抖店商品列表，抓每件: {title, sales_30d, price, stock}
    → 精确匹配: 抖店 title == DB sale_title
    → 匹配成功 → 写 SalesSnapshot
    → 不匹配 → 过滤（别人上的商品）

  scan_and_trigger()
    → 7日累计 ≥ 100 → product.status = "hot"

  check_delist_candidates()
    → 上架满 7 天且累计 < 100 → delist 候选
```

---

## 五、商品状态机

```
pending ──→ crawled ──→ listed ──┬── hot
                                  └── delisted
```

| 状态 | 含义 | 触发 |
|------|------|------|
| `pending` | 待采集 | 创建采集任务时（默认值） |
| `crawled` | 已采集 | 采集完成，Product 入库 |
| `listed` | 在售 | 上架成功（Agent 返回 ok） |
| `hot` | 爆品 | 7 日累计 ≥ 100 单 |
| `delisted` | 下架候选 | 上架满 7 天且累计 < 100 单 |

---

## 六、异常处理

| 异常 | 处理 |
|------|------|
| 3e3e 反爬导致主图为空 | `txt33.py` 自动重试 3 次 + reload 页面 + `src` fallback |
| 材质百分比漏填 | `parse_materials` 自动补足差额到 100% |
| Agent 断连 | 前端平台栏显示离线，任务创建时提示 |
| 登录态过期 | Agent RPC 执行前检查 state 文件 |
| 上架填表失败 | Agent 自动重试 2 次 + 重开浏览器 |

---

## 七、关键文件

| 文件 | 用途 |
|------|------|
| `backend/jvlang/models.py` | Product / Task / SelectionTask / SalesSnapshot 模型 |
| `backend/jvlang/services/task_executor.py` | 任务执行引擎（采集/上架） |
| `backend/jvlang/services/selection/runner.py` | 3e3e 选品执行器 |
| `backend/jvlang/services/sales_monitor.py` | 监控：抓取 + 精确匹配 + 快照 + 爆品/下架判定 |
| `backend/jvlang/services/uploader_service.py` | `_build_item_dict` 上架数据打包 |
| `backend/jvlang/agent_main.py` | Agent RPC 方法注册 |
| `backend/jvlang/agent_scripts/txt33.py` | 3e3e 列表+详情爬虫 |
| `backend/jvlang/agent_scripts/txt33update.py` | 抖店上架 |
| `backend/jvlang/crawler/doudian_product_crawler.py` | 抖店商品列表抓取（监控用） |
| `frontend/src/app/jvlang/workflow/` | 运营流水线页面 |
| `frontend/src/components/jvlang/workflow/` | 四步组件 |

---

## 八、Agent 版本发布

```
1. echo "x.x.x" > VERSION && echo "x.x.x" > backend/jvlang/VERSION
2. cd backend/jvlang && pyinstaller --noconfirm --clean jvlang-agent.spec
3. python upload_agent.py
4. ssh ECS "echo 'x.x.x' > /opt/ecom-image-optimizer/VERSION"
```

⚠️ 第 4 步不能漏——ECS VERSION 不更新，Agent 不会触发自动更新。
