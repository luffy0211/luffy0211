# AI 图片风格统一 — 设计规格

> **目标**：3e3e 选品审核后，用 GPT Image 2 将商品图片统一处理成指定风格的模特上身图，替换原图用于所有平台上架。
>
> **前置验证**：在写任何代码之前，先拿 3-5 个真实 3e3e 商品手动跑一次 prompt，确认 GPT Image 2 能稳定生成可用的童装模特图。验证通过后再进入开发。

---

## 一、流水线位置

```
3e3e选品(Step1) → 审核勾选(Step2) → 🔥AI处理(新增) → 上架(Step3) → 监控(Step4)
```

审核勾选商品后，用户点击"AI 处理"按钮，建议先点"预览模式"（只处理第一张图）看效果，满意后再批量处理全部主图。处理完后 StepUpload 上架时优先取 AI 图。

用户也可以在 Products 管理页面对任意 `pending`/`listed` 状态商品发起 AI 处理。

---

## 二、数据模型

### Product 表新增字段

```python
ai_images: Mapped[str] = mapped_column(Text, default="[]")
# JSON 数组，与 main_images 按顺序一一对应
# ["C:\\...\\童装\\product\\gpt_processed\\img_01.jpg", null, "C:\\...\\gpt_processed\\img_03.jpg"]
# null 表示该张处理失败或未处理，数组长度与 main_images 一致

ai_features_json: Mapped[str] = mapped_column(Text, default="{}")
# LLM 提取的服装特征缓存，避免重复 LLM 调用
# {"garment_type": "...", "colors_detail": "...", ...}
```

### 任务系统

复用现有 `Task` 表，新增 `type = "ai-process"`。与现有 `crawl`/`upload` 任务的区别：
- **不需要 agent 连接**，纯服务端 OpenAI API 调用
- 进度信息存在 `task.result_json` 中

### 文件存储

```
Desktop/童装/{product_name}/gpt_processed/img_01.jpg
Desktop/童装/{product_name}/gpt_processed/img_02.jpg
...
```

命名为 `gpt_processed` 而非 `ai`，避免与现有 `backend/jvlang/ai/` 代码目录混淆。

---

## 三、Prompt 系统

### 3.1 模板结构

6 段式结构化模板：

| 段 | 内容 |
|----|------|
| 制品类型 | `帮我生成图片：电商童装模特主图` |
| 模特描述 | 年龄/性别/外貌/体型/神态 |
| 服装约束 | 严格保留原图细节 |
| 场景光线 | 场景/天气/光源/环境元素 |
| 构图技术 | 画幅/视角/景深/占比 |
| 约束与比例 | 负面清单+比例 |

**关键设计：同一商品所有主图共用完全相同的模特描述（发型/脸型/眼型/表情），仅改变姿势和构图。** 随机种子是 per-product 而非 per-image，确保同一件衣服的 5 张 AI 图是同一个模特。

### 3.2 四种场景模板

#### 场景 1：户外自然 (outdoor)

```
帮我生成图片：将参考图中的童装整套穿搭穿在{年龄}岁{性别}童模身上。
模特描述：{性别}童，皮肤{肤色}，{眼型}，{脸型}，{发型描述}，
{表情描述}，体型匀称自然，五官精致，真实不假人，有儿童的自然神态。
服装要求：严格保留参考图中服装的所有设计细节——
颜色({具体颜色})、图案印花({具体图案})、领口版型({领口描述})、
袖口设计({袖口描述})、面料质感({面料})、纽扣/拉链/装饰位置完全一致，
不可改变，自然穿着效果，布料褶皱和垂坠感自然。
场景：户外{具体场景}，{天气/季节}，{光线描述}，
{地面材质}，周围有{环境元素}。
构图：全身照，{视角}，人物居中，上下左右留环境空间，
浅景深背景微虚化，突出人物和服装。
配件：{鞋子描述}，{发饰/帽子/包包等可选}。
风格：{风格词}童装摄影，{光效}，8K超高清，写实风格，
发丝与面料纹理清晰可见，高质量，真实逼真，商业童装摄影标准。
负面约束：不加水印、不加logo、不扭曲服装款式、不改变图案颜色、
不生成多余文字、不出现变形肢体、不出现成人、不出现其他儿童、
去除原图水印和文字叠加。
比例 {比例}。
```

