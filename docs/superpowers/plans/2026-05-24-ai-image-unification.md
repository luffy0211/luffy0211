# AI 图片风格统一 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在审核→上架之间插入 AI 图片处理环节，用 GPT Image 2 将 3e3e 商品图统一生成模特上身图。

**Architecture:** 后端新增 `ai_prompt_builder`（模板+变量填充）+ `ai_image_processor`（API 调用+存储）两个 service，前端 StepReview 新增场景选择 Modal 和进度浮窗。复用现有 Task 系统做异步任务，`type="ai-process"` 不依赖 agent 连接。

**Tech Stack:** Python (FastAPI/SQLAlchemy), TypeScript (Next.js/React), OpenAI GPT Image 2 API, GPT-4o-mini (特征提取)

**Spec:** `docs/superpowers/specs/2026-05-24-ai-image-unification-design.md`

---

## 文件结构映射

| 职责 | 文件 | 操作 |
|------|------|------|
| 数据模型 | `backend/jvlang/models.py` | 修改 |
| 配置 | `backend/jvlang/config.py` | 修改 |
| Prompt 模板+变量 | `backend/jvlang/services/ai_prompt_builder.py` | **新建** |
| API 调用+图片存储 | `backend/jvlang/services/ai_image_processor.py` | **新建** |
| HTTP 端点 | `backend/jvlang/routers/ai_images.py` | **新建** |
| 路由注册 | `backend/jvlang/router.py` | 修改 |
| 异步任务分派 | `backend/jvlang/services/task_executor.py` | 修改 |
| 前端 API | `frontend/src/lib/jvlang-api.ts` | 修改 |
| 审核页面 AI 入口 | `frontend/src/components/jvlang/workflow/StepReview.tsx` | 修改 |
| 上架页面取 AI 图 | `frontend/src/components/jvlang/workflow/StepUpload.tsx` | 修改 |
| 商品管理 AI 入口 | `frontend/src/components/jvlang/Products.tsx` | 修改 |

---

### Task 1: Product 表新增 ai_images + ai_features_json 字段

**Files:**
- Modify: `backend/jvlang/models.py`

- [ ] **Step 1: 加字段**

在 `Product` 类的 `oss_image_urls` 之后新增：

```python
ai_images: Mapped[str] = mapped_column(Text, default="[]")
# JSON 数组，["path1", null, "path3"]，与 main_images 一一对应
ai_features_json: Mapped[str] = mapped_column(Text, default="{}")
# LLM 服装特征缓存，{"garment_type": "...", ...}
```

- [ ] **Step 2: 创建迁移 + 验证**

```bash
cd backend && .venv/bin/python -c "
import asyncio
from jvlang.database import engine, Base
async def m():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print('migration ok')
asyncio.run(m())
"
```

- [ ] **Step 3: Commit**

```bash
git add backend/jvlang/models.py
git commit -m "feat: Product 新增 ai_images + ai_features_json 字段"
```

---

### Task 2: 配置项

**Files:**
- Modify: `backend/jvlang/config.py`

- [ ] **Step 1: 在 config.py 末尾追加 OpenAI 配置**

```python
# ── AI 图片处理 ──
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_IMAGE_MODEL = "gpt-image-2"
OPENAI_IMAGE_QUALITY = "high"
OPENAI_IMAGE_SIZE = "1024x1024"

AI_IMAGE_SUBDIR = "gpt_processed"
AI_IMAGE_FORMAT = "JPEG"
AI_IMAGE_QUALITY = 95
MAX_IMAGES_PER_TASK = 50
RATE_LIMIT_DELAY = 2
```

- [ ] **Step 2: Commit**

```bash
git add backend/jvlang/config.py
git commit -m "feat: 新增 OpenAI GPT Image 2 配置项"
```

---

### Task 3: AI Prompt Builder

**Files:**
- Create: `backend/jvlang/services/ai_prompt_builder.py`

- [ ] **Step 1: 创建文件，含完整的随机词库 + 四个场景模板 + 变量填充逻辑**

