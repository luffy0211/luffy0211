"""
笔记发布 API。

POST /api/jvlang/notes/publish   — 创建笔记发布任务
GET  /api/jvlang/notes/status/{id} — 查询发布状态
GET  /api/jvlang/notes/history   — 发布历史列表
"""

import asyncio
import json
import logging
import os
import re
import sys
import threading
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from jvlang.database import get_db
from jvlang.models import ImageTextContent, LoginState, User, Product, ProductListing, ShopAccount
from jvlang.routers.auth import get_current_user
from jvlang.services.capability_service import require_feature, require_platform

logger = logging.getLogger("jvlang.notes")

router = APIRouter(tags=["notes"])

RESULTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "results")
NOTE_DRAFT_KEY = "xhs_note_draft"

# 路径在 agent 那边（云端不一定有这些文件），云端只做基础合法性校验：
#   - 必须是字符串
#   - 长度合理
#   - 没有 NULL 字节（防止穿越攻击 + path injection）
#   - 没有 \r/\n 等控制字符
# 真正的白名单（IMAGE_ROOT/data 子树）由 agent 端在 rpc_publish_note 内执行
MAX_IMAGE_PATH_LEN = 1024
MAX_IMAGES_PER_NOTE = 10
XHS_SHOP_PLATFORM_CODES = ("xhs", "xhs_note", "xiaohongshu")
CONTENT_PLATFORM_CODES = ("doudian", "qianniu")
NOTE_PLATFORM_CODES = (*XHS_SHOP_PLATFORM_CODES, *CONTENT_PLATFORM_CODES)

CONTENT_TASK_STATUS: dict[str, dict] = {}
CONTENT_TASK_OWNER: dict[str, int] = {}
PLATFORM_COPY_DRAFT_KEYS = {
    "xhs": NOTE_DRAFT_KEY,
    "doudian": "doudian_note_draft",
    "qianniu": "qianniu_note_draft",
}
COPY_QUALITY_MIN_SCORE = 85


def _sanitize_image_paths(paths: list[str]) -> list[str]:
    """云端弱校验：合法性 + 长度 + 数量上限。真正的白名单在 agent 端做。"""
    if not paths:
        return []
    safe = []
    for p in paths[:MAX_IMAGES_PER_NOTE]:
        if not isinstance(p, str):
            continue
        if len(p) == 0 or len(p) > MAX_IMAGE_PATH_LEN:
            continue
        if "\x00" in p or "\r" in p or "\n" in p:
            continue
        safe.append(p.strip())
    return safe


class PublishNoteRequest(BaseModel):
    platform: str = "xhs"
    product_id: int = None  # 从已有商品数据创建笔记
    shop_account_id: int = None
    title: str = ""
    content: str = ""
    tags: list[str] = []
    images: list[str] = []  # 图片路径列表
    product_name: str = ""  # 挂链接用
    dry_run: bool = False
    review_seconds: int = 0  # 审查模式停留秒数
    ref_image_base64: str = ""  # 参考图 base64，用于 AI 生图
    browser_mode: str = "foreground"
    copy_quality_score: int = 0


class PublishNoteResponse(BaseModel):
    success: bool
    task_id: str = ""
    message: str = ""


class RepublishContentRequest(BaseModel):
    dry_run: bool = False
    browser_mode: str = "foreground"


class GenerateImagesRequest(BaseModel):
    product_id: int
    ref_image_base64: str = ""
    force: bool = False


class GenerateImagesResponse(BaseModel):
    success: bool
    generated: list[str] = []
    failed: int = 0
    total: int = 0
    error: str = ""
    cached: bool = False
    updated_at: str = ""


class NoteDraftResponse(BaseModel):
    success: bool
    images: list[str] = []
    title: str = ""
    content: str = ""
    tags: list[str] = []
    pinned_comment: str = ""
    title_candidates: list[str] = []
    facts_used: list[str] = []
    quality_score: int = 0
    quality_reasons: list[str] = []
    min_quality_score: int = COPY_QUALITY_MIN_SCORE
    updated_at: str = ""
    error: str = ""


def _load_ai_features(product: Product) -> dict:
    try:
        data = json.loads(product.ai_features_json or "{}")
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _copy_draft_key(platform: str) -> str:
    return PLATFORM_COPY_DRAFT_KEYS.get(_normalize_publish_platform(platform), NOTE_DRAFT_KEY)


def _get_note_draft(product: Product, platform: str = "xhs") -> dict:
    data = _load_ai_features(product)
    image_draft = data.get(NOTE_DRAFT_KEY, {})
    copy_draft = data.get(_copy_draft_key(platform), {})
    if not isinstance(image_draft, dict):
        image_draft = {}
    if not isinstance(copy_draft, dict):
        copy_draft = {}
    draft = dict(copy_draft)
    draft["images"] = image_draft.get("images", [])
    if not draft.get("images_updated_at"):
        draft["images_updated_at"] = image_draft.get("images_updated_at", "")
    if not draft.get("updated_at"):
        draft["updated_at"] = copy_draft.get("updated_at") or image_draft.get("updated_at", "")
    return draft