#### 场景 2：简约白底 (studio)

```
帮我生成图片：将参考图中的童装给{年龄}岁{性别}童模穿着，生成标准电商白底主图。
模特：{年龄}岁{性别}童模，{肤色}皮肤，{眼型描述}，{脸型描述}，
{发型描述}，{表情}，五官精致，真实自然。
服装：参照参考图中的童装——{衣服类型描述}，
严格保留细节：{关键特征列举}完全一致，版型自然贴合儿童体型。
场景：纯白背景#FFFFFF，标准电商产品摄影棚，三点柔光均匀照明，
底部5%透明度自然投影，无其他阴影。
构图：正面全身照，模特自然站立，双手自然垂放两侧，
平视角度，商品居中占画面60-70%，上下留白。
风格：干净简约电商主图风，韩系童装摄影风格，色彩还原准确，
8K超高清，面料质感真实，写实摄影。
负面约束：不加水印、不加logo、不出现品牌标识、背景保持纯白、
不扭曲服装版型、不改变面料颜色质感、不生成多余元素、
去除原图水印和文字叠加。
比例 1:1。
```

#### 场景 3：室内生活 (indoor)

```
帮我生成图片：将参考图中的童装穿搭穿在{年龄}岁{性别}童模身上，
在温馨明亮的{室内场景}中拍摄。
模特：{年龄}岁{性别}童模，{肤色}，{眼型}，{脸型}，
{发型}，{表情}，真实自然的儿童神态。
服装：严格保留参考图中服装的所有设计细节——{颜色}、{图案}、
{版型特征}、{面料}完全一致，不可改变，自然的穿着褶皱和垂坠感。
场景：{具体室内场景描述}，{光线}，{家具/装饰描述}，{窗外景色}。
构图：中景全身照，平视视角，人物自然融入场景，
有生活气息但不杂乱，适度景深。
配件：{鞋子}，{手持道具可选}。
风格：温馨生活感童装摄影，自然光为主，日系简约风，8K高清，
细节丰富，色彩温暖柔和，真实家庭氛围感。
负面约束：不加水印、不加logo、不扭曲服装款式、服装细节不可变、
不出现成人、不出现文字、去除原图水印和文字叠加。
比例 3:4。
```

#### 场景 4：店铺展示 (store)

```
帮我生成图片：将参考图中的童装整套穿搭穿在{年龄}岁{性别}童模身上，
在精致的童装店内拍摄。
模特：{年龄}岁{性别}童模，{肤色}，{眼型}，{脸型}，
{发型}，{表情}，时尚精致，有镜头感。
服装：严格保留参考图中服装的所有设计细节——{颜色}、{图案}、
{版型}、{面料}完全一致，不可改变。
场景：高端童装店内，暖白光射灯照明，左侧展示架陈列同款不同色服装，
右侧落地窗，窗外{窗外景色}，地面{浅色木地板/灰色瓷砖}，
背景墙暖色调，整体时尚雅致。
构图：中景全身照，平视微仰视角，人物居中偏左，
右侧留出店铺空间，景深适中。
配件：{鞋子}，{配饰可选}。
风格：高级感童装品牌摄影，商业棚拍+自然窗光混合，
8K超高清，服装细节清晰，质感高级。
负面约束：不加水印、不加logo、不扭曲服装、不出现其他顾客、
不出现收银台/价格牌、去除原图水印和文字叠加。
比例 3:4。
```

### 3.3 变量自动填充

