USER_PROMPT = """# 选品策略：趋势动能优先

用户希望抓住正在快速上升的童装爆品，能容忍一定竞争激烈度，但需要确认这不是已经过气的红海。

# 当前日期
{today_date}（ISO 周 W{current_week}）

# 用户输入
- 平台：{platforms}
- 性别：{gender}
- 年龄段：{age_range}
- 选品策略：趋势动能优先

# 候选商品数据
{candidate_data_json}

# 规则引擎已计算的 8 维分数
{rule_scores_json}

# 趋势数据（关键，重点判断）
- 30 天销量环比增长率：{sales_growth_30d_pct}%
- 30 天关联达人增长率：{creator_growth_30d_pct}%
- 30 天关联视频增长率：{video_growth_30d_pct}%
- 当前关联达人数：{associated_creators}
- 同款在线商品数：{online_products}

# 利润链路（已扣除佣金/支付费/运费/退货损耗）
{profit_breakdown_json}

# 同类目交叉验证数据
- 同类目近 30 天均价：{category_avg_price}
- 同类目销量 TOP 10 平均月销：{category_top10_avg_sales}
- 该商品价格分位（同类目内）：第 {price_percentile}% 分位

# 你的任务

1. 重点判断趋势的真实性：
   - 销量增长是否伴随达人/视频增长？（伴随 = 真趋势；只有销量 = 可能刷单）
   - 增长是否已临近峰值？（关联达人 > 50 = 红海风险）

2. 童装垂直适配性：
   - 季节窗口是否还够 8 周以上？
   - 受众与用户输入的「{gender} + {age_range}」是否高度匹配？

3. 利润和风险审视：
   - profit_margin 是否抗得住竞争加剧后的降价？
   - 同类目均价对比，该商品是否定价过高/过低？

4. 输出 JSON（按 system 中规定的格式）。"""