def _draft_image_urls(draft: dict) -> list[str]:
    images = draft.get("images", [])
    urls = []
    if isinstance(images, list):
        for item in images:
            if isinstance(item, str):
                url = item.strip()
            elif isinstance(item, dict):
                url = str(item.get("url", "")).strip()
            else:
                url = ""
            if url:
                urls.append(url)
    return urls


def _draft_updated_at(draft: dict) -> str:
    return str(
        draft.get("updated_at")
        or draft.get("copy_updated_at")
        or draft.get("images_updated_at")
        or ""
    )


async def _save_note_images_cache(db: AsyncSession, product: Product, urls: list[str]) -> str:
    now = datetime.now().isoformat()
    features = _load_ai_features(product)
    draft = features.get(NOTE_DRAFT_KEY, {})
    if not isinstance(draft, dict):
        draft = {}
    draft["images"] = [{"url": url, "created_at": now} for url in urls if url]
    draft["images_updated_at"] = now
    draft["updated_at"] = now
    features[NOTE_DRAFT_KEY] = draft
    product.ai_features_json = json.dumps(features, ensure_ascii=False)
    await db.commit()
    return now


async def _save_note_copy_cache(
    db: AsyncSession,
    product: Product,
    platform: str,
    title: str,
    content: str,
    tags: list[str],
    pinned_comment: str = "",
    quality: dict | None = None,
) -> str:
    now = datetime.now().isoformat()
    features = _load_ai_features(product)
    draft_key = _copy_draft_key(platform)
    draft = features.get(draft_key, {})
    if not isinstance(draft, dict):
        draft = {}
    draft.update({
        "title": title or "",
        "content": content or "",
        "tags": tags or [],
        "pinned_comment": pinned_comment or "",
        "copy_updated_at": now,
        "updated_at": now,
    })
    if quality:
        draft["copy_quality"] = {
            "title_candidates": quality.get("title_candidates", []),
            "facts_used": quality.get("facts_used", []),
            "quality_score": quality.get("quality_score", 0),
            "quality_reasons": quality.get("quality_reasons", []),
        }
    features[draft_key] = draft
    product.ai_features_json = json.dumps(features, ensure_ascii=False)
    await db.commit()
    return now


def _note_quality_fields(note_or_draft: dict) -> dict:
    quality = note_or_draft.get("copy_quality", note_or_draft)
    if not isinstance(quality, dict):
        quality = {}
    try:
        quality_score = int(quality.get("quality_score") or 0)
    except (TypeError, ValueError):
        quality_score = 0
    return {
        "title_candidates": quality.get("title_candidates", []) if isinstance(quality.get("title_candidates"), list) else [],
        "facts_used": quality.get("facts_used", []) if isinstance(quality.get("facts_used"), list) else [],
        "quality_score": quality_score,
        "quality_reasons": quality.get("quality_reasons", []) if isinstance(quality.get("quality_reasons"), list) else [],
    }


def _product_copy_dict(product: Product) -> dict:
    return {
        "name": product.title or "",
        "category": "童装",
        "price": product.price or "",
        "style": product.style or "",
        "season": product.season or "",
        "material": product.material or "",
        "fabric": product.fabric or "",
        "color": product.color or "",
        "sizes": product.height or "",
        "gender": product.gender or "",
        "safety_level": product.safety_level or "",
    }


def _copy_quality_score(note_or_draft: dict) -> int:
    return _note_quality_fields(note_or_draft)["quality_score"]


def _copy_quality_passes(note_or_draft: dict) -> bool:
    return _copy_quality_score(note_or_draft) >= COPY_QUALITY_MIN_SCORE


def _copy_has_material_claim_risk(note_or_draft: dict) -> bool:
    tags = note_or_draft.get("tags", [])
    if not isinstance(tags, list):
        tags = []
    combined = "\n".join([
        str(note_or_draft.get("title", "")),
        str(note_or_draft.get("content", "")),
        str(note_or_draft.get("body", "")),
        " ".join(str(tag) for tag in tags),
    ])
    return bool(
        re.search(r"100\s*%\s*(?:纯?棉|棉感?)", combined)
        or re.search(r"棉\s*\(\s*100\s*%\s*\)", combined)
        or re.search(r"棉\s*100\s*%", combined)
        or "百分百棉" in combined
        or "百分百纯棉" in combined
        or "纯棉" in combined
        or "全棉" in combined
    )


def _note_payload(title: str, content: str, tags: list[str], pinned_comment: str = "") -> dict:
    return {
        "title": title or "",
        "content": content or "",
        "tags": tags or [],
        "pinned_comment": pinned_comment or "",
    }