| Prompt 变量 | 数据来源 | 提取方式 |
|-------------|---------|---------|
| 年龄 | `height` 字段 | 规则映射：≤90cm→3岁, 90-110cm→5岁, 110-130cm→8岁, >130cm→12岁 |
| 性别 | `gender` 字段 | 男→男童, 女→女童 |
| 肤色 | 固定默认 | "白皙冷白皮" |
| 眼型/脸型/发型/表情 | per-product 随机 | 同一商品所有图共用同一组随机值 |
| 具体颜色 | `color` 字段 | 直接填入 |
| 服装结构化描述 | `title`+`color`+`material`+`fabric` | LLM 提取后缓存到 `ai_features_json` |
| 场景/光线/环境元素 | 用户选择的场景模板 | 从模板预设池随机组合 |

**随机词库（per-product 共享，保证同一商品多图模特一致）：**

```python
EYE_TYPES = ["灵动双眼皮大眼睛", "圆圆的杏眼", "细长丹凤眼", "明亮大圆眼"]
FACE_TYPES = ["鹅蛋脸肉嘟嘟", "圆脸婴儿肥", "瓜子脸精致", "小圆脸软萌"]
HAIR_STYLES_GIRL = [
    "长发自然微卷扎双马尾", "齐刘海短发波波头", "长发编蓬松麻花辫垂胸前",
    "高马尾发尾微卷", "短发齐耳别发卡", "长发披肩自然直"
]
HAIR_STYLES_BOY = [
    "自然黑棕色短发", "清爽碎发", "韩系纹理烫短发", "齐刘海短发"
]
EXPRESSIONS = [
    "甜美开心大笑", "自然放松微笑", "好奇张望", "俏皮眨眼",
    "阳光灿烂笑容", "安静温柔注视镜头"
]
```

### 3.4 LLM 服装特征提取

每个商品仅提取一次，结果缓存到 `ai_features_json`。

输入：`{title} + {color} + {material} + {fabric}`

用 GPT-4o-mini（成本 ~$0.00015/次）提取：

```python
# 输入示例
title = "韩版女童春秋碎花连衣裙三件套"
color = "粉色;白色"
material = "纯棉"
fabric = "棉质"

# LLM 输出（存入 ai_features_json）
{
    "garment_type": "粉色碎花连衣裙三件套（连衣裙+打底裤+小外套）",
    "colors_detail": "浅粉色底+红白小碎花，打底裤纯白，小外套粉色",
    "pattern_detail": "细碎花朵图案均匀分布",
    "collar": "圆领荷叶边领口",
    "sleeve": "短泡泡袖",
    "fabric_texture": "轻薄纯棉面料，柔软透气",
    "key_features": "胸前蝴蝶结装饰，裙摆褶皱，后背隐形拉链"
}
```

如果 LLM 调用失败，回退方案：直接用 `title + color + material` 拼成 `garment_type` 字段，其余字段留空让 GPT Image 2 自行理解。

---

## 四、处理流程

### 4.1 主流程

```
POST /ai/process-images {product_ids, scene, preview: false}
        │
        ▼
创建 Task(type="ai-process", status="pending")
        │
        ▼
execute_task_background() 启动后台线程（不走 agent_registry）
        │
        ▼
run_ai_process(task) 逐个处理
  ├── 校验 product_ids 数量 × 每品主图数 ≤ MAX_IMAGES_PER_TASK (50)
  ├── 对每个 product:
  │   ├── 检查 product 是否存在且未被删除
  │   ├── 解析 main_images → 图片列表
  │   ├── 首次处理该 product：
  │   │   ├── 随机生成该 product 的模特参数（存入内存，不写 DB）
  │   │   └── 调用 LLM 提取服装特征 → 写入 ai_features_json
  │   ├── 对每张主图：
  │   │   ├── 检查 ai_images[index] 是否已有值（非 null）→ 有则跳过
  │   │   ├── 构建完整 prompt（场景模板 + 模特参数 + 服装特征 + 本图特有构图）
  │   │   ├── 调用 OpenAI Chat API (gpt-image-2, 传入参考图 base64)
  │   │   ├── 处理 API 返回：content_filter 错误 → 标记失败；正常 → 下载
  │   │   ├── 保存为 JPG(质量95%)到 gpt_processed/img_{idx+1:02d}.jpg
  │   │   ├── 更新 ai_images[index] = 保存路径
  │   │   ├── commit（每张图单独 commit，防止长时间 session 超时）
  │   │   └── 更新 task.result_json 进度
  │   └── 同步：第一张 AI 图上传 OSS 替换 oss_image_urls
  └── 全部完成 → task.status = "done"
```