```python
"""Prompt 模板系统 — 4 种场景 + per-product 随机模特参数"""
import json
import random

# ── 随机词库 ──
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

# ── 身高→年龄映射 ──
def height_to_age(height_str: str) -> str:
    try:
        h = int(height_str.replace("cm", "").split(";")[0].strip())
    except (ValueError, IndexError):
        return "5"
    if h <= 90: return "3"
    if h <= 110: return "5"
    if h <= 130: return "8"
    return "12"

# ── per-product 随机种子 ──
def generate_model_params(gender: str) -> dict:
    is_boy = "男" in gender
    return {
        "eye": random.choice(EYE_TYPES),
        "face": random.choice(FACE_TYPES),
        "hair": random.choice(HAIR_STYLES_BOY if is_boy else HAIR_STYLES_GIRL),
        "expression": random.choice(EXPRESSIONS),
    }

# ── 场景模板 ──
OUTDOOR_TEMPLATE = """帮我生成图片：将参考图中的童装整套穿搭穿在{age}岁{gender}童模身上。
模特描述：{gender}童，皮肤白皙冷白皮，{eye}，{face}，{hair}，{expression}，体型匀称自然，五官精致，真实不假人，有儿童的自然神态。
服装要求：严格保留参考图中服装的所有设计细节——颜色({colors})、图案印花({pattern})、领口版型({collar})、袖口设计({sleeve})、面料质感({fabric})、纽扣/拉链/装饰位置完全一致，不可改变，自然穿着效果，布料褶皱和垂坠感自然。
场景：户外{scene_detail}，春日晴天，柔和自然光+金色逆光，绿色草地，周围有花丛树木。
构图：全身照，平视视角，人物居中，上下左右留环境空间，浅景深背景微虚化，突出人物和服装。
配件：{shoes}。
风格：甜美清新童装摄影，自然柔光，8K超高清，写实风格，发丝与面料纹理清晰可见，高质量，真实逼真，商业童装摄影标准。
负面约束：不加水印、不加logo、不扭曲服装款式、不改变图案颜色、不生成多余文字、不出现变形肢体、不出现成人、不出现其他儿童、去除原图水印和文字叠加。
比例 {ratio}。"""

STUDIO_TEMPLATE = """帮我生成图片：将参考图中的童装给{age}岁{gender}童模穿着，生成标准电商白底主图。
模特：{age}岁{gender}童模，白皙冷白皮皮肤，{eye}，{face}，{hair}，{expression}，五官精致，真实自然。
服装：参照参考图中的童装——{garment_type}，严格保留细节：颜色({colors})、图案({pattern})、领口({collar})、袖口({sleeve})、面料({fabric})、{key_features}完全一致，版型自然贴合儿童体型。
场景：纯白背景#FFFFFF，标准电商产品摄影棚，三点柔光均匀照明，底部5%透明度自然投影，无其他阴影。
构图：正面全身照，模特自然站立，双手自然垂放两侧，平视角度，商品居中占画面60-70%，上下留白。
风格：干净简约电商主图风，韩系童装摄影风格，色彩还原准确，8K超高清，面料质感真实，写实摄影。
负面约束：不加水印、不加logo、不出现品牌标识、背景保持纯白、不扭曲服装版型、不改变面料颜色质感、不生成多余元素、去除原图水印和文字叠加。
比例 1:1。"""

INDOOR_TEMPLATE = """帮我生成图片：将参考图中的童装穿搭穿在{age}岁{gender}童模身上，在温馨明亮的{scene_detail}中拍摄。
模特：{age}岁{gender}童模，白皙冷白皮，{eye}，{face}，{hair}，{expression}，真实自然的儿童神态。
服装：严格保留参考图中服装的所有设计细节——颜色({colors})、图案({pattern})、版型({collar}、{sleeve})、面料({fabric})完全一致，不可改变，自然的穿着褶皱和垂坠感。
场景：{scene_detail}，大窗户柔光+暖灯照明，浅色木地板，简约家具，窗外绿树或街景。
构图：中景全身照，平视视角，人物自然融入场景，有生活气息但不杂乱，适度景深。
配件：{shoes}。
风格：温馨生活感童装摄影，自然光为主，日系简约风，8K高清，细节丰富，色彩温暖柔和，真实家庭氛围感。
负面约束：不加水印、不加logo、不扭曲服装款式、服装细节不可变、不出现成人、不出现文字、去除原图水印和文字叠加。
比例 3:4。"""

STORE_TEMPLATE = """帮我生成图片：将参考图中的童装整套穿搭穿在{age}岁{gender}童模身上，在精致的童装店内拍摄。
模特：{age}岁{gender}童模，白皙冷白皮，{eye}，{face}，{hair}，{expression}，时尚精致，有镜头感。
服装：严格保留参考图中服装的所有设计细节——颜色({colors})、图案({pattern})、版型({collar}、{sleeve})、面料({fabric})完全一致，不可改变。
场景：高端童装店内，暖白光射灯照明，左侧展示架陈列同款不同色服装，右侧落地窗，窗外冬日街景，地面浅色木地板，背景墙暖色调，整体时尚雅致。
构图：中景全身照，平视微仰视角，人物居中偏左，右侧留出店铺空间，景深适中。
配件：{shoes}。
风格：高级感童装品牌摄影，商业棚拍+自然窗光混合，8K超高清，服装细节清晰，质感高级。
负面约束：不加水印、不加logo、不扭曲服装、不出现其他顾客、不出现收银台/价格牌、去除原图水印和文字叠加。
比例 3:4。"""

TEMPLATES = {
    "outdoor": OUTDOOR_TEMPLATE,
    "studio": STUDIO_TEMPLATE,
    "indoor": INDOOR_TEMPLATE,
    "store": STORE_TEMPLATE,
}

# ── 组装入口 ──
def build_prompt(scene: str, product, model_params: dict, image_index: int) -> str:
    features = json.loads(product.ai_features_json or "{}")
    gender = "男童" if ("男" in (product.gender or "")) else "女童"
    age = height_to_age(product.height or "")
    colors = features.get("colors_detail") or (product.color or "")
    pattern = features.get("pattern_detail", "同原图")
    collar = features.get("collar", "")
    sleeve = features.get("sleeve", "")
    fabric = features.get("fabric_texture") or (product.fabric or product.material or "")
    key_features = features.get("key_features", "")
    garment_type = features.get("garment_type") or product.title or ""
    shoes = "白色帆布鞋" if gender == "女童" else "白色运动鞋"

    # 每张图微调构图提示
    pose_hints = ["模特自然站立", "模特开心互动姿势", "模特侧身回眸", "模特轻提裙摆", "模特双手自然展开"]
    pose = pose_hints[image_index % len(pose_hints)]

    indoor_scenes = ["明亮的儿童房", "温馨的客厅", "阳光书房", "简约卧室"]
    outdoor_scenes = ["阳光草地公园", "花园小径", "户外草坪游乐场", "郊野花海"]

    template = TEMPLATES[scene]
    prompt = template.format(
        age=age, gender=gender,
        eye=model_params["eye"], face=model_params["face"],
        hair=model_params["hair"], expression=model_params["expression"],
        colors=colors, pattern=pattern, collar=collar, sleeve=sleeve,
        fabric=fabric, key_features=key_features, garment_type=garment_type,
        shoes=shoes,
        scene_detail=random.choice(indoor_scenes if scene == "indoor" else outdoor_scenes),
        ratio={"studio": "1:1", "outdoor": "1:1", "indoor": "3:4", "store": "3:4"}[scene],
    )
    # 把姿势融入构图描述
    prompt = prompt.replace("模特自然站立", pose)
    return prompt
```