def _repair_copy_to_quality(platform: str, product_dict: dict, note: dict) -> dict:
    platform = _normalize_publish_platform(platform)
    if platform == "doudian":
        from jvlang.ai.doudian_copywriter import _normalize_note, generate_doudian_copy_sync

        repaired = _normalize_note(product_dict, note)
        return repaired if _copy_quality_passes(repaired) else generate_doudian_copy_sync(product_dict)
    if platform == "qianniu":
        from jvlang.ai.qianniu_copywriter import _normalize_note, generate_qianniu_copy_sync

        repaired = _normalize_note(product_dict, note)
        return repaired if _copy_quality_passes(repaired) else generate_qianniu_copy_sync(product_dict)

    from jvlang.services.note_copy_quality import optimize_note_copy

    repaired = optimize_note_copy(product_dict, note, "")
    if _copy_quality_passes(repaired):
        return repaired
    return optimize_note_copy(
        product_dict,
        {"title": "", "content": "", "tags": [], "pinned_comment": ""},
        "",
    )


def _ensure_publishable_copy(platform: str, product_dict: dict, note: dict) -> dict:
    note = _repair_copy_to_quality(platform, product_dict, note)
    quality = _note_quality_fields(note)
    if quality["quality_score"] < COPY_QUALITY_MIN_SCORE:
        reasons = "；".join(quality["quality_reasons"][:3]) or "文案质量未达标"
        raise ValueError(f"文案评分 {quality['quality_score']} 未达到 {COPY_QUALITY_MIN_SCORE}：{reasons}")
    return note


def _assert_frontend_copy_quality(score: int) -> None:
    if int(score or 0) < COPY_QUALITY_MIN_SCORE:
        raise HTTPException(
            400,
            f"文案评分未达到 {COPY_QUALITY_MIN_SCORE}，请先重新生成达标文案后再发布",
        )


def _safe_json_list(value) -> list:
    if isinstance(value, list):
        return value
    if not value:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return [p.strip() for p in value.split(";") if p.strip()]
    return []


def _dt(value: datetime | None) -> str:
    return value.isoformat() if value else ""


async def _get_user_xhs_listing(
    db: AsyncSession,
    user_id: int,
    product_id: int,
    shop_account_id: int | None = None,
    require_unique_shop: bool = False,
) -> tuple[Product, ProductListing, ShopAccount]:
    result = await db.execute(
        select(Product, ProductListing, ShopAccount)
        .join(ProductListing, Product.id == ProductListing.product_id)
        .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
        .where(
            Product.id == product_id,
            Product.user_id == user_id,
            ShopAccount.user_id == user_id,
            ShopAccount.platform_code.in_(XHS_SHOP_PLATFORM_CODES),
            ProductListing.platform_product_id != "",
        )
    )
    rows = list(result.all())
    if shop_account_id:
        rows = [row for row in rows if row[2].id == shop_account_id]
    if not rows:
        raise HTTPException(404, "商品不存在或尚未从系统上架并获取商品ID")
    shop_ids = {row[2].id for row in rows}
    if require_unique_shop and not shop_account_id and len(shop_ids) > 1:
        raise HTTPException(400, "该商品已上架到多个小红书店铺，请指定 shop_account_id 后再发布笔记")
    return rows[0]


def _normalize_publish_platform(platform: str) -> str:
    code = (platform or "xhs").strip().lower()
    if code in XHS_SHOP_PLATFORM_CODES:
        return "xhs"
    if code in CONTENT_PLATFORM_CODES:
        return code
    raise HTTPException(400, f"暂不支持该内容发布平台: {platform}")


def _platform_listing_codes(platform: str) -> tuple[str, ...]:
    platform = _normalize_publish_platform(platform)
    return XHS_SHOP_PLATFORM_CODES if platform == "xhs" else (platform,)


def _publish_login_capability(platform: str) -> str:
    return "content" if _normalize_publish_platform(platform) == "xhs" else "listing"


