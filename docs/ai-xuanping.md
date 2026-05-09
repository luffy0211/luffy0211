  童装 AI 选品模块 · 开发执行文档

  ▎ 版本：v1.0
  ▎ 日期：2026-05-09
  ▎ 作者：2EU55
  ▎ 状态：开发就绪

  ---
  1. 项目概述

  1.1 目标用户与核心价值

  目标用户：国内童装垂直卖家（自店 + 朋友店），3-30 人小团队，主营天猫 / 抖店 / 拼多多 / 视频号小店多平台分发。

  用户核心痛点（来自调研）：
  1. 每天泡几百件童装人工筛款，效率低
  2. 季节性强，过季滞销 vs 旺季断货两难
  3. 选品凭主观审美，与消费者脱节
  4. 利润算不清，平台佣金 + 退货 + 运费没人帮算
  5. 现有工具（蝉妈妈/灰豚/生意参谋）只给排行榜，不"反向推荐"

  本模块核心价值：用户输入「平台 + 性别 + 年龄段 + 选品策略」4 个维度，系统反向推荐 20 个高质量候选商品，带 8 维评分 +
  利润全链路计算 + 童装合规检测 + AI 深度分析报告，挑中后进入"待铺货池"对接现有铺货流程。

  1.2 产品定位

  ┌──────────┬─────────────────────────────────────────────────────────────────────────────────────────────┐
  │   维度   │                                            定位                                             │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ 服务对象 │ 国内童装独立卖家 + 小团队，不做跨境、不做通用服装                                           │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ 核心模式 │ 反向推荐（用户给条件 → AI 出 20 款），不是排行榜浏览                                        │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ 垂直深度 │ 童装专项：年龄段细分、GB31701 安全等级、季节衰减曲线、套装比例                              │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ 数据策略 │ 自建爬虫全链路：3e3e + 1688 + 淘宝 + 天猫 + 拼多多 + 抖音 + 小红书 + 蝉妈妈免费榜           │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ AI 策略  │ 国产性价比模型主导（Doubao-1.5-pro），prompt cache 控本，结构化输出                         │
  ├──────────┼─────────────────────────────────────────────────────────────────────────────────────────────┤
  │ 盈利环节 │ 利润空间做到全链路（货源价 → 终端价 - 佣金 - 退货损耗 - 运费），跟现有 pricing_rules 表打通 │
  └──────────┴─────────────────────────────────────────────────────────────────────────────────────────────┘

  1.3 竞品差异化对比表

  ┌─────────────────────────┬──────────────┬──────────┬──────────┬──────────┬────────────────┬───────────────────┐
  │          能力           │    蝉妈妈    │   灰豚   │ 生意参谋 │ 多多情报 │ 1688 选品中心  │      本系统       │
  │                         │              │          │          │    通    │                │                   │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 反向推荐（输入条件出商  │ ❌           │ ❌       │ ❌       │ ❌       │ ❌             │ ✅ 核心差异化     │
  │ 品）                    │              │          │          │          │                │                   │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 童装垂直专项            │ ❌ 大类母婴  │ ❌       │ ❌       │ ❌       │ ⚠️ 有童装区但  │ ✅                │
  │                         │              │          │          │          │ 不专项         │                   │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 多平台数据聚合          │ 抖音/小红书  │ 抖音/快  │ 淘系     │ 拼多多   │ 1688           │ ✅ 8 个平台       │
  │                         │              │ 手       │          │          │                │                   │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 季节衰减预测            │ ❌           │ ❌       │ ❌       │ ❌       │ ❌             │ ✅ 核心差异化     │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ GB31701 合规检测        │ ❌           │ ❌       │ ❌       │ ❌       │ ❌             │ ✅ 核心差异化     │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 利润全链路计算          │ 简单佣金     │ ❌       │ ❌       │ 简单价比 │ 简单           │ ✅ 退货/佣金/运费 │
  │                         │              │          │          │          │                │ 全算              │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ AI 综合推荐理由         │ 部分（DeepSe │ ❌       │ ❌       │ ❌       │ ❌             │ ✅                │
  │                         │ ek V4）      │          │          │          │                │                   │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 商品深度交叉验证        │ ❌           │ ❌       │ ❌       │ ❌       │ ❌             │ ✅ 核心差异化     │
  ├─────────────────────────┼──────────────┼──────────┼──────────┼──────────┼────────────────┼───────────────────┤
  │ 价格                    │ 订阅         │ ¥168/月  │ ¥1188/年 │ 0 元试用 │ 平台免费       │ 内部工具，不对外  │
  │                         │ ¥168/月起    │          │ 起       │  + 大促  │                │ 定价              │
  └─────────────────────────┴──────────────┴──────────┴──────────┴──────────┴────────────────┴───────────────────┘

  ---
  2. 系统架构

  2.1 全局架构图

  flowchart TB
      subgraph FE["🖥️ 前端 Next.js 16 frontend/src/app/jvlang/selection/"]
          FE1["新建任务表单<br/>SelectionTaskForm"]
          FE2["任务列表<br/>SelectionTaskList"]
          FE3["候选卡片网格<br/>CandidateCardGrid"]
          FE4["商品深度分析弹窗<br/>CandidateDetailModal<br/>(雷达图 + 8维评分 + 趋势小图 + 利润链路 + AI 推荐理由)"]
          FE5["待铺货池<br/>PendingListingPool"]
      end

      subgraph API["🚪 API 层 backend/jvlang/routers/selection.py"]
          AP1["POST /selection/tasks<br/>创建选品任务"]
          AP2["GET /selection/tasks<br/>任务列表/详情"]
          AP3["GET /selection/candidates<br/>候选商品 + 评分"]
          AP4["POST /selection/picks<br/>挑中候选 → 待铺货池"]
          AP5["GET /selection/pool<br/>待铺货池"]
          AP6["POST /selection/pool/&#123;id&#125;/listing<br/>从池中触发铺货"]
      end

      subgraph SVC["⚙️ 服务层 backend/jvlang/services/selection/"]
          SV1["dispatcher.py<br/>任务调度 + Agent/云端分配"]
          SV2["crawler_orchestrator.py<br/>爬虫编排"]
          SV3["normalizer.py<br/>数据清洗 + 去重 + 安全标提取"]
          SV4["scorer.py<br/>8维规则评分"]
          SV5["llm_pipeline.py<br/>LLM 综合分析 + 交叉验证"]
          SV6["quality_guard.py<br/>20 个高质量保障"]
      end

      subgraph CRAWL["🕸️ 爬虫层"]
          CR1["☁️ 云端 Playwright<br/>(3e3e / 1688 公开页 / 蝉妈妈)"]
          CR2["💻 本地 Agent (luffy-agent.exe)<br/>WebSocket RPC<br/>(淘宝 / 天猫 / PDD / 抖音 / 小红书)"]
      end

      subgraph AI["🧠 AI 层 backend/jvlang/ai/"]
          AI1["llm_router.py<br/>多模型路由 + 缓存"]
          AI2["prompts/selection/<br/>5 种策略提示词"]
          AI3["主模型: Doubao-1.5-pro-32k"]
          AI4["备选: DeepSeek V3.2 / Qwen3-Max"]
      end

      subgraph DB["💾 存储层 SQLite + OSS"]
          D1["selection_tasks"]
          D2["selection_candidates"]
          D3["selection_scores"]
          D4["selection_trends (时序)"]
          D5["selection_picks (待铺货池)"]
          D6["childwear_taxonomy (季节/合规配置)"]
          D7["products / pricing_rules (现有)"]
          D8["OSS 图片 CDN"]
      end

      subgraph SCHED["⏰ 调度 APScheduler"]
          SC1["每日 06:00 全量榜单"]
          SC2["每 2h 飙升 / 新品流"]
          SC3["每 4h 候选商品销量更新"]
          SC4["用户触发任务（即时）"]
      end

      FE1 --> AP1
      FE2 --> AP2
      FE3 --> AP3
      FE4 --> AP3
      FE3 --> AP4
      FE5 --> AP5
      FE5 --> AP6

      AP1 --> SV1
      AP3 --> DB
      AP4 --> D5
      AP6 -.触发.-> EXIST["现有铺货流程<br/>tasks + uploader_service"]

      SV1 --> SV2
      SV2 --> CR1
      SV2 -.WebSocket.-> CR2
      CR1 --> SV3
      CR2 -.结果回流.-> SV3
      SV3 --> D2
      SV3 --> D8
      SV3 --> SV4
      SV4 --> AI1
      AI1 --> AI3
      AI1 --> AI4
      AI1 --> AI2
      SV4 --> SV5
      SV5 --> SV6
      SV6 --> D3

      SCHED --> SV1
      D7 -.profit 计算.-> SV4
      D6 -.season 计算.-> SV4

  2.2 数据流全链路

  sequenceDiagram
      participant U as 用户
      participant FE as 前端
      participant API as FastAPI
      participant DISP as Dispatcher
      participant CL as 云端爬虫
      participant AG as 本地 Agent
      participant N as Normalizer
      participant SC as Scorer
      participant LLM as LLM Pipeline
      participant DB as SQLite

      U->>FE: 选择「平台+性别+年龄段+策略」
      FE->>API: POST /selection/tasks
      API->>DB: INSERT selection_tasks (status=pending)
      API-->>FE: { task_id: 123 }
      FE->>FE: 跳到任务详情页（轮询状态）

      API->>DISP: dispatch(task_id=123)
      Note over DISP: 根据 platform 拆分子任务<br/>云端 vs Agent 路由

      par 并行抓取
          DISP->>CL: 3e3e / 1688 / 蝉妈妈
          CL-->>N: 100 候选 (各 30-50)
      and
          DISP->>AG: 淘宝/天猫/PDD/抖音/小红书 (RPC)
          AG-->>N: 100 候选 (各 20-40)
      end

      N->>N: 字段映射 + 去重 (标题+phash)
      N->>N: 安全标提取 (GB31701 正则)
      N->>DB: INSERT selection_candidates (200 条)
      N->>SC: signal: 数据就绪

      SC->>DB: 计算 8 维规则分数
      SC->>DB: 写 selection_scores (规则版)

      SC->>LLM: top 50 候选 → AI 综合分析
      LLM->>LLM: 5 路并发 (Doubao + 缓存)
      LLM->>SC: 返回 LLM 评分 + 推荐理由
      SC->>DB: 更新 selection_scores (含 ai_reasoning)
      SC->>DB: 排序 + rank 写入 + 截断 top 20

      SC->>API: signal: 任务完成
      API->>DB: UPDATE selection_tasks status=done

      FE->>API: GET /selection/candidates?task_id=123
      API-->>FE: top 20 + 完整评分 JSON
      FE->>U: 展示候选卡片网格

      U->>FE: 点开候选卡 → 深度分析弹窗
      FE->>U: 雷达图 + 趋势小图 + 利润链路 + AI 推荐理由

      U->>FE: 挑中 5 个 → 加入待铺货池
      FE->>API: POST /selection/picks
      API->>DB: INSERT selection_picks
      API->>DB: INSERT products (从 candidate 复制)
      API-->>FE: { pool_count: 5 }

      U->>FE: 在待铺货池触发铺货
      FE->>API: POST /selection/pool/{id}/listing
      API-->>EXIST: 复用现有 task_executor

  2.3 模块职责矩阵

  ┌───────┬──────────────────────────────┬──────────────────────────┬────────────────┐
  │  层   │             模块             │           职责           │    是否新建    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 前端  │ app/jvlang/selection/        │ 路由 / 页面壳            │ 新建           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 前端  │ components/jvlang/selection/ │ 任务表单 / 候选卡 / 弹窗 │ 新建           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 前端  │ lib/jvlang-api.ts            │ 加 selection 客户端方法  │ 修改           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ API   │ routers/selection.py         │ 选品 REST 端点           │ 新建           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ API   │ router.py                    │ 注册新 router            │ 修改           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 服务  │ services/selection/          │ 业务编排                 │ 新建（整目录） │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ AI    │ ai/llm_router.py             │ 多模型路由 + cache       │ 新建           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ AI    │ ai/prompts/selection/        │ 5 种策略提示词           │ 新建           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 模型  │ models.py                    │ 6 张新表                 │ 修改           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 迁移  │ database.py                  │ _migrate_db() 追加       │ 修改           │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/3e3e.py              │ 扩展榜单/搜索接口        │ 修改 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/alibaba_1688.py      │ 1688 全套                │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/tmall_crawler.py     │ 加销量字段               │ 修改 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/pinduoduo.py         │ 全新                     │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/douyin.py            │ 抖店选品广场             │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/xiaohongshu.py       │ 笔记 + 互动              │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 爬虫  │ crawler/chanmama.py          │ 免登录榜单               │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 登录  │ login/alibaba_1688_login.py  │ 复用淘宝 cookie          │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ 登录  │ login/pinduoduo_login.py     │ H5 扫码                  │ 新建 (同事)    │
  ├───────┼──────────────────────────────┼──────────────────────────┼────────────────┤
  │ Agent │ agent_main.py                │ 加 RPC 方法              │ 修改 (同事)    │
  └───────┴──────────────────────────────┴──────────────────────────┴────────────────┘

  ---
  3. 数据采集层

  3.1 各平台爬虫方案汇总

  ▎ 基于第二步调研 + 你的回答（拼多多有账号 / 抖店商家号 / 蝉妈妈有登录态），更新如下：

  ┌─────────────┬────────────┬───────────┬──────────────────────────┬────────────────┬─────────┬─────────────────┐
  │    平台     │  部署位置  │ 反爬强度  │         登录方式         │    单次抓量    │ 抓取频  │  候选贡献占比   │
  │             │            │           │                          │                │   率    │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │             │ 云端 (curl │           │                          │                │ 每日榜  │                 │
  │ 3e3e        │ _cffi)     │ ⭐⭐ 低   │ 复用 e3e3_login.py       │ 50 条/任务     │ 单 + 即 │ 30%（重点源）   │
  │             │            │           │                          │                │ 时搜索  │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │             │ 云端       │           │ 新建扫码登录（复用淘宝   │                │ 即时搜  │                 │
  │ 1688        │ Playwright │ ⭐⭐⭐ 中 │ cookie 域）              │ 30 条/任务     │ 索 + 每 │ 20%             │
  │             │            │           │                          │                │ 日榜单  │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │ 淘宝/天猫   │ 本地 Agent │ ⭐⭐⭐⭐  │ 复用 taobao_login.py     │ 30 条/任务     │ 即时搜  │ 15%             │
  │             │            │ ⭐ 高     │                          │                │ 索      │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │ 拼多多      │ 本地 Agent │ ⭐⭐⭐⭐  │ 新建 pinduoduo_login.py  │ 20 条/任务（限 │ 即时搜  │ 10%             │
  │             │            │ ⭐ 极高   │ H5                       │ 流）           │ 索      │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │             │            │ ⭐⭐⭐⭐  │ 复用 doudian_login.py（  │                │ 即时搜  │                 │
  │ 抖音/抖店   │ 本地 Agent │ 高        │ 商家号）                 │ 30 条/任务     │ 索 + 每 │ 15%             │
  │             │            │           │                          │                │ 日榜单  │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │ 小红书      │ 本地 Agent │ ⭐⭐⭐⭐  │ 复用 xhs_note_login.py   │ 20 条/任务     │ 即时搜  │ 5%              │
  │             │            │ 高        │                          │                │ 索      │                 │
  ├─────────────┼────────────┼───────────┼──────────────────────────┼────────────────┼─────────┼─────────────────┤
  │ 蝉妈妈免费  │ 云端       │ ⭐⭐⭐ 中 │ 复用现有登录态           │ 20 条/任务     │ 每 6h   │ 5%（交叉验证用  │
  │ 榜          │ Playwright │           │                          │                │ 行业榜  │ ）              │
  └─────────────┴────────────┴───────────┴──────────────────────────┴────────────────┴─────────┴─────────────────┘

  单次任务总抓量：≈ 200 条原始候选 → 清洗去重后 ≈ 150 条 → 规则评分 + LLM 分析 → 筛出 top 20

  3.2 单 Agent 资源调度策略

  ▎ 你只有 1 台 Agent EXE，但要爬 5 个强反爬平台。瓶颈是 Agent 串行能力。

  调度规则：

  flowchart LR
      T["选品任务<br/>(用户触发)"] --> P{平台路由}
      P -->|云端组| C["3e3e + 1688 + 蝉妈妈<br/>云端并行 (asyncio.gather)<br/>耗时 ~30s"]
      P -->|Agent 组| A["淘宝 → PDD → 抖音 → 小红书<br/>Agent 串行 (按反爬强度从低到高)<br/>耗时 ~120s"]
      C --> M[合并结果]
      A --> M
      M --> N[Normalizer]

  关键点：

  1. 云端组并行：3 个平台用 asyncio.gather()，30 秒搞定
  2. Agent 组串行：为避免 IP 触发反爬，单 Agent 只抓一个平台再切下一个。每平台间隔 30 秒，整体 ≈ 2 分钟
  3. 优先级队列：用户触发的任务进 high 优先级；定时榜单刷新进 low 优先级，high 来了 low 让位
  4. 失败容忍：Agent 组任意一个平台失败 → 不重试该任务的此平台，但其它平台继续
  5. 总耗时预算：单任务 150 秒内出结果（爬虫 + 清洗 + 评分 + LLM）。前端轮询每 5 秒一次

  Agent 调度代码骨架（services/selection/dispatcher.py）：

  import asyncio
  from jvlang.agent_registry import get_active_agent

  CLOUD_PLATFORMS = ["3e3e", "1688", "chanmama"]
  AGENT_PLATFORMS = ["tmall", "taobao", "pdd", "douyin", "xhs"]
  AGENT_INTER_DELAY_SEC = 30  # 平台间隔，避免单 IP 频控

  async def dispatch_task(task_id: int, platforms: list[str]):
      cloud_jobs = [p for p in platforms if p in CLOUD_PLATFORMS]
      agent_jobs = [p for p in platforms if p in AGENT_PLATFORMS]

      cloud_coros = [run_cloud_crawler(task_id, p) for p in cloud_jobs]
      cloud_results_task = asyncio.gather(*cloud_coros, return_exceptions=True)

      agent_results: list = []
      if agent_jobs:
          agent = await get_active_agent()  # 现有 agent_registry
          if agent is None:
              # 无 Agent 在线 → 仅返回云端结果，标记降级
              await mark_task_degraded(task_id, reason="agent_offline")
          else:
              for idx, p in enumerate(agent_jobs):
                  try:
                      r = await agent.rpc(f"do_{p}_search", task_id=task_id, timeout=60)
                      agent_results.append((p, r))
                  except Exception as e:
                      agent_results.append((p, {"error": str(e)}))
                  if idx < len(agent_jobs) - 1:
                      await asyncio.sleep(AGENT_INTER_DELAY_SEC)

      cloud_results = await cloud_results_task
      return _merge_results(cloud_jobs, cloud_results, agent_results)

  3.3 20 个高质量候选保障机制

  ▎ 你的核心要求："宁可少而精，不要多而烂"。

  三道闸门：

  闸门 1：原始数据完整度过滤

  每条候选必须满足：

  ┌──────────────────────────┬────────────────────────────┬──────────┐
  │         必填字段         │            说明            │ 缺失处理 │
  ├──────────────────────────┼────────────────────────────┼──────────┤
  │ title                    │ 商品标题                   │ 丢弃     │
  ├──────────────────────────┼────────────────────────────┼──────────┤
  │ main_image_url           │ 主图 URL（且能下载到 OSS） │ 丢弃     │
  ├──────────────────────────┼────────────────────────────┼──────────┤
  │ cost_price 或 sale_price │ 至少一个价格字段           │ 丢弃     │
  ├──────────────────────────┼────────────────────────────┼──────────┤
  │ source_item_id           │ 平台原始 ID                │ 丢弃     │
  └──────────────────────────┴────────────────────────────┴──────────┘

  还要求至少 5 个补充字段有值：season、age_range、gender、material、shop_name、shop_age_years、shop_fans、industry_belt
  、safety_class、sku_image_urls。

  闸门 2：去重

  # normalizer.py 核心逻辑
  def deduplicate(candidates):
      seen_ids = set()       # (source, source_item_id)
      seen_phashes = []      # [(phash, candidate_id)]
      survivors = []
      for c in candidates:
          key = (c.source, c.source_item_id)
          if key in seen_ids:
              continue
          # 标题相似度 (编辑距离 < 5) + 主图 phash 距离 < 8 → 视为同款
          if any(hamming(c.image_phash, p) < 8 for p, _ in seen_phashes):
              continue
          seen_ids.add(key)
          seen_phashes.append((c.image_phash, c.id))
          survivors.append(c)
      return survivors

  闸门 3：评分截断 + LLM 二次验证

  1. 规则评分后保留 top 50（防止 LLM 浪费 token 在垃圾候选）
  2. LLM 对 top 50 做"深度分析 + 交叉验证"——每个候选生成详细报告
  3. LLM 评分校准（最多上下浮动 15 分）后，取 top 20 写入 selection_scores
  4. 如果 top 20 中任何一个 total_score < 60，该位置置空，最终只返回 < 20 个但都是高分——绝不凑数

  质量目标：
  - 数据完整度 ≥ 90%（10 个核心字段 9 个有值）
  - top 20 平均 total_score ≥ 70
  - 去重后没有"同款不同店"重复

  3.4 数据清洗与标准化流程

  ▎ services/selection/normalizer.py 核心步骤：

  flowchart LR
      R["原始爬虫返回<br/>(各平台格式不一)"] --> M1["1. 字段映射<br/>统一到 Candidate schema"]
      M1 --> M2["2. 价格归一化<br/>'¥18.50' → 18.50<br/>'18.5-25' → 21.75"]
      M2 --> M3["3. 季节标签提取<br/>正则 + 关键词词典"]
      M3 --> M4["4. 年龄段提取<br/>'2-8 岁'/'90-150cm' → 0-3/4-8/9-14"]
      M4 --> M5["5. 安全等级提取<br/>'GB31701-2015 B 类' 正则"]
      M5 --> M6["6. 产业带识别<br/>商家所在地 → 湖州/中山/广州 标签"]
      M6 --> M7["7. 主图下载到 OSS<br/>utils/oss_upload.py"]
      M7 --> M8["8. 主图 phash 计算<br/>imagehash.phash() 16 位"]
      M8 --> M9["9. 去重 (闸门 2)"]
      M9 --> O["写入 selection_candidates"]

  关键正则示例（季节 + 安全等级 + 年龄段）：

  # normalizer.py
  import re

  SEASON_PATTERNS = {
      "夏": r"(夏|短袖|短裤|背心|夏装|夏季|薄款)",
      "冬": r"(冬|羽绒|加绒|加厚|棉服|羊绒|冬装|冬季|厚款)",
      "春": r"(春|春装|春秋|春季)",
      "秋": r"(秋|秋装|秋冬|秋季)",
  }

  GB31701_PATTERN = re.compile(
      r"GB\s*31701[-\s]?\d{4}\s*([ABC])\s*类|安全[等级类别]\s*([ABC])\s*类"
  )

  AGE_RANGE_PATTERNS = [
      (r"婴幼?儿|新生儿|0[-~]?\s*[123]\s*岁|0[-~]?\s*36\s*月", "0-3"),
      (r"小童|[345678]\s*岁|[4-7][0-9]\s*[-~]?\s*1[0-3][0-9]\s*cm", "4-8"),
      (r"大童|青少年|9\s*岁|1[01234]\s*岁|1[3-7][0-9]\s*cm", "9-14"),
  ]

  def extract_safety_class(title: str, detail: str) -> tuple[str, bool]:
      """返回 (class, has_label)。class ∈ {A, B, C, ''}"""
      text = f"{title} {detail}"
      m = GB31701_PATTERN.search(text)
      if m:
          cls = (m.group(1) or m.group(2)).upper()
          return cls, True
      return "", False

  3.5 反爬失败时的降级策略

  ┌──────────────────────┬──────────────────────────────────────────────────────────────────────────────────────────┐
  │         场景         │                                         降级行为                                         │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ 单平台爬虫超时 60s   │ 该平台返回空，任务继续，记录 partial_failures                                            │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ Agent 离线           │ 强反爬平台全部跳过，仅用云端组（3e3e/1688/蝉妈妈），结果数减少但不阻塞                   │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ 任意平台连续 3       │ APScheduler 暂停该平台 30 分钟，前端在创建任务时禁用该平台并提示                         │
  │ 次任务失败           │                                                                                          │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ 候选总数 <           │ LLM pipeline 仍跑，但提示用户"数据源受限，结果可能不足 20 个"                            │
  │ 30（清洗后）         │                                                                                          │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ 候选总数 < 10        │ 任务标记 failed，提示用户重新选平台或换关键词                                            │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ LLM API 故障         │ 自动 fallback 到备选模型（Doubao → DeepSeek），仍失败 → 仅返回规则评分（标记             │
  │                      │ ai_reasoning 为空字符串）                                                                │
  ├──────────────────────┼──────────────────────────────────────────────────────────────────────────────────────────┤
  │ OSS 上传失败         │ 主图保留原始 URL，前端 <img> 直接引用源站，但记录 warning                                │
  └──────────────────────┴──────────────────────────────────────────────────────────────────────────────────────────┘

  前端展示规则：任务详情页顶部显示"数据来源 X/Y 个平台成功"，让用户知道数据完整度。

  ---
  4. AI 分析层

  4.1 大模型最终选型

  主模型：Doubao-1.5-pro-32k（火山引擎）

  理由：
  1. 抖音电商语料训练最深——童装受众（妈妈群体）画像理解最准
  2. 价格极便宜：¥0.8/MTok 输入 + ¥2/MTok 输出，是 Qwen3-Max 的 1/30
  3. 结构化输出稳定：原生 JSON mode + tool_use
  4. Context Cache 支持：可缓存 system prompt + few-shot，命中后输入价 ¥0.16/MTok（再降 80%）
  5. 境内 ECS 直连：火山引擎在 cn-beijing/cn-shanghai 都有节点，延迟 < 50ms
  6. 32K 上下文够用：单次评分场景 ≤ 8K，新闻级长文本不需要

  备选 1（复杂推理时切换）：DeepSeek V3.2

  触发条件：候选商品评分 65-75 区间（边界模糊）时，调 DeepSeek 二次验证。
  理由：DeepSeek 强逻辑推理对边界判断更稳；¥2/¥8 价格仍便宜。

  备选 2（图像理解）：Qwen3-VL-Plus

  用途：从主图判断"实拍/模特图/PS 卡通"以及"面料质感"——这是文本爬不到的。
  仅对 top 20 用，控本。

  弃用模型

  - Claude Opus/Sonnet：境内 ECS 出境不稳，要中转 ¥80+/月固定成本，且 prompt cache 在国产模型上等价能力已经够，ROI
  不划算
  - GPT-5：同样境外问题
  - Qwen3-Max：性能最强但贵 30x，超出"性价比"原则
  - Kimi K2：长上下文优势在选品场景用不上

  4.2 LLM 集成方案：llm_router.py

  # backend/jvlang/ai/llm_router.py（新建）
  """
  统一多模型 LLM 路由层。
  - 主模型 doubao-1.5-pro-32k
  - 备选 deepseek-v3.2
  - 视觉 qwen3-vl-plus
  - 支持火山引擎 Context Cache 自动管理
  - 自动 fallback、统一重试、成本计量
  """
  import os
  import time
  import json
  import asyncio
  import logging
  from dataclasses import dataclass, field
  from typing import Any, Optional
  from openai import AsyncOpenAI  # 火山/DeepSeek/Qwen 都兼容 OpenAI SDK

  logger = logging.getLogger(__name__)

  DOUBAO_API_KEY = os.getenv("DOUBAO_API_KEY", "")
  DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
  DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")

  @dataclass
  class LLMUsage:
      model: str
      input_tokens: int
      output_tokens: int
      cached_tokens: int = 0
      cost_rmb: float = 0.0
      latency_ms: int = 0

  @dataclass
  class LLMCall:
      role: str           # "primary" / "verifier" / "vision"
      system: str
      user: str
      schema: Optional[dict] = None      # JSON schema for structured output
      cache_key: Optional[str] = None    # 命中此 key 启用 prompt cache
      images: list[str] = field(default_factory=list)  # OSS URL 列表

  class LLMRouter:
      """单例。FastAPI lifespan 启动时初始化。"""

      PRIMARY = "doubao-1-5-pro-32k-250115"
      VERIFIER = "deepseek-chat"        # DeepSeek V3.2 实际模型名
      VISION = "qwen3-vl-plus"

      # 价格表（每 1M token，单位 ¥）
      PRICING = {
          PRIMARY:  {"input": 0.8,  "output": 2.0,  "cached": 0.16},
          VERIFIER: {"input": 2.0,  "output": 8.0,  "cached": 0.5},
          VISION:   {"input": 8.0,  "output": 24.0, "cached": 1.6},
      }

      def __init__(self):
          self.doubao = AsyncOpenAI(
              api_key=DOUBAO_API_KEY,
              base_url="https://ark.cn-beijing.volces.com/api/v3",
          )
          self.deepseek = AsyncOpenAI(
              api_key=DEEPSEEK_API_KEY,
              base_url="https://api.deepseek.com",
          )
          self.dashscope = AsyncOpenAI(
              api_key=DASHSCOPE_API_KEY,
              base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
          )
          # 火山 Context Cache：cache_id → cache 对象（火山接口管理）
          self._volc_cache_ids: dict[str, str] = {}

      async def call(self, c: LLMCall, max_retries: int = 2) -> tuple[dict, LLMUsage]:
          """主入口。自动选模型、自动 cache、自动 fallback。"""
          if c.role == "vision":
              return await self._call_vision(c)

          primary_model, primary_client = self.PRIMARY, self.doubao
          fallback_model, fallback_client = self.VERIFIER, self.deepseek

          if c.role == "verifier":
              primary_model, primary_client = fallback_model, fallback_client
              fallback_model, fallback_client = self.PRIMARY, self.doubao

          for attempt in range(max_retries + 1):
              try:
                  return await self._call_one(primary_client, primary_model, c)
              except Exception as e:
                  logger.warning(f"[llm] primary {primary_model} failed (attempt {attempt}): {e}")
                  if attempt == max_retries:
                      # 最终 fallback
                      logger.warning(f"[llm] falling back to {fallback_model}")
                      return await self._call_one(fallback_client, fallback_model, c)
                  await asyncio.sleep(1.5 ** attempt)

      async def _call_one(self, client, model: str, c: LLMCall) -> tuple[dict, LLMUsage]:
          t0 = time.time()
          messages = [{"role": "system", "content": c.system},
                      {"role": "user", "content": c.user}]

          kwargs = {"model": model, "messages": messages, "temperature": 0.2}
          if c.schema:
              kwargs["response_format"] = {"type": "json_object"}

          # 火山 Context Cache（仅 doubao）
          if model == self.PRIMARY and c.cache_key:
              cache_id = self._volc_cache_ids.get(c.cache_key)
              if cache_id:
                  kwargs["extra_body"] = {"context_id": cache_id}

          resp = await client.chat.completions.create(**kwargs)
          latency = int((time.time() - t0) * 1000)

          content = resp.choices[0].message.content
          try:
              parsed = json.loads(content) if c.schema else {"text": content}
          except json.JSONDecodeError:
              parsed = {"text": content, "_parse_error": True}

          u = resp.usage
          cached = getattr(u, "prompt_cache_hit_tokens", 0) or 0
          pricing = self.PRICING.get(model, {"input": 5.0, "output": 15.0, "cached": 1.0})
          cost = (
              (u.prompt_tokens - cached) * pricing["input"] / 1_000_000
              + cached * pricing["cached"] / 1_000_000
              + u.completion_tokens * pricing["output"] / 1_000_000
          )

          usage = LLMUsage(
              model=model,
              input_tokens=u.prompt_tokens,
              output_tokens=u.completion_tokens,
              cached_tokens=cached,
              cost_rmb=round(cost, 6),
              latency_ms=latency,
          )
          return parsed, usage

      async def _call_vision(self, c: LLMCall) -> tuple[dict, LLMUsage]:
          # Qwen3-VL 多模态消息格式
          content_parts = [{"type": "text", "text": c.user}]
          for url in c.images[:5]:  # 最多 5 张主图
              content_parts.append({"type": "image_url", "image_url": {"url": url}})
          messages = [{"role": "system", "content": c.system},
                      {"role": "user", "content": content_parts}]
          t0 = time.time()
          resp = await self.dashscope.chat.completions.create(
              model=self.VISION, messages=messages, temperature=0.2,
          )
          latency = int((time.time() - t0) * 1000)
          text = resp.choices[0].message.content
          try:
              parsed = json.loads(text)
          except json.JSONDecodeError:
              parsed = {"text": text}
          u = resp.usage
          pricing = self.PRICING[self.VISION]
          cost = (u.prompt_tokens * pricing["input"]
                  + u.completion_tokens * pricing["output"]) / 1_000_000
          return parsed, LLMUsage(
              model=self.VISION, input_tokens=u.prompt_tokens,
              output_tokens=u.completion_tokens, cost_rmb=round(cost, 6),
              latency_ms=latency,
          )


  # 单例
  _router: LLMRouter | None = None
  def get_router() -> LLMRouter:
      global _router
      if _router is None:
          _router = LLMRouter()
      return _router

  4.3 8 维评分模型最终版

  ▎ 基于第三步设计 + 你的回答（pre_return_rate 0.35 全平台、年龄段粗分、过季由我判断），最终版：

  各维度计算细则

  ┌────────────────────┬──────────┬───────────────────────────────────────────────┬─────────────────────────────────┐
  │        维度        │ 默认权重 │                   计算公式                    │            数据来源             │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 趋势动能           │          │ score = clamp(50 + 50 × tanh(2 × growth_30d), │ selection_trends 表 30 天数据 + │
  │ trend_momentum     │ 18%      │  0, 100)growth_30d = 0.5×sales_growth +       │  蝉妈妈榜单                     │
  │                    │          │ 0.3×creator_growth + 0.2×video_growth         │                                 │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │                    │          │ score = 0.5×min(100, keyword_ratio×200) +     │                                 │
  │ 蓝海值 blue_ocean  │ 15%      │ 0.5×max(0, 100 -                              │ 1688 同款数 + 抖音视频数 +      │
  │                    │          │ associated_creators×5)keyword_ratio =         │ 关键词搜索热度                  │
  │                    │          │ keyword_search_index / online_products        │                                 │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 季节适配度         │ 13%      │ 见下方季节函数                                │ 当前周 +                        │
  │ season_fit         │          │                                               │ childwear_taxonomy.peak_*_week  │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 利润空间           │ 17%      │ 见 4.3.2 利润全链路公式                       │ pricing_rules + 候选商品价格    │
  │ profit_potential   │          │                                               │                                 │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 童装合规           │          │ A 类标 + 婴幼儿(0-3) → 100A/B 类标 + 4-8 →    │                                 │
  │ compliance_safety  │ 10%      │ 90有标无指定等级 → 60无标 → 30无标 + 婴幼儿 → │ 商品详情页正则                  │
  │                    │          │  0（否决）                                    │                                 │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 受众匹配度         │ 9%       │ 0.4×age_overlap + 0.3×gender_overlap +        │ 选品任务输入 + 候选受众标签     │
  │ audience_match     │          │ 0.2×region_overlap + 0.1×price_overlap        │                                 │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 退货风险           │ 10%      │ score = max(0, 100 - effective_return_rate ×  │ pricing_rules + 类目基线 +      │
  │ return_risk        │          │ 200)见 4.3.3 退货率综合公式                   │ 差评关键词                      │
  ├────────────────────┼──────────┼───────────────────────────────────────────────┼─────────────────────────────────┤
  │ 货源稳定性         │          │ (min(shop_age,5)×6) + min(fans/10000,5)×5 +   │                                 │
  │ supply_stability   │ 8%       │ (factory_flag×20) + (in_industry_belt×15) +   │ 1688/3e3e 商家信息              │
  │                    │          │ (verified_supplier×10) + base 20capped at 100 │                                 │
  └────────────────────┴──────────┴───────────────────────────────────────────────┴─────────────────────────────────┘

  4.3.2 利润全链路公式

  def calc_profit(candidate, pricing_rule):
      """
      返回 (net_profit, profit_margin, breakdown_dict)
      - candidate.cost_price: 货源价 (1688/3e3e)
      - candidate.sale_price: 终端价 (淘宝/抖音；无则用 estimated_price)
      - pricing_rule: 用户在 pricing_rules 表的设置（含 platform_code，按平台覆盖默认）
      """
      sale = float(candidate.sale_price or candidate.estimated_price or 0)
      cost = float(candidate.cost_price or 0)

      if sale <= 0 or cost <= 0:
          return 0.0, 0.0, {"error": "missing price"}

      fee_rate = pricing_rule.fee_rate              # 平台佣金率
      payment_fee_rate = pricing_rule.payment_fee   # 支付通道费率
      shipping_cost = pricing_rule.shipping_cost    # 包邮单次成本
      pre_return_rate = pricing_rule.pre_return_rate    # 发货前退货率（只压资金）
      post_return_rate = pricing_rule.post_return_rate  # 发货后退货率（实际亏运费 + 折损）

      # 平台扣点
      platform_fee = sale * fee_rate
      payment_fee = sale * payment_fee_rate

      # 发货后退货损耗：货退回了，但来回运费(2x) + 包装折损(估货源价 5%)
      return_shipping_loss = shipping_cost * 2 * post_return_rate
      return_pack_loss = cost * 0.05 * post_return_rate

      # 实际成功率（不退货部分）
      success_rate = 1 - post_return_rate

      # 单件期望净利润
      revenue_per_unit = sale * success_rate
      cost_per_unit = cost                               # 退货货还在，成本不变
      fees_per_unit = platform_fee + payment_fee         # 退货也扣（按平台规则）
      shipping_per_unit = shipping_cost + return_shipping_loss + return_pack_loss

      net_profit = revenue_per_unit - cost_per_unit - fees_per_unit - shipping_per_unit
      profit_margin = net_profit / sale if sale else 0

      breakdown = {
          "sale_price": round(sale, 2),
          "cost_price": round(cost, 2),
          "platform_fee": round(platform_fee, 2),
          "payment_fee": round(payment_fee, 2),
          "shipping_cost": round(shipping_cost, 2),
          "return_shipping_loss": round(return_shipping_loss, 2),
          "return_pack_loss": round(return_pack_loss, 2),
          "success_rate": round(success_rate, 3),
          "net_profit": round(net_profit, 2),
          "profit_margin": round(profit_margin, 4),
      }

      # 评分：≥30% 满分，0% 拿 30 分，亏损按比例扣到 0
      if profit_margin >= 0.30:
          score = 100
      elif profit_margin >= 0:
          score = 30 + (profit_margin / 0.30) * 70
      else:
          score = max(0, 30 + profit_margin * 100)  # -30% → 0

      return net_profit, profit_margin, breakdown, score

  4.3.3 退货率综合公式

  # childwear_taxonomy 种子表里加一列 base_return_rate
  # 默认基线：婴幼儿套装 0.18 / 大童套装 0.12 / 鞋袜 0.22 / 外套 0.10 / 裙装 0.20

  def calc_effective_return_rate(candidate, pricing_rule, taxonomy_row):
      """
      退货率分层：
      1. 用户全局设置：pricing_rule.post_return_rate (默认 0.15)
      2. 类目基线倍数：婴幼儿 ×1.2 / 大童 ×0.9 / 鞋袜 ×1.4
      3. 差评关键词加权：每命中 +0.02
      4. 上限 0.5
      """
      base = pricing_rule.post_return_rate or 0.15

      age_multiplier = {
          "0-3": 1.2,
          "4-8": 1.0,
          "9-14": 0.9,
      }.get(candidate.age_range, 1.0)

      category_baseline = taxonomy_row.base_return_rate or 0.15

      # 差评关键词命中
      NEGATIVE_KW = ["尺码", "偏小", "偏大", "色差", "掉色", "起球", "异味", "薄", "粗糙"]
      hits = 0
      for kw in NEGATIVE_KW:
          if kw in (candidate.raw_payload or ""):
              hits += 1
      keyword_penalty = hits * 0.02

      # 加权平均（用户全局占 50%，类目基线占 30%，年龄修正占 20%）
      blended = base * 0.5 + category_baseline * 0.3 + (base * age_multiplier) * 0.2

      effective = min(0.5, blended + keyword_penalty)
      return effective

  4.3.4 季节适配度函数

  import datetime

  def calc_season_fit(candidate, taxonomy_row, today: datetime.date):
      """
      返回 0-100 分。

      时序窗口（按 ISO 周，1-52）：
      - 春装：peak W6-W18, 末期 W19-W22, 过季 ≥W23（直到 W5 复活）
      - 夏装：peak W18-W36, 末期 W37-W40, 过季 ≥W41
      - 秋装：peak W36-W44, 末期 W45-W48, 过季 ≥W49
      - 冬装：peak W44-W8 (跨年), 末期 W9-W12, 过季 W13-W43
      - 四季：恒定 60 分
      """
      if not candidate.season or candidate.season == "四季":
          return 60

      current_week = today.isocalendar().week
      peak_start = taxonomy_row.peak_start_week
      peak_end = taxonomy_row.peak_end_week

      def in_range(w, s, e):
          if s <= e:
              return s <= w <= e
          else:  # 跨年（冬装）
              return w >= s or w <= e

      # 1. 当前在峰季
      if in_range(current_week, peak_start, peak_end):
          # 黄金期前半段满分；后半段衰减到 70
          if peak_start <= peak_end:
              progress = (current_week - peak_start) / max(1, peak_end - peak_start)
          else:
              progress = ((current_week - peak_start) % 52) / max(1, ((peak_end - peak_start) % 52))
          return int(100 - progress * 30)

      # 2. 末期窗口（峰季后 4 周）
      end_window_end = (peak_end + 4) % 52 or 52
      if in_range(current_week, peak_end + 1, end_window_end):
          return 50

      # 3. 计算到下一个峰季还有多少周
      weeks_to_peak = (peak_start - current_week) % 52
      if weeks_to_peak <= 8:
          # 早入场窗口：8 周外 30 分；越接近峰季越高
          return int(30 + (8 - weeks_to_peak) * 5)  # 30~70

      # 4. 真过季
      return 0

  4.4 5 种选品策略权重预设

  ┌───────────────────┬──────────────┬───────────────────┬─────────────────┬───────────────┬────────────────────┐
  │       维度        │ 趋势 (trend) │ 蓝海 (blue_ocean) │ 高利润 (profit) │ 季节 (season) │ 新品 (new_arrival) │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ trend_momentum    │ 30%          │ 8%                │ 5%              │ 8%            │ 12%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ blue_ocean        │ 5%           │ 30%               │ 8%              │ 8%            │ 18%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ season_fit        │ 12%          │ 10%               │ 8%              │ 30%           │ 10%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ profit_potential  │ 13%          │ 18%               │ 38%             │ 14%           │ 12%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ compliance_safety │ 10%          │ 10%               │ 10%             │ 10%           │ 13%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ audience_match    │ 10%          │ 8%                │ 10%             │ 12%           │ 10%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ return_risk       │ 12%          │ 8%                │ 13%             │ 10%           │ 10%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ supply_stability  │ 8%           │ 8%                │ 8%              │ 8%            │ 15%                │
  ├───────────────────┼──────────────┼───────────────────┼─────────────────┼───────────────┼────────────────────┤
  │ 合计              │ 100%         │ 100%              │ 100%            │ 100%          │ 100%               │
  └───────────────────┴──────────────┴───────────────────┴─────────────────┴───────────────┴────────────────────┘

  特殊筛选（每种策略额外的硬过滤）：

  ┌────────┬───────────────────────────────────────────────────────────────┐
  │  策略  │                            硬过滤                             │
  ├────────┼───────────────────────────────────────────────────────────────┤
  │ 趋势   │ trend_momentum >= 60，否则不进 top 50                         │
  ├────────┼───────────────────────────────────────────────────────────────┤
  │ 蓝海   │ blue_ocean >= 70 且 associated_creators < 30，否则不进 top 50 │
  ├────────┼───────────────────────────────────────────────────────────────┤
  │ 高利润 │ profit_margin >= 0.20，否则强制不进 top 50                    │
  ├────────┼───────────────────────────────────────────────────────────────┤
  │ 季节   │ season_fit >= 50，否则不进 top 50                             │
  ├────────┼───────────────────────────────────────────────────────────────┤
  │ 新品   │ 商品 crawled_at 距今 ≤ 14 天 + supply_stability >= 60         │
  └────────┴───────────────────────────────────────────────────────────────┘

  4.5 5 种策略 Prompt 模板（完整）

  ▎ 这是 LLM 拿到 top 50 规则评分后的"综合分析 + 交叉验证"提示词。每个候选独立调一次，输出结构化 JSON。

  4.5.1 公共 System Prompt（所有策略共享，进 prompt cache）

  你是「巨浪 Jvlang」童装选品 AI 分析师，专精国内童装垂直市场。你的任务是对单个候选商品做深度分析，输出严格 JSON
  格式的评估报告。

  # 你的判断准则

  1. 童装垂直专家视角：你了解 0-3 岁婴幼儿、4-8 岁小童、9-14
  岁大童三个细分市场的差异化需求。婴幼儿市场最重视安全（GB31701 A
  类强制）和面料；小童市场重视款式和性价比；大童市场重视风格和品牌感。

  2. 国内市场常识：童装产业带集中在湖州织里（中低价批发主力）、广州（中高端时尚）、中山（外贸欧美风）。同价位下，产业带
  源头工厂的稳定性 > 非产业带商家。

  3. 季节判断刚性：当前日期会被注入到上下文中。夏装在 5-9 月初是黄金期；冬装在 11 月-次年 2
  月是黄金期。过季商品即使再便宜也不推荐。

  4. 利润全链路认知：你看到的 profit_breakdown 已经计算了平台佣金、支付通道、运费、退货损耗。如果 profit_margin <
  15%，应在分析中明确指出风险。

  5. 蓝海 vs 红海：关联达人数 < 10 且关键词倍数 > 0.5 → 蓝海；关联达人数 > 50 → 已是红海。

  6. 否决规则（任一触发，total_score 强制 ≤ 30）：
     - 婴幼儿（0-3 岁）商品无 GB31701 A 类标
     - profit_margin < 0
     - 已过季

  # 输出格式

  严格输出以下 JSON（不要 markdown 包裹，不要解释，只要 JSON）：

  {
    "ai_total_score_adjustment": <-15 到 +15 的整数>,  // 对规则评分的微调
    "ai_reasoning": "<150-300 字的综合推荐理由，提到 2-3 个最强优势 + 1-2 个风险点>",
    "ai_dimension_notes": {
      "trend_momentum": "<对趋势数据的解读，30 字内>",
      "blue_ocean": "<对竞争格局的解读，30 字内>",
      "season_fit": "<对季节窗口的解读，30 字内>",
      "profit_potential": "<对利润链路的解读，30 字内>",
      "compliance_safety": "<对童装合规的解读，30 字内>",
      "audience_match": "<对受众匹配的解读，30 字内>",
      "return_risk": "<对退货风险的解读，30 字内>",
      "supply_stability": "<对货源稳定的解读，30 字内>"
    },
    "key_warnings": ["<风险点 1>", "<风险点 2>"],   // 0-3 个
    "key_strengths": ["<优势点 1>", "<优势点 2>"],  // 1-3 个
    "verdict": "<'强推' / '推荐' / '可选' / '不推荐'>"
  }

  4.5.2 策略 1：趋势选品（trend）User Prompt 模板

  # 选品策略：趋势动能优先

  用户希望抓住正在快速上升的童装爆品，能容忍一定竞争激烈度，但需要确认这不是已经过气的红海。

  # 当前日期
  {today_date}（ISO 周 W{current_week}）

  # 用户输入
  - 平台：{platforms}
  - 性别：{gender}
  - 年龄段：{age_range}
  - 选品策略：趋势动能优先

  # 候选商品数据
  {
    "title": "{title}",
    "source": "{source}",
    "category": "{category}",
    "age_range": "{age_range_detected}",
    "gender": "{gender_detected}",
    "season": "{season}",
    "material": "{material}",
    "safety_class": "{safety_class}",
    "shop_name": "{shop_name}",
    "shop_age_years": {shop_age_years},
    "shop_fans": {shop_fans},
    "industry_belt": "{industry_belt}",
    "cost_price": {cost_price},
    "sale_price": {sale_price}
  }

  # 规则引擎已计算的 8 维分数
  {
    "trend_momentum": {trend_score},
    "blue_ocean": {blue_ocean_score},
    "season_fit": {season_fit_score},
    "profit_potential": {profit_score},
    "compliance_safety": {compliance_score},
    "audience_match": {audience_score},
    "return_risk": {return_risk_score},
    "supply_stability": {supply_score},
    "rule_total_score": {rule_total}
  }

  # 趋势数据（关键，重点判断）
  - 30 天销量环比增长率：{sales_growth_30d_pct}%
  - 30 天关联达人增长率：{creator_growth_30d_pct}%
  - 30 天关联视频增长率：{video_growth_30d_pct}%
  - 当前关联达人数：{associated_creators}
  - 同款在线商品数：{online_products}

  # 利润链路（已扣除佣金/支付费/运费/退货损耗）
  {profit_breakdown_json}

  # 同类目交叉验证数据
  - 同类目近 30 天均价：¥{category_avg_price}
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

  4. 输出 JSON（按 system 中规定的格式）。

  4.5.3 策略 2：蓝海选品（blue_ocean）User Prompt 模板

  # 选品策略：蓝海发现

  用户希望找到尚未被大量竞争者占领、但有需求基础的童装。这意味着关联达人数和同款数低，但搜索热度不能为 0。

  # 当前日期
  {today_date}（ISO 周 W{current_week}）

  # 用户输入
  - 平台：{platforms}
  - 性别：{gender}
  - 年龄段：{age_range}
  - 选品策略：蓝海

  # 候选商品数据
  {
    "title": "{title}",
    "source": "{source}",
    "category": "{category}",
    "age_range": "{age_range_detected}",
    "gender": "{gender_detected}",
    "season": "{season}",
    "material": "{material}",
    "safety_class": "{safety_class}",
    "shop_name": "{shop_name}",
    "shop_age_years": {shop_age_years},
    "shop_fans": {shop_fans},
    "industry_belt": "{industry_belt}",
    "cost_price": {cost_price},
    "sale_price": {sale_price}
  }

  # 规则引擎已计算的 8 维分数
  {
    "trend_momentum": {trend_score},
    "blue_ocean": {blue_ocean_score},
    "season_fit": {season_fit_score},
    "profit_potential": {profit_score},
    "compliance_safety": {compliance_score},
    "audience_match": {audience_score},
    "return_risk": {return_risk_score},
    "supply_stability": {supply_score},
    "rule_total_score": {rule_total}
  }

  # 蓝海关键数据（重点判断）
  - 关键词倍数（搜索热度 / 在线品数）：{keyword_ratio}
  - 同款在线商品数：{online_products}
  - 关联达人数：{associated_creators}
  - 关联视频数：{associated_videos}
  - 该商品所在子类目（如「男童 4-8 岁 夏季 套装」）TOP 10 商家平均月销：{subcategory_top10_sales}

  # 利润链路
  {profit_breakdown_json}

  # 同类目交叉验证
  - 同类目近 30 天均价：¥{category_avg_price}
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

  4. 输出 JSON。

  4.5.4 策略 3：高利润选品（profit）User Prompt 模板

  # 选品策略：高利润优先

  用户希望选择利润空间大的童装款，可以容忍一定的销量平淡。

  # 当前日期
  {today_date}（ISO 周 W{current_week}）

  # 用户输入
  - 平台：{platforms}
  - 性别：{gender}
  - 年龄段：{age_range}
  - 选品策略：高利润

  # 候选商品数据
  （同上，省略字段说明）{candidate_data_json}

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
     - 婴幼儿成本 ¥10-15 → 终端 ¥50-80 是常态利润区间
     - 大童外套（冬季羽绒）天然高客单，利润空间大

  4. 输出 JSON，重点把 profit_breakdown 解读说人话。

  4.5.5 策略 4：季节选品（season）User Prompt 模板

  # 选品策略：季节卡位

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
     - 现在入场到首单铺货上线的时间约 7-14 天，扣除后剩余黄金期是否 ≥ 4 周？
     - 用户在 {current_season_label} 季节入场该商品，是「正逢其时」还是「将至末期」？

  2. 童装季节节奏特殊性：
     - 童装比成人服装提前 2-3 周入场（家长会提前买）
     - 春装 / 秋装窗口短（仅 8-10 周），夏装 / 冬装窗口长（12-16 周）
     - 婴幼儿季节款比大童更刚需（0-3 岁孩子长得快，每季都得换）

  3. 跨季款警惕：
     - 标记为「四季」的童装实际多为基础款（卫衣/T恤），适合长期款而非季节卡位
     - 春秋款警惕"南北方差异"——北方 W36 已经凉了，南方还在穿夏装

  4. 输出 JSON，重点说清「现在该不该上 / 上了能赚多少」。

  4.5.6 策略 5：新品选品（new_arrival）User Prompt 模板

  # 选品策略：新品发现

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

  4. 输出 JSON。

  4.6 评分流水线

  flowchart TD
      A[Normalizer 输出<br/>~200 候选] --> B[规则评分器 scorer.py<br/>计算 8 维分数 + 加权总分]
      B --> C{硬过滤<br/>策略特定}
      C -->|通过| D[排序取 top 50]
      C -->|否决项触发| X1[total_score ≤ 30, 标记 rejected]
      D --> E[LLM 综合分析<br/>llm_pipeline.py<br/>5 路并发 / Doubao]
      E --> F{LLM 评分调整<br/>±15 分内}
      F --> G[二次排序<br/>取 top 30]
      G --> H{边界商品<br/>65 ≤ score ≤ 75}
      H -->|是| I[备选模型 DeepSeek 二次验证<br/>取两次平均]
      H -->|否| J[直接保留]
      I --> K[最终 top 20]
      J --> K
      K --> L{质量闸门<br/>top 20 中 score < 60 的<br/>不进结果}
      L -->|< 20 个达标| M[只返回达标的<br/>"宁缺毋滥"]
      L -->|>= 20 个达标| N[返回 top 20]
      M --> O[selection_scores 表写入]
      N --> O

  关键代码骨架（services/selection/scorer.py）：

  async def score_pipeline(task_id: int) -> int:
      """返回最终入库的 candidate 数量"""
      candidates = await load_candidates(task_id)
      task = await load_task(task_id)
      pricing_rule = await load_pricing_rule(task.user_id, platform_code=None)
      taxonomy = await load_taxonomy_index()

      # 1. 规则评分
      scored = []
      for c in candidates:
          dims = calc_all_dimensions(c, pricing_rule, taxonomy, task.strategy)
          rule_total = weighted_sum(dims, STRATEGY_WEIGHTS[task.strategy])
          if hard_filter_passed(c, dims, task.strategy):
              scored.append((c, dims, rule_total))

      # 2. 取 top 50
      scored.sort(key=lambda x: x[2], reverse=True)
      top50 = scored[:50]

      # 3. LLM 并发分析
      semaphore = asyncio.Semaphore(5)
      async def llm_one(c, dims, rule_total):
          async with semaphore:
              return await llm_analyze(c, dims, rule_total, task)

      llm_results = await asyncio.gather(*[llm_one(*x) for x in top50])

      # 4. 应用 LLM 调整
      final = []
      for (c, dims, rule_total), llm_r in zip(top50, llm_results):
          adjusted = max(0, min(100, rule_total + llm_r.get("ai_total_score_adjustment", 0)))
          final.append({
              "candidate": c, "dimensions": dims,
              "rule_total": rule_total, "ai_adjustment": llm_r.get("ai_total_score_adjustment", 0),
              "total_score": adjusted, "ai_payload": llm_r,
          })
      final.sort(key=lambda x: x["total_score"], reverse=True)

      # 5. 边界商品二次验证（DeepSeek）
      boundary = [f for f in final[:30] if 65 <= f["total_score"] <= 75]
      if boundary:
          verifier_results = await asyncio.gather(*[llm_verify(f, task) for f in boundary])
          for f, vr in zip(boundary, verifier_results):
              f["total_score"] = round((f["total_score"] + vr.get("verifier_score", f["total_score"])) / 2, 2)
          final.sort(key=lambda x: x["total_score"], reverse=True)

      # 6. 质量闸门：< 60 分不进 top 20
      qualified = [f for f in final if f["total_score"] >= 60][:20]

      # 7. 写入 selection_scores
      await save_scores(task_id, qualified, task.strategy)
      return len(qualified)

  4.7 商品卡深度分析输出结构

  ▎ 用户点开候选卡片时，前端展示的全部内容。来自 selection_scores.dimension_details JSON。

  {
    "candidate_id": 88241,
    "task_id": 123,
    "rank": 3,
    "total_score": 82.4,
    "verdict": "强推",
    "snapshot": {
      "title": "夏季纯棉短袖套装 男童女童 2-8岁 实力工厂",
      "source": "1688",
      "source_item_id": "688234521234",
      "source_url": "https://detail.1688.com/offer/688234521234.html",
      "main_image_oss_url": "https://jvlangai-images.oss-cn-hangzhou.aliyuncs.com/...",
      "sku_image_urls": ["https://...", "https://..."],
      "cost_price": 18.50,
      "sale_price": 59.00,
      "estimated_price": 65.00,
      "shop_name": "织里小左小右制衣厂",
      "shop_age_years": 7,
      "shop_fans": 156000,
      "industry_belt": "湖州织里",
      "season": "夏",
      "age_range": "4-8",
      "gender": "unisex",
      "material": "100% 棉",
      "safety_class": "B",
      "safety_label": true
    },
    "dimensions": {
      "trend_momentum": {
        "score": 71, "weight": 0.08,
        "raw": { "sales_growth_30d": 0.18, "creator_growth_30d": 0.22, "video_growth_30d": 0.31 },
        "trend_chart_data": [
          { "date": "2026-04-09", "sales": 23 }, { "date": "2026-04-16", "sales": 28 },
          { "date": "2026-04-23", "sales": 35 }, { "date": "2026-04-30", "sales": 41 },
          { "date": "2026-05-07", "sales": 52 }
        ],
        "explanation": "近 30 天销量环比 +18%，关联达人 +22%，处于上升期",
        "ai_note": "趋势真实，达人和销量同步上涨"
      },
      "blue_ocean": {
        "score": 92, "weight": 0.30,
        "raw": { "keyword_ratio": 0.62, "associated_creators": 7, "online_products": 1240 },
        "explanation": "关键词倍数 0.62，关联达人 7 个，蓝海区间",
        "ai_note": "蓝海明显，竞争未饱和"
      },
      "season_fit": {
        "score": 88, "weight": 0.10,
        "raw": { "season": "夏", "weeks_to_off_season": 11, "is_in_peak": true },
        "explanation": "距离夏季结束 11 周，当季黄金期",
        "ai_note": "刚好赶上夏装爬坡末段"
      },
      "profit_potential": {
        "score": 78, "weight": 0.18,
        "breakdown": {
          "sale_price": 59.00, "cost_price": 18.50,
          "platform_fee": 2.95, "payment_fee": 0.35,
          "shipping_cost": 3.50,
          "return_shipping_loss": 1.05, "return_pack_loss": 0.14,
          "success_rate": 0.85, "net_profit": 14.20, "profit_margin": 0.241
        },
        "explanation": "估算终端价 ¥59，货源价 ¥18.5，扣除退货 15% / 佣金 5% / 运费 ¥3.5，净利润 ¥14.2（24.1%）",
        "ai_note": "利润健康，能抗住竞争降价 10%"
      },
      "compliance_safety": {
        "score": 70, "weight": 0.10,
        "raw": { "gb31701_class": "B", "has_label": true, "ph_value_labeled": true, "color_fastness_labeled": true },
        "explanation": "标注 GB31701 B 类，合规",
        "ai_note": "4-8 岁 B 类合规，无问题"
      },
      "audience_match": {
        "score": 84, "weight": 0.08,
        "raw": { "age_overlap": 0.9, "gender_overlap": 0.7, "region_overlap": 0.85, "price_overlap": 0.8 },
        "explanation": "目标受众 2-8 岁男女童，匹配度 84%，主力消费区域 江浙沪",
        "ai_note": "匹配度高"
      },
      "return_risk": {
        "score": 72, "weight": 0.08,
        "raw": { "effective_return_rate": 0.14, "category_baseline": 0.13, "negative_keywords_hit": 1 },
        "explanation": "综合退货率 14%，差评命中「尺码偏小」1 项，风险 中",
        "ai_note": "建议详情页加详细尺码表"
      },
      "supply_stability": {
        "score": 95, "weight": 0.08,
        "raw": { "shop_age_years": 7, "fans": 156000, "is_factory": true, "industry_belt": "湖州织里" },
        "explanation": "湖州织里产地 7 年商家，15.6w 粉，实力工厂，稳定性 高",
        "ai_note": "源头工厂，断货风险低"
      }
    },
    "ai_reasoning": "推荐理由：纯棉夏季套装在 2-8 岁男女童赛道处于早期蓝海，关联达人仅 7 个但销量环比上涨
  18%，源头工厂稳定性高（织里 7 年商家、15.6w 粉、实力工厂标）。利润全链路扣除佣金运费退货后净利率
  24.1%，能抗住竞争加剧后的降价。注意点：差评提到尺码偏小，建议在详情页加详细尺码表降低退货。",
    "key_strengths": [
      "蓝海赛道：关联达人仅 7 个，竞争未饱和",
      "源头工厂稳定：织里 7 年实力工厂，15.6w 粉",
      "净利率 24.1%：足够抗竞争降价"
    ],
    "key_warnings": [
      "差评提到「尺码偏小」，需详情页强化尺码表"
    ],
    "verdict": "强推",
    "scorer_model": "doubao-1-5-pro-32k-250115",
    "verifier_model": null,
    "scorer_version": "v1.0",
    "scored_at": "2026-05-09T02:14:33+08:00"
  }

  前端展示分块（4.7 输出对应到 7.x 章节的 UI 设计）：

  ┌─────────────────────────────────┬───────────────────────────────────────────────────────────────────────────────┐
  │           商品卡区域            │                                   数据来源                                    │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 卡头：主图 + 标题 + 总分 +      │ snapshot + total_score + verdict                                              │
  │ verdict                         │                                                                               │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 价格条：货源价 → 终端价 →       │ snapshot.cost_price / sale_price /                                            │
  │ 净利润                          │ dimensions.profit_potential.breakdown.net_profit                              │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 8 维雷达图                      │ dimensions.*.score                                                            │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 趋势小图（mini chart）          │ dimensions.trend_momentum.trend_chart_data                                    │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 利润链路条形图                  │ dimensions.profit_potential.breakdown                                         │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ AI 推荐理由文本                 │ ai_reasoning                                                                  │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 优势 / 风险标签                 │ key_strengths / key_warnings                                                  │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 货源稳定性标签                  │ dimensions.supply_stability.raw                                               │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 合规标签                        │ dimensions.compliance_safety.raw                                              │
  └─────────────────────────────────┴───────────────────────────────────────────────────────────────────────────────┘

  ---
  第 1 部分到此结束。

  剩余章节（5 数据存储 + 6 后端 API + 7 前端 + 8 文件清单 + 9 排期 + 10 风险 + 11 成本 + 12 后续）我等你说"继续"再输出。

