"""楼层并发生成 + 长图拼接。"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

from services_v2 import image_service, qwen_vision
from sqlmodel import select
from services_v2.db import Floor, Message, Task, Variant, get_session
from services_v2.prompt_builder import build_floor_prompts, build_image_prompt_en, score_floor_generation_risk

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")


def _write_stage_marker(floor_id: int, stage: str, label: str) -> None:
    """向楼层写入阶段进度标记（无 image_url，quality.stage 标识当前阶段）。"""
    try:
        with get_session() as s:
            for v in s.exec(select(Variant).where(Variant.floor_id == floor_id)).all():
                try:
                    meta = json.loads(v.quality_json or "{}")
                    if "stage" in meta and not meta.get("preview") and not meta.get("fatal") and not v.image_url:
                        s.delete(v)
                except Exception:
                    pass
            s.add(Variant(
                floor_id=floor_id,
                image_url="",
                is_current=False,
                quality_score=None,
                quality_json=json.dumps({"stage": stage, "stage_label": label}, ensure_ascii=False),
            ))
            s.commit()
    except Exception as e:
        print(f"[floor {floor_id}] stage marker write failed: {e}")

PROMPT_MODE_ORDER = ["normal", "compressed", "textless_safe", "ultra_safe"]


async def _background_review(floor_id: int, variant_id: int, image_path: str, **kwargs):
    """后台运行 review_generation 并把结果写回 Variant.quality_json。"""
    try:
        review = await qwen_vision.review_generation(image_path, **kwargs)
        with get_session() as s:
            v = s.get(Variant, variant_id)
            if v and v.quality_json:
                meta = json.loads(v.quality_json)
                meta["review"] = review
                v.quality_json = json.dumps(meta, ensure_ascii=False)
                s.add(v)
                s.commit()
    except Exception as e:
        print(f"[floor {floor_id}] background review 失败: {e}")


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


def _safe_refs_for_floor(
    floor: Floor,
    sku_images: list[str],
    style_images: Optional[list[str]] = None,
) -> list[str]:
    """永远安全的参考图：SKU 商品图 + 风格图（无人脸）。"""
    refs = list(sku_images[:2])
    style_images = style_images or []
    if not _needs_model_reference(floor) and style_images:
        refs += style_images[:1]
    return refs[:4]


def _model_refs_for_floor(floor: Floor, model_images: list[str]) -> list[str]:
    """模特参考图（含真实儿童脸）— 仅 outfit 楼层用，且仅在 normal/compressed 模式启用。"""
    if _needs_model_reference(floor):
        return list((model_images or [])[:2])
    return []


def _floor_prompt_mode(floor: Floor) -> str:
    meta = _parse_floor_prompt_meta(floor)
    return meta["prompt_mode"]


def _base_prompt_for_floor(floor: Floor) -> str:
    meta = _parse_floor_prompt_meta(floor)
    return meta["base_prompt"]


def _parse_floor_prompt_meta(floor: Floor) -> dict[str, object]:
    prompt = floor.prompt or ""
    if "\n[META]" not in prompt:
        return {"base_prompt": prompt, "prompt_mode": "normal", "risk_score": 0, "risk_reasons": []}
    base, meta_text = prompt.split("\n[META]", 1)
    result: dict[str, object] = {"base_prompt": base.strip(), "prompt_mode": "normal", "risk_score": 0, "risk_reasons": []}
    for part in meta_text.split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key == "prompt_mode":
            result["prompt_mode"] = value or "normal"
        elif key == "risk_score":
            try:
                result["risk_score"] = int(float(value or "0"))
            except Exception:
                result["risk_score"] = 0
        elif key == "risk_reasons":
            result["risk_reasons"] = [v for v in value.split("|") if v]
    return result


def _attach_floor_prompt_meta(prompt: str, prompt_mode: str, risk_score: int, risk_reasons: list[str]) -> str:
    reasons = "|".join(risk_reasons)
    return f"{prompt}\n[META]prompt_mode={prompt_mode};risk_score={risk_score};risk_reasons={reasons}"


def _risk_profile_for_floor(task: Optional[Task], floor: Floor, info: dict) -> dict[str, object]:
    parsed = _parse_floor_prompt_meta(floor)
    task_type = task.type if task else "detail"
    risk = score_floor_generation_risk(task_type, floor.name or "", str(parsed["base_prompt"]), info, preserve=getattr(floor, "preserve", None) or "outfit")
    stored_mode = str(parsed.get("prompt_mode") or "normal")
    risk["prompt_mode"] = _more_conservative_mode(stored_mode, str(risk.get("prompt_mode") or "normal"))
    risk["risk_score"] = max(int(parsed.get("risk_score") or 0), int(risk.get("risk_score") or 0))
    if parsed.get("risk_reasons"):
        merged = list(dict.fromkeys(list(parsed.get("risk_reasons") or []) + list(risk.get("risk_reasons") or [])))
        risk["risk_reasons"] = merged
    return risk


def _classify_generation_failure(err_text: str, qc: Optional[dict] = None) -> str:
    text = (err_text or "").lower()
    if "safety system" in text or "rejected" in text or "moderation" in text or "policy" in text:
        return "safety_rejection"
    if "timeout" in text or "timed out" in text or "connection" in text or "502" in text or "503" in text or "504" in text:
        return "provider_instability_or_timeout"
    qc = qc or {}
    if qc.get("text_errors"):
        return "text_render_failure"
    if qc.get("pass") is False or (qc.get("subject_consistency") or 10) < 6:
        return "subject_drift_or_qc_fail"
    return "unknown"


def _more_conservative_mode(*modes: str) -> str:
    best = "normal"
    best_idx = 0
    for mode in modes:
        try:
            idx = PROMPT_MODE_ORDER.index(mode)
        except ValueError:
            idx = 1
            mode = "compressed"
        if idx > best_idx:
            best_idx = idx
            best = mode
    return best


def _next_prompt_mode(current_mode: str, failure_class: str) -> str:
    if failure_class == "safety_rejection":
        cascade = {
            "normal": "compressed",
            "compressed": "textless_safe",
            "textless_safe": "ultra_safe",
            "ultra_safe": "ultra_safe",
        }
    elif failure_class == "provider_instability_or_timeout":
        cascade = {
            "normal": "compressed",
            "compressed": "compressed",
            "textless_safe": "textless_safe",
            "ultra_safe": "ultra_safe",
        }
    else:
        cascade = {
            "normal": "normal",
            "compressed": "compressed",
            "textless_safe": "textless_safe",
            "ultra_safe": "ultra_safe",
        }
    return cascade.get(current_mode, "compressed")


def _retry_feedback_for_failure(failure_class: str, issues: list[str], prompt_mode: str) -> str:
    issue_text = "; ".join(issues)[:400]
    if failure_class == "safety_rejection":
        return (
            "previous output was blocked by safety review; keep adult-safe retail catalog style, remove marketing claims, remove readable long Chinese text, "
            f"avoid badges/stickers, stay in {prompt_mode} mode"
        )
    if failure_class == "provider_instability_or_timeout":
        return f"previous request was unstable; keep the same intent but simplify density and keep composition clean in {prompt_mode} mode"
    if failure_class == "text_render_failure":
        return issue_text or "previous output had text rendering issues; use no text or one very short factual label only"
    if failure_class == "subject_drift_or_qc_fail":
        return issue_text or "previous output drifted from the product; preserve garment details more strictly"
    return issue_text or "previous output failed; keep the composition simpler and more stable"


def _serialize_attempt_trace(trace: list[dict]) -> list[dict]:
    clean = []
    for item in trace:
        clean.append({
            "attempt": item.get("attempt"),
            "prompt_mode": item.get("prompt_mode"),
            "failure_class": item.get("failure_class"),
            "risk_score": item.get("risk_score"),
            "reason": item.get("reason"),
        })
    return clean


def _is_hero_layout_floor(floor: Floor) -> bool:
    name = (getattr(floor, "name", None) or "").strip()
    return name in {"主图 1 · 首图", "主图 3 · 核心卖点"}


def _effective_refs(prompt_mode: str, sku_refs: list[str], model_refs: list[str], flatlay_tmpl: Optional[str] = None) -> list[str]:
    """根据安全模式分级决定本次 attempt 用哪些参考图。

    textless_safe / ultra_safe → 仅 SKU 商品图（无人脸，避免儿童脸触发儿童安全分类器）
    normal / compressed → SKU + 模特图，全保真
    flatlay_tmpl → 平铺模板风格图，放在首位（作为 base image 被编辑），任何安全模式均保留
    """
    sku_refs = sku_refs or []
    model_refs = model_refs or []
    if flatlay_tmpl:
        # Template-first: 模板图作为第一张（edit base），SKU 商品图作为后续 reference
        remaining_sku = [x for x in sku_refs if x != flatlay_tmpl]
        if prompt_mode in ("textless_safe", "ultra_safe"):
            return [flatlay_tmpl] + remaining_sku[:2]
        return [flatlay_tmpl] + remaining_sku[:3]
    # 普通非平铺楼层（不涉及模板）
    if prompt_mode in ("textless_safe", "ultra_safe"):
        return sku_refs[:2]
    return (sku_refs + model_refs)[:4]


async def _generate_one_floor(
    floor: Floor,
    info: dict,
    ref_images: Optional[list[str]] = None,
    model: Optional[str] = None,
    max_retries: int = 0,
    model_ref_images: Optional[list[str]] = None,
    flatlay_tmpl: Optional[str] = None,
) -> Variant:
    """为一个楼层生成 1 张变体。QC 不过则把问题回灌进下轮 prompt,最多 max_retries 次。

    ref_images = SKU 商品参考图（永远使用）
    model_ref_images = 品牌模特参考图（仅 normal/compressed 模式使用，避免被儿童安全分类器拦截）
    flatlay_tmpl = 平铺模板风格参考图路径（单张，任何安全模式下都保留）
    """
    floor_id = floor.id
    prompt_cn = _base_prompt_for_floor(floor)
    aspect_ratio = floor.aspect_ratio
    resolution = floor.resolution
    preserve = getattr(floor, "preserve", None) or "outfit"
    risk = _risk_profile_for_floor(info.get("_task") if isinstance(info.get("_task"), Task) else None, floor, info) if info.get("_task") else {
        "risk_score": 0,
        "risk_reasons": [],
        "prompt_mode": _floor_prompt_mode(floor),
    }

    size = _resolve_size(aspect_ratio, resolution, model=model)

    best_variant = None
    best_score = -1.0
    retry_feedback = ""
    prompt_mode = str(risk.get("prompt_mode") or "normal")
    failure_class = ""
    attempt_trace: list[dict] = []

    sku_refs_safe = list(ref_images or [])
    model_refs_risky = list(model_ref_images or [])

    _write_stage_marker(floor_id, "building_prompt", "制作提示词")

    for attempt in range(max_retries + 1):
        effective_refs = _effective_refs(prompt_mode, sku_refs_safe, model_refs_risky, flatlay_tmpl=flatlay_tmpl)
        risk_mode = "safety_softened" if (attempt > 0 and failure_class == "safety_rejection" and info.get("_task") and getattr(info.get("_task"), "type", None) == "hero" and _is_hero_layout_floor(floor)) else "normal"
        prompt_en = build_image_prompt_en(prompt_cn, info, preserve=preserve, retry_feedback=retry_feedback, risk_mode=risk_mode, prompt_mode=prompt_mode, floor_name=getattr(floor, "name", "") or "", floor_idx=getattr(floor, "order", 0))
        _write_stage_marker(floor_id, "calling", "调用模型中")

        def _on_partial(partial_url: str, idx: int):
            try:
                with get_session() as s2:
                    prev = s2.exec(
                        select(Variant).where(Variant.floor_id == floor_id)
                    ).all()
                    for pv in prev:
                        if pv.is_current:
                            pv.is_current = False
                            s2.add(pv)
                    pv_new = Variant(
                        floor_id=floor_id,
                        image_url=partial_url,
                        is_current=False,
                        quality_score=None,
                        quality_json=json.dumps({
                            "preview": True,
                            "partial_index": idx,
                            "prompt_mode": prompt_mode,
                            "risk_score": risk.get("risk_score") or 0,
                        }, ensure_ascii=False),
                    )
                    s2.add(pv_new); s2.commit()
            except Exception as e:
                print(f"[floor {floor_id}] partial 写入失败: {e}")

        qc: dict = {}
        score: float = 0.0
        error_text = ""
        image_url = ""
        local_path = ""
        _review_kwargs: dict = {}
        is_final_attempt = (attempt >= max_retries)
        try:
            # 平铺用 medium(镜像上游对 high edit 经常 Cloudflare 524 超时),普通 hero 用 high
            is_flatlay_floor = "平铺" in (getattr(floor, "name", "") or "") or "挂拍" in (getattr(floor, "name", "") or "")
            quality_arg = "medium" if is_flatlay_floor else (
                "high" if (info.get("_task") and getattr(info.get("_task"), "type", None) == "hero") else None
            )
            print(f"[floor {floor_id}] attempt {attempt+1}/{max_retries+1} mode={prompt_mode} refs={len(effective_refs)} quality={quality_arg or 'default'} final={is_final_attempt}")
            urls = await image_service.generate(
                prompt_en, size=size, n=1, model=model, reference_images=effective_refs,
                on_partial=_on_partial, quality=quality_arg,
            )
            image_url = urls[0] if urls else ""
            local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), image_url.lstrip("/"))
            # flatlay 模板换衣模式：QC 参考图用 SKU 图（不用模板图），且跳过主体一致性检查
            # 因为模板图里的衣服本来就和最终商品不同，Qwen 拿模板做参考会误判"商品错位"
            has_flatlay_tmpl = bool(flatlay_tmpl) or info.get("flatlay_has_template")
            if has_flatlay_tmpl:
                # template 在 sku_refs_safe[0]，跳过它，用 [1:] 的 SKU 图做 QC 参考
                sku_only_refs = [p for p in sku_refs_safe if p != flatlay_tmpl] if flatlay_tmpl else sku_refs_safe[1:]
                qc_ref = sku_only_refs[:1] if sku_only_refs else None
            else:
                qc_ref = sku_refs_safe[:1] if sku_refs_safe else None

            if not is_final_attempt and not has_flatlay_tmpl:
                # flatlay 模板换衣场景跳过 QC 重试，直接接受生成结果（避免 Qwen 误判商品错位）
                # 非最终次：同步跑 QC + review，用于决策是否重试
                if preserve == "loose":
                    qc, ocr = await asyncio.gather(
                        qwen_vision.check_quality(local_path, reference_paths=qc_ref),
                        qwen_vision.check_text_errors(local_path),
                    )
                    if ocr.get("errors"):
                        qc["text_errors"] = list(set((qc.get("text_errors") or []) + ocr["errors"]))
                        qc["pass"] = False
                    qc["ocr"] = ocr
                else:
                    qc = await qwen_vision.check_quality(local_path, reference_paths=qc_ref)
                score = float(qc.get("overall_score") or 0)
                _review_kwargs = dict(
                    task_type=getattr(info.get("_task"), "type", "detail") if info.get("_task") else "detail",
                    floor_name=floor.name or "",
                    floor_prompt=prompt_cn,
                    product_info={k: v for k, v in info.items() if k != "_task"},
                    qc=qc,
                    reference_paths=qc_ref,
                )
                try:
                    review = await qwen_vision.review_generation(local_path, **_review_kwargs)
                    qc["review"] = review
                except Exception as re:
                    print(f"[floor {floor_id}] review failed: {re}")
            else:
                # 最终次：跳过 QC，图片已出来直接写入，QC 后台异步补充
                qc = {"skipped": True}
                score = 0.0
                _review_kwargs = dict(
                    task_type=getattr(info.get("_task"), "type", "detail") if info.get("_task") else "detail",
                    floor_name=floor.name or "",
                    floor_prompt=prompt_cn,
                    product_info={k: v for k, v in info.items() if k != "_task"},
                    qc={},
                    reference_paths=sku_refs_safe[:1] if sku_refs_safe else None,
                )

            failure_class = _classify_generation_failure("", qc)
        except Exception as e:
            error_text = f"{type(e).__name__}: {str(e)[:300]}"
            qc = {"error": error_text}
            failure_class = _classify_generation_failure(error_text, qc)

        attempt_trace.append({
            "attempt": attempt + 1,
            "prompt_mode": prompt_mode,
            "failure_class": failure_class if (error_text or qc.get("pass") is False or qc.get("text_errors")) else "success",
            "risk_score": risk.get("risk_score") or 0,
            "reason": error_text or "; ".join(qc.get("issues") or []) or "ok",
        })

        meta = dict(qc)
        meta.update({
            "prompt_mode": prompt_mode,
            "risk_score": risk.get("risk_score") or 0,
            "risk_reasons": risk.get("risk_reasons") or [],
            "attempt": attempt + 1,
            "attempt_trace": _serialize_attempt_trace(attempt_trace),
        })
        if error_text:
            meta["failure_class"] = failure_class
            meta["error"] = error_text

        with get_session() as s:
            existing = s.exec(
                select(Variant).where(Variant.floor_id == floor_id)
            ).all()
            for ev in existing:
                try:
                    old_meta = json.loads(ev.quality_json or "{}")
                    if old_meta.get("preview") or ("stage" in old_meta and not ev.image_url and not old_meta.get("fatal")):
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
                is_current=bool(image_url),
                quality_score=score if image_url else None,
                quality_json=json.dumps(meta, ensure_ascii=False),
            )
            s.add(v); s.commit(); s.refresh(v)
            if image_url and score > best_score:
                best_variant = v
                best_score = score

        if attempt >= max_retries:
            # Qwen review 已关闭，直接结束
            break

        need_retry = False
        issues: list[str] = []
        try:
            if error_text:
                need_retry = True
            if qc.get("pass") is False:
                need_retry = True
            if preserve in ("strict", "outfit") and (qc.get("subject_consistency") or 10) < 6:
                need_retry = True
            if preserve == "loose" and qc.get("text_errors"):
                need_retry = True
            issues = list(qc.get("issues") or [])
            if qc.get("text_errors"):
                issues.append("图中文字错别字: " + ", ".join(qc.get("text_errors") or []))
            if error_text:
                issues.append(error_text)
        except Exception:
            pass

        if need_retry:
            prompt_mode = _next_prompt_mode(prompt_mode, failure_class)
            retry_feedback = _retry_feedback_for_failure(failure_class, issues, prompt_mode)
            # Qwen点评 patch 回流：把 review 里的改进建议注入下次重试 prompt
            review = qc.get("review") or {}
            review_label = (review.get("overall") or {}).get("label", "")
            if review_label in ("建议微调", "建议重生"):
                patches = [
                    sg.get("action", {}).get("prompt_patch", "")
                    for sg in (review.get("suggestions") or [])
                    if sg.get("action", {}).get("prompt_patch")
                ]
                if patches:
                    patch_text = "; ".join(patches[:2])
                    retry_feedback = f"{retry_feedback}; Qwen建议: {patch_text}"
                    print(f"[floor {floor_id}] Qwen patch 注入重试: {patch_text[:80]}")
            print(f"[floor {floor_id}] 第 {attempt+1}/{max_retries} 次失败, failure_class={failure_class}, prompt_mode=>{prompt_mode}")
            continue

        # 「建议微调」自动二次迭代：pass 已通过但 score < 8 且有高优先级 patch → 多跑一次精修
        if image_url and not retry_feedback and attempt < max_retries:
            review = qc.get("review") or {}
            review_label = (review.get("overall") or {}).get("label", "")
            try:
                review_score = float((review.get("overall") or {}).get("score") or 10)
            except Exception:
                review_score = 10.0
            if review_label == "建议微调" and review_score < 8:
                high_patches = [
                    sg.get("action", {}).get("prompt_patch", "")
                    for sg in (review.get("suggestions") or [])
                    if sg.get("priority") == "high" and sg.get("action", {}).get("prompt_patch")
                ]
                if high_patches:
                    retry_feedback = "REFINEMENT (keep current image's good parts, fix only): " + "; ".join(high_patches[:2])
                    print(f"[floor {floor_id}] 质量微调({review_score}<8): {retry_feedback[:120]}")
                    continue
        break

    if best_variant is not None:
        with get_session() as s:
            all_v = s.exec(
                select(Variant).where(Variant.floor_id == floor_id)
            ).all()
            for vv in all_v:
                vv.is_current = (vv.id == best_variant.id)
                s.add(vv)
            s.commit()
        return best_variant

    with get_session() as s:
        latest = s.exec(
            select(Variant).where(Variant.floor_id == floor_id).order_by(Variant.id.desc())
        ).first()
        if latest:
            return latest
    raise RuntimeError(f"floor {floor_id} generation failed without variant")


async def _generate_one_floor_safe(
    floor: Floor,
    info: dict,
    ref_images: Optional[list[str]] = None,
    model: Optional[str] = None,
    per_floor_timeout: float = 900.0,
    model_ref_images: Optional[list[str]] = None,
    flatlay_tmpl: Optional[str] = None,
) -> Variant:
    """Wrap _generate_one_floor with a hard per-floor timeout.
    On timeout / unhandled exception, write a marker Variant so the
    frontend can surface the failure instead of hanging in 'generating'.
    """
    floor_id = floor.id
    try:
        return await asyncio.wait_for(
            _generate_one_floor(floor, info, ref_images=ref_images, model=model, model_ref_images=model_ref_images, flatlay_tmpl=flatlay_tmpl),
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
            # 清理本轮 preview 和 stage 标记
            for ev in s.exec(select(Variant).where(Variant.floor_id == floor_id)).all():
                try:
                    meta = json.loads(ev.quality_json or "{}")
                    if meta.get("preview") or ("stage" in meta and not ev.image_url and not meta.get("fatal")):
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
            select(Floor).where(Floor.task_id == task_id).order_by(Floor.order)
        ).all()
        floors = [Floor(**{c.name: getattr(f, c.name) for c in Floor.__table__.columns}) for f in floors_rows]
        task.status = "generating"
        s.add(task)
        s.commit()
        info = json.loads(task.product_info or "{}")
        info["_task"] = task
        snapshot = _model_snapshot(task)
        if snapshot:
            info["model_profile"] = snapshot
        upload_ids = json.loads(task.upload_ids or "[]")
        from utils.path_safety import safe_upload_path
        sku_images = [p for p in (safe_upload_path(uid) for uid in upload_ids) if p]
        info["sku_count"] = info.get("sku_count") or len(sku_images) or 1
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
        if settings.get("reference_analysis") and settings.get("hero_flatlay_mode") != "only":
            info["reference_analysis"] = settings.get("reference_analysis")
        for key in ("hero_selling_points", "hero_first_image_style", "hero_model_requirement", "hero_text_level", "hero_visual_taboo", "hero_flatlay_mode"):
            if settings.get(key):
                info[key] = settings.get(key)
        # 平铺模板风格参考图 — 动态按 shoot_type + sku_type 查库
        flatlay_template_images = []
        flatlay_mode = settings.get("flatlay_mode", "auto")
        if flatlay_mode != "none":
            shoot_type = "hanger" if settings.get("hero_flatlay_plan") == "B" else "flatlay"
            sku_type = "multi" if info.get("sku_count", 1) >= 2 else "single"
            override_id = settings.get("flatlay_template_id_override")
            from routers_v2.flatlay_templates import get_auto_template
            from services_v2.db import FlatlayTemplate as _FT
            with get_session() as ft_s:
                ft = ft_s.get(_FT, int(override_id)) if override_id else get_auto_template(task.owner_user_id, shoot_type, sku_type, ft_s)
            if ft and ft.status == "active":
                ft_ids = json.loads(ft.reference_image_ids or "[]")
                flatlay_template_images = [p for p in (safe_upload_path(uid) for uid in ft_ids) if p]
                if flatlay_template_images:
                    info["flatlay_has_template"] = True

    def _flatlay_refs_for_floor(sku_imgs, tmpl_imgs, floor_idx, sku_count):
        """Per-floor reference image selection.
        Floor 0/1: big scene (2 SKUs together or single); Floor 2/3/4: individual SKU detail.
        Multi-SKU pairs rotate across floors for variety.
        """
        N = int(sku_count or 1)

        def _sku_pair():
            if N <= 1:
                return sku_imgs[:1]
            if N >= 5:
                return sku_imgs[:2]
            # 2-4 SKUs: rotate pairs by floor index
            pair_start = (floor_idx * 2) % N
            pair = sku_imgs[pair_start:pair_start + 2]
            if len(pair) < 2:
                pair = sku_imgs[:2]
            return pair

        if tmpl_imgs:
            tmpl = tmpl_imgs[:1]
            if floor_idx in (0, 1):
                return (tmpl + _sku_pair())[:3]       # scene: template + up to 2 SKUs
            elif floor_idx == 2:
                return tmpl + sku_imgs[:1]             # detail 1: SKU#1
            elif floor_idx == 3:
                return tmpl + (sku_imgs[1:2] if N >= 2 else sku_imgs[:1])  # detail 2: SKU#2
            else:
                return tmpl + sku_imgs[:1]             # silhouette: SKU#1

        # No template
        if N <= 1:
            return sku_imgs[:5]
        if floor_idx in (0, 1):
            return _sku_pair()
        elif floor_idx == 2:
            return sku_imgs[:1]
        elif floor_idx == 3:
            return sku_imgs[1:2] if N >= 2 else sku_imgs[:1]
        else:
            return sku_imgs[:1]

    _sem = asyncio.Semaphore(5)

    async def _run_floor(f):
        async with _sem:
            return await _generate_one_floor_safe(
                f,
                info,
                ref_images=(
                    _flatlay_refs_for_floor(
                        sku_images, flatlay_template_images,
                        floor_idx=f.order, sku_count=info.get("sku_count", 1)
                    )
                    if ("平铺" in f.name or "挂拍" in f.name)
                    else _safe_refs_for_floor(f, sku_images, style_images)
                ),
                model_ref_images=_model_refs_for_floor(f, model_images),
                model=model,
                flatlay_tmpl=(flatlay_template_images[0] if ("平铺" in f.name or "挂拍" in f.name) and flatlay_template_images else None),
            )

    results = await asyncio.gather(
        *[_run_floor(f) for f in floors],
        return_exceptions=True,
    )

    ok = 0
    fail = 0
    for r in results:
        if isinstance(r, Exception):
            fail += 1
        elif isinstance(r, Variant):
            try:
                meta = json.loads(r.quality_json or "{}")
            except Exception:
                meta = {}
            if r.image_url and not meta.get("preview") and not meta.get("fatal"):
                ok += 1
            else:
                fail += 1
        else:
            fail += 1
    with get_session() as s:
        task = s.get(Task, task_id)
        task.status = "done" if ok > 0 else "failed"
        s.add(task); s.commit()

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
        if settings.get("set_analysis"):
            info["set_analysis"] = settings.get("set_analysis")
        ref_analysis = settings.get("reference_analysis") or {}
        if ref_analysis and settings.get("hero_flatlay_mode") != "only":
            info["reference_analysis"] = ref_analysis
        for key in ("hero_selling_points", "hero_first_image_style", "hero_model_requirement", "hero_text_level", "hero_visual_taboo", "hero_flatlay_mode"):
            if settings.get(key):
                info[key] = settings.get(key)
        # 收集对话历史(让 Qwen 合并 user chat 里透露的信息,例如"聚酯纤维")
        msgs = s.exec(
            select(Message).where(Message.task_id == task_id).order_by(Message.id)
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
            select(Floor).where(Floor.task_id == task_id)
        ).all()
        for of in old:
            old_variants = s.exec(
                select(Variant).where(Variant.floor_id == of.id)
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
                prompt=_attach_floor_prompt_meta(
                    fl["prompt_cn"],
                    fl.get("prompt_mode", "normal"),
                    int(fl.get("risk_score", 0) or 0),
                    list(fl.get("risk_reasons") or []),
                ),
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