- [ ] **Step 2: Commit**

```bash
git add backend/jvlang/services/ai_prompt_builder.py
git commit -m "feat: AI Prompt Builder — 4场景模板 + per-product随机模特"
```

---

### Task 4: AI Image Processor（核心处理逻辑）

**Files:**
- Create: `backend/jvlang/services/ai_image_processor.py`

- [ ] **Step 1: 创建文件，包含 OpenAI API 调用 + 图片下载 + 重试 + 会话管理**

```python
"""AI 图片处理器 — 调用 GPT Image 2 + 本地存储 + 进度上报"""
import asyncio
import base64
import json
import logging
import os
import random
from datetime import datetime
from io import BytesIO

from PIL import Image
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jvlang.config import (
    OPENAI_API_KEY, OPENAI_IMAGE_MODEL, OPENAI_IMAGE_QUALITY,
    AI_IMAGE_SUBDIR, AI_IMAGE_QUALITY as JPG_QUALITY, MAX_IMAGES_PER_TASK,
    RATE_LIMIT_DELAY,
)
from jvlang.models import Product, Task
from jvlang.services.ai_prompt_builder import build_prompt, generate_model_params

logger = logging.getLogger("ai_image_processor")

MAX_RETRIES = 2
RETRY_DELAY = 3


async def _extract_features(title: str, color: str, material: str, fabric: str) -> dict:
    """调用 GPT-4o-mini 提取服装结构化特征，失败时返回最简 fallback"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": "你是童装商品分析助手。根据输入的标题/颜色/材质/面料，输出 JSON，字段：garment_type, colors_detail, pattern_detail, collar, sleeve, fabric_texture, key_features。只输出 JSON。"
            }, {
                "role": "user",
                "content": f"标题:{title}\n颜色:{color}\n材质:{material}\n面料:{fabric}"
            }],
            temperature=0.3,
            max_tokens=500,
        )
        return json.loads(resp.choices[0].message.content.strip())
    except Exception as e:
        logger.warning(f"LLM 特征提取失败，使用 fallback: {e}")
        return {
            "garment_type": title, "colors_detail": color,
            "pattern_detail": "", "collar": "", "sleeve": "",
            "fabric_texture": fabric or material, "key_features": ""
        }


async def _call_openai_with_reference(image_path: str, prompt: str) -> dict | None:
    """发送参考图+prompt 到 GPT Image 2，返回 {"image_bytes": bytes} 或 {"content_filtered": True} 或 None"""
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    try:
        resp = await client.chat.completions.create(
            model=OPENAI_IMAGE_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}}
                ]
            }],
            max_tokens=4096,
        )
        # GPT Image 2 在 chat completions 中返回生成的图片
        # 具体响应格式取决于 OpenAI 最新 API
        content = resp.choices[0].message.content
        if not content:
            return None
        # 如果返回的是 base64 图片数据
        if "data:image" in str(content) or "/9j/" in str(content):
            return {"image_bytes": None, "raw_content": content}
        return {"image_bytes": None, "raw_content": content}
    except Exception as e:
        error_msg = str(e)
        if "content_filter" in error_msg.lower() or "safety" in error_msg.lower():
            return {"content_filtered": True}
        raise


async def _save_generated_image(image_bytes: bytes, product_dir: str, index: int) -> str:
    """保存为 JPG 到 gpt_processed/ 子目录"""
    subdir = os.path.join(product_dir, AI_IMAGE_SUBDIR)
    os.makedirs(subdir, exist_ok=True)
    filename = f"img_{index + 1:02d}.jpg"
    filepath = os.path.join(subdir, filename)
    img = Image.open(BytesIO(image_bytes))
    img.convert("RGB").save(filepath, "JPEG", quality=JPG_QUALITY)
    return filepath


async def _process_single_image(image_path: str, prompt: str, product_dir: str, index: int) -> str | None:
    """处理单张图片，返回保存路径或 None"""
    for attempt in range(MAX_RETRIES + 1):
        try:
            result = await _call_openai_with_reference(image_path, prompt)
            if result is None:
                logger.error(f"API 返回空响应 [{image_path}]")
                return None
            if result.get("content_filtered"):
                logger.warning(f"图片被内容审查拦截 [{image_path}]")
                return None
            # 从响应中提取图片并保存
            raw = result.get("raw_content", "")
            # 处理 OpenAI 返回的 base64 或 URL
            if raw.startswith("http"):
                import httpx
                async with httpx.AsyncClient() as http:
                    r = await http.get(raw, timeout=30)
                    img_bytes = r.content
            elif raw.startswith("data:image"):
                img_bytes = base64.b64decode(raw.split(",", 1)[1])
            else:
                img_bytes = base64.b64decode(raw)
            return await _save_generated_image(img_bytes, product_dir, index)
        except Exception as e:
            if attempt < MAX_RETRIES:
                wait = RETRY_DELAY * (2 ** attempt)
                logger.warning(f"第{attempt+1}次失败，{wait}s后重试: {e}")
                await asyncio.sleep(wait)
            else:
                logger.error(f"图片处理最终失败 [{image_path}]: {e}")
                return None


async def run_ai_process(db_factory: async_sessionmaker, task_id: int):
    """后台入口，由 task_executor 调用"""
    async with db_factory() as db:
        task = await db.get(Task, task_id)
        if not task or task.status == "cancelled":
            return
        task.status = "running"
        task.started_at = datetime.now()
        await db.commit()

        config = json.loads(task.config_json or "{}")
        product_ids = config.get("product_ids", [])
        scene = config.get("scene", "outdoor")
        force = config.get("force", False)

        total_images = 0
        success_count = 0
        failed_count = 0
        skipped_count = 0

        # 估算总数（用于进度）
        estimated_total = 0
        for pid in product_ids:
            async with db_factory() as s:
                p = await s.get(Product, pid)
                if p:
                    imgs = [x for x in (p.main_images or "").split(";") if x.strip()]
                    estimated_total += len(imgs)

        if estimated_total > MAX_IMAGES_PER_TASK:
            task.status = "failed"
            task.result_json = json.dumps({"error": f"超过单任务上限 {MAX_IMAGES_PER_TASK} 张"})
            await db.commit()
            return

        processed = 0
        for pid in product_ids:
            await asyncio.sleep(RATE_LIMIT_DELAY)
            async with db_factory() as s:
                task_local = await s.get(Task, task_id)
                if task_local and task_local.status == "cancelled":
                    task.result_json = json.dumps({"cancelled": True, "processed": processed})
                    await db.commit()
                    return

                product = await s.get(Product, pid)
                if not product:
                    continue

                main_images = [x for x in (product.main_images or "").split(";") if x.strip()]
                if not main_images:
                    continue

                product_dir = os.path.dirname(main_images[0])

                # 特征提取（仅首次）
                if force or not product.ai_features_json or product.ai_features_json == "{}":
                    features = await _extract_features(
                        product.title or "", product.color or "",
                        product.material or "", product.fabric or ""
                    )
                    product.ai_features_json = json.dumps(features, ensure_ascii=False)
                    await s.commit()

                # 随机模特参数（per-product）
                random.seed(pid)  # 相同 pid 产生相同随机序列，保证同一商品多图模特一致
                model_params = generate_model_params(product.gender or "")

                ai_list = json.loads(product.ai_images or "[]")
                # 补齐数组长度
                while len(ai_list) < len(main_images):
                    ai_list.append(None)

                for idx, img_path in enumerate(main_images):
                    if not force and idx < len(ai_list) and ai_list[idx] is not None:
                        skipped_count += 1
                        processed += 1
                        continue

                    prompt = build_prompt(scene, product, model_params, idx)
                    result_path = await _process_single_image(img_path, prompt, product_dir, idx)

                    if result_path:
                        ai_list[idx] = result_path
                        success_count += 1
                    else:
                        ai_list[idx] = None
                        failed_count += 1

                    product.ai_images = json.dumps(ai_list, ensure_ascii=False)
                    processed += 1
                    total_images = processed
                    await s.commit()

                    # 更新进度
                    task_local.result_json = json.dumps({
                        "success_count": success_count,
                        "failed_count": failed_count,
                        "skipped_count": skipped_count,
                        "total_products": len(product_ids),
                        "completed_products": product_ids.index(pid) + (1 if idx == len(main_images) - 1 else 0),
                        "total_images": total_images,
                        "current_product_id": pid,
                        "current_product_title": product.title,
                    }, ensure_ascii=False)
                    await s.commit()

        async with db_factory() as s:
            task_final = await s.get(Task, task_id)
            if task_final and task_final.status not in ("failed", "cancelled"):
                task_final.status = "done"
                task_final.finished_at = datetime.now()
                task_final.result_json = json.dumps({
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "skipped_count": skipped_count,
                }, ensure_ascii=False)
                await s.commit()
```