### 4.2 预览模式

```json
// Request
{"product_ids": [1], "scene": "outdoor", "preview": true}

// 只处理第一个商品的第一张图，完成后 task.status = "done"
// 用户查看效果，满意后再发 preview: false 批量处理剩余
```

### 4.3 幂等策略

- 每张主图处理前检查 `ai_images[index]` 是否为 `null`
- 非 null（已处理成功）→ 跳过
- `force: true` 参数 → 忽略已有结果，重新生成
- 特征提取检查 `ai_features_json` 是否为空 `{}` → 非空则跳过 LLM 调用

### 4.4 错误处理

```python
MAX_RETRIES = 2
RETRY_DELAY = 3  # seconds

async def _process_single_image(image_path, prompt, product_dir, index):
    for attempt in range(MAX_RETRIES + 1):
        try:
            result = await _call_openai_with_reference(image_path, prompt)
            if result.get("content_filtered"):
                logger.warning(f"图片被内容审查拦截 [{image_path}]")
                return None  # 不重试，内容审查不是临时错误
            saved_path = await _save_as_jpg(result["image_bytes"], product_dir, index)
            return saved_path
        except openai.RateLimitError:
            wait = RETRY_DELAY * (2 ** attempt)  # 指数退避
            await asyncio.sleep(wait)
        except Exception as e:
            if attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_DELAY)
            else:
                logger.error(f"图片处理最终失败 [{image_path}]: {e}")
                return None
```

### 4.5 取消支持

每张图处理前检查 `task.status == "cancelled"`，已处理的保留，未处理的停止。

### 4.6 数据库会话管理

```python
# 每完成一张图独立 commit，不使用单一大事务
async def _process_product_images(db_factory, product, ...):
    for idx, img_path in enumerate(image_paths):
        async with db_factory() as db:
            product = await db.get(Product, product_id)
            if not product:
                return  # 商品已被删除
            # ... 处理单张图 ...
            product.ai_images = updated_list
            await db.commit()
```

### 4.7 并发与限流

- **串行处理**，逐个商品逐张图
- 配置项 `OPENAI_RATE_LIMIT_DELAY = 2`（每张图之间间隔秒数）
- 单任务上限 `MAX_IMAGES_PER_TASK = 50` 张

---

## 五、API 设计

### POST /api/jvlang/ai/process-images

```json
// Request
{
  "product_ids": [1, 2, 3],
  "scene": "outdoor",      // outdoor | studio | indoor | store
  "preview": false,         // true=只处理第一张，用于预览
  "force": false            // 强制重新生成
}

// Response
{"ok": true, "task_id": 42}
```

### GET /api/jvlang/ai/process-images/{task_id}

```json
{
  "ok": true,
  "task": {
    "id": 42,
    "status": "running",
    "progress": {
      "total_products": 3,
      "completed_products": 1,
      "total_images": 15,
      "completed_images": 4,
      "current_product_id": 2,
      "current_product_title": "韩版女童春秋..."
    },
    "result": {
      "success_count": 4,
      "failed_count": 0,
      "skipped_count": 0
    }
  }
}
```

### POST /api/jvlang/ai/process-images/{task_id}/cancel

