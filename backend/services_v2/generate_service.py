"""楼层并发生成 + 长图拼接。"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

from services_v2 import image_service, qwen_vision
from services_v2.db import Floor, Message, Task, Variant, get_session
from services_v2.prompt_builder import build_floor_prompts, build_image_prompt_en

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")


def _resolve_size(aspect: str, resolution: str, model: Optional[str] = None) -> str:
    """Convert aspect/resolution to a supported image size.
    高清/4K use the largest supported size for the selected aspect; 标准/2K keep square for speed.
    """
    high_res = resolution in ("高清", "4K")
    if not high_res:
        return "1024x1024"
    if (model or "").startswith("dall-e-3") or model == "dall-e-3":
        table = {
            "1:1": "1024x1024",
            "3:4": "1024x1792",
            "9:16": "1024x1792",
            "4:3": "1792x1024",
            "16:9": "1792x1024",
        }
    else:
        table = {
            "1:1": "1024x1024",
            "3:4": "1024x1536",
            "9:16": "1024x1536",
            "4:3": "1536x1024",
            "16:9": "1536x1024",
        }
    return table.get(aspect, "1024x1024")


def _model_snapshot(task: Task) -> dict:
    try:
        return json.loads(task.model_profile_snapshot or "{}")
    except Exception:
        return {}


def _needs_model_reference(floor: Floor) -> bool:
    return (getattr(floor, "preserve", None) or "outfit") == "outfit"


def _style_reference_images(task: Task) -> list[str]:
    try:
        settings = json.loads(task.settings or "{}")
    except Exception:
        settings = {}
    ref_ids = settings.get("reference_ids") or []
    from utils.path_safety import safe_upload_path
    return [p for p in (safe_upload_path(uid) for uid in ref_ids) if p]


def _reference_images_for_floor(
    floor: Floor,
    sku_images: list[str],
    model_images: list[str],
    style_images: Optional[list[str]] = None,
) -> list[str]:
    refs = sku_images[:2]
    style_images = style_images or []
    if _needs_model_reference(floor):
        refs += model_images[:2]
    elif style_images:
        refs += style_images[:1]
    return refs[:4]


async def _generate_one_floor(floor: Floor, info: dict, ref_images: Optional[list[str]] = None, model: Optional[str] = None, max_retries: int = 2) -> Variant:
    """为一个楼层生成 1 张变体。QC 不过则把问题回灌进下轮 prompt,最多 max_retries 次。"""
    floor_id = floor.id
    prompt_cn = floor.prompt or ""
    aspect_ratio = floor.aspect_ratio
    resolution = floor.resolution
    preserve = getattr(floor, "preserve", None) or "outfit"

    size = _resolve_size(aspect_ratio, resolution, model=model)

    best_variant = None
    best_score = -1.0
    retry_feedback = ""

    for attempt in range(max_retries + 1):
        prompt_en = build_image_prompt_en(prompt_cn, info, preserve=preserve, retry_feedback=retry_feedback)

        # 流式 partial 回调:把 partial 也落成 Variant(作为预览),前端轮询可见
        def _on_partial(partial_url: str, idx: int):
            try:
                with get_session() as s2:
                    prev = s2.exec(
                        __import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id)
                    ).all()
                    for pv in prev:
                        if pv.is_current:
                            pv.is_current = False
                            s2.add(pv)
                    pv_new = Variant(
                        floor_id=floor_id,
                        image_url=partial_url,
                        is_current=True,
                        quality_score=None,
                        quality_json=json.dumps({"preview": True, "partial_index": idx}, ensure_ascii=False),
                    )
                    s2.add(pv_new); s2.commit()
            except Exception as e:
                print(f"[floor {floor_id}] partial 写入失败: {e}")

        urls = await image_service.generate(
            prompt_en, size=size, n=1, model=model, reference_images=ref_images,
            on_partial=_on_partial,
        )
        image_url = urls[0] if urls else ""
        qc: dict = {}
        score: float = 0.0
        try:
            local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), image_url.lstrip("/"))
            qc = await qwen_vision.check_quality(local_path, reference_paths=ref_images[:1] if ref_images else None)
            score = float(qc.get("overall_score") or 0)
            # loose 楼层(海报/文案)做专项 OCR
            if preserve == "loose":
                ocr = await qwen_vision.check_text_errors(local_path)
                if ocr.get("errors"):
                    qc["text_errors"] = list(set((qc.get("text_errors") or []) + ocr["errors"]))
                    qc["pass"] = False
                qc["ocr"] = ocr
        except Exception as e:
            qc = {"error": str(e)[:200]}

        with get_session() as s:
            existing = s.exec(
                __import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id)
            ).all()
            for ev in existing:
                # 清理本轮流式 partial 预览(避免堆历史)
                try:
                    meta = json.loads(ev.quality_json or "{}")
                    if meta.get("preview"):
                        s.delete(ev)
                        continue
                except Exception:
                    pass
                if ev.is_current:
                    ev.is_current = False
                    s.add(ev)
            v = Variant(
                floor_id=floor_id,
                image_url=image_url,
                is_current=True,
                quality_score=score,
                quality_json=json.dumps(qc, ensure_ascii=False),
            )
            s.add(v); s.commit(); s.refresh(v)
            if score > best_score:
                best_variant = v
                best_score = score

        # 判定是否重试(最后一轮不重试)
        if attempt >= max_retries:
            break

        need_retry = False
        issues: list[str] = []
        try:
            if qc.get("pass") is False:
                need_retry = True
            if preserve in ("strict", "outfit") and (qc.get("subject_consistency") or 10) < 6:
                need_retry = True
            if preserve == "loose" and qc.get("text_errors"):
                need_retry = True
            issues = list(qc.get("issues") or [])
            if qc.get("text_errors"):
                issues.append("图中文字错别字: " + ", ".join(qc.get("text_errors") or []))
        except Exception:
            pass

        if need_retry:
            retry_feedback = "; ".join(issues)[:400] or "previous output failed quality check, improve consistency and fix text errors"
            print(f"[floor {floor_id}] QC 未通过({score:.1f}/10),第 {attempt+1}/{max_retries} 次回流: {retry_feedback[:120]}")
            continue
        break

    # 确保最终 current 指向最高分的 variant
    if best_variant is not None:
        with get_session() as s:
            all_v = s.exec(
                __import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id)
            ).all()
            for vv in all_v:
                vv.is_current = (vv.id == best_variant.id)
                s.add(vv)
            s.commit()

    return best_variant


async def _generate_one_floor_safe(
    floor: Floor,
    info: dict,
    ref_images: Optional[list[str]] = None,
    model: Optional[str] = None,
    per_floor_timeout: float = 900.0,
) -> Variant:
    """Wrap _generate_one_floor with a hard per-floor timeout.
    On timeout / unhandled exception, write a marker Variant so the
    frontend can surface the failure instead of hanging in 'generating'.
    """
    floor_id = floor.id
    try:
        return await asyncio.wait_for(
            _generate_one_floor(floor, info, ref_images=ref_images, model=model),
            timeout=per_floor_timeout,
        )
    except asyncio.TimeoutError:
        err_msg = f"楼层生成超时(>{int(per_floor_timeout)}s)"
        print(f"[floor {floor_id}] {err_msg}")
    except Exception as e:
        err_msg = f"{type(e).__name__}: {str(e)[:200]}"
        print(f"[floor {floor_id}] 生成失败: {err_msg}")

    # Write an error-marker Variant so the floor isn't silently empty
    try:
        with get_session() as s:
            # 清理本轮 preview
            for ev in s.exec(__import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id)).all():
                try:
                    meta = json.loads(ev.quality_json or "{}")
                    if meta.get("preview"):
                        s.delete(ev)
                except Exception:
                    pass
            mv = Variant(
                floor_id=floor_id,
                image_url="",
                is_current=False,
                quality_score=None,
                quality_json=json.dumps({"error": err_msg, "fatal": True}, ensure_ascii=False),
            )
            s.add(mv); s.commit(); s.refresh(mv)
            return mv
    except Exception as we:
        print(f"[floor {floor_id}] 写 error variant 失败: {we}")
        raise RuntimeError(err_msg)


async def generate_all_floors(task_id: int, model: Optional[str] = None) -> dict:
    """为一个任务的所有楼层并发生成(每个楼层都带原 SKU 图做 edit,保样式)。"""
    with get_session() as s:
        task = s.get(Task, task_id)
        if not task:
            raise ValueError(f"任务 {task_id} 不存在")
        floors_rows = s.exec(
            __import__("sqlmodel").select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)
        ).all()
        floors = [Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns}) for f in floors_rows]
        task.status = "generating"
        s.add(task)
        s.commit()
        info = json.loads(task.product_info or "{}")
        snapshot = _model_snapshot(task)
        if snapshot:
            info["model_profile"] = snapshot
        # 载入原商品 SKU 图作为参考,强约束保留原衣服样式
        upload_ids = json.loads(task.upload_ids or "[]")
        from utils.path_safety import safe_upload_path
        sku_images = [p for p in (safe_upload_path(uid) for uid in upload_ids) if p]
        model_ids = snapshot.get("reference_image_ids") or []
        model_images = [p for p in (safe_upload_path(uid) for uid in model_ids) if p]
        style_images = _style_reference_images(task)
        try:
            settings = json.loads(task.settings or "{}")
        except Exception:
            settings = {}
        if settings.get("platform"):
            info["platform"] = settings.get("platform")
        if settings.get("language"):
            info["language"] = settings.get("language")
        if settings.get("reference_analysis"):
            info["reference_analysis"] = settings.get("reference_analysis")
        for key in ("hero_selling_points", "hero_first_image_style", "hero_model_requirement", "hero_text_level", "hero_visual_taboo"):
            if settings.get(key):
                info[key] = settings.get(key)

    results = await asyncio.gather(
        *[
            _generate_one_floor_safe(
                f,
                info,
                ref_images=_reference_images_for_floor(f, sku_images, model_images, style_images),
                model=model,
            )
            for f in floors
        ],
        return_exceptions=True,
    )

    # A floor "succeeded" if we got a Variant with a non-empty image_url
    ok = 0
    fail = 0
    for r in results:
        if isinstance(r, Exception):
            fail += 1
        elif isinstance(r, Variant) and r.image_url:
            ok += 1
        else:
            fail += 1
    with get_session() as s:
        task = s.get(Task, task_id)
        # Partial success still counts as done — user can regenerate the failed floors
        task.status = "done" if ok > 0 else "failed"
        s.add(task); s.commit()

    # 生成完毕 → 叮当风格完成总结
    if ok > 0:
        try:
            from services_v2 import agent_orchestrator
            await agent_orchestrator.narrate_generation_summary(task_id)
        except Exception as e:
            print(f"[summary] 失败: {e}")

    return {
        "ok": ok,
        "failed": fail,
        "total": len(results),
        "errors": [str(r) for r in results if isinstance(r, Exception)],
    }


async def plan_floors(task_id: int, floors_count: int = 6) -> list[Floor]:
    """根据选定方案,生成楼层列表并入库。"""
    # 先在锁外拿 task 基本信息 + 消息历史 (Qwen 合并 truth 需要网络调用,不能占 DB 锁)
    with get_session() as s:
        task = s.get(Task, task_id)
        if not task:
            raise ValueError(f"任务 {task_id} 不存在")
        info = json.loads(task.product_info or "{}")
        plans_obj = json.loads(task.plans_json or "{}")
        selected = task.plan_selected or "A"
        plan = next((p for p in plans_obj.get("plans", []) if p.get("id") == selected), {})
        settings = json.loads(task.settings or "{}")
        aspect = settings.get("aspect_ratio", "3:4")
        resolution = settings.get("resolution", "高清")
        language = settings.get("language", "中文")
        # 注入用户表单原文供 prompt_builder 解析尺码等硬约束
        info["user_product_info"] = settings.get("product_info", "") or ""
        info["user_extra"] = settings.get("extra", "") or ""
        info["platform"] = settings.get("platform", "") or ""
        info["language"] = language
        ref_analysis = settings.get("reference_analysis") or {}
        if ref_analysis:
            info["reference_analysis"] = ref_analysis
        for key in ("hero_selling_points", "hero_first_image_style", "hero_model_requirement", "hero_text_level", "hero_visual_taboo"):
            if settings.get(key):
                info[key] = settings.get(key)
        # 收集对话历史(让 Qwen 合并 user chat 里透露的信息,例如"聚酯纤维")
        msgs = s.exec(
            __import__("sqlmodel").select(Message).where(Message.task_id == task_id).order_by(Message.id)
        ).all()
        chat_text = "\n".join(f"[{m.role}] {m.content}" for m in msgs if m.role in ("user", "assistant"))

    # 调 Qwen 合并 truth(表单 + Qwen 反推 + 聊天原话) → 更新 info
    try:
        from services_v2 import qwen_vision
        merged = await qwen_vision.merge_truth(
            base_info=info,
            form_text=f"{info.get('user_product_info','')}\n{info.get('user_extra','')}".strip(),
            chat_text=chat_text,
        )
        if isinstance(merged, dict):
            # 保留原 info 字段 + 合并 Qwen 修正/补充
            info.update({k: v for k, v in merged.items() if v not in (None, "", [])})
            print(f"[plan_floors] merged truth keys: {list(merged.keys())}")
    except Exception as e:
        print(f"[plan_floors] merge_truth 失败(不致命): {e}")

    # 写回 task.product_info,这样前端/导出也能看到完整事实
    with get_session() as s:
        task = s.get(Task, task_id)
        task.product_info = json.dumps(info, ensure_ascii=False)
        s.add(task); s.commit()

        floors_list = build_floor_prompts(task.type, info, plan, floors_count=floors_count)

        # 清空旧楼层 —— 必须先删 Variant,否则 Variant.floor_id 会变成孤儿,
        # SQLite PK 回收后会被新 Floor "继承",导致新任务瞬间显示老图的 ghost bug
        old = s.exec(
            __import__("sqlmodel").select(Floor).where(Floor.task_id == task_id)
        ).all()
        for of in old:
            old_variants = s.exec(
                __import__("sqlmodel").select(Variant).where(Variant.floor_id == of.id)
            ).all()
            for ov in old_variants:
                s.delete(ov)
            s.delete(of)
        s.commit()

        created = []
        for fl in floors_list:
            f = Floor(
                task_id=task_id,
                order=fl["order"],
                name=fl["name"],
                prompt=fl["prompt_cn"],
                aspect_ratio=aspect if aspect else fl.get("aspect_ratio", "3:4"),
                resolution=resolution,
                preserve=fl.get("preserve", "outfit"),
            )
            s.add(f)
            created.append(f)
        s.commit()
        for f in created:
            s.refresh(f)

    # 输出叮当风格的楼层规划说明
    try:
        from services_v2 import agent_orchestrator
        await agent_orchestrator.narrate_floor_plan(task_id)
    except Exception as e:
        print(f"[floor_plan] 失败: {e}")

    return created