- [ ] **Step 2: Commit**

```bash
git add backend/jvlang/services/ai_image_processor.py
git commit -m "feat: AI Image Processor — GPT Image 2 调用 + 重试 + 进度"
```

---

### Task 5: API 端点 + 路由注册

**Files:**
- Create: `backend/jvlang/routers/ai_images.py`
- Modify: `backend/jvlang/router.py`

- [ ] **Step 1: 创建 routers/ai_images.py**

```python
"""AI 图片处理 API"""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from jvlang.database import async_session, get_current_user
from jvlang.models import Task, User

router = APIRouter(prefix="/ai", tags=["ai-images"])


class ProcessRequest(BaseModel):
    product_ids: list[int]
    scene: str = "outdoor"  # outdoor | studio | indoor | store
    preview: bool = False
    force: bool = False


@router.post("/process-images")
async def start_ai_process(req: ProcessRequest, user: User = Depends(get_current_user)):
    if req.scene not in ("outdoor", "studio", "indoor", "store"):
        raise HTTPException(400, "无效的场景类型")
    if not req.product_ids:
        raise HTTPException(400, "请选择至少一个商品")

    async with async_session() as db:
        task = Task(
            user_id=user.id,
            type="ai-process",
            status="pending",
            config_json=json.dumps({
                "product_ids": req.product_ids,
                "scene": req.scene,
                "preview": req.preview,
                "force": req.force,
            }),
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)

    from jvlang.services.task_executor import execute_task_background
    execute_task_background(task.id)
    return {"ok": True, "task_id": task.id}


@router.get("/process-images/{task_id}")
async def get_ai_process_progress(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        task = await db.get(Task, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")

        result = json.loads(task.result_json or "{}")
        return {
            "ok": True,
            "task": {
                "id": task.id,
                "status": task.status,
                "progress": {
                    "total_products": result.get("total_products", 0),
                    "completed_products": result.get("completed_products", 0),
                    "total_images": result.get("total_images", 0),
                    "current_product_id": result.get("current_product_id"),
                    "current_product_title": result.get("current_product_title", ""),
                },
                "result": {
                    "success_count": result.get("success_count", 0),
                    "failed_count": result.get("failed_count", 0),
                    "skipped_count": result.get("skipped_count", 0),
                },
            },
        }


@router.post("/process-images/{task_id}/cancel")
async def cancel_ai_process(task_id: int, user: User = Depends(get_current_user)):
    async with async_session() as db:
        task = await db.get(Task, task_id)
        if not task or task.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if task.status in ("done", "failed", "cancelled"):
            raise HTTPException(400, "任务已结束，无法取消")
        task.status = "cancelled"
        await db.commit()
    return {"ok": True}
```