✽ Fermenting… (running stop hooks… 0/7 · 6m 56s · ↓ 12.7k tokens)
  ⎿  Tip: Run tasks in the cloud while you keep coding locally · clau.de/web

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
> 
────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
  ⏵⏵ bypass permissions on (shift+tab to cycle) · esc to interrupt
  │ 净利润                          │ dimensions.profit_potential.breakdown.net_profit                              │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 8 维雷达图                      │ dimensions.*.score                                                            │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 趋势小图（mini chart）          │ dimensions.trend_momentum.trend_chart_data                                    │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 利润链路条形图                  │ dimensions.profit_potential.breakdown                                         │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ AI 推荐理由文本                 │ ai_reasoning                                                                  │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 优势 / 风险标签                 │ key_strengths / key_warnings                                                  │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 货源稳定性标签                  │ dimensions.supply_stability.raw                                               │
  ├─────────────────────────────────┼───────────────────────────────────────────────────────────────────────────────┤
  │ 合规标签                        │ dimensions.compliance_safety.raw                                              │
  └─────────────────────────────────┴───────────────────────────────────────────────────────────────────────────────┘

  ---
  第 1 部分到此结束。

  剩余章节（5 数据存储 + 6 后端 API + 7 前端 + 8 文件清单 + 9 排期 + 10 风险 + 11 成本 + 12 后续）我等你说"继续"再输出。

