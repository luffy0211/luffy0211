USER_PROMPT = """# 选品策略：蓝海发现

用户希望找到尚未被大量竞争者占领、但有需求基础的童装。这意味着关联达人数和同款数低，但搜索热度不能为 0。

# 当前日期
{today_date}（ISO 周 W{current_week}）

# 用户输入
- 平台：{platforms}
- 性别：{gender}
- 年龄段：{age_range}
- 选品策略：蓝海

# 候选商品数据
{candidate_data_json}

# 规则引擎已计算的 8 维分数
{rule_scores_json}

# 蓝海关键数据（重点判断）
- 关键词倍数（搜索热度 / 在线品数）：{keyword_ratio}
- 同款在线商品数：{online_products}
- 关联达人数：{associated_creators}
- 关联视频数：{associated_videos}
- 该商品所在子类目 TOP 10 商家平均月销：{subcategory_top10_sales}

# 利润链路
{profit_breakdown_json}

# 同类目交叉验证
- 同类目近 30 天均价：{category_avg_price}
- 同类目销量 TOP 10 平均月销：{category_top10_avg_sales}

# 你的任务

1. 判断"是否真蓝海"：
   - 关键词倍数 > 0.5 但销量为 0 → 可能是无人买的伪需求
   - 关键词倍数 > 0.5 + 子类目 TOP 10 月销 > 100 → 真蓝海
   - 关联达人 > 30 但销量没起来 → 已被验证为红海/伪需求

2. 童装蓝海特别注意：
   - 婴幼儿市场入场门槛高（合规），但红利大；如果是 0-3 岁商品，要特别确认 GB31701 A 类
   - 大童（9-14）市场常因风格细分（学院/JK/运动）天然分散，蓝海机会多

3. 利润必须能抗住小批量起步：
   - 蓝海意味着流量小，需要更高的客单 / 更高的利润率支撑

4. 输出 JSON。"""