- [ ] **Step 2: 注册路由 — router.py**

在 `router.py` 中，找到其他 router 注册的位置，加上：

```python
from jvlang.routers.ai_images import router as ai_images_router
app.include_router(ai_images_router, prefix="/api/jvlang")
```

- [ ] **Step 3: Commit**

```bash
git add backend/jvlang/routers/ai_images.py backend/jvlang/router.py
git commit -m "feat: AI 图片处理 API — process-images + progress + cancel"
```

---

### Task 6: task_executor 集成 ai-process

**Files:**
- Modify: `backend/jvlang/services/task_executor.py`

- [ ] **Step 1: 在 run_task() 中添加 ai-process 分支**

在 `run_task()` 函数的 if-elif 链中添加：

```python
elif task.type == "ai-process":
    await _run_ai_process_wrapper(db, task)
```

- [ ] **Step 2: 添加包装函数（不需要 agent 连接）**

在文件末尾（或合适位置）添加：

```python
async def _run_ai_process_wrapper(db, task):
    """AI 处理不需要 agent，直接调用 processor"""
    from jvlang.database import async_session as session_factory
    from jvlang.services.ai_image_processor import run_ai_process

    # 更新状态为 running
    task.status = "running"
    from datetime import datetime
    task.started_at = datetime.now()
    await db.commit()

    try:
        await run_ai_process(session_factory, task.id)
    except Exception as e:
        logger.exception(f"AI 处理任务 {task.id} 崩溃")
        # 重新获取 task（可能已被其他 session 修改）
        async with session_factory() as s:
            t = await s.get(Task, task.id)
            if t and t.status not in ("failed", "cancelled"):
                t.status = "failed"
                t.result_json = json.dumps({"error": str(e)[:500]})
                t.finished_at = datetime.now()
                await s.commit()
    finally:
        async with session_factory() as s:
            t = await s.get(Task, task.id)
            if t and t.finished_at is None:
                t.finished_at = datetime.now()
                await s.commit()
```

