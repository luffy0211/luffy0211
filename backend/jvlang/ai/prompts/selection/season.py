USER_PROMPT = """# 选品策略：季节卡位

用户希望抓住当前季节窗口的爆款，避免过季或过早入场。

# 当前日期
{today_date}（ISO 周 W{current_week}）
当前对应季节：{current_season_label}（剩余黄金期：{remaining_peak_weeks} 周）

# 用户输入
- 平台：{platforms}
- 性别：{gender}
- 年龄段：{age_range}
- 选品策略：季节

# 候选商品数据
{candidate_data_json}

# 季节窗口数据（重点）
- 该商品季节标签：{candidate_season}
- 季节峰季窗口：W{peak_start} ~ W{peak_end}
- 当前是峰季的第 {peak_progress_pct}% 进度
- 距离过季还有：{weeks_to_off_season} 周
- 该季节同类目历史 7 天衰减系数（最后 4 周）：{recent_decay_curve}

# 规则引擎已计算的 8 维分数
{rule_scores_json}

# 利润链路
{profit_breakdown_json}

# 你的任务

1. 季节卡位精度：
   - 现在入场到首单铺货上线的时间约 7-14 天，扣除后剩余黄金期是否 >= 4 周？
   - 用户在 {current_season_label} 季节入场该商品，是「正逢其时」还是「将至末期」？

2. 童装季节节奏特殊性：
   - 童装比成人服装提前 2-3 周入场（家长会提前买）
   - 春装 / 秋装窗口短（仅 8-10 周），夏装 / 冬装窗口长（12-16 周）
   - 婴幼儿季节款比大童更刚需（0-3 岁孩子长得快，每季都得换）

3. 跨季款警惕：
   - 标记为「四季」的童装实际多为基础款（卫衣/T恤），适合长期款而非季节卡位
   - 春秋款警惕"南北方差异"——北方 W36 已经凉了，南方还在穿夏装

4. 输出 JSON，重点说清「现在该不该上 / 上了能赚多少」。"""