```json
{"ok": true}
```

---

## 六、前端改动

### 6.1 StepReview — AI 处理按钮

- 勾选商品后，出现"AI 处理"按钮
- 点击弹出 Modal：
  - 场景选择（4 个卡片：户外/白底/室内/店铺，单选）
  - "先预览一张" checkbox（默认勾选）
  - "强制重新生成" checkbox（默认不勾选）
- 确认后发起请求，显示进度浮窗
- 完成：toast 通知，刷新列表，已处理的商品显示"AI"角标
- 前端 3 秒轮询进度接口

### 6.2 Products 页面 — AI 处理按钮

- 商品列表每行或批量选择后，也有"AI 处理"入口
- 弹出同样的场景选择 Modal
- 支持对单个已上架商品做 AI 处理

### 6.3 StepUpload — 优先取 AI 图

```typescript
function getImageDirForUpload(product: Product): string | null {
  const aiImages: (string | null)[] = JSON.parse(product.ai_images || "[]");
  const validAiImages = aiImages.filter(Boolean);
  
  if (validAiImages.length > 0 && validAiImages.length === aiImages.length) {
    // AI 图完整，用 AI 图目录
    return path.dirname(validAiImages[0]!);
  }
  // AI 图不全（有 null 位），回退原图
  const mainImages = (product.main_images || "").split(";").filter(Boolean);
  return mainImages.length > 0 ? path.dirname(mainImages[0]) : null;
}
```

**回退逻辑**：AI 图不全（部分处理失败）→ 保守回退用原图，避免上架时图片数量不足。

### 6.4 Products 列表/详情 — 优先展示 AI 图

解析 `ai_images` JSON，第一张非 null 图用于缩略图。有 AI 图时优先显示，否则回退 `oss_image_urls`。

### 6.5 新增 API 调用

```typescript
// jvlang-api.ts
export async function startAIProcess(
  productIds: number[], scene: string, preview?: boolean, force?: boolean
) {
  return api.post("/ai/process-images", { product_ids: productIds, scene, preview, force });
}
export async function getAIProcessProgress(taskId: number) {
  return api.get(`/ai/process-images/${taskId}`);
}
export async function cancelAIProcess(taskId: number) {
  return api.post(`/ai/process-images/${taskId}/cancel`);
}
```

---

## 七、配置

```python
# config.py 新增

# OpenAI API
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_IMAGE_MODEL = "gpt-image-2"
OPENAI_IMAGE_QUALITY = "high"    # low | medium | high
OPENAI_IMAGE_SIZE = "1024x1024"  # 1:1，由场景比例决定

# AI 处理控制
AI_IMAGE_SUBDIR = "gpt_processed"
AI_IMAGE_FORMAT = "JPEG"
AI_IMAGE_QUALITY = 95            # JPG 质量 1-100
MAX_IMAGES_PER_TASK = 50         # 单任务最大处理张数（费用上限 ~$8.5）
RATE_LIMIT_DELAY = 2             # 每张图之间间隔秒数
```

---

## 八、成本与预算

### 8.1 单张成本

| 质量 | 估价 |
|------|------|
| high | ~$0.17/张 |
| medium | ~$0.04/张 |

推荐 high，童装面料质感和颜色还原要求高。白底场景可降为 medium。

### 8.2 批量成本

| 商品 | 每品图数 | 单张 | 总成本 |
|------|---------|------|--------|
| 10 | 5 | $0.17 | ~$8.5 (¥61) |
| 50 | 5 | $0.17 | ~$42.5 (¥305) |
| 100 (上限) | 5 | $0.17 | ~$85 (¥610) |

LLM 特征提取成本：~$0.00015/商品，几乎忽略。

### 8.3 成本控制

- 幂等跳过已处理（最大省钱点）
- 预览模式先看效果再批量
- `MAX_IMAGES_PER_TASK = 50` 单任务硬上限
- 场景 2（白底）可配 medium 质量