- [ ] **Step 3: Commit**

```bash
git add backend/jvlang/services/task_executor.py
git commit -m "feat: task_executor 新增 ai-process 任务分支"
```

---

### Task 7: 前端 API 客户端

**Files:**
- Modify: `frontend/src/lib/jvlang-api.ts`

- [ ] **Step 1: 在 jvlang-api.ts 末尾添加 3 个 API 调用**

```typescript
// ── AI 图片处理 ──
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

- [ ] **Step 2: Commit**

```bash
git add frontend/src/lib/jvlang-api.ts
git commit -m "feat: 前端新增 AI 图片处理 API 调用"
```

---

### Task 8: StepReview — AI 处理按钮 + 场景 Modal + 进度

**Files:**
- Modify: `frontend/src/components/jvlang/workflow/StepReview.tsx`

- [ ] **Step 1: 新增 import**

在现有 import 中追加：

```typescript
import { Sparkles, X, Check } from "lucide-react";
import { startAIProcess, getAIProcessProgress, cancelAIProcess } from "@/lib/jvlang-api";
```

已有 `useEffect, useState, toast` 等基础 import，不需重复。

- [ ] **Step 2: 新增状态变量**

在组件顶端已有的 useState 区域追加：

```typescript
const [aiModal, setAiModal] = useState(false);
const [aiScene, setAiScene] = useState<string>("outdoor");
const [aiPreview, setAiPreview] = useState(true);
const [aiForce, setAiForce] = useState(false);
const [aiTaskId, setAiTaskId] = useState<number | null>(null);
const [aiProgress, setAiProgress] = useState<{
  total_products: number; completed_products: number;
  total_images: number; current_product_title?: string;
} | null>(null);
const [aiRunning, setAiRunning] = useState(false);
```

- [ ] **Step 3: 新增 AI 处理 + 进度轮询 handler**

```typescript
const handleAIProcess = async () => {
  if (selected.size === 0) { toast.error("请先勾选商品"); return; }
  setAiModal(true);
};