async def _require_note_publish_login_state(
    db: AsyncSession,
    user: User,
    *,
    platform: str,
    shop: ShopAccount,
) -> None:
    platform = _normalize_publish_platform(platform)
    if shop.user_id != user.id or shop.platform_code not in _platform_listing_codes(platform):
        raise HTTPException(400, "店铺账号与内容发布平台不匹配")
    if (shop.status or "active") != "active":
        raise HTTPException(400, f"店铺账号已停用: {shop.account_name}")

    capability = _publish_login_capability(platform)
    result = await db.execute(
        select(LoginState.id)
        .where(
            LoginState.user_id == user.id,
            LoginState.shop_account_id == shop.id,
            LoginState.platform_code == platform,
            LoginState.capability == capability,
            LoginState.login_status == "active",
            LoginState.agent_id != "",
        )
        .limit(1)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(400, f"{platform} 店铺未登录，请先在账号管理完成 {capability} 登录")


async def _get_user_product(
    db: AsyncSession,
    user_id: int,
    product_id: int,
) -> Product:
    product = await db.get(Product, product_id)
    if not product or product.user_id != user_id:
        raise HTTPException(404, "商品不存在")
    return product


async def _get_user_platform_listing(
    db: AsyncSession,
    user_id: int,
    product_id: int,
    platform: str,
    shop_account_id: int | None = None,
    require_unique_shop: bool = False,
) -> tuple[Product, ProductListing, ShopAccount]:
    result = await db.execute(
        select(Product, ProductListing, ShopAccount)
        .join(ProductListing, Product.id == ProductListing.product_id)
        .join(ShopAccount, ProductListing.shop_account_id == ShopAccount.id)
        .where(
            Product.id == product_id,
            Product.user_id == user_id,
            ShopAccount.user_id == user_id,
            ShopAccount.platform_code.in_(_platform_listing_codes(platform)),
            ProductListing.platform_product_id != "",
        )
    )
    rows = list(result.all())
    if shop_account_id:
        rows = [row for row in rows if row[2].id == shop_account_id]
    if not rows:
        raise HTTPException(404, "商品不存在，或尚未上架到该平台并获取商品ID")
    shop_ids = {row[2].id for row in rows}
    if require_unique_shop and not shop_account_id and len(shop_ids) > 1:
        raise HTTPException(400, "该商品已上架到多个店铺，请指定 shop_account_id 后再发布内容")
    return rows[0]


def _update_content_task_status(
    task_id: str,
    message: str,
    status: str = "running",
    step: int = 1,
    total: int = 2,
    **extra,
) -> None:
    CONTENT_TASK_STATUS[task_id] = {
        "task_id": task_id,
        "status": status,
        "step": step,
        "total": total,
        "message": message,
        "updated_at": datetime.now().isoformat(),
        **extra,
    }


def _execute_content_publish_background(
    *,
    task_id: str,
    user_id: int,
    product_id: int,
    platform: str,
    content_id: int,
    browser_mode: str,
    dry_run: bool,
    review_seconds: int = 0,
) -> None:
    CONTENT_TASK_OWNER[task_id] = user_id
    _update_content_task_status(
        task_id,
        "图文发布任务已创建，等待 Agent 执行",
        platform=platform,
        content_id=content_id,
    )

    def _target():
        if sys.platform.startswith("win"):
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            async def _run():
                from jvlang.services.content_scheduler import ContentScheduler

                _update_content_task_status(
                    task_id,
                    "正在调用平台图文发布自动化",
                    platform=platform,
                    content_id=content_id,
                )
                result = await ContentScheduler().publish_at_time(
                    product_id=product_id,
                    platform=platform,
                    content_type="image_text",
                    content_id=content_id,
                    browser_mode=browser_mode,
                    dry_run=dry_run,
                    review_seconds=review_seconds,
                )
                if result.get("success"):
                    raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
                    preview_result = dry_run or review_seconds > 0 or bool(result.get("dry_run") or raw.get("dry_run"))
                    _update_content_task_status(
                        task_id,
                        "预览完成" if preview_result else "发布成功",
                        status="done",
                        step=2,
                        total=2,
                        platform=platform,
                        content_id=content_id,
                        result=result,
                    )
                else:
                    _update_content_task_status(
                        task_id,
                        str(result.get("error") or "发布失败"),
                        status="failed",
                        step=2,
                        total=2,
                        platform=platform,
                        content_id=content_id,
                        result=result,
                    )

            loop.run_until_complete(_run())
        except Exception as exc:
            logger.exception("content publish task failed: %s", task_id)
            _update_content_task_status(
                task_id,
                str(exc),
                status="failed",
                step=2,
                total=2,
                platform=platform,
                content_id=content_id,
            )
        finally:
            loop.close()

    threading.Thread(target=_target, daemon=True).start()


@router.post("/generate-images", response_model=GenerateImagesResponse)
async def generate_images(
    body: GenerateImagesRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """AI 生成模特穿搭图 — 云端构建 prompt，委派 Agent 调用 API易。"""
    await require_feature(db, user, "notes")
    product = await _get_user_product(db, user.id, body.product_id)

    draft = _get_note_draft(product)
    cached_urls = _draft_image_urls(draft)
    if cached_urls and not body.force:
        return GenerateImagesResponse(
            success=True,
            generated=cached_urls,
            failed=0,
            total=len(cached_urls),
            cached=True,
            updated_at=_draft_updated_at(draft),
        )

    main_images = [p.strip() for p in (product.main_images or "").split(";") if p.strip()]
    if not main_images:
        raise HTTPException(400, "商品没有图片")

    # ── 1. 构建 3 张图的 prompts ──
    try:
        from jvlang.services.ai_prompt_builder import build_edit_prompts
        import random as _random

        _random.seed(product.id)
        prompts = build_edit_prompts(
            product.gender or "",
            has_scene_reference=bool(body.ref_image_base64),
        )
        model_path = (
            os.environ.get("AI_MODEL_IMAGE_GIRL", "")
            or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "models", "model_template_girl.png")
        )
        if not os.path.exists(model_path):
            model_path = ""
    except Exception as e:
        logger.exception("build prompt failed")
        return GenerateImagesResponse(success=False, error=f"prompt构建失败: {e}")

    # ── 2. 委派 Agent 生成 3 张图 ──
    try:
        from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
        import os as _os
        conn = agent_registry.get_any_for_user(user.id)
        result = await agent_registry.call(
            conn.agent_id,
            "generate_images",
            {
                "prompts": [p["prompt"] for p in prompts],
                "clothing_images": main_images[:1],  # 只用第一张白底衣服图
                "model_image": model_path,
                "ref_image_base64": body.ref_image_base64 or "",
                "api_base": _os.getenv("OPENAI_BASE_URL", "https://api.apiyi.com/v1"),
                "api_key": _os.getenv("OPENAI_API_KEY", ""),
                "model": _os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2-all"),
            },
            timeout=600.0,
        )
        # 上传 AI 图到 OSS
        urls = []
        if result.get("success") and result.get("generated_b64"):
            from jvlang.utils.oss_upload import _upload_image
            batch_id = datetime.now().strftime("%Y%m%d%H%M%S%f")
            for i, b64 in enumerate(result["generated_b64"]):
                tmp_path = ""
                try:
                    import base64 as _b64
                    import tempfile
                    img_data = _b64.b64decode(b64)
                    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                        tmp.write(img_data)
                        tmp_path = tmp.name
                    oss_url = _upload_image(tmp_path, body.product_id, f"ai_{batch_id}_{i+1}")
                    if oss_url:
                        urls.append(oss_url)
                except Exception:
                    logger.exception("OSS upload ai image failed")
                finally:
                    if tmp_path and os.path.exists(tmp_path):
                        os.unlink(tmp_path)
        updated_at = ""
        if urls:
            updated_at = await _save_note_images_cache(db, product, urls)
        return GenerateImagesResponse(
            success=result.get("success", False),
            generated=urls,
            failed=result.get("failed", 0),
            total=result.get("total", 0),
            error=result.get("error", ""),
            updated_at=updated_at,
        )
    except AgentNotConnected:
        return GenerateImagesResponse(success=False, error="本地代理未连接")
    except AgentCallError as e:
        return GenerateImagesResponse(success=False, error=str(e)[:500])
    except Exception as e:
        logger.exception("generate-images failed")
        return GenerateImagesResponse(success=False, error=str(e)[:500])


class GenerateCopyRequest(BaseModel):
    product_id: int
    platform: str = "xhs"
    force: bool = False


class GenerateCopyResponse(BaseModel):
    success: bool
    title: str = ""
    content: str = ""
    tags: list[str] = []
    pinned_comment: str = ""
    title_candidates: list[str] = []
    facts_used: list[str] = []
    quality_score: int = 0
    quality_reasons: list[str] = []
    min_quality_score: int = COPY_QUALITY_MIN_SCORE
    error: str = ""
    cached: bool = False
    updated_at: str = ""


@router.post("/generate-copy", response_model=GenerateCopyResponse)
async def generate_copy(
    body: GenerateCopyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """AI 生成笔记文案 — 优先走 Agent 端（可视觉分析本地图片），Agent 不在线则云端降级。"""
    await require_feature(db, user, "notes")
    platform = _normalize_publish_platform(body.platform)
    await require_platform(db, user, platform, "content_publish")
    product = await _get_user_product(db, user.id, body.product_id)
    product_dict = _product_copy_dict(product)

    draft = _get_note_draft(product, platform)
    if not body.force and (draft.get("title") or draft.get("content")):
        if _copy_quality_passes(draft):
            if _copy_has_material_claim_risk(draft):
                try:
                    repaired_draft = _ensure_publishable_copy(platform, product_dict, draft)
                except Exception:
                    repaired_draft = {}
            else:
                repaired_draft = draft
        else:
            repaired_draft = {}
        if repaired_draft:
            updated_at = _draft_updated_at(draft)
            if (
                repaired_draft.get("title") != draft.get("title")
                or repaired_draft.get("content") != draft.get("content")
                or repaired_draft.get("tags") != draft.get("tags")
            ):
                updated_at = await _save_note_copy_cache(
                    db,
                    product,
                    platform,
                    repaired_draft["title"],
                    repaired_draft["content"],
                    repaired_draft["tags"],
                    repaired_draft.get("pinned_comment", ""),
                    _note_quality_fields(repaired_draft),
                )
            return GenerateCopyResponse(
                success=True,
                title=str(repaired_draft.get("title", "")),
                content=str(repaired_draft.get("content", "")),
                tags=repaired_draft.get("tags", []) if isinstance(repaired_draft.get("tags"), list) else [],
                pinned_comment=str(repaired_draft.get("pinned_comment", "")),
                **_note_quality_fields(repaired_draft),
                cached=True,
                updated_at=updated_at,
            )
        logger.info(
            "[notes] cached %s copy below threshold, regenerating: product=%s score=%s",
            platform,
            product.id,
            _copy_quality_score(draft),
        )

    if platform == "doudian":
        try:
            from jvlang.ai.doudian_copywriter import generate_doudian_copy

            note = _ensure_publishable_copy(platform, product_dict, await generate_doudian_copy(product_dict))
            updated_at = await _save_note_copy_cache(
                db,
                product,
                platform,
                note["title"],
                note["content"],
                note["tags"],
                "",
                _note_quality_fields(note),
            )
            return GenerateCopyResponse(
                success=True,
                title=note["title"],
                content=note["content"],
                tags=note["tags"],
                pinned_comment="",
                **_note_quality_fields(note),
                updated_at=updated_at,
            )
        except Exception as e:
            logger.exception("generate doudian copy failed")
            return GenerateCopyResponse(success=False, error=str(e)[:500])

    if platform == "qianniu":
        try:
            from jvlang.ai.qianniu_copywriter import generate_qianniu_copy

            note = _ensure_publishable_copy(platform, product_dict, await generate_qianniu_copy(product_dict))
            note = _ensure_publishable_copy(platform, product_dict, note)
            updated_at = await _save_note_copy_cache(
                db,
                product,
                platform,
                note["title"],
                note["content"],
                note["tags"],
                "",
                _note_quality_fields(note),
            )
            return GenerateCopyResponse(
                success=True,
                title=note["title"],
                content=note["content"],
                tags=note["tags"],
                pinned_comment="",
                **_note_quality_fields(note),
                updated_at=updated_at,
            )
        except Exception as e:
            logger.exception("generate qianniu copy failed")
            return GenerateCopyResponse(success=False, error=str(e)[:500])

    # 视觉分析只用：白底图 + AI生成第一张
    main_images = [p.strip() for p in (product.main_images or "").split(";") if p.strip()]
    vision_images = []
    if main_images:
        vision_images.append(main_images[0])  # 白底图
        ai_dir = os.path.join(os.path.dirname(main_images[0]), "gpt_processed")
        ai_first = os.path.join(ai_dir, "img_01.jpg")
        if os.path.exists(ai_first):
            vision_images.append(ai_first)

    # ── 尝试走 Agent 端（可以做视觉分析） ──
    try:
        from jvlang.agent_registry import agent_registry, AgentNotConnected, AgentCallError
        import os as _os
        conn = agent_registry.get_any_for_user(user.id)
        note = await agent_registry.call(
            conn.agent_id,
            "generate_note",
            {
                "product": product_dict,
                "images": vision_images,
                "deepseek_key": _os.getenv("DEEPSEEK_API_KEY", ""),
                "vision_key": _os.getenv("DASHSCOPE_API_KEY", ""),
                "vision_base_url": "https://api.siliconflow.cn/v1",
                "vision_model": "Qwen/Qwen3-VL-32B-Instruct",
            },
            timeout=180.0,
        )
        if note.get("success"):
            note = _ensure_publishable_copy(platform, product_dict, note)
            updated_at = await _save_note_copy_cache(
                db,
                product,
                platform,
                note["title"],
                note["content"],
                note["tags"],
                note.get("pinned_comment", ""),
                _note_quality_fields(note),
            )
            return GenerateCopyResponse(
                success=True,
                title=note["title"],
                content=note["content"],
                tags=note["tags"],
                pinned_comment=note.get("pinned_comment", ""),
                **_note_quality_fields(note),
                updated_at=updated_at,
            )
        logger.warning(f"Agent generate_note 失败: {note.get('error')}, 降级云端")
    except (AgentNotConnected, AgentCallError, Exception) as e:
        logger.warning(f"Agent generate_note 不可用 ({e}), 降级云端纯文本生成")

    # ── 降级：云端纯文本生成 (DeepSeek-V4, 无视觉) ──
    try:
        from jvlang.ai.note_copywriter import generate_note
        note = _ensure_publishable_copy(platform, product_dict, await generate_note(product_dict, []))
        updated_at = await _save_note_copy_cache(
            db,
            product,
            platform,
            note["title"],
            note["content"],
            note["tags"],
            note.get("pinned_comment", ""),
            _note_quality_fields(note),
        )
        return GenerateCopyResponse(
            success=True,
            title=note["title"],
            content=note["content"],
            tags=note["tags"],
            pinned_comment=note.get("pinned_comment", ""),
            **_note_quality_fields(note),
            updated_at=updated_at,
        )
    except Exception as e:
        logger.exception("generate-copy failed")
        return GenerateCopyResponse(success=False, error=str(e)[:500])


@router.get("/draft/{product_id}", response_model=NoteDraftResponse)
async def get_note_draft(
    product_id: int,
    platform: str = Query("xhs"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    platform = _normalize_publish_platform(platform)
    product = await _get_user_product(db, user.id, product_id)
    draft = _get_note_draft(product, platform)
    if (draft.get("title") or draft.get("content")) and _copy_has_material_claim_risk(draft):
        try:
            product_dict = _product_copy_dict(product)
            repaired_draft = _ensure_publishable_copy(platform, product_dict, draft)
            if (
                repaired_draft.get("title") != draft.get("title")
                or repaired_draft.get("content") != draft.get("content")
                or repaired_draft.get("tags") != draft.get("tags")
            ):
                await _save_note_copy_cache(
                    db,
                    product,
                    platform,
                    repaired_draft["title"],
                    repaired_draft["content"],
                    repaired_draft["tags"],
                    repaired_draft.get("pinned_comment", ""),
                    _note_quality_fields(repaired_draft),
                )
            draft.update(repaired_draft)
        except Exception:
            pass
    tags = draft.get("tags", [])
    return NoteDraftResponse(
        success=True,
        images=_draft_image_urls(draft),
        title=str(draft.get("title", "")),
        content=str(draft.get("content", "")),
        tags=tags if isinstance(tags, list) else [],
        pinned_comment=str(draft.get("pinned_comment", "")),
        **_note_quality_fields(draft),
        updated_at=_draft_updated_at(draft),
    )


@router.post("/publish", response_model=PublishNoteResponse)
async def create_note_publish(
    body: PublishNoteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建笔记发布任务。

    如果提供 product_id，则从商品数据自动生成文案和图片。
    否则使用传入的 title/content/images。
    """
    await require_feature(db, user, "notes")
    platform = _normalize_publish_platform(body.platform)
    await require_platform(db, user, platform, "content_publish")
    task_id = f"note_{platform}_{int(__import__('time').time())}"

    # 如果指定了商品，先查商品信息
    if not body.product_id:
        raise HTTPException(400, "请选择已上架到对应平台的商品后再发布内容")

    if platform == "xhs":
        product, listing, shop = await _get_user_platform_listing(
            db,
            user.id,
            body.product_id,
            platform,
            shop_account_id=body.shop_account_id,
            require_unique_shop=True,
        )
        await _require_note_publish_login_state(db, user, platform=platform, shop=shop)
        _assert_frontend_copy_quality(body.copy_quality_score)
        note = _ensure_publishable_copy(
            platform,
            _product_copy_dict(product),
            _note_payload(body.title, body.content, body.tags, ""),
        )

        # 路径在 agent 端，云端只做基础合法性校验
        safe_images = _sanitize_image_paths(body.images or [])

        # 在后台线程执行
        from jvlang.services.note_pipeline import execute_note_task_background
        execute_note_task_background(
            task_id=task_id,
            user_id=user.id,
            product=product,
            title=note["title"],
            content=note["content"],
            tags=note["tags"],
            images=safe_images,
            product_name=body.product_name,
            dry_run=body.dry_run,
            review_seconds=body.review_seconds,
            ref_image_base64=body.ref_image_base64,
            shop_account_id=shop.id,
            shop_account_name=shop.account_name,
            product_listing_id=listing.id,
            platform_product_id=listing.platform_product_id or "",
            browser_mode="hidden" if body.browser_mode == "hidden" else "foreground",
        )

        return PublishNoteResponse(
            success=True,
            task_id=task_id,
            message=f"笔记发布任务已创建 (task_id={task_id})",
        )

    product, listing, shop = await _get_user_platform_listing(
        db,
        user.id,
        body.product_id,
        platform,
        shop_account_id=body.shop_account_id,
        require_unique_shop=True,
    )
    await _require_note_publish_login_state(db, user, platform=platform, shop=shop)
    safe_images = _sanitize_image_paths(body.images or [])[:9]
    if not safe_images:
        raise HTTPException(400, "请选择至少一张图片后再发布内容")

    if platform == "doudian":
        publish_title = (body.title or listing.sale_title or product.sale_title or product.title or "抖店图文").strip()
        publish_body = "抖店自动生成作品描述和小黄车标题"
        note_tags: list[str] = []
    else:
        publish_title = (body.title or listing.sale_title or product.sale_title or product.title or "").strip()
        publish_body = (body.content or product.title or "").strip()
        if not publish_title or not publish_body:
            raise HTTPException(400, "请先生成或填写标题和正文")
        _assert_frontend_copy_quality(body.copy_quality_score)
        note = _ensure_publishable_copy(
            platform,
            _product_copy_dict(product),
            _note_payload(publish_title, publish_body, body.tags, ""),
        )
        publish_title = note["title"]
        publish_body = note["content"]
        note_tags = note["tags"] or []

    content = ImageTextContent(
        product_id=product.id,
        shop_account_id=shop.id,
        product_listing_id=listing.id,
        platform=platform,
        title=publish_title,
        published_title=publish_title,
        body=publish_body,
        tags=json.dumps(note_tags, ensure_ascii=False),
        image_urls=json.dumps(safe_images, ensure_ascii=False),
        status="pending",
        scheduled_at=datetime.now(),
    )
    db.add(content)
    await db.commit()
    await db.refresh(content)

    _execute_content_publish_background(
        task_id=task_id,
        user_id=user.id,
        product_id=product.id,
        platform=platform,
        content_id=content.id,
        browser_mode="hidden" if body.browser_mode == "hidden" else "foreground",
        dry_run=body.dry_run,
        review_seconds=int(body.review_seconds or 0),
    )

    return PublishNoteResponse(
        success=True,
        task_id=task_id,
        message=f"{platform} 图文发布任务已创建 (task_id={task_id})",
    )


@router.get("/status/{task_id}")
async def get_note_status(task_id: str, user: User = Depends(get_current_user)):
    """查询笔记发布状态（仅本人任务）。"""
    from jvlang.services.note_pipeline import get_task_status, get_task_owner
    status = get_task_status(task_id)
    owner = get_task_owner(task_id)
    if not status:
        status = CONTENT_TASK_STATUS.get(task_id)
        owner = CONTENT_TASK_OWNER.get(task_id)
    if not status:
        raise HTTPException(404, "任务不存在")
    if owner is not None and owner != user.id:
        raise HTTPException(404, "任务不存在")  # 不暴露存在性
    return status


@router.post("/history/{content_id}/republish", response_model=PublishNoteResponse)
async def republish_note_content(
    content_id: int,
    body: RepublishContentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ImageTextContent, Product)
        .join(Product, ImageTextContent.product_id == Product.id)
        .where(ImageTextContent.id == content_id, Product.user_id == user.id)
    )
    row = result.first()
    if not row:
        raise HTTPException(404, "发布记录不存在")

    content, product = row
    await require_feature(db, user, "notes")
    platform = _normalize_publish_platform(content.platform)
    await require_platform(db, user, platform, "content_publish")
    status = (content.status or "").strip().lower()
    if status == "published":
        raise HTTPException(400, "已发布内容不能直接重发，避免重复发布")
    if status not in {"failed", "dry_run", "pending", "scheduled", "review"}:
        raise HTTPException(400, f"当前状态不支持重发: {content.status or '-'}")
    if not (content.title or "").strip():
        raise HTTPException(400, "发布记录缺少标题，不能重发")
    if not (content.body or "").strip():
        raise HTTPException(400, "发布记录缺少正文，不能重发")
    if not _safe_json_list(content.image_urls):
        raise HTTPException(400, "发布记录缺少图片，不能重发")

    if content.shop_account_id:
        shop = await db.get(ShopAccount, content.shop_account_id)
        if not shop:
            raise HTTPException(400, "发布记录缺少有效店铺账号，不能重发")
    else:
        _product, listing, shop = await _get_user_platform_listing(
            db,
            user.id,
            product.id,
            platform,
            require_unique_shop=True,
        )
        content.shop_account_id = shop.id
        content.product_listing_id = listing.id
    await _require_note_publish_login_state(db, user, platform=platform, shop=shop)

    content.status = "pending"
    content.error_msg = ""
    content.platform_content_id = ""
    content.published_at = None
    content.scheduled_at = datetime.now()
    await db.commit()

    task_id = f"content_retry_{platform}_{content.id}_{int(__import__('time').time())}"
    _execute_content_publish_background(
        task_id=task_id,
        user_id=user.id,
        product_id=product.id,
        platform=platform,
        content_id=content.id,
        browser_mode="hidden" if body.browser_mode == "hidden" else "foreground",
        dry_run=body.dry_run,
    )

    return PublishNoteResponse(
        success=True,
        task_id=task_id,
        message=f"{platform} 图文重发任务已创建 (task_id={task_id})",
    )


@router.get("/history")
async def get_note_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
):
    """获取图文发布历史（仅当前用户）。

    新记录统一来自 ImageTextContent，旧的小红书结果 JSON 继续兼容展示。
    """
    history: list[dict] = []
    rows = (
        await db.execute(
            select(ImageTextContent, Product)
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(Product.user_id == user.id)
            .order_by(ImageTextContent.created_at.desc())
            .limit(limit)
        )
    ).all()
    total = (
        await db.execute(
            select(func.count(ImageTextContent.id))
            .join(Product, ImageTextContent.product_id == Product.id)
            .where(Product.user_id == user.id)
        )
    ).scalar() or 0

    for content, product in rows:
        status = (content.status or "").strip().lower()
        success = status in {"published", "dry_run"}
        published_at = _dt(content.published_at) or _dt(content.created_at)
        history.append({
            "id": content.id,
            "content_id": content.id,
            "task_id": f"content_{content.id}",
            "platform": content.platform,
            "product_id": content.product_id,
            "shop_account_id": content.shop_account_id,
            "product_title": product.title if product else "",
            "success": success,
            "status": content.status,
            "title": content.title,
            "tags": _safe_json_list(content.tags),
            "images": _safe_json_list(content.image_urls),
            "url": "",
            "error": content.error_msg or "",
            "published_at": published_at,
            "created_at": _dt(content.created_at),
            "platform_content_id": content.platform_content_id or "",
        })

    remaining = max(0, limit - len(history))
    user_dir = os.path.join(RESULTS_DIR, f"user_{user.id}")
    if remaining and os.path.isdir(user_dir):
        files = sorted(
            [f for f in os.listdir(user_dir) if f.startswith("result_") and f.endswith(".json")],
            reverse=True,
        )[:remaining]
        for fname in files:
            try:
                with open(os.path.join(user_dir, fname), encoding="utf-8") as f:
                    data = json.load(f)
                # 双重校验：文件中 user_id 必须与当前用户一致
                if data.get("user_id") not in (None, user.id):
                    continue
                history.append({
                    "id": None,
                    "content_id": None,
                    "task_id": data.get("task_id", ""),
                    "platform": data.get("platform", "xhs"),
                    "product_id": data.get("product_id"),
                    "product_title": data.get("product_title", ""),
                    "success": data.get("success", False),
                    "status": "published" if data.get("success", False) else "failed",
                    "title": data.get("title", ""),
                    "tags": data.get("tags", []),
                    "images": data.get("images", []),
                    "url": data.get("url", ""),
                    "error": data.get("error", ""),
                    "published_at": data.get("published_at", ""),
                    "created_at": data.get("published_at", ""),
                    "platform_content_id": data.get("platform_content_id", ""),
                })
            except Exception:
                pass
    return {"items": history[:limit], "total": max(total, len(history))}