---

## 九、风险与限制

| 风险 | 影响 | 缓解 |
|------|------|------|
| 服装细节走样 | 货不对板→退货 | prompt 强调"不可改变"；前置验证 3-5 个商品 |
| API 不稳定/限流 | 处理中断 | 重试 2 次+指数退避；幂等可续传 |
| 成本超预期 | 利润侵蚀 | 预览模式 + MAX_IMAGES_PER_TASK + 幂等 |
| 儿童形象合规 | 平台审核不通过 | positive 场景 + 无性感化描述 + 纯儿童模特 |
| 内容审查拦截 | 某张图无法生成 | 不重试，标记失败，不阻塞其他图 |
| 商品处理中被删除 | 更新不存在的记录 | 每张图前检查 product 是否存在 |
| 原图有水印 | AI 图带水印痕迹 | prompt 负面约束明确排除 |
| 模型下架/API 变更 | 功能不可用 | config 里单独配置模型名，易替换 |
| 数据库 session 超时 | 长任务丢失进度 | 每张图独立 commit |

---

## 十、文件改动清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `backend/jvlang/models.py` | 修改 | Product 新增 `ai_images` (JSON) + `ai_features_json` |
| `backend/jvlang/config.py` | 修改 | 新增 OpenAI 配置项 |
| `backend/jvlang/services/ai_prompt_builder.py` | **新建** | 4 种场景 Prompt 模板 + per-product 变量填充 |
| `backend/jvlang/services/ai_image_processor.py` | **新建** | 核心处理：API 调用 + 图片下载 + 进度上报 |
| `backend/jvlang/routers/ai_images.py` | **新建** | POST/GET/cancel 三个端点 |
| `backend/jvlang/router.py` | 修改 | 注册 ai_images 路由 |
| `backend/jvlang/services/task_executor.py` | 修改 | `type="ai-process"` 分支（不依赖 agent_registry） |
| `frontend/src/lib/jvlang-api.ts` | 修改 | 3 个 API 调用 |
| `frontend/../workflow/StepReview.tsx` | 修改 | AI 处理按钮 + 场景 Modal + 进度浮窗 |
| `frontend/../workflow/StepUpload.tsx` | 修改 | 优先取 AI 图，不全时回退原图 |
| `frontend/../Products.tsx` | 修改 | 展示 AI 图 + AI 处理入口 |

---

## 十一、明确排除（V1 不做）

- ❌ 不处理 SKU 图（已知不一致：主图 AI 模特，SKU 图原图白底，后续单独方案）
- ❌ 不处理视频
- ❌ 不保证跨商品模特一致性（不同商品可以有不同模特）
- ❌ 不自动触发（必须手动点按钮）
- ❌ 不做平台专属尺寸适配（后续按需加）
- ❌ 不做 Revert/撤销功能（数据库层面可手动清空 ai_images 字段回退）

---

## 十二、验收标准

1. **预览模式**：勾选 1 商品 → 选场景 → 勾"先预览一张"→ 只处理第一张图 → 完成后展示结果
2. **批量处理**：勾选 3 商品 → 不勾预览 → 15 张图在 5 分钟内处理完 → 每商品 5 张 AI 图
3. **幂等**：再次发起相同商品 → 全部跳过（除非 force=true）
4. **存储**：AI 图存 `{product}/gpt_processed/img_0X.jpg`，JPG 格式
5. **上架集成**：StepUpload 自动用 AI 图目录；AI 图不全时回退原图
6. **取消**：处理中取消 → 已完成部分持久化，状态=cancelled
7. **错误容忍**：单张失败 → 对应位 null，其他图正常处理，不阻塞
8. **OSS 同步**：第一张 AI 图替换 oss_image_urls，前端立即可见
9. **费用上限**：超过 50 张图拒绝处理
10. **Products 页**：任意商品可直接发起 AI 处理