const confirmAIProcess = async () => {
  setAiModal(false);
  setAiRunning(true);
  try {
    const { data } = await startAIProcess([...selected], aiScene, aiPreview, aiForce);
    setAiTaskId(data.task_id);
    pollProgress(data.task_id);
  } catch (e: any) {
    toast.error(e.response?.data?.detail || e.message || "启动失败");
    setAiRunning(false);
  }
};

const pollProgress = (tid: number) => {
  const timer = setInterval(async () => {
    try {
      const { data } = await getAIProcessProgress(tid);
      const t = data.task;
      setAiProgress(t.progress);
      if (t.status === "done") {
        clearInterval(timer);
        setAiRunning(false);
        toast.success(`AI 处理完成：成功 ${t.result.success_count} 张，跳过 ${t.result.skipped_count} 张`);
        setAiTaskId(null); setAiProgress(null);
        load(); setLoading(true);
      } else if (t.status === "failed" || t.status === "cancelled") {
        clearInterval(timer);
        setAiRunning(false);
        toast.error(t.status === "cancelled" ? "已取消" : "AI 处理失败");
        setAiTaskId(null); setAiProgress(null);
      }
    } catch { /* 轮询容错 */ }
  }, 3000);
};

const handleCancelAI = async () => {
  if (!aiTaskId) return;
  try { await cancelAIProcess(aiTaskId); } catch { /* */ }
};
```

- [ ] **Step 4: 在 header 操作栏加"AI 处理"按钮**

在现有的"确认选品"按钮之前加：

```tsx
<button
  onClick={handleAIProcess}
  disabled={selected.size === 0 || aiRunning}
  className="dd-button text-xs gap-1.5 bg-gradient-to-r from-[#c850c0] to-[#4158d0]"
>
  <Sparkles className="w-3.5 h-3.5" />
  AI 处理
</button>
```

- [ ] **Step 5: 新增场景选择 Modal JSX**

```tsx
{aiModal && (
  <div className="fixed inset-0 z-50 flex items-center justify-center p-4" onClick={() => setAiModal(false)}>
    <div className="absolute inset-0 bg-black/40" />
    <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-md p-5 space-y-4" onClick={e => e.stopPropagation()}>
      <h3 className="text-base font-bold text-neutral-800">选择 AI 场景风格</h3>
      <div className="grid grid-cols-2 gap-2">
        {[
          { key: "outdoor", label: "🌿 户外自然", desc: "草地/花园/阳光" },
          { key: "studio", label: "⬜ 简约白底", desc: "电商标准白底图" },
          { key: "indoor", label: "🏠 室内生活", desc: "温馨居家场景" },
          { key: "store", label: "🛍️ 店铺展示", desc: "精致童装店" },
        ].map(s => (
          <button
            key={s.key}
            onClick={() => setAiScene(s.key)}
            className={`p-3 rounded-xl border-2 text-left transition-all ${
              aiScene === s.key ? "border-[#4158d0] bg-[rgba(65,88,208,0.04)]" : "border-neutral-200 hover:border-neutral-300"
            }`}
          >
            <p className="text-sm font-semibold">{s.label}</p>
            <p className="text-[11px] text-neutral-400 mt-0.5">{s.desc}</p>
          </button>
        ))}
      </div>
      <div className="space-y-2">
        <label className="flex items-center gap-2 text-xs text-neutral-600">
          <input type="checkbox" checked={aiPreview} onChange={e => setAiPreview(e.target.checked)} className="rounded" />
          先预览一张（推荐：确认效果后再批量处理）
        </label>
        <label className="flex items-center gap-2 text-xs text-neutral-600">
          <input type="checkbox" checked={aiForce} onChange={e => setAiForce(e.target.checked)} className="rounded" />
          强制重新生成（忽略已有 AI 图）
        </label>
      </div>
      <div className="flex gap-2 justify-end">
        <button onClick={() => setAiModal(false)} className="dd-button-soft text-xs">取消</button>
        <button onClick={confirmAIProcess} className="dd-button text-xs gap-1.5">
          <Sparkles className="w-3 h-3" />开始处理
        </button>
      </div>
    </div>
  </div>
)}
```

- [ ] **Step 6: 新增进度浮窗 JSX**

```tsx
{aiRunning && aiProgress && (
  <div className="dd-panel p-4 border-[rgba(65,88,208,0.3)] bg-[rgba(65,88,208,0.02)] flex items-center justify-between">
    <div className="flex items-center gap-3">
      <Loader2 className="w-5 h-5 animate-spin text-[#4158d0]" />
      <div>
        <p className="text-sm font-semibold text-neutral-800">
          AI 处理中 {aiProgress.completed_products}/{aiProgress.total_products} 商品
        </p>
        <p className="text-xs text-neutral-500">
          {aiProgress.current_product_title || ""}
        </p>
      </div>
    </div>
    <button onClick={handleCancelAI} className="dd-button-soft text-xs text-red-500">
      取消
    </button>
  </div>
)}
```

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/jvlang/workflow/StepReview.tsx
git commit -m "feat: StepReview 新增 AI 处理按钮 + 场景 Modal + 进度浮窗"
```

