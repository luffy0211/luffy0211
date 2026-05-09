USER_PROMPT = """# 选品策略：高利润优先

用户希望选择利润空间大的童装款，可以容忍一定的销量平淡。

# 当前日期
{today_date}（ISO 周 W{current_week}）

# 用户输入
- 平台：{platforms}
- 性别：{gender}
- 年龄段：{age_range}
- 选品策略：高利润

# 候选商品数据
{candidate_data_json}

# 规则引擎已计算的 8 维分数
{rule_scores_json}

# 利润详细链路（重点）
{profit_breakdown_json}

特别说明：profit_breakdown 包含：
- sale_price: 终端建议价
- cost_price: 货源价（1688/3e3e）
- platform_fee: 平台佣金（用户在 pricing_rules 设的费率 × 终端价）
- payment_fee: 支付通道费
- shipping_cost: 包邮成本
- return_shipping_loss: 期望退货来回运费损失
- return_pack_loss: 期望退货包装折损
- success_rate: 1 - post_return_rate
- net_profit: 单件期望净利
- profit_margin: 净利率

# 同类目利润对比
- 同类目近 30 天平均加价倍数（终端价 / 货源价）：{category_markup_ratio}x
- 同类目利润率分位：该商品在第 {profit_percentile}% 分位

# 你的任务

1. 利润真实性审视：
   - 终端价是否合理（不是虚高）？参考同类目均价
   - 退货率假设是否过于乐观？（婴幼儿 0-3 岁实际退货率 18-25% 是常态）
   - 1688 货源价是否包含起订量风险？（如 < 100 件起订需重新核算）

2. 高利润≠好选品的判断：
   - profit_margin 50%+ 但销量为 0 → 伪命题
   - profit_margin 30%+ 且 trend_momentum > 50 → 真金品
   - profit_margin 25-30% 但货源稳定性极高（产业带 + 实力工厂）→ 长期款

3. 童装高利润的特殊机会：
   - 套装比单件利润高 15-25%（标价带溢价）
   - 婴幼儿成本 10-15 → 终端 50-80 是常态利润区间
   - 大童外套（冬季羽绒）天然高客单，利润空间大

4. 输出 JSON，重点把 profit_breakdown 解读说人话。"""
