# 平台监控接入验收清单

> 目标：新增或迁移任一平台时，用同一套规则判断“账号、上架、RPC、匹配、快照、前端展示”是否闭环。  
> 当前已实测基准：小红书完整闭环；抖店已验证空数据链路，当前没有抖店上架记录时应返回 `no_listings`。

## 一、接入原则

1. 平台监控必须以 `ShopAccount` 为账号核心，不能只靠 `account_name`。
2. 店铺任务必须绑定 `shop_account_id + capability`，能力至少区分 `listing`、`sales_monitor`、`content_publish`、`content_monitor`、`after_sales`。
3. 店铺 state 和采集 state 分开；collector state 不能当店铺上架、售后或发布凭证使用。
4. 多 Agent 场景必须校验 `agent_id`；任务不能使用另一台 Agent 的本地 state。
5. 监控只展示已落库、能解释的数据；没有数据时必须返回明确 `skipped_reason`，不能静默失败。
6. 新平台先做最小闭环，再扩展复杂看板；前端只展示关键运营数据，不做信息堆叠。

## 二、平台接入分级

| 阶段 | 目标 | 通过标准 |
| --- | --- | --- |
| S0 静态占位 | 前端可见平台入口 | 页面显示平台卡片，但没有同步按钮或详细数据 |
| S1 空数据链路 | 能正确解释“为什么没数据” | 接口返回 `no_accounts`、`no_listings`、`rpc_no_products` 或 `no_matches` |
| S2 真实抓取 | Agent RPC 能返回平台商品/内容 | 日志能看到对应 RPC，返回结构稳定 |
| S3 匹配入库 | 平台数据能匹配系统记录并写快照 | `SalesSnapshot` 或 `ContentSnapshot` 有当天记录 |
| S4 前端闭环 | 运营页能展示关键数据 | 平台卡片、商品表、内容表或指标卡与数据库一致 |
| S5 运维稳定 | 失败可定位、可重复验证 | 有测试、日志、空结果说明和回归命令 |

## 三、销量监控验收

### 1. 账号检查

必须确认：

- `ShopAccount.platform_code` 使用平台规范 code，例如 `xhs`、`doudian`。
- `ShopAccount.status == "active"`。
- 登录态能力是店铺级 `listing` 或 `sales_monitor`，不是 collector。
- `require_current_agent_login_state(...)` 使用当前 `agent_id` 校验。

通过结果：

- 没有账号：返回 `skipped_reason=no_accounts`。
- 有账号但没有上架记录：返回 `skipped_reason=no_listings`。

### 2. 上架记录检查

销量监控不能直接从平台商品列表生成系统商品，必须先有系统内的上架记录：

- `ProductListing.product_id`
- `ProductListing.shop_account_id`
- `ProductListing.sale_title`
- 优先补齐 `ProductListing.platform_product_id`

下架后不再监控的商品必须写入 `ProductListingMonitorIgnore`，而不是删除历史数据。

### 3. RPC 检查

每个平台必须有明确 RPC 方法：

| 平台 | RPC 方法 | 当前状态 |
| --- | --- | --- |
| 小红书 | `xhs_monitor` | 已接入 |
| 抖店 | `doudian_monitor` | 服务层已支持，需有上架记录后做真实抓取验收 |
| 千牛 | `qianniu_monitor` | 服务层预留，未开放手动触发 |
| 视频号 | `shipinhao_monitor` | 服务层预留，未开放手动触发 |
| 拼多多 | `pinduoduo_monitor` | 服务层预留，未开放手动触发 |

RPC 参数必须包含：

```json
{
  "account_name": "店铺展示名",
  "shop_account_id": 1,
  "capability": "listing",
  "browser_mode": "foreground",
  "auto_login": true
}
```

### 4. 匹配规则

匹配优先级：

1. `platform_product_id` 精确匹配。
2. 平台返回标题与 `ProductListing.sale_title` 精确匹配，且同账号下唯一。
3. 不允许自动模糊匹配写入快照；模糊匹配只能进入待确认。

通过结果：

- 抓到商品但 0 匹配：返回 `skipped_reason=no_matches`。
- 抓不到商品：返回 `skipped_reason=rpc_no_products`。
- 匹配成功：当天 `SalesSnapshot` 写入 `product_id + shop_account_id + product_listing_id + platform + snapshot_date`。

### 5. 前端展示

平台卡片只展示三类核心数：

- 上架数量：有效 `ProductListing`，不含已忽略下架记录。
- 7 日销量：最新 `SalesSnapshot.sales_7d`。
- 数据状态：真实数据、部分接入、待接入、空数据。

空数据必须在按钮下显示人能看懂的原因，例如：

```text
抖店销量采集返回：账号 1 个，监控 0 个，忽略 0 个，抓取 0 个，匹配 0 个。账号存在，但没有已上架商品记录
```

## 四、内容/笔记监控验收

### 1. 发布记录

内容监控只能基于系统发布记录：