✻ Sautéed for 6m 57s

> 继续

● 童装 AI 选品模块 · 开发执行文档（续 1）

  ---
  5. 数据存储层

  5.1 最终版 DDL（SQLite 方言，含字段注释）

  ▎ 全部新建表都用 SQLAlchemy Base.metadata.create_all 建，但下面给等价 SQL 便于审阅。新建文件：backend/jvlang/models.py
  ▎  末尾追加 6 个 ORM 类。

  -- ════════════════════════════════════════════════════════════════════
  -- 1. selection_tasks  ── 选品任务（用户每次提交一条）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE selection_tasks (
      id              INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id         INTEGER NOT NULL REFERENCES jvlang_users(id),
      -- 用户输入的 4 个核心字段
      platforms       TEXT    NOT NULL,
          -- JSON 字符串数组：["3e3e","1688","tmall","taobao","pdd","douyin","xhs","chanmama"]
          -- 全平台 = 上述 8 个全选
      gender          VARCHAR(20)  NOT NULL,        -- male / female / unisex（unisex = 男女都行）
      age_segment     VARCHAR(20)  NOT NULL,        -- xiao(0-7) / da(8-14) （UI 二分；内部仍可细分到 0-3/4-8/9-14）
      strategy        VARCHAR(20)  NOT NULL,        -- trend / blue_ocean / profit / season / new_arrival
      -- 任务执行状态
      status          VARCHAR(20)  NOT NULL DEFAULT 'pending',
          -- pending → crawling → scoring → llm_analyzing → done / failed / partial
      error_msg       TEXT         DEFAULT '',
      progress_pct    INTEGER      DEFAULT 0,       -- 0-100
      -- 数据源完整度
      sources_attempted   TEXT     DEFAULT '[]',    -- JSON 数组：["3e3e","1688",...]
      sources_succeeded   TEXT     DEFAULT '[]',
      sources_failed      TEXT     DEFAULT '[]',
      candidates_raw_count    INTEGER DEFAULT 0,    -- 原始抓取数
      candidates_after_dedup  INTEGER DEFAULT 0,    -- 去重后
      candidates_after_filter INTEGER DEFAULT 0,    -- 硬过滤后
      candidates_top_n        INTEGER DEFAULT 0,    -- 最终入 selection_scores 的数量
      -- LLM 调用统计
      llm_calls_count     INTEGER  DEFAULT 0,
      llm_total_cost_rmb  REAL     DEFAULT 0.0,
      -- 时间戳
      started_at      TIMESTAMP,
      finished_at     TIMESTAMP,
      created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
  );
  CREATE INDEX idx_sel_tasks_user_status  ON selection_tasks(user_id, status);
  CREATE INDEX idx_sel_tasks_created_desc ON selection_tasks(created_at DESC);


  -- ════════════════════════════════════════════════════════════════════
  -- 2. selection_candidates  ── 候选商品池（每个任务独立产出，不进 products）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE selection_candidates (
      id                      INTEGER PRIMARY KEY AUTOINCREMENT,
      task_id                 INTEGER NOT NULL REFERENCES selection_tasks(id) ON DELETE CASCADE,
      -- 平台溯源
      source                  VARCHAR(20)  NOT NULL,      -- 3e3e / 1688 / tmall / taobao / pdd / douyin / xhs /
  chanmama
      source_item_id          VARCHAR(100) NOT NULL,
      source_url              VARCHAR(2000) DEFAULT '',
      source_shop_id          VARCHAR(100) DEFAULT '',
      -- 商品基础
      title                   VARCHAR(500) NOT NULL,
      main_image_url          VARCHAR(2000) DEFAULT '',
      main_image_oss          VARCHAR(2000) DEFAULT '',   -- OSS 镜像（统一 CDN，过期无效后用源 URL）
      sku_image_urls          TEXT         DEFAULT '[]',  -- JSON 数组
      detail_image_urls       TEXT         DEFAULT '[]',  -- JSON 数组（详情页大图）
      -- 价格
      cost_price              REAL,                       -- 货源价（1688/3e3e）
      sale_price              REAL,                       -- 终端在售价（淘宝/抖音）
      estimated_price         REAL,                       -- AI/规则估算的合理终端价
      price_currency          VARCHAR(10)  DEFAULT 'CNY',
      -- 童装属性
      season                  VARCHAR(20)  DEFAULT '',    -- 春/夏/秋/冬/四季
      age_range               VARCHAR(20)  DEFAULT '',    -- 0-3 / 4-8 / 9-14 / mixed
      gender                  VARCHAR(20)  DEFAULT '',    -- male/female/unisex
      style                   VARCHAR(100) DEFAULT '',    -- 套装/连衣裙/外套/...
      material                VARCHAR(200) DEFAULT '',    -- 100% 棉 / 涤棉 / 羊绒 ...
      safety_class            VARCHAR(10)  DEFAULT '',    -- A / B / C / ''（空 = 未标注）
      safety_label            BOOLEAN      DEFAULT 0,     -- 详情页是否明确标注 GB31701
      -- 商家信息
      shop_name               VARCHAR(200) DEFAULT '',
      shop_age_years          INTEGER      DEFAULT 0,
      shop_fans               INTEGER      DEFAULT 0,
      is_factory              BOOLEAN      DEFAULT 0,     -- 1688/3e3e 实力工厂标
      industry_belt           VARCHAR(100) DEFAULT '',    -- 湖州织里 / 中山 / 广州 / ''
      region                  VARCHAR(100) DEFAULT '',    -- 商家所在省市
      -- 销量类指标（如能抓到）
      sales_30d               INTEGER,                    -- 30 天销量
      sales_7d                INTEGER,
      review_count            INTEGER,
      rating_avg              REAL,                       -- 平均评分 0-5
      -- 趋势类指标（来自蝉妈妈 / 抖店 / 灰豚等）
      associated_creators     INTEGER,                    -- 关联带货达人数
      associated_videos       INTEGER,                    -- 关联视频数
      keyword_search_index    REAL,                       -- 关键词搜索热度
      online_products         INTEGER,                    -- 同款在线商品数（蓝海分母）
      listing_date            TIMESTAMP,                  -- 首次上架时间（新品判定）
      -- 原始与去重
      raw_payload             TEXT         DEFAULT '{}',  -- 原始爬虫返回 JSON
      image_phash             VARCHAR(32)  DEFAULT '',    -- 主图感知哈希（去重用）
      title_normalized        VARCHAR(500) DEFAULT '',    -- 标题归一化（去重用）
      -- 时间戳
      crawled_at              TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(task_id, source, source_item_id)
  );
  CREATE INDEX idx_sel_cand_task        ON selection_candidates(task_id);
  CREATE INDEX idx_sel_cand_phash       ON selection_candidates(image_phash);
  CREATE INDEX idx_sel_cand_source_item ON selection_candidates(source, source_item_id);


  -- ════════════════════════════════════════════════════════════════════
  -- 3. selection_scores  ── 评分结果（每个候选 × 每个策略 一行；若做二次评分有版本字段）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE selection_scores (
      id                  INTEGER PRIMARY KEY AUTOINCREMENT,
      task_id             INTEGER NOT NULL REFERENCES selection_tasks(id) ON DELETE CASCADE,
      candidate_id        INTEGER NOT NULL REFERENCES selection_candidates(id) ON DELETE CASCADE,
      strategy            VARCHAR(20)  NOT NULL,        -- trend/blue_ocean/profit/season/new_arrival
      -- 总分与排名
      total_score         REAL         NOT NULL,         -- 0-100
      rule_score          REAL         NOT NULL,         -- 规则引擎得分（不含 AI 调整）
      ai_adjustment       INTEGER      DEFAULT 0,        -- LLM 调整 -15 到 +15
      rank                INTEGER      NOT NULL,         -- task 内排名 1-N
      verdict             VARCHAR(20)  DEFAULT '',       -- 强推/推荐/可选/不推荐
      -- 8 维分数
      trend_momentum      REAL,
      blue_ocean          REAL,
      season_fit          REAL,
      profit_potential    REAL,
      compliance_safety   REAL,
      audience_match      REAL,
      return_risk         REAL,
      supply_stability    REAL,
      -- 否决标记
      rejection_flags     TEXT         DEFAULT '[]',     -- JSON
  数组：["expired_season","negative_profit","missing_a_class"]
      -- 详细数据（含 raw + explanation + ai_note 完整 JSON，给前端深度面板用）
      dimension_details   TEXT         DEFAULT '{}',     -- JSON：见 4.7 章节
      profit_breakdown    TEXT         DEFAULT '{}',     -- 利润链路 JSON
      trend_chart_data    TEXT         DEFAULT '[]',     -- 趋势小图数据
      -- AI 输出
      ai_reasoning        TEXT         DEFAULT '',
      ai_key_strengths    TEXT         DEFAULT '[]',     -- JSON 数组
      ai_key_warnings     TEXT         DEFAULT '[]',
      -- 元数据
      scorer_model        VARCHAR(50)  DEFAULT '',
      verifier_model      VARCHAR(50),                   -- 边界商品二次验证用的模型
      scorer_version      VARCHAR(20)  DEFAULT 'v1.0',
      scored_at           TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
  );
  CREATE INDEX idx_sel_score_task_rank        ON selection_scores(task_id, rank);
  CREATE INDEX idx_sel_score_candidate        ON selection_scores(candidate_id);
  CREATE INDEX idx_sel_score_total_score_desc ON selection_scores(total_score DESC);


  -- ════════════════════════════════════════════════════════════════════
  -- 4. selection_trends  ── 趋势时序快照（每商品每天一条；用于 trend_momentum 计算）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE selection_trends (
      id                  INTEGER PRIMARY KEY AUTOINCREMENT,
      source              VARCHAR(20)  NOT NULL,
      source_item_id      VARCHAR(100) NOT NULL,
      snapshot_date       DATE         NOT NULL,
      sales_30d           INTEGER,
      sales_7d            INTEGER,
      sales_1d            INTEGER,
      creators_count      INTEGER,
      videos_count        INTEGER,
      keyword_index       REAL,
      online_products     INTEGER,
      review_count        INTEGER,
      rating_avg          REAL,
      raw_payload         TEXT         DEFAULT '{}',
      created_at          TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(source, source_item_id, snapshot_date)
  );
  CREATE INDEX idx_sel_trend_lookup ON selection_trends(source, source_item_id, snapshot_date DESC);


  -- ════════════════════════════════════════════════════════════════════
  -- 5. selection_picks  ── 待铺货池（用户挑中的候选 → 最终流入 products 的桥接表）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE selection_picks (
      id              INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id         INTEGER NOT NULL REFERENCES jvlang_users(id),
      task_id         INTEGER NOT NULL REFERENCES selection_tasks(id),
      candidate_id    INTEGER NOT NULL REFERENCES selection_candidates(id),
      score_id        INTEGER REFERENCES selection_scores(id),
      -- 状态机：picked → details_fetched → product_created → listing_triggered → archived
      status          VARCHAR(30)  NOT NULL DEFAULT 'picked',
      -- 关联到 products（挑中后立即创建 products 记录）
      product_id      INTEGER REFERENCES products(id),
      -- 用户备注
      pick_note       VARCHAR(500) DEFAULT '',           -- 用户挑中时填的"为什么挑这个"
      -- 数据补全状态
      needs_detail_fetch  BOOLEAN  DEFAULT 0,            -- 1 = 数据不全，需要再次抓详情页
      detail_fetched_at   TIMESTAMP,
      -- 时间戳
      picked_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
      listing_triggered_at TIMESTAMP,
      archived_at     TIMESTAMP,
      UNIQUE(user_id, candidate_id)
  );
  CREATE INDEX idx_sel_picks_user_status ON selection_picks(user_id, status, picked_at DESC);
  CREATE INDEX idx_sel_picks_task        ON selection_picks(task_id);


  -- ════════════════════════════════════════════════════════════════════
  -- 6. childwear_taxonomy  ── 童装类目主数据（季节窗口 + 退货基线 + 安全要求）
  -- ════════════════════════════════════════════════════════════════════
  CREATE TABLE childwear_taxonomy (
      id                      INTEGER PRIMARY KEY AUTOINCREMENT,
      category                VARCHAR(100) NOT NULL,    -- 套装/连衣裙/外套/T恤/裤装/...
      season                  VARCHAR(20)  NOT NULL,    -- 春/夏/秋/冬/四季
      age_range               VARCHAR(20)  NOT NULL,    -- 0-3 / 4-8 / 9-14 / all
      -- 季节窗口（ISO 周）
      peak_start_week         INTEGER      NOT NULL,
      peak_end_week           INTEGER      NOT NULL,
      end_window_weeks        INTEGER      DEFAULT 4,   -- 末期延续多少周
      -- 退货基线
      base_return_rate        REAL         DEFAULT 0.15,
      -- 合规
      required_safety_class   VARCHAR(10)  DEFAULT 'B', -- A 类（婴幼儿强制）/ B 类（直接接触皮肤）/ C 类
      -- 客单价参考
      typical_cost_low        REAL,
      typical_cost_high       REAL,
      typical_sale_low        REAL,
      typical_sale_high       REAL,
      notes                   TEXT         DEFAULT '',
      UNIQUE(category, season, age_range)
  );
  CREATE INDEX idx_taxonomy_lookup ON childwear_taxonomy(category, age_range, season);

  5.2 ER 关系图

  erDiagram
      jvlang_users ||--o{ selection_tasks      : "creates"
      jvlang_users ||--o{ pricing_rules        : "owns"
      jvlang_users ||--o{ selection_picks      : "makes"
      jvlang_users ||--o{ products             : "owns (existing)"

      selection_tasks ||--o{ selection_candidates : "produces"
      selection_tasks ||--o{ selection_scores    : "has"
      selection_tasks ||--o{ selection_picks     : "triggers"

      selection_candidates ||--o{ selection_scores : "scored as"
      selection_candidates ||--o{ selection_picks  : "selected as"
      selection_picks }o--o| products              : "promoted to"

      selection_candidates }o..o{ selection_trends : "tracked by (source, source_item_id)"

      pricing_rules }|..|| selection_scores : "drives profit calc"
      childwear_taxonomy }|..|| selection_scores : "drives season_fit / return_risk / safety"

      products ||--o{ task_items   : "(existing) flows into upload tasks"
      tasks    ||--o{ task_items   : "(existing) upload tasks"

      jvlang_users {
          int id PK
          string username
          string role
          string email
      }
      pricing_rules {
          int id PK
          int user_id FK
          string platform_code
          real profit_rate
          real fee_rate
          real pre_return_rate
          real post_return_rate
          real shipping_cost
          real payment_fee
      }
      selection_tasks {
          int id PK
          int user_id FK
          text platforms
          string gender
          string age_segment
          string strategy
          string status
          int progress_pct
          text sources_succeeded
          int candidates_top_n
          real llm_total_cost_rmb
          timestamp created_at
      }
      selection_candidates {
          int id PK
          int task_id FK
          string source
          string source_item_id
          string title
          string main_image_oss
          real cost_price
          real sale_price
          string season
          string age_range
          string safety_class
          string industry_belt
          int sales_30d
          int associated_creators
          string image_phash
      }
      selection_scores {
          int id PK
          int task_id FK
          int candidate_id FK
          string strategy
          real total_score
          real rule_score
          int rank
          string verdict
          real trend_momentum
          real blue_ocean
          real profit_potential
          text dimension_details
          text profit_breakdown
          text ai_reasoning
          text rejection_flags
      }
      selection_trends {
          int id PK
          string source
          string source_item_id
          date snapshot_date
          int sales_30d
          int creators_count
          real keyword_index
      }
      selection_picks {
          int id PK
          int user_id FK
          int task_id FK
          int candidate_id FK
          int score_id FK
          int product_id FK
          string status
          bool needs_detail_fetch
          timestamp picked_at
      }
      childwear_taxonomy {
          int id PK
          string category
          string season
          string age_range
          int peak_start_week
          int peak_end_week
          real base_return_rate
          string required_safety_class
      }
      products {
          int id PK
          int user_id FK
          string title
          string source
          string oss_image_urls
      }
      task_items {
          int id PK
          int task_id FK
          int product_id FK
      }

  5.3 与现有表的关联说明

  ┌─────────────────┬────────────────────────────────────────────────────────────────────────────────────┬──────────┐
  │     现有表      │                                  选品模块如何使用                                  │ 是否修改 │
  ├─────────────────┼────────────────────────────────────────────────────────────────────────────────────┼──────────┤
  │ jvlang_users    │ selection_tasks.user_id 等所有用户级字段都 FK 到这里                               │ 否       │
  ├─────────────────┼────────────────────────────────────────────────────────────────────────────────────┼──────────┤
  │ pricing_rules   │ 计算 profit_potential 维度的输入；按 user_id × platform_code 查询；未匹配到        │ 否       │
  │                 │ platform 的回落到 platform_code IS NULL 的全局规则                                 │          │
  ├─────────────────┼────────────────────────────────────────────────────────────────────────────────────┼──────────┤
  │ products        │ 用户在选品池挑中 → 自动 INSERT INTO products，将 selection_candidates              │ 否       │
  │                 │ 字段映射过去；后续铺货流程不动                                                     │          │
  ├─────────────────┼────────────────────────────────────────────────────────────────────────────────────┼──────────┤
  │ tasks /         │ 用户在待铺货池触发"上架"时，照旧创建 tasks (type='upload') + 多个                  │ 否       │
  │ task_items      │ task_items（platform 一对多）→ 走现有 task_executor                                │          │
  ├─────────────────┼────────────────────────────────────────────────────────────────────────────────────┼──────────┤
  │ platforms       │ 选品任务的 platforms JSON 字段值需要在 platforms.code                              │ 否       │
  │                 │ 中存在；前端表单从这张表拉可选项                                                   │          │
  └─────────────────┴────────────────────────────────────────────────────────────────────────────────────┴──────────┘

  关键约束：选品模块不污染任何现有表的 schema，全部新增表通过 FK 关联，可以独立删除整个选品模块而不影响现有铺货流程。

  5.4 数据生命周期管理

  ┌──────────────────────┬────────────────────┬──────────────────┬──────────────────────────────────────────────────┐
  │          表          │       写入方       │      读取方      │                     清理策略                     │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │                      │ API（用户创建）+   │                  │ 保留 90 天；定时任务每月清理 status=done 且      │
  │ selection_tasks      │ Scheduler          │ API + Frontend   │ created_at < now-90d 且无关联 selection_picks    │
  │                      │                    │                  │ 的任务                                           │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │ selection_candidates │ Crawler            │ Scorer +         │ 跟随 selection_tasks 级联删除（ON DELETE         │
  │                      │                    │ Frontend         │ CASCADE）                                        │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │ selection_scores     │ Scorer             │ Frontend         │ 跟随 selection_tasks 级联删除                    │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │ selection_trends     │ 定时爬虫（每日）   │ Scorer 计算      │ 保留 180 天；超期归档/删除                       │
  │                      │                    │ trend_momentum   │                                                  │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │ selection_picks      │ API（用户挑中）    │ Frontend         │ 永久保留（用户资产）；status=archived            │
  │                      │                    │                  │ 后可前端隐藏但不删                               │
  ├──────────────────────┼────────────────────┼──────────────────┼──────────────────────────────────────────────────┤
  │ childwear_taxonomy   │ 一次性种子数据 +   │ Scorer           │ 永久                                             │
  │                      │ 后续手工运营       │                  │                                                  │
  └──────────────────────┴────────────────────┴──────────────────┴──────────────────────────────────────────────────┘

  定时清理任务（在 services/scheduler_service.py 加 job）：

  # 每日凌晨 03:00 清理过期数据
  @scheduler.scheduled_job("cron", hour=3, minute=0, id="selection_gc")
  async def selection_gc():
      cutoff_tasks = datetime.now() - timedelta(days=90)
      cutoff_trends = datetime.now() - timedelta(days=180)
      async with async_session() as s:
          # 删除 90 天前的已完成任务（CASCADE 会带走 candidates/scores）
          await s.execute(text("""
              DELETE FROM selection_tasks
              WHERE status IN ('done','failed','partial')
                AND created_at < :cutoff
                AND id NOT IN (SELECT task_id FROM selection_picks)
          """), {"cutoff": cutoff_tasks})
          # 清理 trends 时序
          await s.execute(text("""
              DELETE FROM selection_trends WHERE snapshot_date < :cutoff
          """), {"cutoff": cutoff_trends.date()})
          await s.commit()

  5.5 迁移脚本

  ▎ 沿用现有手写 _migrate_db() 风格。改 backend/jvlang/database.py:init_db() 和 _migrate_db()，不引入 Alembic。

  # backend/jvlang/database.py 改动

  async def init_db():
      # 加入新模型，让 create_all 自动建表
      from jvlang.models import (
          Product, Task, TaskItem, Platform, DevicePair, User, ShopAccount, PricingRule,
          # 新增 ↓
          SelectionTask, SelectionCandidate, SelectionScore,
          SelectionTrend, SelectionPick, ChildwearTaxonomy,
      )  # noqa: F401
      async with engine.begin() as conn:
          await conn.run_sync(Base.metadata.create_all)

      await _migrate_db()
      await _migrate_luffy_users()
      await _seed_childwear_taxonomy()        # 新增

      async with async_session() as session:
          # ... 原有 Platform 种子 ...
          pass


  async def _seed_childwear_taxonomy():
      """首次启动时填充童装类目主数据。已有数据则跳过。"""
      from jvlang.models import ChildwearTaxonomy
      async with async_session() as s:
          from sqlalchemy import select, func
          result = await s.execute(select(func.count(ChildwearTaxonomy.id)))
          if result.scalar() > 0:
              return

          # 童装类目 × 季节 × 年龄段 种子数据
          # 季节窗口按 ISO 周（北方为基准；南方往后顺延 2-3 周由前端 UI 提示）
          rows = [
              # ── 套装（最大品类）──
              ("套装", "夏",   "0-3", 18, 36, 4, 0.18, "A", 12, 35, 49, 89),
              ("套装", "夏",   "4-8", 18, 36, 4, 0.13, "B", 18, 50, 59, 119),
              ("套装", "夏",   "9-14",18, 36, 4, 0.10, "B", 25, 70, 79, 149),
              ("套装", "冬",   "0-3", 44,  8, 4, 0.16, "A", 38, 90, 129,229),
              ("套装", "冬",   "4-8", 44,  8, 4, 0.12, "B", 50, 130, 159, 299),
              ("套装", "冬",   "9-14",44,  8, 4, 0.10, "B", 70, 180, 199, 399),
              ("套装", "春",   "0-3",  6, 18, 3, 0.18, "A", 18, 45, 59, 99),
              ("套装", "春",   "4-8",  6, 18, 3, 0.13, "B", 25, 60, 79, 139),
              ("套装", "春",   "9-14", 6, 18, 3, 0.10, "B", 35, 80, 99, 179),
              ("套装", "秋",   "0-3", 36, 44, 3, 0.18, "A", 22, 50, 69, 109),
              ("套装", "秋",   "4-8", 36, 44, 3, 0.13, "B", 30, 65, 89, 149),
              ("套装", "秋",   "9-14",36, 44, 3, 0.10, "B", 40, 90, 109, 199),
              # ── 连衣裙（女童）──
              ("连衣裙","夏",  "0-3", 16, 36, 4, 0.20, "A", 18, 40, 49, 99),
              ("连衣裙","夏",  "4-8", 16, 36, 4, 0.15, "B", 25, 60, 69, 139),
              ("连衣裙","夏",  "9-14",16, 36, 4, 0.12, "B", 35, 90, 99, 199),
              # ── 外套 ──
              ("外套",  "冬",  "0-3", 42,  8, 4, 0.15, "A", 60, 150, 199, 399),
              ("外套",  "冬",  "4-8", 42,  8, 4, 0.10, "B", 80, 200, 249, 499),
              ("外套",  "冬",  "9-14",42,  8, 4, 0.08, "B",120, 280, 299, 699),
              ("外套",  "秋",  "0-3", 38, 46, 3, 0.15, "A", 30, 80, 99, 199),
              ("外套",  "秋",  "4-8", 38, 46, 3, 0.10, "B", 40, 100, 119, 249),
              ("外套",  "秋",  "9-14",38, 46, 3, 0.08, "B", 55, 130, 149, 299),
              # ── T恤 / 单上衣 ──
              ("T恤",   "夏",  "0-3", 18, 38, 4, 0.16, "A",  6, 18, 19, 49),
              ("T恤",   "夏",  "4-8", 18, 38, 4, 0.12, "B",  8, 25, 29, 69),
              ("T恤",   "夏",  "9-14",18, 38, 4, 0.10, "B", 12, 35, 39, 89),
              # ── 裤装 ──
              ("裤装",  "夏",  "0-3", 18, 36, 4, 0.16, "A", 10, 25, 29, 59),
              ("裤装",  "夏",  "4-8", 18, 36, 4, 0.12, "B", 12, 30, 39, 79),
              ("裤装",  "夏",  "9-14",18, 36, 4, 0.10, "B", 18, 45, 49, 109),
              ("裤装",  "冬",  "0-3", 44,  8, 4, 0.14, "A", 25, 60, 79, 149),
              ("裤装",  "冬",  "4-8", 44,  8, 4, 0.10, "B", 30, 70, 89, 169),
              ("裤装",  "冬",  "9-14",44,  8, 4, 0.08, "B", 40, 90, 109, 199),
              # ── 哈衣（婴幼儿专属）──
              ("哈衣",  "四季","0-3",  1, 52, 0, 0.20, "A", 15, 35, 39, 89),
              # ── 鞋袜（高退货）──
              ("鞋袜",  "夏",  "0-3", 16, 38, 4, 0.25, "A", 15, 40, 49, 99),
              ("鞋袜",  "夏",  "4-8", 16, 38, 4, 0.20, "B", 20, 60, 69, 139),
              ("鞋袜",  "冬",  "0-3", 42,  8, 4, 0.22, "A", 30, 80, 99, 189),
              ("鞋袜",  "冬",  "4-8", 42,  8, 4, 0.18, "B", 40, 100, 119, 229),
              # ── 配饰 ──
              ("配饰",  "四季","all", 1, 52, 0, 0.10, "C",  3, 15,  9, 49),
          ]
          for r in rows:
              cat, season, age, ps, pe, ew, rr, sc, cl, ch, sl, sh = r
              s.add(ChildwearTaxonomy(
                  category=cat, season=season, age_range=age,
                  peak_start_week=ps, peak_end_week=pe, end_window_weeks=ew,
                  base_return_rate=rr, required_safety_class=sc,
                  typical_cost_low=cl, typical_cost_high=ch,
                  typical_sale_low=sl, typical_sale_high=sh,
              ))
          await s.commit()
          print(f"[seed] childwear_taxonomy: {len(rows)} 条")


  # 在 _migrate_db() 末尾追加（与现有迁移并列）
  async def _migrate_db():
      # ... 保留所有现有迁移逻辑 ...

      # 新增：selection 模块表索引（create_all 不会建复合索引）
      async with engine.begin() as conn:
          for ddl in [
              "CREATE INDEX IF NOT EXISTS idx_sel_tasks_user_status ON selection_tasks(user_id, status)",
              "CREATE INDEX IF NOT EXISTS idx_sel_tasks_created_desc ON selection_tasks(created_at DESC)",
              "CREATE INDEX IF NOT EXISTS idx_sel_cand_task ON selection_candidates(task_id)",
              "CREATE INDEX IF NOT EXISTS idx_sel_cand_phash ON selection_candidates(image_phash)",
              "CREATE INDEX IF NOT EXISTS idx_sel_cand_source_item ON selection_candidates(source, source_item_id)",
              "CREATE INDEX IF NOT EXISTS idx_sel_score_task_rank ON selection_scores(task_id, rank)",
              "CREATE INDEX IF NOT EXISTS idx_sel_score_candidate ON selection_scores(candidate_id)",
              "CREATE INDEX IF NOT EXISTS idx_sel_score_total_score_desc ON selection_scores(total_score DESC)",
              "CREATE INDEX IF NOT EXISTS idx_sel_trend_lookup ON selection_trends(source, source_item_id, snapshot_date
   DESC)",
              "CREATE INDEX IF NOT EXISTS idx_sel_picks_user_status ON selection_picks(user_id, status, picked_at
  DESC)",
              "CREATE INDEX IF NOT EXISTS idx_sel_picks_task ON selection_picks(task_id)",
              "CREATE INDEX IF NOT EXISTS idx_taxonomy_lookup ON childwear_taxonomy(category, age_range, season)",
          ]:
              await conn.execute(text(ddl))

  ---
  6. 后端 API 设计

  6.1 完整接口列表

  ▎ 所有路径都在 /api/jvlang/selection/* 下。需登录（Depends(get_current_user)）。新建文件
  ▎ backend/jvlang/routers/selection.py。

  ┌─────┬────────┬──────────────────────────────────────────────────┬─────────────────────────────────────────┐
  │  #  │ Method │                       Path                       │                  说明                   │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 1   │ POST   │ /api/jvlang/selection/tasks                      │ 创建选品任务                            │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 2   │ GET    │ /api/jvlang/selection/tasks                      │ 任务列表（分页）                        │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 3   │ GET    │ /api/jvlang/selection/tasks/{task_id}            │ 任务详情 + 进度                         │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 4   │ DELETE │ /api/jvlang/selection/tasks/{task_id}            │ 删除任务（CASCADE 候选 + 评分）         │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 5   │ GET    │ /api/jvlang/selection/tasks/{task_id}/candidates │ 任务的 top 20 候选 + 评分               │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 6   │ GET    │ /api/jvlang/selection/candidates/{candidate_id}  │ 单个候选商品深度详情                    │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 7   │ POST   │ /api/jvlang/selection/picks                      │ 挑中候选 → 入待铺货池                   │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 8   │ GET    │ /api/jvlang/selection/picks                      │ 待铺货池列表（分页 + 筛选）             │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 9   │ DELETE │ /api/jvlang/selection/picks/{pick_id}            │ 从待铺货池移除（archive）               │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 10  │ POST   │ /api/jvlang/selection/picks/{pick_id}/refetch    │ 数据不全时主动补抓详情                  │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 11  │ POST   │ /api/jvlang/selection/picks/{pick_id}/listing    │ 从待铺货池触发铺货任务                  │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 12  │ GET    │ /api/jvlang/selection/taxonomy                   │ 童装类目主数据（前端表单/筛选用）       │
  ├─────┼────────┼──────────────────────────────────────────────────┼─────────────────────────────────────────┤
  │ 13  │ GET    │ /api/jvlang/selection/stats                      │ 用户选品统计（任务数、命中率、AI 成本） │
  └─────┴────────┴──────────────────────────────────────────────────┴─────────────────────────────────────────┘

  6.2 接口详细规格

  6.2.1 创建选品任务

  POST /api/jvlang/selection/tasks
  Authorization: Bearer <token>
  Content-Type: application/json

  请求体：
  {
    "platforms": ["1688", "tmall", "douyin"],
    "gender": "female",
    "age_segment": "xiao",
    "strategy": "blue_ocean"
  }

  字段规则：
  - platforms：1-8 个，从 ["3e3e","1688","tmall","taobao","pdd","douyin","xhs","chanmama"] 选；["all"] = 全选
  - gender：male / female / unisex
  - age_segment：xiao（小童 0-7） / da（大童 8-14）
  - strategy：trend / blue_ocean / profit / season / new_arrival

  响应（201 Created）：
  {
    "task_id": 123,
    "status": "pending",
    "estimated_seconds": 150,
    "created_at": "2026-05-09T02:14:33+08:00"
  }

  错误响应：
  - 400：参数缺失/非法
  - 403：未登录
  - 429：用户当前已有 ≥ 3 个 pending/crawling/scoring 状态的任务（限流）

  6.2.2 任务列表

  GET /api/jvlang/selection/tasks?page=1&page_size=20&status=done

  响应：
  {
    "total": 47,
    "items": [
      {
        "id": 123,
        "platforms": ["1688", "tmall", "douyin"],
        "gender": "female",
        "age_segment": "xiao",
        "strategy": "blue_ocean",
        "strategy_label": "蓝海发现",
        "status": "done",
        "progress_pct": 100,
        "candidates_top_n": 20,
        "candidates_raw_count": 187,
        "sources_succeeded": ["1688", "tmall", "douyin"],
        "sources_failed": [],
        "llm_total_cost_rmb": 0.32,
        "started_at": "2026-05-09T02:14:35+08:00",
        "finished_at": "2026-05-09T02:16:48+08:00",
        "created_at": "2026-05-09T02:14:33+08:00"
      }
    ]
  }

  6.2.3 任务详情（含进度）

  GET /api/jvlang/selection/tasks/{task_id}

  响应（任务进行中）：
  {
    "id": 123,
    "platforms": ["1688", "tmall", "douyin"],
    "gender": "female",
    "age_segment": "xiao",
    "strategy": "blue_ocean",
    "status": "scoring",
    "progress_pct": 65,
    "progress_stage": "AI 综合分析中（30/50）",
    "sources_attempted": ["1688", "tmall", "douyin"],
    "sources_succeeded": ["1688", "tmall"],
    "sources_failed": ["douyin"],
    "candidates_raw_count": 142,
    "candidates_after_dedup": 118,
    "candidates_after_filter": 87,
    "candidates_top_n": 0,
    "error_msg": "",
    "llm_calls_count": 32,
    "llm_total_cost_rmb": 0.18,
    "started_at": "2026-05-09T02:14:35+08:00",
    "finished_at": null,
    "created_at": "2026-05-09T02:14:33+08:00"
  }

  6.2.4 任务的 top 20 候选 + 评分

  GET /api/jvlang/selection/tasks/{task_id}/candidates

  响应：
  {
    "task_id": 123,
    "task_status": "done",
    "strategy": "blue_ocean",
    "items": [
      {
        "candidate_id": 88241,
        "score_id": 5012,
        "rank": 1,
        "total_score": 89.2,
        "verdict": "强推",
        "snapshot": {
          "title": "夏季纯棉短袖套装 男童女童 2-8岁 实力工厂",
          "source": "1688",
          "source_item_id": "688234521234",
          "source_url": "https://detail.1688.com/offer/688234521234.html",
          "main_image_oss_url": "https://jvlangai-images.oss-cn-hangzhou.aliyuncs.com/...",
          "cost_price": 18.50,
          "sale_price": 59.00,
          "estimated_price": 65.00,
          "shop_name": "织里小左小右制衣厂",
          "industry_belt": "湖州织里",
          "season": "夏",
          "safety_class": "B"
        },
        "dimensions_summary": {
          "trend_momentum": 71,
          "blue_ocean": 92,
          "season_fit": 88,
          "profit_potential": 78,
          "compliance_safety": 70,
          "audience_match": 84,
          "return_risk": 72,
          "supply_stability": 95
        },
        "key_strengths": ["蓝海赛道", "源头工厂稳定", "净利率 24.1%"],
        "key_warnings": ["差评提到尺码偏小"],
        "ai_reasoning_brief": "纯棉夏季套装在 2-8 岁男女童赛道处于早期蓝海..."
      }
    ]
  }

  ▎ 注意：列表只返回 dimensions_summary（8 个数字 + 简要文字），完整的 dimension_details / profit_breakdown /
  ▎ trend_chart_data 走 6.2.5（按候选 ID 获取详情）以减少列表传输量。

  6.2.5 单个候选商品深度详情

  GET /api/jvlang/selection/candidates/{candidate_id}

  响应（结构见 4.7 章节，完整 JSON）：
  {
    "candidate_id": 88241,
    "task_id": 123,
    "rank": 1,
    "total_score": 89.2,
    "verdict": "强推",
    "snapshot": { /* 完整商品快照，含所有字段 */ },
    "dimensions": {
      "trend_momentum": {
        "score": 71, "weight": 0.08,
        "raw": { "sales_growth_30d": 0.18, "creator_growth_30d": 0.22 },
        "trend_chart_data": [
          { "date": "2026-04-09", "sales": 23 },
          { "date": "2026-04-16", "sales": 28 }
        ],
        "explanation": "近 30 天销量环比 +18%",
        "ai_note": "趋势真实"
      },
      "blue_ocean": { "score": 92, "weight": 0.30, "raw": {...}, "explanation": "...", "ai_note": "..." },
      "season_fit": { "score": 88, "weight": 0.10, "raw": {...}, "explanation": "...", "ai_note": "..." },
      "profit_potential": {
        "score": 78, "weight": 0.18,
        "breakdown": {
          "sale_price": 59.00, "cost_price": 18.50,
          "platform_fee": 2.95, "payment_fee": 0.35,
          "shipping_cost": 3.50,
          "return_shipping_loss": 1.05, "return_pack_loss": 0.14,
          "success_rate": 0.85,
          "net_profit": 14.20, "profit_margin": 0.241
        },
        "explanation": "净利润 ¥14.2（24.1%）",
        "ai_note": "利润健康"
      },
      "compliance_safety": { "score": 70, "weight": 0.10, "raw": {...}, "explanation": "...", "ai_note": "..." },
      "audience_match":    { "score": 84, "weight": 0.08, "raw": {...}, "explanation": "...", "ai_note": "..." },
      "return_risk":       { "score": 72, "weight": 0.08, "raw": {...}, "explanation": "...", "ai_note": "..." },
      "supply_stability":  { "score": 95, "weight": 0.08, "raw": {...}, "explanation": "...", "ai_note": "..." }
    },
    "rejection_flags": [],
    "ai_reasoning": "推荐理由：纯棉夏季套装在 2-8 岁男女童赛道处于早期蓝海...",
    "key_strengths": ["蓝海赛道", "源头工厂稳定", "净利率 24.1%"],
    "key_warnings": ["差评提到「尺码偏小」，需详情页强化尺码表"],
    "scorer_model": "doubao-1-5-pro-32k-250115",
    "scorer_version": "v1.0",
    "scored_at": "2026-05-09T02:16:42+08:00",
    "is_picked": false,
    "pick_id": null
  }

  6.2.6 挑中候选 → 入待铺货池

  POST /api/jvlang/selection/picks

  请求体：
  {
    "candidate_id": 88241,
    "pick_note": "客户特别要求的款"
  }

  响应（201）：
  {
    "pick_id": 4521,
    "candidate_id": 88241,
    "product_id": 9012,
    "status": "picked",
    "needs_detail_fetch": false,
    "picked_at": "2026-05-09T02:30:11+08:00"
  }

  服务端动作：
  1. INSERT selection_picks
  2. INSERT products（从 selection_candidates 字段映射，source / title / oss_image_urls / style / season 等）
  3. 评估数据完整度：必填字段（标题、主图、SKU 图、详情图、价格、面料、尺码表）若有缺失，置 needs_detail_fetch=true

  字段映射（selection_candidate → products）：

  ┌────────────────┬───────────────────────────────────────────────────┐
  │ products 字段  │                       来源                        │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ user_id        │ selection_picks.user_id                           │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ title          │ selection_candidate.title                         │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ price          │ selection_candidate.cost_price 字符串化           │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ sale_price     │ selection_candidate.estimated_price 或 sale_price │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ url            │ selection_candidate.source_url                    │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ style          │ selection_candidate.style                         │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ color          │ ''（候选阶段不抓 SKU 颜色）                       │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ season         │ selection_candidate.season                        │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ material       │ selection_candidate.material                      │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ safety_level   │ selection_candidate.safety_class                  │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ gender         │ selection_candidate.gender                        │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ main_images    │ selection_candidate.main_image_url                │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ sku_images     │ selection_candidate.sku_image_urls (JSON)         │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ oss_image_urls │ selection_candidate.main_image_oss 等             │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ source         │ selection_candidate.source                        │
  ├────────────────┼───────────────────────────────────────────────────┤
  │ status         │ 'pending'                                         │
  └────────────────┴───────────────────────────────────────────────────┘

  6.2.7 待铺货池列表

  GET /api/jvlang/selection/picks?status=picked&page=1&page_size=20

  响应：
  {
    "total": 12,
    "items": [
      {
        "pick_id": 4521,
        "candidate_id": 88241,
        "product_id": 9012,
        "status": "picked",
        "task_id": 123,
        "task_strategy": "blue_ocean",
        "snapshot_title": "夏季纯棉短袖套装 男童女童 2-8岁 实力工厂",
        "snapshot_main_image": "https://jvlangai-images...",
        "snapshot_sale_price": 59.00,
        "snapshot_total_score": 89.2,
        "needs_detail_fetch": false,
        "pick_note": "客户特别要求的款",
        "picked_at": "2026-05-09T02:30:11+08:00",
        "listing_triggered_at": null
      }
    ]
  }

  6.2.8 数据不全时主动补抓详情

  POST /api/jvlang/selection/picks/{pick_id}/refetch

  请求体：空。

  响应：
  {
    "pick_id": 4521,
    "status": "fetching",
    "estimated_seconds": 30
  }

  服务端动作：把 pick_id 对应的 selection_candidate.source_url 推到爬虫队列做"详情完整抓取"（图组、SKU
  表、尺码表、详情图），完成后回写 products。

  6.2.9 触发铺货

  POST /api/jvlang/selection/picks/{pick_id}/listing

  请求体（复用现有铺货任务格式）：
  {
    "target_platforms": ["weixin", "shipinhao"],
    "schedule_type": "immediate",
    "config": {
      "title_strategy": "ai_optimize",
      "price_markup": 1.0
    }
  }

  响应：
  {
    "pick_id": 4521,
    "task_id": 7890,
    "task_type": "upload",
    "status": "pending"
  }

  服务端动作：复用现有 services/uploader_service.py 创建 tasks (type='upload') + task_items（每个 target_platform
  一条），更新 selection_picks.listing_triggered_at 和 status='listing_triggered'。

  6.2.10 童装类目主数据

  GET /api/jvlang/selection/taxonomy

  响应：
  {
    "categories": ["套装", "连衣裙", "外套", "T恤", "裤装", "哈衣", "鞋袜", "配饰"],
    "seasons": ["春", "夏", "秋", "冬", "四季"],
    "age_segments": [
      { "value": "xiao", "label": "小童 0-7 岁", "internal": ["0-3", "4-8"] },
      { "value": "da",   "label": "大童 8-14 岁", "internal": ["9-14"] }
    ],
    "strategies": [
      { "value": "trend", "label": "趋势动能", "desc": "抓正在快速上升的爆品" },
      { "value": "blue_ocean", "label": "蓝海发现", "desc": "竞争未饱和的潜力品" },
      { "value": "profit", "label": "高利润优先", "desc": "利润空间大，可容忍销量平淡" },
      { "value": "season", "label": "季节卡位", "desc": "当前季节窗口的爆款" },
      { "value": "new_arrival", "label": "新品发现", "desc": "14 天内上架但有潜力的款" }
    ],
    "current_season_hint": {
      "current_week": 19,
      "primary_season": "夏",
      "remaining_peak_weeks": 17
    }
  }

  6.2.11 用户选品统计

  GET /api/jvlang/selection/stats?range=30d

  响应：
  {
    "range_days": 30,
    "tasks_total": 47,
    "tasks_done": 41,
    "tasks_failed": 3,
    "tasks_partial": 3,
    "candidates_total": 8230,
    "picks_total": 156,
    "products_listed": 89,
    "pick_rate": 0.077,             // picks / candidates_top_n_sum
    "listing_rate": 0.571,          // listed / picks
    "llm_cost_rmb_total": 12.40,
    "by_strategy": {
      "blue_ocean": { "tasks": 18, "picks": 62, "listing_rate": 0.61 },
      "trend":      { "tasks": 12, "picks": 38, "listing_rate": 0.55 }
    },
    "by_platform": {
      "1688":  { "candidates": 2890, "picks": 71 },
      "3e3e":  { "candidates": 2440, "picks": 48 },
      "tmall": { "candidates": 1320, "picks": 22 }
    }
  }

  6.3 选品任务生命周期状态机

  stateDiagram-v2
      [*] --> pending : 用户提交
      pending --> crawling : Dispatcher 启动
      crawling --> scoring : 候选 ≥ 30 入库
      crawling --> partial : 部分平台失败但候选 ≥ 10
      crawling --> failed : 候选 < 10 / 全部平台失败
      scoring --> llm_analyzing : 规则评分完成
      llm_analyzing --> done : top 20 写入完成
      llm_analyzing --> partial : LLM 全部 fallback 失败但有规则评分

      pending --> failed : 调度异常
      crawling --> failed : 超时（> 5 分钟）
      scoring --> failed : 评分异常
      llm_analyzing --> failed : LLM 全部失败 + 规则评分也异常

      done --> [*]
      partial --> [*]
      failed --> [*]

  状态字段说明：
  - pending：刚创建，未启动
  - crawling：爬虫执行中（云端 + Agent 并发）
  - scoring：规则引擎计算 8 维分数中
  - llm_analyzing：LLM 综合分析中
  - done：top 20 全部就绪
  - partial：部分数据源失败但仍产出结果（前端显示提示）
  - failed：彻底失败，无结果

  进度百分比映射（用于前端进度条）：

  ┌────────────────┬─────────────────────────────┐
  │      状态      │        progress_pct         │
  ├────────────────┼─────────────────────────────┤
  │ pending        │ 0                           │
  ├────────────────┼─────────────────────────────┤
  │ crawling       │ 10–50（按已成功源数量插值） │
  ├────────────────┼─────────────────────────────┤
  │ scoring        │ 55–65                       │
  ├────────────────┼─────────────────────────────┤
  │ llm_analyzing  │ 70–95（按 LLM 完成数插值）  │
  ├────────────────┼─────────────────────────────┤
  │ done / partial │ 100                         │
  ├────────────────┼─────────────────────────────┤
  │ failed         │ 任意（前端显示红色）        │
  └────────────────┴─────────────────────────────┘

  6.4 定时任务设计

  ▎ 全部加在 backend/jvlang/services/scheduler_service.py（现有 APScheduler）。

  ┌───────────────────────────────┬───────────┬─────────────────────────────────────────────────────────────────────┐
  │            Job ID             │   Cron    │                                说明                                 │
  ├───────────────────────────────┼───────────┼─────────────────────────────────────────────────────────────────────┤
  │ selection_trends_daily        │ 0 5 * * * │ 每日 05:00 拉取昨日热销榜 → 写 selection_trends，给后续             │
  │                               │           │ trend_momentum 计算供数                                             │
  ├───────────────────────────────┼───────────┼─────────────────────────────────────────────────────────────────────┤
  │ selection_trends_realtime     │ 0 */2 * * │ 每 2 小时刷新「飙升」「新品」榜（仅蝉妈妈 + 抖店选品广场，量小）    │
  │                               │  *        │                                                                     │
  ├───────────────────────────────┼───────────┼─────────────────────────────────────────────────────────────────────┤
  │ selection_pick_detail_refetch │ */15 * *  │ 每 15 分钟扫描 selection_picks WHERE                                │
  │                               │ * *       │ needs_detail_fetch=1，逐个补抓详情页                                │
  ├───────────────────────────────┼───────────┼─────────────────────────────────────────────────────────────────────┤
  │ selection_gc                  │ 0 3 * * * │ 每日 03:00 清理 90 天前任务 + 180 天前趋势                          │
  ├───────────────────────────────┼───────────┼─────────────────────────────────────────────────────────────────────┤
  │ selection_cost_alert          │ 0 */6 * * │ 每 6 小时检查 LLM 总成本，超阈值发飞书告警（阈值默认 ¥50/天）       │
  │                               │  *        │                                                                     │
  └───────────────────────────────┴───────────┴─────────────────────────────────────────────────────────────────────┘

  实现示例：

  # backend/jvlang/services/scheduler_service.py 末尾追加
  from jvlang.services.selection.trend_collector import collect_daily_trends, collect_realtime_trends
  from jvlang.services.selection.pick_refetcher import refetch_pending_pickss
  from jvlang.services.selection.gc import gc_old_data
  from jvlang.services.selection.cost_monitor import alert_if_overcost

  @scheduler.scheduled_job("cron", hour=5, minute=0, id="selection_trends_daily")
  async def _selection_trends_daily():
      await collect_daily_trends()

  @scheduler.scheduled_job("cron", minute=0, hour="*/2", id="selection_trends_realtime")
  async def _selection_trends_realtime():
      await collect_realtime_trends()

  @scheduler.scheduled_job("cron", minute="*/15", id="selection_pick_detail_refetch")
  async def _selection_pick_refetch():
      await refetch_pending_picks(limit=20)

  @scheduler.scheduled_job("cron", hour=3, minute=0, id="selection_gc")
  async def _selection_gc():
      await gc_old_data()

  @scheduler.scheduled_job("cron", hour="*/6", id="selection_cost_alert")
  async def _selection_cost_alert():
      await alert_if_overcost(daily_threshold_rmb=50.0)

  6.5 缓存策略

  ┌───────────────────────────────────┬─────────────────────┬────────────────────┬─────────────────────────────────┐
  │             缓存对象              │        存储         │        TTL         │            失效策略             │
  ├───────────────────────────────────┼─────────────────────┼────────────────────┼─────────────────────────────────┤
  │ taxonomy 主数据                   │ 进程内 lru_cache    │ 进程重启           │ 改 taxonomy 后手工重启          │
  ├───────────────────────────────────┼─────────────────────┼────────────────────┼─────────────────────────────────┤
  │ pricing_rules（按 user_id ×       │ 进程内 dict + TTL 5 │ 5 分钟             │ 用户改 pricing 后通过 API hook  │
  │ platform）                        │  min                │                    │ 主动失效                        │
  ├───────────────────────────────────┼─────────────────────┼────────────────────┼─────────────────────────────────┤
  │ LLM Prompt Cache（火山引擎）      │ 火山服务端          │ 1 小时（火山默认） │ Prompt 改了自动 miss            │
  ├───────────────────────────────────┼─────────────────────┼────────────────────┼─────────────────────────────────┤
  │ 主图 OSS CDN                      │ OSS 自身            │ 7 天（你 OSS       │ OSS 自动清                      │
  │                                   │                     │ 配置）             │                                 │
  ├───────────────────────────────────┼─────────────────────┼────────────────────┼─────────────────────────────────┤
  │ 任务详情（前端轮询时）            │ 前端 React state    │ 任务结束           │ 任务 done 后停止轮询            │
  └───────────────────────────────────┴─────────────────────┴────────────────────┴─────────────────────────────────┘

  进程内缓存用 cachetools.TTLCache：

  # backend/jvlang/services/selection/cache.py
  from cachetools import TTLCache
  from threading import Lock

  _pricing_cache = TTLCache(maxsize=1000, ttl=300)
  _pricing_lock = Lock()

  async def get_pricing_rule_cached(user_id: int, platform: str | None):
      key = (user_id, platform or "_default")
      with _pricing_lock:
          if key in _pricing_cache:
              return _pricing_cache[key]
      rule = await _fetch_pricing_rule_from_db(user_id, platform)
      with _pricing_lock:
          _pricing_cache[key] = rule
      return rule

  def invalidate_pricing_cache(user_id: int):
      with _pricing_lock:
          keys_to_drop = [k for k in _pricing_cache if k[0] == user_id]
          for k in keys_to_drop:
              del _pricing_cache[k]

  6.6 待铺货池逻辑详解

  stateDiagram-v2
      [*] --> picked : 用户挑中
      picked --> details_fetched : 自动判定数据完整
      picked --> details_pending : needs_detail_fetch=1
      details_pending --> details_fetched : 补抓完成
      details_fetched --> product_created : 写入 products 表
      product_created --> listing_triggered : 用户点"开始铺货"
      listing_triggered --> archived : 铺货完成或用户手动归档

      picked --> archived : 用户手动移除（不铺货了）
      details_pending --> archived : 用户放弃

  核心逻辑：

  1. 挑中即建 product（API 6.2.6）：候选刚挑中就 INSERT products，避免后续状态机复杂；但
  products.status='pending'，铺货前不会被任何分发流程触达
  2. 数据完整度判定：
  def needs_refetch(candidate) -> bool:
      missing = []
      if not candidate.sku_image_urls or candidate.sku_image_urls == "[]":
          missing.append("sku_images")
      if not candidate.detail_image_urls or candidate.detail_image_urls == "[]":
          missing.append("detail_images")
      if not candidate.material:
          missing.append("material")
      return len(missing) > 0
  3. 铺货触发（API 6.2.9）：复用现有 services/uploader_service.py，不写新逻辑，selection 模块只是给现有上传链路喂数据
  4. 回滚：用户在待铺货池删除一个 pick → soft delete（status='archived'），关联的 products
  记录保留（用户铺过一次后可能重复用）

  前端分类视图（待铺货池页面 Tab）：

  - 全部 (status IN ('picked','details_pending','details_fetched','product_created'))
  - 数据待补 (status='details_pending')
  - 已铺货 (status='listing_triggered' OR 'archived')

  ---
  7. 前端设计

  7.1 页面路由与导航集成

  新增页面（在 frontend/src/app/jvlang/selection/ 下）：

  ┌────────────────────────────┬─────────────────────────────┬─────────────────────────────────────┐
  │            路由            │            文件             │                说明                 │
  ├────────────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
  │ /jvlang/selection          │ selection/page.tsx          │ 选品任务列表（默认页）              │
  ├────────────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
  │ /jvlang/selection/new      │ selection/new/page.tsx      │ 新建选品任务表单                    │
  ├────────────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
  │ /jvlang/selection/[taskId] │ selection/[taskId]/page.tsx │ 任务详情 + 候选卡片网格（含进度条） │
  ├────────────────────────────┼─────────────────────────────┼─────────────────────────────────────┤
  │ /jvlang/selection/pool     │ selection/pool/page.tsx     │ 待铺货池                            │
  └────────────────────────────┴─────────────────────────────┴─────────────────────────────────────┘

  导航集成（修改 frontend/src/app/jvlang/layout.tsx）：

  // 修改 layout.tsx 顶部
  import { LayoutDashboard, ListTodo, Download, Users, LogOut, Monitor, Key, Sparkles } from "lucide-react";

  const jvlangNavs = [
    { href: "/jvlang", label: "任务管理", icon: ListTodo },
    { href: "/jvlang/dashboard", label: "仪表盘", icon: LayoutDashboard },
    { href: "/jvlang/selection", label: "AI 选品", icon: Sparkles },  // ← 新增
    { href: "/jvlang/accounts", label: "账号管理", icon: Key },
  ];

  7.2 页面结构图

  flowchart TD
      NAV["顶部导航 (现有)<br/>任务管理 | 仪表盘 | AI 选品 | 账号管理 | 设备 | 用户"]
      NAV --> SEL["/jvlang/selection<br/>选品任务列表 + 待铺货池入口"]
      SEL --> NEW["/jvlang/selection/new<br/>新建选品任务"]
      SEL --> DETAIL["/jvlang/selection/[taskId]<br/>任务详情 + 候选卡片网格"]
      SEL --> POOL["/jvlang/selection/pool<br/>待铺货池"]

      NEW --> CFORM["TaskForm<br/>4 步表单：<br/>1. 平台选择<br/>2. 性别<br/>3. 年龄段<br/>4. 策略"]

      DETAIL --> PROGRESS["进度条<br/>(任务进行中显示)"]
      DETAIL --> GRID["候选卡片网格 4 列<br/>20 个 CandidateCard"]
      GRID --> CARD["CandidateCard<br/>主图+总分+verdict+价格<br/>核心标签（蓝海/源头工厂/合规）"]
      CARD -.点击.-> MODAL["CandidateDetailModal<br/>深度分析弹窗：<br/>- 商品大图轮播<br/>- 8
  维雷达图（DimensionRadar）<br/>- 利润链路条形图（ProfitFlowChart）<br/>- 趋势小图（TrendMiniChart）<br/>- AI
  推荐理由全文<br/>- 优势 / 风险标签<br/>- '挑入待铺货池' 按钮"]

      POOL --> POOLLIST["PendingPoolList<br/>分 Tab：全部 / 数据待补 / 已铺货"]
      POOLLIST --> POOLITEM["PoolItem<br/>商品行 + 状态徽章 + 操作按钮"]
      POOLITEM -.触发铺货.-> EXIST["跳转到现有铺货任务页"]

  7.3 选品任务创建表单设计

  字段：

  ┌──────────┬──────────────────────────────────────────────────┬─────────────┐
  │   字段   │                       控件                       │    校验     │
  ├──────────┼──────────────────────────────────────────────────┼─────────────┤
  │ 平台     │ 多选标签（chips）+ "全选/全不选"按钮             │ 至少选 1 个 │
  ├──────────┼──────────────────────────────────────────────────┼─────────────┤
  │ 性别     │ 三选单选（男/女/通用）                           │ 必选        │
  ├──────────┼──────────────────────────────────────────────────┼─────────────┤
  │ 年龄段   │ 二选单选（小童 0-7 / 大童 8-14）                 │ 必选        │
  ├──────────┼──────────────────────────────────────────────────┼─────────────┤
  │ 选品策略 │ 卡片式单选（5 选 1，每张卡含图标 + 名称 + 描述） │ 必选        │
  └──────────┴──────────────────────────────────────────────────┴─────────────┘

  交互：
  - 提交时禁用按钮 + 显示 spinner（防双击）
  - 成功后自动跳到 /jvlang/selection/[taskId] 详情页（开始轮询）
  - 失败按钮恢复，toast 错误提示
  - 用户当前已有 ≥ 3 个 in-flight 任务时，提交按钮置灰，提示"请等其它任务完成"

  TSX 骨架（components/jvlang/selection/TaskForm.tsx）：

  "use client";

  import { useState } from "react";
  import { useRouter } from "next/navigation";
  import { Sparkles, TrendingUp, Compass, Coins, Calendar, Sprout } from "lucide-react";
  import { toast } from "sonner";
  import { jvlangCreateSelectionTask, type SelectionStrategy } from "@/lib/jvlang-api";

  const PLATFORMS = [
    { code: "3e3e",  label: "3e3e" },
    { code: "1688",  label: "1688" },
    { code: "tmall", label: "天猫" },
    { code: "taobao", label: "淘宝" },
    { code: "pdd",   label: "拼多多" },
    { code: "douyin",label: "抖店" },
    { code: "xhs",   label: "小红书" },
    { code: "chanmama", label: "蝉妈妈榜" },
  ];

  const STRATEGIES: { value: SelectionStrategy; label: string; desc: string; icon: any }[] = [
    { value: "trend",       label: "趋势动能", desc: "抓正在快速上升的爆品",       icon: TrendingUp },
    { value: "blue_ocean",  label: "蓝海发现", desc: "竞争未饱和的潜力品",         icon: Compass },
    { value: "profit",      label: "高利润优先", desc: "利润空间大，能抗降价",      icon: Coins },
    { value: "season",      label: "季节卡位", desc: "当前季节窗口的爆款",         icon: Calendar },
    { value: "new_arrival", label: "新品发现", desc: "14 天内上架且有潜力的款",   icon: Sprout },
  ];

  export function SelectionTaskForm() {
    const router = useRouter();
    const [platforms, setPlatforms] = useState<string[]>([]);
    const [gender, setGender] = useState<"male" | "female" | "unisex">("unisex");
    const [ageSegment, setAgeSegment] = useState<"xiao" | "da">("xiao");
    const [strategy, setStrategy] = useState<SelectionStrategy>("blue_ocean");
    const [submitting, setSubmitting] = useState(false);

    const togglePlatform = (code: string) => {
      setPlatforms(prev =>
        prev.includes(code) ? prev.filter(c => c !== code) : [...prev, code]
      );
    };
    const selectAll = () => setPlatforms(PLATFORMS.map(p => p.code));
    const clearAll  = () => setPlatforms([]);

    const submit = async () => {
      if (platforms.length === 0) { toast.error("至少选 1 个平台"); return; }
      setSubmitting(true);
      try {
        const { data } = await jvlangCreateSelectionTask({
          platforms, gender, age_segment: ageSegment, strategy,
        });
        router.push(`/jvlang/selection/${data.task_id}`);
      } catch (e: any) {
        toast.error(e.message || "创建失败");
        setSubmitting(false);
      }
    };

    return (
      <div className="max-w-3xl mx-auto px-5 py-8 space-y-8">
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <Sparkles className="w-6 h-6 text-[#4158d0]" />
          新建选品任务
        </h1>

        {/* 平台选择 */}
        <section>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold">数据源平台</h2>
            <div className="flex gap-2 text-xs">
              <button onClick={selectAll} className="text-[#4158d0] hover:underline">全选</button>
              <button onClick={clearAll}  className="text-neutral-400 hover:underline">清空</button>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {PLATFORMS.map(p => {
              const on = platforms.includes(p.code);
              return (
                <button
                  key={p.code}
                  onClick={() => togglePlatform(p.code)}
                  className={`px-3 py-1.5 rounded-xl text-sm font-medium transition ${
                    on
                      ? "bg-[#4158d0] text-white shadow"
                      : "bg-white border border-[rgba(199,210,254,0.5)] text-neutral-600
  hover:bg-[rgba(65,88,208,0.06)]"
                  }`}
                >
                  {p.label}
                </button>
              );
            })}
          </div>
        </section>

        {/* 性别 */}
        <section>
          <h2 className="text-sm font-bold mb-3">性别</h2>
          <div className="flex gap-2">
            {[
              { v: "male",    l: "男童" },
              { v: "female",  l: "女童" },
              { v: "unisex",  l: "通用" },
            ].map(opt => (
              <button
                key={opt.v}
                onClick={() => setGender(opt.v as any)}
                className={`flex-1 py-3 rounded-xl text-sm font-bold border transition ${
                  gender === opt.v
                    ? "bg-[#4158d0] text-white border-transparent"
                    : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"
                }`}
              >
                {opt.l}
              </button>
            ))}
          </div>
        </section>

        {/* 年龄段 */}
        <section>
          <h2 className="text-sm font-bold mb-3">年龄段</h2>
          <div className="flex gap-2">
            {[
              { v: "xiao", l: "小童", sub: "0-7 岁" },
              { v: "da",   l: "大童", sub: "8-14 岁" },
            ].map(opt => (
              <button
                key={opt.v}
                onClick={() => setAgeSegment(opt.v as any)}
                className={`flex-1 py-4 rounded-xl border transition ${
                  ageSegment === opt.v
                    ? "bg-[#4158d0] text-white border-transparent"
                    : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"
                }`}
              >
                <div className="text-base font-bold">{opt.l}</div>
                <div className="text-xs opacity-80">{opt.sub}</div>
              </button>
            ))}
          </div>
        </section>

        {/* 策略卡片 */}
        <section>
          <h2 className="text-sm font-bold mb-3">选品策略</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {STRATEGIES.map(s => {
              const on = strategy === s.value;
              const Icon = s.icon;
              return (
                <button
                  key={s.value}
                  onClick={() => setStrategy(s.value)}
                  className={`text-left p-4 rounded-xl border transition ${
                    on
                      ? "bg-[#4158d0] text-white border-transparent shadow-md"
                      : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-700 hover:bg-[rgba(65,88,208,0.06)]"
                  }`}
                >
                  <Icon className="w-5 h-5 mb-2" />
                  <div className="font-bold mb-1">{s.label}</div>
                  <div className={`text-xs ${on ? "text-white/80" : "text-neutral-500"}`}>{s.desc}</div>
                </button>
              );
            })}
          </div>
        </section>

        {/* 提交 */}
        <div className="pt-4">
          <button
            onClick={submit}
            disabled={submitting || platforms.length === 0}
            className="w-full py-3 rounded-xl bg-[#4158d0] text-white font-bold text-base disabled:opacity-50
  disabled:cursor-not-allowed hover:bg-[#3548b8] transition"
          >
            {submitting ? "正在创建任务…" : "开始 AI 选品（约 2-3 分钟）"}
          </button>
          <p className="mt-2 text-xs text-neutral-500 text-center">
            系统会从你选的平台抓 ~200 个候选，AI 评分后筛 top 20 给你
          </p>
        </div>
      </div>
    );
  }

  7.4 商品卡组件详细设计

  7.4.1 候选卡片（网格中显示）

  视觉规格：
  - 卡片宽度：自适应 4 列（每列 280px+），手机 1 列
  - 卡片高度：固定 380px
  - 主图：上半部 220x220 居中
  - 标题：单行省略
  - 总分 + verdict 徽章：左下角
  - 价格：右下角（货源价 + 终端价）
  - 标签条：3 个核心标签（蓝海/工厂/合规）

  // components/jvlang/selection/CandidateCard.tsx
  import { Sparkles, Factory, ShieldCheck, TrendingUp, Compass, AlertTriangle } from "lucide-react";
  import type { CandidateSummary } from "@/lib/jvlang-api";

  const VERDICT_STYLE: Record<string, string> = {
    "强推":   "bg-[#c850c0] text-white",
    "推荐":   "bg-[#4158d0] text-white",
    "可选":   "bg-amber-500 text-white",
    "不推荐": "bg-neutral-300 text-neutral-700",
  };

  export function CandidateCard({ c, rank, onOpen }: {
    c: CandidateSummary;
    rank: number;
    onOpen: () => void;
  }) {
    const tags: { icon: any; text: string }[] = [];
    if (c.dimensions_summary.blue_ocean >= 80)        tags.push({ icon: Compass,     text: "蓝海" });
    if (c.dimensions_summary.supply_stability >= 85)  tags.push({ icon: Factory,     text: c.snapshot.industry_belt ||
  "源头工厂" });
    if (c.dimensions_summary.compliance_safety >= 80) tags.push({ icon: ShieldCheck, text: `${c.snapshot.safety_class}
  类合规` });
    if (c.dimensions_summary.trend_momentum >= 80)    tags.push({ icon: TrendingUp,  text: "高动能" });
    if (c.key_warnings.length > 0)                    tags.push({ icon: AlertTriangle, text: "有风险" });

    const profit = c.snapshot.cost_price && c.snapshot.sale_price
      ? (((c.snapshot.sale_price - c.snapshot.cost_price) / c.snapshot.sale_price) * 100).toFixed(0) + "%"
      : "—";

    return (
      <button
        onClick={onOpen}
        className="group relative bg-white rounded-2xl border border-[rgba(199,210,254,0.5)] hover:border-[#4158d0]
  hover:shadow-lg transition overflow-hidden text-left h-[380px] flex flex-col"
      >
        <div className="absolute top-2 left-2 w-7 h-7 rounded-full bg-white/90 backdrop-blur text-xs font-bold flex
  items-center justify-center shadow z-10">
          #{rank}
        </div>
        <span className={`absolute top-2 right-2 px-2 py-0.5 rounded-full text-[10px] font-bold z-10
  ${VERDICT_STYLE[c.verdict] || VERDICT_STYLE["可选"]}`}>
          {c.verdict}
        </span>

        <div className="h-[220px] bg-neutral-50 flex items-center justify-center overflow-hidden">
          <img
            src={c.snapshot.main_image_oss_url || c.snapshot.main_image_url}
            alt={c.snapshot.title}
            className="w-full h-full object-cover group-hover:scale-105 transition"
            loading="lazy"
          />
        </div>

        <div className="flex-1 p-3 flex flex-col gap-2">
          <h3 className="text-sm font-bold line-clamp-2 leading-snug">{c.snapshot.title}</h3>

          <div className="flex flex-wrap gap-1">
            {tags.slice(0, 3).map((t, i) => {
              const Icon = t.icon;
              return (
                <span key={i} className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[rgba(65,88,208,0.08)]
  text-[#4158d0] text-[10px] font-medium">
                  <Icon className="w-3 h-3" /> {t.text}
                </span>
              );
            })}
          </div>

          <div className="mt-auto flex items-end justify-between">
            <div className="flex items-center gap-1">
              <Sparkles className="w-4 h-4 text-[#4158d0]" />
              <span className="text-xl font-bold text-[#4158d0]">{c.total_score.toFixed(0)}</span>
              <span className="text-xs text-neutral-400">分</span>
            </div>
            <div className="text-right text-xs">
              <div className="text-neutral-400 line-through">¥{c.snapshot.cost_price?.toFixed(2) || "—"}</div>
              <div className="text-neutral-700 font-bold text-base">¥{c.snapshot.sale_price?.toFixed(2) ||
  c.snapshot.estimated_price?.toFixed(2) || "—"}</div>
              <div className="text-emerald-600 text-[10px]">毛利 {profit}</div>
            </div>
          </div>
        </div>
      </button>
    );
  }

  7.4.2 深度分析弹窗

  结构（左右分栏）：

  ┌─────────────────────────────────────────────────────────────┐
  │ ✕                                                           │
  │ ┌───────────────┐  ┌─────────────────────────────────────┐  │
  │ │ 主图轮播       │  │ 标题 + #排名 + 总分大数字 + verdict │  │
  │ │ (4-5 张 SKU 图)│  │ 价格条：货源 → 终端 → 净利润        │  │
  │ │                │  │ 核心标签                            │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── 8 维雷达图（含每维分数）    │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── 利润链路条形图              │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── 30 天销量趋势小图           │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── AI 推荐理由（150-300 字）   │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── 优势标签 / 风险标签          │  │
  │ │                │  │                                     │  │
  │ │                │  │ ─────── 8 维细节展开（每维 ai_note）│  │
  │ │                │  │                                     │  │
  │ │                │  │ [ 查看源页面 ] [ 加入待铺货池 ]     │  │
  │ └───────────────┘  └─────────────────────────────────────┘  │
  └─────────────────────────────────────────────────────────────┘

  TSX 骨架（components/jvlang/selection/CandidateDetailModal.tsx）：

  "use client";
  import { useEffect, useState } from "react";
  import { X, ExternalLink, Plus, Check, Sparkles, AlertTriangle, ThumbsUp } from "lucide-react";
  import { jvlangFetchCandidate, jvlangPickCandidate, type CandidateDetail } from "@/lib/jvlang-api";
  import { toast } from "sonner";
  import { DimensionRadar } from "./DimensionRadar";
  import { ProfitFlowChart } from "./ProfitFlowChart";
  import { TrendMiniChart } from "./TrendMiniChart";

  export function CandidateDetailModal({
    candidateId, onClose, onPicked,
  }: {
    candidateId: number;
    onClose: () => void;
    onPicked: (pickId: number) => void;
  }) {
    const [detail, setDetail] = useState<CandidateDetail | null>(null);
    const [picking, setPicking] = useState(false);

    useEffect(() => {
      jvlangFetchCandidate(candidateId).then(r => setDetail(r.data));
    }, [candidateId]);

    if (!detail) {
      return <ModalShell onClose={onClose}><div className="p-12 text-center
  text-neutral-400">加载中…</div></ModalShell>;
    }

    const pick = async () => {
      setPicking(true);
      try {
        const { data } = await jvlangPickCandidate({ candidate_id: candidateId });
        toast.success("已加入待铺货池");
        onPicked(data.pick_id);
      } catch (e: any) {
        toast.error(e.message || "加入失败");
      } finally { setPicking(false); }
    };

    const d = detail.dimensions;
    const profitMargin = d.profit_potential.breakdown.profit_margin;

    return (
      <ModalShell onClose={onClose}>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 p-6 max-h-[90vh] overflow-y-auto">
          {/* 左：图片 */}
          <div className="space-y-2">
            <div className="aspect-square rounded-xl bg-neutral-50 overflow-hidden">
              <img src={detail.snapshot.main_image_oss_url} alt={detail.snapshot.title} className="w-full h-full
  object-cover" />
            </div>
            <div className="grid grid-cols-4 gap-2">
              {(detail.snapshot.sku_image_urls || []).slice(0, 8).map((u, i) => (
                <div key={i} className="aspect-square rounded-lg bg-neutral-50 overflow-hidden">
                  <img src={u} alt="" className="w-full h-full object-cover" />
                </div>
              ))}
            </div>
          </div>

          {/* 右：分析 */}
          <div className="space-y-5">
            {/* 标题区 */}
            <div>
              <div className="flex items-start justify-between gap-2 mb-2">
                <span className="text-xs text-neutral-400">#{detail.rank}</span>
                <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-[#c850c0]
  text-white">{detail.verdict}</span>
              </div>
              <h2 className="text-lg font-bold leading-snug">{detail.snapshot.title}</h2>
              <div className="mt-2 flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-[#4158d0]" />
                <span className="text-3xl font-bold text-[#4158d0]">{detail.total_score.toFixed(1)}</span>
                <span className="text-sm text-neutral-400">/ 100</span>
              </div>
            </div>

            {/* 价格条 */}
            <div className="bg-neutral-50 rounded-xl p-3 grid grid-cols-3 gap-2 text-center">
              <div>
                <div className="text-[10px] text-neutral-400">货源价</div>
                <div className="text-base font-bold text-neutral-600">¥{detail.snapshot.cost_price?.toFixed(2)}</div>
              </div>
              <div>
                <div className="text-[10px] text-neutral-400">建议终端价</div>
                <div className="text-base font-bold text-[#4158d0]">¥{(detail.snapshot.sale_price ??
  detail.snapshot.estimated_price)?.toFixed(2)}</div>
              </div>
              <div>
                <div className="text-[10px] text-neutral-400">单件净利</div>
                <div className="text-base font-bold
  text-emerald-600">¥{d.profit_potential.breakdown.net_profit.toFixed(2)}（{(profitMargin * 100).toFixed(1)}%）</div>
              </div>
            </div>

            {/* 雷达图 */}
            <Section title="8 维评分">
              <DimensionRadar dimensions={d} />
            </Section>

            {/* 利润链路 */}
            <Section title="利润全链路">
              <ProfitFlowChart breakdown={d.profit_potential.breakdown} />
            </Section>

            {/* 趋势小图 */}
            {d.trend_momentum.trend_chart_data?.length > 0 && (
              <Section title="30 天销量趋势">
                <TrendMiniChart data={d.trend_momentum.trend_chart_data} />
              </Section>
            )}

            {/* AI 推荐理由 */}
            <Section title="AI 推荐理由" icon={<Sparkles className="w-4 h-4 text-[#4158d0]" />}>
              <p className="text-sm text-neutral-700 leading-relaxed">{detail.ai_reasoning}</p>
            </Section>

            {/* 优势 / 风险 */}
            <div className="grid grid-cols-2 gap-3">
              <div className="bg-emerald-50 rounded-xl p-3">
                <div className="flex items-center gap-1 mb-2 text-xs font-bold text-emerald-700">
                  <ThumbsUp className="w-3.5 h-3.5" /> 优势
                </div>
                <ul className="space-y-1 text-xs text-emerald-900">
                  {detail.key_strengths.map((s, i) => <li key={i}>• {s}</li>)}
                </ul>
              </div>
              <div className="bg-amber-50 rounded-xl p-3">
                <div className="flex items-center gap-1 mb-2 text-xs font-bold text-amber-700">
                  <AlertTriangle className="w-3.5 h-3.5" /> 风险点
                </div>
                <ul className="space-y-1 text-xs text-amber-900">
                  {detail.key_warnings.length === 0 && <li className="text-amber-500">— 无明显风险 —</li>}
                  {detail.key_warnings.map((s, i) => <li key={i}>• {s}</li>)}
                </ul>
              </div>
            </div>

            {/* 8 维详情列表 */}
            <Section title="维度详解">
              <div className="space-y-2">
                {Object.entries(d).filter(([k]) => k !== "trend_chart_data" && k !== "profit_breakdown").map(([key,
  val]: any) => (
                  <div key={key} className="flex items-start gap-3 text-xs">
                    <div className="w-20 shrink-0 font-bold">{DIM_LABEL[key]}</div>
                    <div className="w-12 shrink-0 text-right tabular-nums">{val.score}/100</div>
                    <div className="flex-1 text-neutral-600">
                      <div>{val.explanation}</div>
                      {val.ai_note && <div className="text-[#4158d0] mt-0.5">💡 {val.ai_note}</div>}
                    </div>
                  </div>
                ))}
              </div>
            </Section>

            {/* 操作按钮 */}
            <div className="flex gap-3 pt-2 border-t border-neutral-100">
              <a
                href={detail.snapshot.source_url}
                target="_blank"
                rel="noopener"
                className="flex-1 py-2.5 rounded-xl border border-neutral-200 text-sm text-neutral-600 font-medium
  text-center hover:bg-neutral-50 inline-flex items-center justify-center gap-1.5"
              >
                <ExternalLink className="w-4 h-4" /> 查看源页面
              </a>
              <button
                onClick={pick}
                disabled={picking || detail.is_picked}
                className="flex-1 py-2.5 rounded-xl bg-[#4158d0] text-white text-sm font-bold disabled:opacity-50
  hover:bg-[#3548b8] inline-flex items-center justify-center gap-1.5"
              >
                {detail.is_picked
                  ? <><Check className="w-4 h-4" /> 已在待铺货池</>
                  : picking
                  ? "加入中…"
                  : <><Plus className="w-4 h-4" /> 加入待铺货池</>}
              </button>
            </div>
          </div>
        </div>
      </ModalShell>
    );
  }

  const DIM_LABEL: Record<string, string> = {
    trend_momentum:    "趋势动能",
    blue_ocean:        "蓝海值",
    season_fit:        "季节适配",
    profit_potential:  "利润空间",
    compliance_safety: "童装合规",
    audience_match:    "受众匹配",
    return_risk:       "退货风险",
    supply_stability:  "货源稳定",
  };

  function Section({ title, icon, children }: { title: string; icon?: React.ReactNode; children: React.ReactNode }) {
    return (
      <div>
        <div className="flex items-center gap-1.5 mb-2 text-xs font-bold text-neutral-500 uppercase tracking-wider">
          {icon} {title}
        </div>
        {children}
      </div>
    );
  }

  function ModalShell({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
    return (
      <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4"
  onClick={onClose}>
        <div className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl relative" onClick={e => e.stopPropagation()}>
          <button onClick={onClose} className="absolute top-3 right-3 z-10 w-8 h-8 rounded-full bg-white/80
  hover:bg-neutral-100 flex items-center justify-center">
            <X className="w-5 h-5" />
          </button>
          {children}
        </div>
      </div>
    );
  }

  7.4.3 雷达图组件

  // components/jvlang/selection/DimensionRadar.tsx
  "use client";
  import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer } from "recharts";

  const DIM_LABELS: { key: string; label: string }[] = [
    { key: "trend_momentum",    label: "趋势" },
    { key: "blue_ocean",        label: "蓝海" },
    { key: "season_fit",        label: "季节" },
    { key: "profit_potential",  label: "利润" },
    { key: "compliance_safety", label: "合规" },
    { key: "audience_match",    label: "受众" },
    { key: "return_risk",       label: "退货" },
    { key: "supply_stability",  label: "货源" },
  ];

  export function DimensionRadar({ dimensions }: { dimensions: any }) {
    const data = DIM_LABELS.map(d => ({
      label: d.label,
      score: dimensions[d.key]?.score ?? 0,
    }));

    return (
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <RadarChart data={data} cx="50%" cy="50%" outerRadius="80%">
            <PolarGrid stroke="#e0e7ff" />
            <PolarAngleAxis dataKey="label" tick={{ fontSize: 11, fill: "#4158d0" }} />
            <PolarRadiusAxis angle={90} domain={[0, 100]} tick={{ fontSize: 9, fill: "#9ca3af" }} />
            <Radar name="评分" dataKey="score" stroke="#4158d0" fill="#4158d0" fillOpacity={0.35} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
    );
  }

  7.4.4 利润链路条形图

  // components/jvlang/selection/ProfitFlowChart.tsx
  "use client";
  import { Bar, BarChart, XAxis, YAxis, ResponsiveContainer, Cell, LabelList } from "recharts";

  export function ProfitFlowChart({ breakdown }: { breakdown: any }) {
    const data = [
      { label: "终端价",     value: breakdown.sale_price,           color: "#4158d0" },
      { label: "− 货源价",    value: -breakdown.cost_price,          color: "#94a3b8" },
      { label: "− 平台佣金",  value: -breakdown.platform_fee,        color: "#94a3b8" },
      { label: "− 支付费",    value: -breakdown.payment_fee,         color: "#94a3b8" },
      { label: "− 运费",      value: -breakdown.shipping_cost,       color: "#94a3b8" },
      { label: "− 退货损耗",  value: -(breakdown.return_shipping_loss + breakdown.return_pack_loss), color: "#ef4444" },
      { label: "= 净利润",    value: breakdown.net_profit,           color: "#10b981" },
    ];

    return (
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 70, right: 30, top: 5, bottom: 5 }}>
            <XAxis type="number" hide />
            <YAxis type="category" dataKey="label" tick={{ fontSize: 11, fill: "#4b5563" }} />
            <Bar dataKey="value" radius={[4, 4, 4, 4]}>
              {data.map((d, i) => <Cell key={i} fill={d.color} />)}
              <LabelList dataKey="value" position="right" formatter={(v: number) => `¥${v.toFixed(2)}`} style={{
  fontSize: 11, fill: "#374151" }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    );
  }

  7.4.5 趋势小图

  // components/jvlang/selection/TrendMiniChart.tsx
  "use client";
  import { Area, AreaChart, ResponsiveContainer, XAxis, YAxis, Tooltip } from "recharts";

  export function TrendMiniChart({ data }: { data: { date: string; sales: number }[] }) {
    return (
      <div className="h-32">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data}>
            <defs>
              <linearGradient id="trendGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#4158d0" stopOpacity={0.4} />
                <stop offset="100%" stopColor="#4158d0" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#9ca3af" }} tickFormatter={(s) => s.slice(5)} />
            <YAxis tick={{ fontSize: 10, fill: "#9ca3af" }} />
            <Tooltip contentStyle={{ fontSize: 11, borderRadius: 8 }} />
            <Area type="monotone" dataKey="sales" stroke="#4158d0" strokeWidth={2} fill="url(#trendGrad)" />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    );
  }

  7.5 任务详情页（含进度轮询）

  // app/jvlang/selection/[taskId]/page.tsx
  "use client";
  import { useEffect, useState, useCallback } from "react";
  import { useParams } from "next/navigation";
  import { jvlangFetchTask, jvlangFetchTaskCandidates, type SelectionTask, type CandidateSummary } from
  "@/lib/jvlang-api";
  import { CandidateCard } from "@/components/jvlang/selection/CandidateCard";
  import { CandidateDetailModal } from "@/components/jvlang/selection/CandidateDetailModal";

  const POLLING_STATES = ["pending", "crawling", "scoring", "llm_analyzing"];

  export default function SelectionTaskDetailPage() {
    const params = useParams();
    const taskId = Number(params.taskId);
    const [task, setTask] = useState<SelectionTask | null>(null);
    const [candidates, setCandidates] = useState<CandidateSummary[]>([]);
    const [openCandidate, setOpenCandidate] = useState<number | null>(null);

    const fetchAll = useCallback(async () => {
      const t = await jvlangFetchTask(taskId);
      setTask(t.data);
      if (t.data.status === "done" || t.data.status === "partial") {
        const c = await jvlangFetchTaskCandidates(taskId);
        setCandidates(c.data.items);
      }
    }, [taskId]);

    useEffect(() => { fetchAll(); }, [fetchAll]);

    useEffect(() => {
      if (!task || !POLLING_STATES.includes(task.status)) return;
      const id = setInterval(fetchAll, 5000);
      return () => clearInterval(id);
    }, [task, fetchAll]);

    if (!task) return <div className="p-8 text-center text-neutral-400">加载中…</div>;

    const isRunning = POLLING_STATES.includes(task.status);

    return (
      <div className="h-full overflow-y-auto">
        <div className="max-w-7xl mx-auto px-5 py-6 space-y-6">
          {/* 任务头 */}
          <div className="flex items-start justify-between gap-4">
            <div>
              <h1 className="text-xl font-bold">选品任务 #{task.id}</h1>
              <div className="mt-1 flex flex-wrap gap-2 text-xs text-neutral-500">
                <span>策略：{task.strategy_label}</span>
                <span>性别：{task.gender}</span>
                <span>年龄：{task.age_segment === "xiao" ? "小童" : "大童"}</span>
                <span>平台：{task.platforms.join("、")}</span>
              </div>
            </div>
            <StatusBadge status={task.status} />
          </div>

          {/* 进度条 */}
          {isRunning && (
            <div className="bg-white rounded-xl border border-[rgba(199,210,254,0.5)] p-4">
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-bold">{task.progress_stage || task.status}</span>
                <span className="text-sm text-[#4158d0]">{task.progress_pct}%</span>
              </div>
              <div className="h-2 bg-neutral-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-[#4158d0] to-[#c850c0] transition-all"
                  style={{ width: `${task.progress_pct}%` }}
                />
              </div>
              <div className="mt-3 grid grid-cols-4 gap-2 text-[10px] text-neutral-500">
                <div>原始抓取 {task.candidates_raw_count}</div>
                <div>去重后 {task.candidates_after_dedup}</div>
                <div>过滤后 {task.candidates_after_filter}</div>
                <div>top {task.candidates_top_n}</div>
              </div>
            </div>
          )}

          {/* 数据源覆盖警告 */}
          {task.sources_failed.length > 0 && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl px-4 py-3 text-sm text-amber-800">
              ⚠ 部分数据源未成功：{task.sources_failed.join("、")}（仍按可用数据出结果）
            </div>
          )}

          {/* 候选网格 */}
          {candidates.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {candidates.map((c, i) => (
                <CandidateCard key={c.candidate_id} c={c} rank={i + 1} onOpen={() => setOpenCandidate(c.candidate_id)}
  />
              ))}
            </div>
          )}

          {(task.status === "done" || task.status === "partial") && candidates.length === 0 && (
            <div className="py-16 text-center text-neutral-400">
              <p>本次任务没有产出符合质量要求的候选。</p>
              <p className="text-xs mt-2">建议：换个策略，或扩大平台选择，或换个季节关键词</p>
            </div>
          )}
        </div>

        {openCandidate !== null && (
          <CandidateDetailModal
            candidateId={openCandidate}
            onClose={() => setOpenCandidate(null)}
            onPicked={() => { setOpenCandidate(null); fetchAll(); }}
          />
        )}
      </div>
    );
  }

  function StatusBadge({ status }: { status: string }) {
    const map: Record<string, { label: string; cls: string }> = {
      pending:        { label: "排队中",     cls: "bg-neutral-200 text-neutral-700" },
      crawling:       { label: "采集数据中", cls: "bg-blue-100 text-blue-700" },
      scoring:        { label: "规则评分中", cls: "bg-blue-100 text-blue-700" },
      llm_analyzing:  { label: "AI 分析中",  cls: "bg-purple-100 text-purple-700" },
      done:           { label: "已完成",     cls: "bg-emerald-100 text-emerald-700" },
      partial:        { label: "部分完成",   cls: "bg-amber-100 text-amber-700" },
      failed:         { label: "失败",       cls: "bg-red-100 text-red-700" },
    };
    const m = map[status] || map.pending;
    return <span className={`px-2 py-1 rounded-full text-xs font-bold ${m.cls}`}>{m.label}</span>;
  }

  7.6 待铺货池页面

  // app/jvlang/selection/pool/page.tsx
  "use client";
  import { useEffect, useState } from "react";
  import { jvlangFetchPicks, jvlangRefetchPick, jvlangTriggerListing, type Pick } from "@/lib/jvlang-api";
  import { Sparkles, ExternalLink, RefreshCw, Send, Trash2 } from "lucide-react";
  import { toast } from "sonner";

  const TABS = [
    { value: "all",       label: "全部" },
    { value: "picked",    label: "数据完整" },
    { value: "details_pending", label: "待补数据" },
    { value: "listing_triggered", label: "已铺货" },
  ];

  export default function PoolPage() {
    const [tab, setTab] = useState("all");
    const [items, setItems] = useState<Pick[]>([]);
    const [loading, setLoading] = useState(true);

    const reload = async () => {
      setLoading(true);
      const params = tab === "all" ? {} : { status: tab };
      const r = await jvlangFetchPicks(params);
      setItems(r.data.items);
      setLoading(false);
    };

    useEffect(() => { reload(); }, [tab]);

    const refetch = async (pickId: number) => {
      await jvlangRefetchPick(pickId);
      toast.success("已发起补抓，30 秒后刷新");
      setTimeout(reload, 30000);
    };

    const triggerListing = async (pickId: number) => {
      // 跳到现有铺货任务创建页，预填 product_id
      window.location.href = `/jvlang?from_pick=${pickId}`;
    };

    return (
      <div className="h-full overflow-y-auto">
        <div className="max-w-7xl mx-auto px-5 py-6">
          <h1 className="text-xl font-bold mb-4">待铺货池</h1>

          <div className="flex gap-2 mb-4 border-b border-neutral-200">
            {TABS.map(t => (
              <button
                key={t.value}
                onClick={() => setTab(t.value)}
                className={`px-3 py-2 text-sm font-medium border-b-2 -mb-px transition ${
                  tab === t.value ? "border-[#4158d0] text-[#4158d0]" : "border-transparent text-neutral-500
  hover:text-neutral-700"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {loading ? (
            <div className="py-16 text-center text-neutral-400">加载中…</div>
          ) : items.length === 0 ? (
            <div className="py-16 text-center text-neutral-400">这里还没有商品。去 <a className="text-[#4158d0]"
  href="/jvlang/selection">AI 选品</a> 挑几个吧。</div>
          ) : (
            <div className="space-y-2">
              {items.map(p => (
                <div key={p.pick_id} className="bg-white border border-[rgba(199,210,254,0.5)] rounded-xl p-3 flex
  items-center gap-4">
                  <img src={p.snapshot_main_image} alt="" className="w-16 h-16 rounded-lg object-cover" />
                  <div className="flex-1">
                    <h3 className="text-sm font-bold line-clamp-1">{p.snapshot_title}</h3>
                    <div className="mt-1 flex items-center gap-3 text-xs text-neutral-500">
                      <span className="inline-flex items-center gap-1"><Sparkles className="w-3 h-3 text-[#4158d0]" />
  {p.snapshot_total_score?.toFixed(0)} 分</span>
                      <span>¥{p.snapshot_sale_price?.toFixed(2)}</span>
                      <span>策略：{p.task_strategy}</span>
                      {p.needs_detail_fetch && <span className="text-amber-600">⚠ 数据待补</span>}
                    </div>
                  </div>
                  <div className="flex gap-1">
                    {p.needs_detail_fetch && (
                      <button onClick={() => refetch(p.pick_id)} className="px-2 py-1.5 rounded-lg text-xs border
  hover:bg-neutral-50 inline-flex items-center gap-1">
                        <RefreshCw className="w-3 h-3" /> 补抓
                      </button>
                    )}
                    <button onClick={() => triggerListing(p.pick_id)} className="px-2 py-1.5 rounded-lg text-xs
  bg-[#4158d0] text-white hover:bg-[#3548b8] inline-flex items-center gap-1">
                      <Send className="w-3 h-3" /> 铺货
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  7.7 与现有前端代码的集成方式

  修改文件清单：

  ┌────────────────────────────────────┬─────────────────────────────────────────────────────────────────────────────┐
  │                文件                │                                    改动                                     │
  ├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────┤
  │ frontend/package.json              │ 添加 recharts: ^2.15.0 依赖                                                 │
  ├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────┤
  │ frontend/src/app/jvlang/layout.tsx │ 在 jvlangNavs 加 { href: "/jvlang/selection", label: "AI 选品", icon:       │
  │                                    │ Sparkles }                                                                  │
  ├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────┤
  │ frontend/src/lib/jvlang-api.ts     │ 末尾追加选品相关 API 客户端方法（见 7.8）                                   │
  ├────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────┤
  │ frontend/src/app/jvlang/page.tsx   │ 检测 query string ?from_pick=NN，预填铺货表单的 product_id（最小修改）      │
  └────────────────────────────────────┴─────────────────────────────────────────────────────────────────────────────┘

  新增文件清单（前端共 11 个）：

  frontend/src/app/jvlang/selection/
  ├── page.tsx                      # 任务列表（默认页）
  ├── new/page.tsx                  # 新建任务（壳）
  ├── [taskId]/page.tsx             # 任务详情（含进度轮询）
  └── pool/page.tsx                 # 待铺货池

  frontend/src/components/jvlang/selection/
  ├── TaskForm.tsx                  # 任务表单（已给出骨架）
  ├── TaskList.tsx                  # 任务列表组件
  ├── CandidateCard.tsx             # 候选卡片（已给出骨架）
  ├── CandidateDetailModal.tsx      # 深度分析弹窗（已给出骨架）
  ├── DimensionRadar.tsx            # 8 维雷达图（已给出骨架）
  ├── ProfitFlowChart.tsx           # 利润链路条形图（已给出骨架）
  └── TrendMiniChart.tsx            # 趋势小图（已给出骨架）

  7.8 lib/jvlang-api.ts 追加内容

  // frontend/src/lib/jvlang-api.ts 末尾追加

  // ────────── 选品模块类型 ──────────
  export type SelectionStrategy = "trend" | "blue_ocean" | "profit" | "season" | "new_arrival";

  export interface SelectionTaskCreate {
    platforms: string[];
    gender: "male" | "female" | "unisex";
    age_segment: "xiao" | "da";
    strategy: SelectionStrategy;
  }

  export interface SelectionTask {
    id: number;
    platforms: string[];
    gender: string;
    age_segment: string;
    strategy: SelectionStrategy;
    strategy_label: string;
    status: "pending" | "crawling" | "scoring" | "llm_analyzing" | "done" | "partial" | "failed";
    progress_pct: number;
    progress_stage?: string;
    candidates_raw_count: number;
    candidates_after_dedup: number;
    candidates_after_filter: number;
    candidates_top_n: number;
    sources_attempted: string[];
    sources_succeeded: string[];
    sources_failed: string[];
    llm_total_cost_rmb: number;
    error_msg?: string;
    started_at: string | null;
    finished_at: string | null;
    created_at: string;
  }

  export interface CandidateSnapshot {
    title: string;
    source: string;
    source_item_id: string;
    source_url: string;
    main_image_oss_url: string;
    main_image_url: string;
    sku_image_urls: string[];
    cost_price: number | null;
    sale_price: number | null;
    estimated_price: number | null;
    shop_name: string;
    industry_belt: string;
    season: string;
    safety_class: string;
  }

  export interface CandidateSummary {
    candidate_id: number;
    score_id: number;
    rank: number;
    total_score: number;
    verdict: string;
    snapshot: CandidateSnapshot;
    dimensions_summary: {
      trend_momentum: number;
      blue_ocean: number;
      season_fit: number;
      profit_potential: number;
      compliance_safety: number;
      audience_match: number;
      return_risk: number;
      supply_stability: number;
    };
    key_strengths: string[];
    key_warnings: string[];
    ai_reasoning_brief: string;
  }

  export interface DimensionDetail {
    score: number;
    weight: number;
    raw: Record<string, any>;
    explanation: string;
    ai_note?: string;
    trend_chart_data?: { date: string; sales: number }[];
    breakdown?: {
      sale_price: number;
      cost_price: number;
      platform_fee: number;
      payment_fee: number;
      shipping_cost: number;
      return_shipping_loss: number;
      return_pack_loss: number;
      success_rate: number;
      net_profit: number;
      profit_margin: number;
    };
  }

  export interface CandidateDetail {
    candidate_id: number;
    task_id: number;
    rank: number;
    total_score: number;
    verdict: string;
    snapshot: CandidateSnapshot & {
      sku_image_urls: string[];
      detail_image_urls?: string[];
      cost_price: number | null;
      age_range: string;
      gender: string;
      style: string;
      material: string;
      safety_label: boolean;
      shop_age_years: number;
      shop_fans: number;
      is_factory: boolean;
    };
    dimensions: {
      trend_momentum: DimensionDetail;
      blue_ocean: DimensionDetail;
      season_fit: DimensionDetail;
      profit_potential: DimensionDetail;
      compliance_safety: DimensionDetail;
      audience_match: DimensionDetail;
      return_risk: DimensionDetail;
      supply_stability: DimensionDetail;
    };
    rejection_flags: string[];
    ai_reasoning: string;
    key_strengths: string[];
    key_warnings: string[];
    scorer_model: string;
    scorer_version: string;
    scored_at: string;
    is_picked: boolean;
    pick_id: number | null;
  }

  export interface Pick {
    pick_id: number;
    candidate_id: number;
    product_id: number;
    status: string;
    task_id: number;
    task_strategy: string;
    snapshot_title: string;
    snapshot_main_image: string;
    snapshot_sale_price: number | null;
    snapshot_total_score: number | null;
    needs_detail_fetch: boolean;
    pick_note: string;
    picked_at: string;
    listing_triggered_at: string | null;
  }

  // ────────── 选品模块 API ──────────
  const SEL = `${BASE}/selection`;

  async function fetchJson<T>(url: string, init?: RequestInit): Promise<{ data: T }> {
    const r = await fetch(url, {
      ...init,
      headers: { ...authHeaders(), ...(init?.headers || {}) },
    });
    if (!r.ok) {
      const t = await r.text();
      throw new Error(`${r.status}: ${t}`);
    }
    return { data: await r.json() };
  }

  export const jvlangCreateSelectionTask = (body: SelectionTaskCreate) =>
    fetchJson<{ task_id: number; status: string; estimated_seconds: number; created_at: string }>(`${SEL}/tasks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

  export const jvlangFetchTask = (taskId: number) =>
    fetchJson<SelectionTask>(`${SEL}/tasks/${taskId}`);

  export const jvlangFetchTasks = (params: { status?: string; page?: number; page_size?: number } = {}) => {
    const q = new URLSearchParams(params as any).toString();
    return fetchJson<{ total: number; items: SelectionTask[] }>(`${SEL}/tasks${q ? "?" + q : ""}`);
  };

  export const jvlangDeleteTask = (taskId: number) =>
    fetchJson<{ ok: boolean }>(`${SEL}/tasks/${taskId}`, { method: "DELETE" });

  export const jvlangFetchTaskCandidates = (taskId: number) =>
    fetchJson<{ task_id: number; task_status: string; strategy: string; items: CandidateSummary[]
  }>(`${SEL}/tasks/${taskId}/candidates`);

  export const jvlangFetchCandidate = (candidateId: number) =>
    fetchJson<CandidateDetail>(`${SEL}/candidates/${candidateId}`);

  export const jvlangPickCandidate = (body: { candidate_id: number; pick_note?: string }) =>
    fetchJson<{ pick_id: number; candidate_id: number; product_id: number; status: string; needs_detail_fetch: boolean;
  picked_at: string }>(`${SEL}/picks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

  export const jvlangFetchPicks = (params: { status?: string; page?: number; page_size?: number } = {}) => {
    const q = new URLSearchParams(params as any).toString();
    return fetchJson<{ total: number; items: Pick[] }>(`${SEL}/picks${q ? "?" + q : ""}`);
  };

  export const jvlangDeletePick = (pickId: number) =>
    fetchJson<{ ok: boolean }>(`${SEL}/picks/${pickId}`, { method: "DELETE" });

  export const jvlangRefetchPick = (pickId: number) =>
    fetchJson<{ pick_id: number; status: string; estimated_seconds: number }>(`${SEL}/picks/${pickId}/refetch`, {
  method: "POST" });

  export const jvlangTriggerListing = (pickId: number, body: any) =>
    fetchJson<{ pick_id: number; task_id: number; task_type: string; status: string }>(`${SEL}/picks/${pickId}/listing`,
   {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

  export const jvlangFetchTaxonomy = () =>
    fetchJson<{ categories: string[]; seasons: string[]; age_segments: any[]; strategies: any[]; current_season_hint:
  any }>(`${SEL}/taxonomy`);

  export const jvlangFetchSelectionStats = (rangeDays = 30) =>
    fetchJson<any>(`${SEL}/stats?range=${rangeDays}d`);

  ---
  第 2 部分到此结束。

  剩余章节（8 文件改动清单 + 同事任务清单 / 9 排期 / 10 风险 / 11 成本 / 12 后续）我等你说"继续"再输出。

✻ Cooked for 7m 17s

> 继续

● 童装 AI 选品模块 · 开发执行文档（续 2，完结）

  ---
  8. 文件改动清单

  8.1 新增文件清单（你做 / 2EU55 域）

  后端（21 个新文件）

  backend/jvlang/
  ├── routers/
  │   └── selection.py                              # 选品 REST 端点（13 个接口）
  ├── services/selection/
  │   ├── __init__.py
  │   ├── dispatcher.py                             # 任务调度（云端 + Agent 路由）
  │   ├── crawler_orchestrator.py                   # 爬虫编排（并发 / 串行）
  │   ├── normalizer.py                             # 字段映射 + 去重 + 安全标提取
  │   ├── scorer.py                                 # 8 维规则评分
  │   ├── llm_pipeline.py                           # LLM 综合分析 + 边界二次验证
  │   ├── quality_guard.py                          # 20 个高质量保障
  │   ├── pick_handler.py                           # 待铺货池业务逻辑
  │   ├── pick_refetcher.py                         # 数据补抓
  │   ├── trend_collector.py                        # 趋势时序采集
  │   ├── cost_monitor.py                           # LLM 成本监控
  │   ├── gc.py                                     # 数据清理
  │   ├── cache.py                                  # 进程内缓存（TTL）
  │   ├── season_calc.py                            # 季节适配函数
  │   ├── profit_calc.py                            # 利润链路计算
  │   └── return_risk_calc.py                       # 退货风险综合公式
  ├── ai/
  │   ├── llm_router.py                             # 多模型路由（Doubao/DeepSeek/Qwen-VL）
  │   └── prompts/selection/
  │       ├── __init__.py
  │       ├── common.py                             # 公共 system prompt
  │       ├── trend.py                              # 趋势策略 user prompt 模板
  │       ├── blue_ocean.py
  │       ├── profit.py
  │       ├── season.py
  │       └── new_arrival.py
  └── utils/
      └── image_phash.py                            # 主图感知哈希（去重用）

  前端（11 个新文件）

  frontend/src/
  ├── app/jvlang/selection/
  │   ├── page.tsx                                  # 任务列表 + 待铺货池入口
  │   ├── new/page.tsx                              # 新建任务页（壳，里面渲染 TaskForm）
  │   ├── [taskId]/page.tsx                         # 任务详情 + 候选网格 + 进度轮询
  │   └── pool/page.tsx                             # 待铺货池
  └── components/jvlang/selection/
      ├── TaskForm.tsx                              # 4 步表单
      ├── TaskList.tsx                              # 任务列表
      ├── CandidateCard.tsx                         # 候选卡片
      ├── CandidateDetailModal.tsx                  # 深度分析弹窗
      ├── DimensionRadar.tsx                        # 8 维雷达图
      ├── ProfitFlowChart.tsx                       # 利润链路条形图
      └── TrendMiniChart.tsx                        # 趋势小图

  文档与配置（5 个）

  docs/
  ├── colleague-tasks-selection.md                  # 同事任务清单（章节 8.4 全文）
  └── selection-module.md                           # 模块说明（部署 + 环境变量 + 上线检查）

  backend/
  └── jvlang/services/selection/seed_taxonomy.py    # 童装类目种子数据脚本（也可内联进 database.py）

  scripts/
  └── selection_smoke_test.py                       # 端到端冒烟测试

  .env.example                                      # （修改）追加新环境变量

  8.2 修改文件清单（你做 / 2EU55 域）

  ┌──────────────────────────────────────────────┬──────────┬───────────────────────────────────────────────────────┐
  │                     文件                     │ 改动类型 │                       改动说明                        │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │                                              │          │ 末尾追加 6 个 ORM 类：SelectionTask /                 │
  │ backend/jvlang/models.py                     │ 追加     │ SelectionCandidate / SelectionScore / SelectionTrend  │
  │                                              │          │ / SelectionPick / ChildwearTaxonomy                   │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │                                              │          │ init_db() 末尾调                                      │
  │ backend/jvlang/database.py                   │ 追加     │ _seed_childwear_taxonomy()；_migrate_db()             │
  │                                              │          │ 末尾追加新表索引 DDL                                  │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │                                              │          │ from jvlang.routers import selection +                │
  │ backend/jvlang/router.py                     │ 追加     │ router.include_router(selection.router,               │
  │                                              │          │ prefix="/selection", tags=["jvlang-selection"])       │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │                                              │          │ 末尾加 5 个 @scheduler.scheduled_job                  │
  │ backend/jvlang/services/scheduler_service.py │ 追加     │ 定时任务（trends_daily / trends_realtime /            │
  │                                              │          │ pick_refetch / gc / cost_alert）                      │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ backend/requirements.prod.txt                │ 追加     │ openai>=1.50.0 / imagehash>=4.3.1 / cachetools>=5.3.0 │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │                                              │          │ DOUBAO_API_KEY= / DEEPSEEK_API_KEY= /                 │
  │ backend/.env.example                         │ 追加     │ DASHSCOPE_API_KEY=（已有可保留） /                    │
  │                                              │          │ SELECTION_LLM_DAILY_BUDGET_RMB=50                     │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ frontend/package.json                        │ 追加     │ "recharts": "^2.15.0" 到 dependencies                 │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ frontend/src/app/jvlang/layout.tsx           │ 追加 +   │ 导航数组加 { href: "/jvlang/selection", label: "AI    │
  │                                              │ 修改     │ 选品", icon: Sparkles }；导入 Sparkles                │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ frontend/src/lib/jvlang-api.ts               │ 追加     │ 末尾追加全部选品类型定义和 API 客户端方法（章节 7.8） │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ frontend/src/app/jvlang/page.tsx             │ 小改     │ 检测 ?from_pick=NN query                              │
  │                                              │          │ string，若存在则预填铺货任务的 product_id             │
  ├──────────────────────────────────────────────┼──────────┼───────────────────────────────────────────────────────┤
  │ JOURNAL.md                                   │ 追加     │ 每周收尾时记录开发进度                                │
  └──────────────────────────────────────────────┴──────────┴───────────────────────────────────────────────────────┘

  8.3 同事 jvlang0211 域的改动清单

  ▎ 这是 docs/colleague-tasks-selection.md 的核心摘要，详细文档见 8.4。

  ┌────────────────────────────────────────────┬──────┬────────────────────────────────────────────────┐
  │                    文件                    │ 类型 │                      改动                      │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/3e3e.py             │ 扩展 │ 新增 4 个抓取函数（榜单/搜索/新品流/店铺商品） │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/alibaba_1688.py     │ 新建 │ 1688 完整爬虫（搜索/类目/详情/榜单）           │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/tmall_crawler.py    │ 扩展 │ 加 search_by_keyword() + 销量字段              │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/taobaoasyncio.py    │ 扩展 │ 同上，淘宝 C 店分支                            │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/pinduoduo.py        │ 新建 │ H5 端 + anti_content 注入 + 多账号轮换         │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/douyin.py           │ 新建 │ 抖店选品广场 + a-bogus 注入                    │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/xiaohongshu.py      │ 新建 │ 笔记搜索 + 互动数据 + x-s 注入                 │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/crawler/chanmama.py         │ 新建 │ 免登录榜单 + 已登录态深抓                      │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/login/alibaba_1688_login.py │ 新建 │ 复用淘宝 storage_state 扫码登录                │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/login/pinduoduo_login.py    │ 新建 │ H5 扫码登录                                    │
  ├────────────────────────────────────────────┼──────┼────────────────────────────────────────────────┤
  │ backend/jvlang/agent_main.py               │ 扩展 │ 加 5 个 RPC 方法对应强反爬平台                 │
  └────────────────────────────────────────────┴──────┴────────────────────────────────────────────────┘

  8.4 docs/colleague-tasks-selection.md 全文

  ▎ 这一节的内容直接作为该文件保存（路径：docs/colleague-tasks-selection.md）。

  # AI 选品模块 — jvlang0211 任务清单

  > 本文件由 2EU55 起草，记录 AI 选品模块需要 jvlang0211 完成的爬虫扩展与 Agent RPC 改动。
  > 任何疑问群里讨论。所有新建文件路径都在你（jvlang0211）的专属域，无需协调。
  > 共享文件 `services/crawler_service.py` 如需改动，改前在群里说一声。

  ## 一、统一接口约定

  为了让选品调度器（services/selection/dispatcher.py）能统一对接所有平台，请你写的每个爬虫
  模块都暴露以下标准接口（按 Python module 函数级别）：

  ```python
  # 每个 crawler 模块都要有这 3 个 async 函数

  async def search_for_selection(
      keyword: str | None,
      category: str,             # 童装大类：套装/连衣裙/外套/...
      age_range: str,            # 0-3 / 4-8 / 9-14
      gender: str,               # male / female / unisex
      season: str,               # 春/夏/秋/冬/四季
      limit: int = 50,
  ) -> list[CandidateRaw]:
      """
      选品场景的搜索抓取。返回原始字段的 dict 数组。
      限速、登录态、错误处理都在内部完成。
      返回每条 CandidateRaw 至少含：
          source, source_item_id, source_url, title, main_image_url,
          cost_price 或 sale_price, season（可选）, age_range（可选）,
          shop_name, raw_payload（原始 JSON）
      """

  async def fetch_detail(source_item_id: str) -> CandidateRaw:
      """补抓详情页（用户挑入待铺货池后，数据不全时调用）"""

  async def fetch_top_chart(category: str, age_range: str = "all", top_n: int = 30) -> list[CandidateRaw]:
      """每日榜单/飙升榜抓取（被定时任务调用）"""

  CandidateRaw 结构（与 selection_candidates 表字段一一对应）：

  @dataclass
  class CandidateRaw:
      source: str                    # "3e3e" / "1688" / ...
      source_item_id: str
      source_url: str = ""
      title: str = ""
      main_image_url: str = ""
      sku_image_urls: list[str] = field(default_factory=list)
      detail_image_urls: list[str] = field(default_factory=list)
      cost_price: float | None = None
      sale_price: float | None = None
      season: str = ""
      age_range: str = ""
      gender: str = ""
      style: str = ""
      material: str = ""
      safety_class: str = ""        # 详情页正则提取
      safety_label: bool = False
      shop_name: str = ""
      shop_age_years: int = 0
      shop_fans: int = 0
      is_factory: bool = False
      industry_belt: str = ""
      region: str = ""
      sales_30d: int | None = None
      sales_7d: int | None = None
      review_count: int | None = None
      rating_avg: float | None = None
      associated_creators: int | None = None
      associated_videos: int | None = None
      keyword_search_index: float | None = None
      online_products: int | None = None
      listing_date: datetime | None = None
      raw_payload: str = "{}"        # 原始 JSON dump

  二、按平台任务详解

  1. 3e3e（扩展现有）

  文件：backend/jvlang/crawler/3e3e.py

  需新增 4 个函数：

  - search_for_selection(keyword, category, age_range, gender, season, limit) 通过移动端搜索接口 m.3e3e.cn/wechat/search
   抓取，注意：
    - 列表页有 SSR 注入数据（<script>__NUXT__），优先解析这里
    - 用 curl_cffi 模拟 Chrome 指纹（你 requirements 已有）
    - 限速 30 req/min（避免触发 IP 封）
  - fetch_detail(source_item_id) 抓 www.3e3e.cn/item/{id} 详情，提取所有 SKU 图、详情图、面料、季节、年龄段、安全标
  - fetch_top_chart(category, age_range, top_n) 抓平台飙升榜和热销榜
  - fetch_new_arrivals(hours_back: int = 24) 抓最近 24 小时新上架（用于「新品策略」）

  重点提取字段（童装专项）：
  - 安全等级（GB31701 A/B/C 类）— 在详情页 description 文本中正则匹配
  - 产业带（湖州/中山/广州）— 商家所在地映射
  - 是否实力工厂 — 平台标签

  2. 1688（新建）

  文件：backend/jvlang/crawler/alibaba_1688.py + backend/jvlang/login/alibaba_1688_login.py

  接口：同上 3 个函数。

  关键点：
  - 1688 与淘宝是同集团，cookie 互通。建议 login/alibaba_1688_login.py 直接尝试加载 login/taobao_login.py 的
  storage_state.json，cookie 域 .alibaba.com 和 .1688.com 重叠
  - 详情页有 mtop 接口 mtop.1688.shop.offer.detail.get，要走 page.evaluate 调用页面内 mtop runtime（不要自己实现签名）
  - 童装类目入口 muying.1688.com/tongzhuang
  - 选品中心 s.1688.com/selloffer/offer_search.htm?keywords=童装套装
  - 每日 TOP 榜 page.1688.com/shtml/clothing/toplist.html（无需登录，但只能看 TOP 50）

  3. 淘宝 / 天猫（扩展现有）

  文件：backend/jvlang/crawler/tmall_crawler.py + backend/jvlang/crawler/taobaoasyncio.py

  需新增：
  - search_by_keyword(keyword, age_range, gender, page=1) -> list[CandidateRaw]
  - fetch_with_sales_metrics(item_id) -> CandidateRaw（在现有详情抓取基础上加月销/累计评论/评分/收藏）

  只走本地 Agent。已登录的 storage_state 沿用。

  4. 拼多多（新建）

  文件：backend/jvlang/crawler/pinduoduo.py + backend/jvlang/login/pinduoduo_login.py

  只走本地 Agent。

  实现方案（推荐）：
  1. Playwright 拉起 H5 站 mobile.yangkeduo.com，先扫码登录
  2. 进入搜索页，让浏览器自然生成 anti_content
  3. 在每个 API 调用前用 page.evaluate('window.anti_content') 取 token
  4. 把 token 注入到对 apiv4.yangkeduo.com/api/... 的 fetch 请求里

  参考开源：https://github.com/onetwo1/pinduoduo

  接受失败率 30%+。失败的 candidate 直接丢弃，由 selection 调度器决定要不要补其它平台。

  5. 抖音 / 抖店（新建）

  文件：backend/jvlang/crawler/douyin.py

  只走本地 Agent，且必须用商家账号登录（用户已有抖店商家号）。

  入口：
  - 抖店选品广场：selection.jinritemai.com/index?productCategoryCode=xxx（童装类目 code 需运行时探测）
  - 抖音商城：haohuo.jinritemai.com

  签名：a-bogus 不要自己逆向，调 page.evaluate('window.byted_acrawler.sign(...)') 让浏览器自己签。

  6. 小红书（新建）

  文件：backend/jvlang/crawler/xiaohongshu.py

  只走本地 Agent。复用 login/xhs_note_login.py。

  签名：x-s 同样调 page.evaluate('window._webmsxyw(...)') 让浏览器自己签。

  抓取目标：
  - 笔记搜索结果（含商品笔记）
  - 笔记详情：标题、图片、互动数据（点赞/收藏/评论）、绑定商品 ID

  7. 蝉妈妈免费数据（新建）

  文件：backend/jvlang/crawler/chanmama.py

  云端 Playwright（不需要本地 Agent）。复用现有蝉妈妈登录态。

  抓取目标：
  - 免登录榜单：www.chanmama.com/promotionRank/（童装类目）
  - 已登录的：行业大盘趋势图（截图保存，备查）

  严格限速：5 req/min 单 IP。

  8. Agent RPC 扩展

  文件：backend/jvlang/agent_main.py

  需新增 5 个 RPC handler：

  # RPC 命名约定：do_<source>_<action>
  async def do_taobao_search(keyword, age_range, gender, season, limit): ...
  async def do_tmall_search(keyword, age_range, gender, season, limit): ...
  async def do_pdd_search(keyword, age_range, gender, season, limit): ...
  async def do_douyin_search(keyword, age_range, gender, season, limit): ...
  async def do_xhs_search(keyword, age_range, gender, season, limit): ...

  async def do_<source>_fetch_detail(source_item_id): ...   # 5 个详情补抓

  每个 handler 内部直接调你写的 crawler 模块的 search_for_selection() / fetch_detail()。
  RPC 协议沿用现有 agent_registry.py 的 WebSocket 消息格式（不改）。

  三、对接进度建议

  我（2EU55）会先以 3e3e + 1688 跑通主链路（云端组），你不在线时也能演示。
  强反爬平台（淘宝 / PDD / 抖音 / 小红书）按你时间排期——只要 Agent RPC 接口规约定下了，
  我前后端可以先用 mock 数据继续推进，你哪天好了哪天接入。

  四、对接方式

  - 接口约定锁定 ≤ 第 1 周末
  - 3e3e 扩展 + 1688 新建 ≤ 第 2 周末（先打通 1 个云端 + 1 个 Agent 平台）
  - 抖音 + 小红书 ≤ 第 4 周末
  - 拼多多 + 淘宝/天猫扩展 ≤ 第 6 周末
  - 蝉妈妈 ≤ 第 7 周末

  如果时间紧，优先级：3e3e（最稳）> 1688（产业带数据）> 抖音（趋势数据）> 淘宝/天猫（终端验证）

  ▎ 小红书（互动数据）> 蝉妈妈（交叉验证）> 拼多多（最难，可放最后）。

  五、共同验收

  每个爬虫交付时跑这条命令，至少返回 30 条干净候选：

  cd backend
  python -m jvlang.crawler.<source> --keyword "童装套装" --category 套装 --age 4-8 --gender unisex --season 夏 --limit
  50

  数据完整度（10 字段中至少 7 个有值）≥ 80% 视为通过。

  ---

  ## 9. 开发排期

  ### 9.1 整体节奏

  > 假设：你（2EU55）每周可投入 5 个工作日，jvlang0211 每周可投入 2-3 个工作日。
  > 总周期：**8 周到生产可用**，前 4 周 MVP，后 4 周完整版 + 优化。

  ### 9.2 周维度排期表

  | 周 | 你（2EU55）的交付 | jvlang0211 的交付 | 联调与验收 |
  |---|---|---|---|
  | **W1** | • 数据库 6 张表 + ORM + `_migrate_db` + 种子数据<br>• `routers/selection.py` 13 个 API 框架（不实现业务，先
   mock）<br>• 前端 4 个页面壳 + `lib/jvlang-api.ts` 接口定义 | • 锁定 `CandidateRaw` 接口规约<br>• 3e3e 扩展函数签名 |
  跑通"创建任务 → 状态轮询 → 拿 mock 候选"前后端链路 |
  | **W2** | • `services/selection/dispatcher.py`（云端组并发）<br>• `services/selection/normalizer.py`（字段映射 +
  去重）<br>• `ai/llm_router.py`（Doubao 接通） | • `crawler/3e3e.py` 4 个新函数<br>• `crawler/alibaba_1688.py` 主体 |
  3e3e + 1688 真实数据可入库；规则评分跑通 |
  | **W3** | • `services/selection/scorer.py` 8 维评分完整实现<br>• `services/selection/llm_pipeline.py`（含 prompt
  cache）<br>• 5 种策略 prompt 模板写入 `ai/prompts/selection/` | • 完成 `crawler/3e3e.py` 详情补抓<br>• 验证 1688
  登录态稳定性 | top 50 → LLM 分析 → top 20 链路打通 |
  | **W4 — MVP 截止** | • 前端 `CandidateCard` + `CandidateDetailModal`<br>• `DimensionRadar` / `ProfitFlowChart` /
  `TrendMiniChart`<br>• 待铺货池 `pool/page.tsx` | • 验收 3e3e + 1688 数据完整度 ≥ 80% | **MVP 上线**：3e3e + 1688
  两个平台，5 种策略全部可用，单任务 ≤ 3 分钟出 top 20 |
  | **W5** | • Agent RPC dispatcher 接入<br>• `services/selection/quality_guard.py`<br>• 任务列表筛选 + 历史回看 | •
  `crawler/douyin.py` 完成<br>• `agent_main.py` 加 douyin RPC | 抖店数据接入；完整数据源覆盖 3 个 |
  | **W6** | • LLM 边界二次验证（DeepSeek fallback）<br>• Qwen3-VL 主图理解（仅 top 20 用）<br>• 成本监控 + 飞书告警 | •
   `crawler/xiaohongshu.py`<br>• `crawler/tmall_crawler.py` 扩展 | 小红书 + 天猫接入 |
  | **W7** | • `services/selection/pick_refetcher.py`（待铺货池补抓）<br>• 用户统计接口 `/selection/stats`<br>•
  前端任务列表 + 待铺货池打磨 | • `crawler/pinduoduo.py`（H5 + anti_content）<br>• `crawler/chanmama.py` | 拼多多 +
  蝉妈妈接入；7 个数据源就绪 |
  | **W8 — 完整版** | • 端到端冒烟测试 `scripts/selection_smoke_test.py`<br>• `services/selection/gc.py` + 定时清理<br>•
   文档：`docs/selection-module.md`<br>• ECS 部署、环境变量、监控 | • 跑完整流程压测；修边角 bug | **完整版上线**：8
  个数据源，20 个高质量候选稳定输出 |

  ### 9.3 MVP 定义（W4 末交付）

  **MVP 必须满足**：

  1. **数据源**：至少 **3e3e + 1688** 两个平台真实数据接入
  2. **策略**：5 种策略全部可选并出结果（即使数据源少）
  3. **流程**：用户从「新建任务 → 等 ≤ 3 分钟 → 看 top 20 → 挑 5 个 → 待铺货池 → 触发现有铺货流程」全程跑通
  4. **AI**：Doubao 接入，prompt cache 启用，所有 8 维评分有 ai_note，每个候选有 ai_reasoning 全文
  5. **质量**：top 20 平均 total_score ≥ 70，单候选数据完整度 ≥ 8/10 字段
  6. **监控**：日志 + LLM 成本 + 任务成功率统计可见

  **MVP 不要求**：
  - 不要求 8 个数据源全接（只 3e3e + 1688 + 蝉妈妈足够）
  - 不要求边界二次验证（仅 Doubao 单模型即可）
  - 不要求图像理解（Qwen-VL 不接）
  - 不要求待铺货池数据补抓（数据不全前端只显示警告，不做主动 refetch）

  ### 9.4 每周验收标准

  | 周 | 主交付物 | 验收方式 |
  |---|---|---|
  | W1 | API 骨架 + 数据库 + 前端壳 | `curl POST /api/jvlang/selection/tasks` 成功返回 task_id；前端 `/jvlang/selection`
   能跳到 4 个页面（无数据）|
  | W2 | 调度 + 清洗 + 一个真实平台 | 创建任务后能看到 3e3e 的真实商品出现在 `selection_candidates` 表 |
  | W3 | 评分 + LLM | `selection_scores` 表有数据；前端候选卡显示总分；点开能看到 AI 推荐理由 |
  | **W4 (MVP)** | 端到端 | 自己造 5 个不同策略的任务，全部产出 ≥ 15 条 top score ≥ 60 的候选；挑 5
  个进池能跑现有铺货流程 |
  | W5 | 抖店接入 | 同 W4 但 platforms 含 douyin |
  | W6 | 小红书 + 天猫 | 单任务覆盖 5+ 平台时仍能 ≤ 3 分钟出结果 |
  | W7 | PDD + 蝉妈妈 | 全平台覆盖；PDD 失败率 ≤ 50% |
  | W8 | 上线 | ECS 部署、定时任务跑了 7 天稳定、LLM 月成本符合预算 |

  ### 9.5 风险缓冲

  - **W3 LLM 接通有风险**（可能踩 Doubao API quota / 网络坑）→ 备选模型 DeepSeek 同步接入作 fallback
  - **W4 MVP 截止前**留 1 整天作集成 bug 修复，不再加新功能
  - **W7 拼多多最难**，如果 W6 末仍未启动可砍掉，对完整版无致命影响（PDD 占候选贡献仅 10%）
  - **W8 上线后**留 1 周观察期，每日检查 cost / 成功率 / 用户挑中率

  ---

  ## 10. 风险评估与应对

  ### 10.1 技术风险

  | 风险 | 概率 | 影响 | 应对方案 | 触发监控 |
  |---|---|---|---|---|
  | **Doubao API 抽风 / quota 超限** | 中 | 选品全功能不可用 | 自动 fallback 到 DeepSeek；DeepSeek 也挂时仅返回规则评分
  | 每个 LLM 调用记录 latency / error rate；连续 3 次 5xx → 告警 |
  | **拼多多 anti_content 反爬升级失效** | 高 | PDD 数据源中断 | 失败 24h 内自动从可选源中剔除；前端禁选
  PDD；同时尝试新版 anti_content js | Agent 端记录每平台成功率，跌破 30% 触发告警 |
  | **淘宝/天猫滑块频繁触发** | 中 | Agent 跑不动 | Agent 端弹窗让真人滑一次（已支持）；24h 内不再自动重试 | 同上 |
  | **3e3e 改版 / 接口失效** | 低 | 主数据源中断 | 同事修；2EU55 临时切到 1688 + 蝉妈妈兜底 | 每日定时跑健康检查 |
  | **OSS 上传配额超限** | 低 | 主图无法镜像 | 前端 fallback 到源 URL；同时报警 | OSS 控制台告警 |
  | **LLM 输出 JSON schema 不合规** | 中 | 单候选评分丢失 | LLMRouter 已捕获 `_parse_error`，错误候选标
  `ai_reasoning="(分析失败)"` 但仍按规则分排序 | 每日统计 parse_error 率 > 5% 告警 |
  | **LLM 模型幻觉**（推荐理由不符合事实） | 中 | 用户被误导挑错品 | system prompt
  加"严格依据给定数据，不臆造"；输出后做关键字段反查（推荐理由提到「净利率 30%」必须和 profit_breakdown 对得上）|
  抽样审查 |
  | **单 Agent 串行瓶颈** | 中 | 用户高峰期等候过久 | 任务队列 + 限制单用户 ≤ 3 个并发任务；超过 3 任务返回 429 | 监控
  task pending 队列长度 |
  | **SQLite 单文件并发瓶颈** | 低（当前数据量）| 写入慢 | 短期不动；超过 1GB 或 QPS 50+ 时再考虑 PostgreSQL | DB
  文件大小监控 |
  | **季节性突发流量**（开学季 / 双 11）| 低 | 任务积压 | 临时调高 Doubao quota；Agent 串行间隔从 30s 降到 15s |
  任务队列长度阈值告警 |

  ### 10.2 数据质量风险

  | 风险 | 应对 |
  |---|---|
  | 候选数据缺关键字段（如材质 / 安全等级） | normalizer 标记 `data_completeness < 0.7` 的候选不进 top
  50；前端商品卡显示警告 |
  | 主图被去重误杀 | phash 距离阈值从 8 调到 12 测试；保留 raw_payload 便于人工核查 |
  | 同款商品来自不同平台（货源 vs 终端）未关联 | 短期不解决；后续可加"跨平台同款匹配"功能（图像相似度 + 标题相似度 +
  价格区间）作迭代项 |
  | 童装合规字段提取漏标 | 正则不命中时 LLM 兜底审视（system prompt 已要求"婴幼儿无 A 类标必须否决"） |

  ### 10.3 业务风险

  | 风险 | 应对 |
  |---|---|
  | 用户挑中率低（< 5%） | 复盘策略权重 + 8 维评分公式；每周看 stats 接口的 `pick_rate` 趋势 |
  | 用户挑了但不铺货（listing_rate 低） | 大概率是数据补抓不及时；增强待铺货池"一键补抓"按钮的可见度 |
  | AI 推荐理由太套路化 | 调温度 0.2 → 0.4；增加 few-shot 例子的多样性 |

  ### 10.4 整体降级方案（按严重性递进）

  ```mermaid
  flowchart TD
      A[正常运行<br/>8 平台 + Doubao + DeepSeek 验证] --> B{监控异常}
      B -->|某平台失败率 ≥ 50%| C[自动剔除该平台<br/>用户不可见]
      B -->|LLM 主备都挂| D[退化为纯规则评分<br/>ai_reasoning 为空字符串]
      B -->|Agent 离线| E[仅云端组数据源<br/>3e3e + 1688 + 蝉妈妈]
      B -->|任务排队 > 5| F[新建任务 429<br/>提示稍后]
      B -->|总成本超日预算| G[暂停所有新任务<br/>飞书告警值班人]

      C --> H[运维补救]
      D --> H
      E --> H
      F --> H
      G --> H

  ---
  11. 成本估算

  11.1 AI 模型月度成本

  假设场景（基于 MVP 后稳定使用）：

  - 日均选品任务：100 次
  - 每任务规则评分 → top 50 走 LLM
  - 每任务边界商品（10-15 个）走 DeepSeek 二次验证
  - 每任务 top 20 走 Qwen3-VL（仅命中边界 5 个）

  单任务 token 用量：

  ┌────────────────────┬──────────┬──────────────────────────────────┬─────────────┬────────────────┐
  │        阶段        │ 调用次数 │            单次 input            │ 单次 output │      模型      │
  ├────────────────────┼──────────┼──────────────────────────────────┼─────────────┼────────────────┤
  │ LLM 综合分析       │ 50       │ 4500 token (system 缓存后 ~1500) │ 1500        │ Doubao-1.5-pro │
  ├────────────────────┼──────────┼──────────────────────────────────┼─────────────┼────────────────┤
  │ 边界二次验证       │ 12       │ 5500                             │ 1800        │ DeepSeek V3.2  │
  ├────────────────────┼──────────┼──────────────────────────────────┼─────────────┼────────────────┤
  │ 主图理解（仅边界） │ 5        │ 3000 + 5 张图                    │ 800         │ Qwen3-VL-Plus  │
  └────────────────────┴──────────┴──────────────────────────────────┴─────────────┴────────────────┘

  单任务 token 总量与成本：

  ┌────────────┬───────────────┬──────────────┬───────────────────────────┬────────────────────────────────────────┐
  │    模型    │  输入 token   │  输出 token  │         缓存命中          │                单次成本                │
  ├────────────┼───────────────┼──────────────┼───────────────────────────┼────────────────────────────────────────┤
  │ Doubao     │ 50 × 4500 =   │ 50 × 1500 =  │ 50 × 3000 = 150,000       │ (75,000 × 0.8 + 150,000 × 0.16 +       │
  │            │ 225,000       │ 75,000       │ (缓存命中 system)         │ 75,000 × 2.0) / 1M = ¥0.234            │
  ├────────────┼───────────────┼──────────────┼───────────────────────────┼────────────────────────────────────────┤
  │ DeepSeek   │ 12 × 5500 =   │ 12 × 1800 =  │ 0                         │ (66,000 × 2.0 + 21,600 × 8.0) / 1M =   │
  │            │ 66,000        │ 21,600       │                           │ ¥0.305                                 │
  ├────────────┼───────────────┼──────────────┼───────────────────────────┼────────────────────────────────────────┤
  │ Qwen3-VL   │ 5 × 3000 =    │ 5 × 800 =    │ 0                         │ (15,000 × 8.0 + 4,000 × 24.0) / 1M =   │
  │            │ 15,000        │ 4,000        │                           │ ¥0.216                                 │
  ├────────────┼───────────────┼──────────────┼───────────────────────────┼────────────────────────────────────────┤
  │ 单任务合计 │ —             │ —            │ —                         │ ¥0.755                                 │
  └────────────┴───────────────┴──────────────┴───────────────────────────┴────────────────────────────────────────┘

  日均与月度：

  ┌───────────────────────────┬────────┬─────────────────┐
  │           用量            │ 日成本 │ 月成本（30 天） │
  ├───────────────────────────┼────────┼─────────────────┤
  │ 100 任务/日               │ ¥75.5  │ ¥2,265          │
  ├───────────────────────────┼────────┼─────────────────┤
  │ 200 任务/日（MVP 后增长） │ ¥151   │ ¥4,530          │
  ├───────────────────────────┼────────┼─────────────────┤
  │ 50 任务/日（MVP 阶段）    │ ¥37.8  │ ¥1,134          │
  └───────────────────────────┴────────┴─────────────────┘

  结论：MVP 阶段（W4-W8）月度 LLM 成本预估 ¥1,000-2,500；稳定期 ¥2,000-5,000。

  ▎ 注意：火山引擎 / DeepSeek / DashScope 都按当前公示牌价计算；实际使用前应再核对。火山引擎对新企业有 50%
  ▎ 折扣或赠金活动，应主动申请。

  11.2 服务器增量成本

  ┌─────────────────────────┬────────────────────────────┬──────────────┬─────────────────────────────────────────┐
  │          项目           │            现状            │     增量     │                  说明                   │
  ├─────────────────────────┼────────────────────────────┼──────────────┼─────────────────────────────────────────┤
  │ ECS（jvlangai.com       │ 已有 2c4g                  │ 0            │ 选品云端爬虫开销不大，APScheduler       │
  │ 主机）                  │                            │              │ 已在跑                                  │
  ├─────────────────────────┼────────────────────────────┼──────────────┼─────────────────────────────────────────┤
  │ OSS 存储                │ 已有 jvlangai-images       │ +10-30 元/月 │ 主图镜像每月新增 ~5GB；7 天自动清理     │
  │                         │ bucket                     │              │                                         │
  ├─────────────────────────┼────────────────────────────┼──────────────┼─────────────────────────────────────────┤
  │ OSS 带宽                │ 已有                       │ +50-100      │ 候选图被前端访问                        │
  │                         │                            │ 元/月        │                                         │
  ├─────────────────────────┼────────────────────────────┼──────────────┼─────────────────────────────────────────┤
  │ 域名 / SSL              │ 已有                       │ 0            │ —                                       │
  ├─────────────────────────┼────────────────────────────┼──────────────┼─────────────────────────────────────────┤
  │ 飞书告警 webhook        │ 已有                       │ 0            │ —                                       │
  └─────────────────────────┴────────────────────────────┴──────────────┴─────────────────────────────────────────┘

  总服务器增量：¥60-130/月

  11.3 总月度成本估算

  ┌────────────────────────┬────────┬────────┬─────────────┐
  │          场景          │  LLM   │ 服务器 │    合计     │
  ├────────────────────────┼────────┼────────┼─────────────┤
  │ MVP 阶段（50 任务/日） │ ¥1,100 │ ¥80    │ ≈ ¥1,180/月 │
  ├────────────────────────┼────────┼────────┼─────────────┤
  │ 稳定期（100 任务/日）  │ ¥2,265 │ ¥120   │ ≈ ¥2,385/月 │
  ├────────────────────────┼────────┼────────┼─────────────┤
  │ 高峰期（200 任务/日）  │ ¥4,530 │ ¥150   │ ≈ ¥4,680/月 │
  └────────────────────────┴────────┴────────┴─────────────┘

  边际成本（每多 1 次任务）：约 ¥0.76（主要是 LLM）。

  11.4 一次性开发成本

  ▎ 工期：8 周。如果按外包人时计费可参考；自研项目可忽略此项。

  - 你（2EU55）：5 天/周 × 8 周 = 40 工作日（自研）
  - jvlang0211：2.5 天/周 × 8 周 = 20 工作日（自研）

  外采依赖：
  - Doubao API 充值起步：建议 ¥500（够用 2 个月）
  - DeepSeek API 充值起步：¥200
  - DashScope（Qwen-VL）充值起步：¥200

  开发期总外采：≈ ¥900

  ---
  12. 后续迭代方向

  ▎ 上线 8 周后稳定运行 1-2 个月再考虑这些。

  12.1 短期迭代（上线后 1-2 个月内）

  ┌────────────────┬───────────────────────────────────────────────────────────────────────────────────────┐
  │      方向      │                                         说明                                          │
  ├────────────────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 跨平台同款匹配 │ 1688 货源 vs 淘宝同款自动关联，让用户看到"这个款在淘宝月销 1200，1688 货源 ¥18"的对照 │
  ├────────────────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 历史选品复盘   │ 用户过去 30 天挑中的商品现在在自家店铺销售如何？回流真实利润数据，校准评分模型        │
  ├────────────────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 批量挑中       │ 候选网格支持 Ctrl 多选 + 批量加入待铺货池（当前一次只能挑一个）                       │
  ├────────────────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 任务模板       │ 用户存常用筛选条件（如"夏季 4-8 岁女童 蓝海"），一键复用                              │
  ├────────────────┼───────────────────────────────────────────────────────────────────────────────────────┤
  │ 更细的童装类目 │ 在 childwear_taxonomy 加二级类目（如套装下分"哈衣套装"、"运动套装"）                  │
  └────────────────┴───────────────────────────────────────────────────────────────────────────────────────┘

  12.2 中期迭代（上线后 3-6 个月）

  ┌──────────────────────────────┬──────────────────────────────────────────────────────────────────────────────────┐
  │             方向             │                                       说明                                       │
  ├──────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────┤
  │ AI 主图打分（视觉模型独立）  │ Qwen3-VL 不只看 top 20，而是给所有候选打"主图质感分"，对接进 compliance_safety   │
  │                              │ 维度                                                                             │
  ├──────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────┤
  │ 价格趋势预测                 │ 用 selection_trends 累积的时序数据，跑简单时序模型预测未来 30 天价格走势         │
  ├──────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────┤
  │ 客户分层                     │ 不同年限 / 类型客户用不同 default 权重（婴幼儿专卖店 vs 综合童装店）             │
  ├──────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────┤
  │ 同事的爬虫复用为 SaaS 数据   │ 给其它童装客户做"数据查询"接口（与你 memory 里 Jvlang 战略 SaaS 阶段对齐）       │
  │ API                          │                                                                                  │
  ├──────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────┤
  │ 退货数据回流                 │ 用户铺货后，对接电商平台退货 API（或 Excel 导入），用真实退货数据校正            │
  │                              │ pricing_rules.post_return_rate                                                   │
  └──────────────────────────────┴──────────────────────────────────────────────────────────────────────────────────┘

  12.3 长期迭代（6 个月以后，与战略对齐）

  ┌─────────────────────────────────────────────────┬───────────────────────────────────────────────────────────────┐
  │                      方向                       │                        与战略蓝图关系                         │
  ├─────────────────────────────────────────────────┼───────────────────────────────────────────────────────────────┤
  │ 选品 → 自动铺货全自动化                         │ 用户设定"自动挑分 ≥ 80 的"+"自动加入铺货池"，每日定时跑       │
  ├─────────────────────────────────────────────────┼───────────────────────────────────────────────────────────────┤
  │ 多店铺对比选品                                  │ 同一用户多个店铺（女童店 vs 男童店），不同店铺的              │
  │                                                 │ pricing_rules / 受众 / 历史不同，AI 给不同店铺推不同款        │
  ├─────────────────────────────────────────────────┼───────────────────────────────────────────────────────────────┤
  │ 直播带货数据接入                                │ 抖音直播间实时数据接入趋势分析（蝉妈妈高级功能）              │
  ├─────────────────────────────────────────────────┼───────────────────────────────────────────────────────────────┤
  │ 跨境分支（如客户战略变更才考虑）                │ 如果未来真要做跨境，同 SaaS 接 Pickon / Jungle Scout 数据     │
  ├─────────────────────────────────────────────────┼───────────────────────────────────────────────────────────────┤
  │ 拍照选品（用户拍一张实体店看到的童装，AI 反查   │ 移动场景                                                      │
  │ 1688/3e3e 同款 + 评分）                         │                                                               │
  └─────────────────────────────────────────────────┴───────────────────────────────────────────────────────────────┘

  12.4 不做的事（明确边界）

  按你 memory 里的战略铁律：

  - ❌ 不做跨境 — 客户战略明确国内童装垂类
  - ❌ 不做通用服装 / 男装 / 女装 — 童装专项
  - ❌ 不付费采购第三方数据 API（蝉妈妈 / 飞瓜）— 全自建爬虫
  - ❌ 不做 MediaCrawler 商用集成 — 许可证问题
  - ⚠️ 不主动声张爬虫细节 — 即使在 docs/ 里也只描述功能，不写"我们爬了 XX 平台"

  ---
  附录：环境变量清单

  ▎ 加进 backend/.env.example 和 frontend/.env.local.example。

  # ─── 后端：选品模块新增 ───

  # AI 模型
  DOUBAO_API_KEY=               # 火山引擎 ARK API Key
  DEEPSEEK_API_KEY=             # DeepSeek API Key
  DASHSCOPE_API_KEY=            # 阿里云 DashScope（Qwen-VL）

  # 选品行为
  SELECTION_LLM_DAILY_BUDGET_RMB=50         # 日成本预算阈值
  SELECTION_MAX_CONCURRENT_TASKS_PER_USER=3 # 单用户并发任务上限
  SELECTION_AGENT_INTER_DELAY_SEC=30        # Agent 平台间切换延迟
  SELECTION_TASK_TIMEOUT_SEC=300            # 单任务总超时

  # 已有，复用
  OSS_ACCESS_KEY_ID=
  OSS_ACCESS_KEY_SECRET=
  OSS_BUCKET=jvlangai-images
  OSS_ENDPOINT=https://oss-cn-hangzhou.aliyuncs.com
  FEISHU_WEBHOOK_URL=           # 成本告警走这个

  # ─── 前端 ───
  # 选品模块用现有 NEXT_PUBLIC_API_URL，无需新增

  ---
  附录：上线检查清单

  ## 上线前 24 小时 checklist

  ### 后端
  - [ ] `.env` 填齐 DOUBAO/DEEPSEEK/DASHSCOPE API Key
  - [ ] `python -m jvlang.crawler.3e3e --keyword "童装" --limit 30` 本地测通
  - [ ] `python -m jvlang.crawler.alibaba_1688 --keyword "童装" --limit 30` 本地测通
  - [ ] DB 启动后，`SELECT COUNT(*) FROM childwear_taxonomy` ≥ 35
  - [ ] APScheduler 启动后，`scheduler.print_jobs()` 包含 5 个 selection_* job
  - [ ] 用 curl 测 `/api/jvlang/selection/tasks` POST 能创建任务

  ### 前端
  - [ ] `npm run build` 无报错
  - [ ] `frontend/out/` 含 `_next/static/chunks/app/jvlang/selection/...` 静态文件
  - [ ] 浏览器打开 `/jvlang/selection` 显示新建按钮和任务列表
  - [ ] recharts 图表能渲染（候选 modal 打开后看雷达图）

  ### 部署
  - [ ] ECS 上 `pip install -r requirements.prod.txt` 成功
  - [ ] systemd / pm2 重启后 `/api/jvlang/selection/taxonomy` 200
  - [ ] OSS 主图能从前端 `<img>` 加载（CDN HTTPS）
  - [ ] 飞书 webhook 测试消息能收到

  ### 监控
  - [ ] 提交一个选品任务，等 3 分钟，能看到 ≥ 15 条 top 20 候选
  - [ ] 选品任务的 `llm_total_cost_rmb` 字段不为 0
  - [ ] `/api/jvlang/selection/stats` 返回正常

  ---
  文档结束

  总览：

  - 📐 架构层级：前端（Next.js 16）→ API（FastAPI）→ 服务编排（services/selection/）→ 数据采集（云端 + 本地 Agent）→ AI
  分析（Doubao 主 + DeepSeek 备 + Qwen-VL 视觉）→ 存储（SQLite 6 张新表 + OSS）
  - 🎯 核心差异化：反向推荐 + 童装垂直 + 8 维评分 + 季节衰减预测 + GB31701 合规 + 利润全链路
  - 📦 新增交付：后端 21 文件 + 前端 11 文件 + 修改 11 文件 + 文档 5 份
  - 📅 总周期：8 周到生产可用，W4 末 MVP（3e3e + 1688 + 蝉妈妈）
  - 💰 月度成本：MVP ¥1,180 / 稳定期 ¥2,385 / 高峰期 ¥4,680
  - 🤝 协作边界：你（2EU55）做 services / API / 前端 / AI / 数据库；jvlang0211 做爬虫 + Agent RPC

  接下来你应该做的：

  1. 审阅本文档，确认章节 6 API、章节 7 前端组件、章节 11 成本符合预期
  2. 审阅 8.4 同事任务清单，转发给 jvlang0211 群里讨论 / 锁定接口
  3. 有调整的地方告诉我，我改文档
  4. 锁定后 → 我开 W1 任务清单，进入开发模式

  需要我把本文档保存为 docs/AI-选品模块-开发执行文档.md 吗？还是你先复制走？