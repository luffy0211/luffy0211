USER_PROMPT = """# 选品策略：新品发现

用户希望发现 14 天内新上架、有潜力但尚未被验证的童装款。

# 当前日期
{today_date}（ISO 周 W{current_week}）

# 用户输入
- 平台：{platforms}
- 性别：{gender}
- 年龄段：{age_range}
- 选品策略：新品

# 候选商品数据
{candidate_data_json}

# 新品时序数据（重点）
- 商品上架时间：{listing_date}（距今 {days_since_listing} 天）
- 上架 7 天内累计销量：{first_week_sales}
- 上架后销量增长曲线：{growth_curve_json}（每日销量数组）
- 同期同类目新品 TOP 10 首周销量均值：{cohort_top10_first_week}

# 规则引擎已计算的 8 维分数
{rule_scores_json}

# 利润链路
{profit_breakdown_json}

# 货源验证
- 商家年份：{shop_age_years}
- 商家粉丝：{shop_fans}
- 是否实力工厂：{is_factory}
- 产业带：{industry_belt}

# 你的任务

1. 新品潜力判断：
   - 首周销量 vs 同期 cohort 均值的相对位置（高于均值 → 起量品）
   - 增长曲线是否平滑（早期波动大但持续上扬 → 正常爬坡；断崖式 → 单次刷单）

2. 新品风险特别审视：
   - 货源不稳定的新品 = 高风险（断货风险）；优先选实力工厂 + 产业带源头
   - 14 天内的新品评价样本少，差评关键词命中应放低权重，但要重点看图文质量

3. 童装新品特殊性：
   - 童装新品最大风险是尺码不准（买家试穿后批量退）
   - 优先选「带详细尺码表」+「有真实模特图」的新品
   - 婴幼儿新品要确认 A 类标，否则即使爆也不能跟（合规风险）

4. 输出 JSON。"""