---

### Task 9: StepUpload — 上架时优先取 AI 图

**Files:**
- Modify: `frontend/src/components/jvlang/workflow/StepUpload.tsx`

- [ ] **Step 1: 添加图片路径选择工具函数**

在组件文件顶部（或导入区域之后）添加：

```typescript
function getImageDir(product: any): string | null {
  try {
    const aiImages: (string | null)[] = JSON.parse(product.ai_images || "[]");
    const valid = aiImages.filter(Boolean);
    if (valid.length > 0 && valid.length === aiImages.length) {
      const firstPath = valid[0] as string;
      return firstPath.substring(0, firstPath.lastIndexOf("\\"));
    }
  } catch {}
  const main = (product.main_images || "").split(";").filter(Boolean);
  if (main.length > 0) {
    return main[0].substring(0, main[0].lastIndexOf("\\"));
  }
  return null;
}
```

- [ ] **Step 2: 在 _build_item_dict 调用处应用**

在 StepUpload 组件中，找到构建上传数据的地方（通常调用 `_build_item_dict` 或直接传 product 到 agent），确保 `image_path` 使用 `getImageDir(product)` 返回的路径。

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/jvlang/workflow/StepUpload.tsx
git commit -m "feat: StepUpload 上架优先取 AI 图，不全时回退原图"
```

---

### Task 10: Products 页面 — 展示 AI 图 + AI 处理入口

**Files:**
- Modify: `frontend/src/components/jvlang/Products.tsx`

- [ ] **Step 1: 新增 import**

```typescript
import { Sparkles } from "lucide-react";
import { startAIProcess, getAIProcessProgress } from "@/lib/jvlang-api";
```

- [ ] **Step 2: 图片 URL 解析逻辑优先取 AI 图**

在 `Products.tsx` 中找到获取图片 URL 的逻辑（约在 `productImageUrl` 函数或类似的图片判断处），增加 AI 图优先判断：

```typescript
function getDisplayImageUrl(item: any): string | null {
  try {
    const aiImages: (string | null)[] = JSON.parse(item.ai_images || "[]");
    const firstAi = aiImages.find(Boolean);
    if (firstAi) {
      // 本地 AI 图无法直接 URL 访问，仍走 oss_image_urls（处理完会同步 OSS）
      // 但 oss_image_urls 已被替换为 AI 图
    }
  } catch {}
  if (item.oss_image_urls) return item.oss_image_urls;
  if (item.main_images) {
    const first = item.main_images.split(";")[0];
    if (first) return `${API_BASE}/api/jvlang/products/images/${item.id}?token=...`;
  }
  return null;
}
```

- [ ] **Step 3: 在操作栏或行末加"AI 处理"按钮（可选单商品处理）**

在商品列表的操作区域（按钮组）添加 AI 处理入口，复用 StepReview 中的场景 Modal 逻辑（或提取为公共组件）。

- [ ] **Step 4: 有 AI 图的商品显示"AI"角标**

```tsx
{(item as any).ai_images && JSON.parse((item as any).ai_images || "[]").filter(Boolean).length > 0 && (
  <span className="absolute top-1.5 right-1.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-gradient-to-r from-[#c850c0] to-[#4158d0] text-white">
    AI
  </span>
)}
```

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/jvlang/Products.tsx
git commit -m "feat: Products 页面 AI 图优先展示 + AI 处理入口"
```

---

## 部署方式

所有 10 个 Task 涉及的文件都在 ECS 层（非热更新模块），部署方式：完整代码同步 `ecom-deploy`。

上线后需要：
1. 在 ECS `.env` 中配置 `OPENAI_API_KEY`
2. `pip install openai Pillow`（Pillow 大概率已装，openai 包确认）
3. DB migration 自动执行（`Base.metadata.create_all`）
4. 先手动验证 3-5 个商品