- `ImageTextContent.product_id`
- `ImageTextContent.shop_account_id`
- `ImageTextContent.product_listing_id`
- `ImageTextContent.title`
- `ImageTextContent.title_match_key`
- `ImageTextContent.status == "published"`
- `ImageTextContent.published_at IS NOT NULL`

没有发布记录的外部内容不能直接展示到运营闭环前端。

### 2. 小红书特殊规则

小红书笔记后台当前没有稳定 note id，只能按“店铺 + 标题”匹配：

1. 发布笔记时必须保存最终标题。
2. 发布笔记必须绑定同一个 `ShopAccount` 和上架记录。
3. 采集热度时用后台可见标题生成 `metric_title_match_key`。
4. 未匹配发布记录的原始指标可以保留在原始表，但默认不出现在 `platform-monitor` 页面。

### 3. 内容快照

内容快照写入 `ContentSnapshot` 时必须绑定：

- `content_id`
- `product_id`
- `platform`
- `snapshot_date`
- `views`
- `likes`
- `comments`
- `collects`
- `shares`

互动数统一按 `likes + comments + collects + shares` 计算。

## 五、接口验收命令

先登录拿 token，再验平台接口。不要在日志或文档里写真实密码。

```powershell
$base = "https://jvlangai.com/api/jvlang"
$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType "application/json" -Body (@{
  username = "<username>"
  password = "<password>"
} | ConvertTo-Json -Compress)
$headers = @{ Authorization = "Bearer $($login.access_token)" }
```

销量触发：

```powershell
Invoke-RestMethod -Method Post `
  -Uri "$base/platform-monitor/debug/<platform>/sales-snapshot" `
  -Headers $headers `
  -ContentType "application/json" `
  -Body (@{ browser_mode = "foreground" } | ConvertTo-Json -Compress)
```

平台概览：

```powershell
Invoke-RestMethod -Method Get `
  -Uri "$base/platform-monitor/overview?platform=<platform>&days=7" `
  -Headers $headers
```

商品列表：

```powershell
Invoke-RestMethod -Method Get `
  -Uri "$base/platform-monitor/products?platform=<platform>&days=7" `
  -Headers $headers
```

小红书对账：

```powershell
Invoke-RestMethod -Method Get `
  -Uri "$base/platform-monitor/debug/xhs/reconcile" `
  -Headers $headers
```

## 六、Agent 日志验收

本机 Agent 日志：

```powershell
Get-Content C:\Users\Administrator\Downloads\logs\agent.log -Tail 120
```

销量监控要找：

- `收到 RPC 请求: method=<platform>_monitor`
- 浏览器启动模式是否符合 `browser_mode`
- 登录态校验是否通过
- 平台商品抓取数量
- RPC 完成或明确错误

如果后端返回 `no_accounts` 或 `no_listings`，Agent 日志里不应该出现平台 monitor RPC，这是正确短路。

## 七、前端验收

页面：

```text
https://jvlangai.com/jvlang/platform-monitor
```

必须检查：

- 平台卡片数据与 `/overview?platform=<platform>` 一致。
- 同步按钮只给已开放手动触发的平台显示。
- 空数据原因显示在人能看懂的位置。
- 小红书详细区仍只展示小红书，不被其它平台半成品数据污染。
- 未匹配发布记录的小红书原始指标不出现在前端默认表格。

## 八、测试与发布门槛

后端改动至少跑：

```powershell
python -m py_compile backend\jvlang\routers\platform_monitor.py
pytest backend\jvlang\tests\test_platform_monitor_api.py
```

前端改动至少跑：

```powershell
cd frontend
npm run build
```

提交/部署前必须跑：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check-secrets.ps1 -All
```

部署后必须跑：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\verify-deploy.ps1 -BaseUrl https://jvlangai.com -RemoteHost root@47.118.16.115 -RemoteKey C:/Users/Administrator/.ssh/ZS.pem
```

## 九、平台接入记录模板

每接一个平台，按下面记录结果：

```markdown
## <平台名> 接入记录

- platform_code:
- shop_account_id:
- capability:
- RPC method:
- browser_mode:
- 上架记录数:
- 抓取商品数:
- 匹配商品数:
- 写入 SalesSnapshot 数:
- 内容发布记录数:
- 写入 ContentSnapshot 数:
- 前端页面:
- 当前阶段: S0/S1/S2/S3/S4/S5
- 剩余风险:
```

## 十、当前平台状态

| 平台 | 当前阶段 | 说明 |
| --- | --- | --- |
| 小红书 | S5 | 销量、笔记发布、笔记热度、前端闭环均已跑通 |
| 抖店 | S1 | 有账号，无上架记录；空数据链路返回 `no_listings` 正常 |
| 拼多多 | S0 | 静态入口 |
| 视频号 | S0 | 静态入口 |
| 千牛 | S0 | 静态入口 |
| 淘宝/天猫 | S0 | 静态入口 |
