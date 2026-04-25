"""楼层并发生成 + 长图拼接。"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

from services_v2 import image_service, qwen_vision
from services_v2.db import Floor, Message, Task, Variant, get_session
from services_v2.prompt_builder import build_floor_prompts, build_image_prompt_en, score_floor_generation_risk

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")

PROMPT_MODE_ORDER = ["normal", "compressed", "textless_safe", "ultra_safe"]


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


async def _generate_one_floor(floor: Floor, info: dict, ref_images: Optional[list[str]] = None, model: Optional[str] = None, max_retries: int = 2) -> Variant:
    """为一个楼层生成 1 张变体。QC 不过则把问题回灌进下轮 prompt,最多 max_retries 次。"""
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

    for attempt in range(max_retries + 1):
        risk_mode = "safety_softened" if (attempt > 0 and failure_class == "safety_rejection" and info.get("_task") and getattr(info.get("_task"), "type", None) == "hero" and _is_hero_layout_floor(floor)) else "normal"
        prompt_en = build_image_prompt_en(prompt_cn, info, preserve=preserve, retry_feedback=retry_feedback, risk_mode=risk_mode)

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
        try:
            urls = await image_service.generate(
                prompt_en, size=size, n=1, model=model, reference_images=ref_images,
                on_partial=_on_partial,
            )
            image_url = urls[0] if urls else ""
            local_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), image_url.lstrip("/"))
            qc = await qwen_vision.check_quality(local_path, reference_paths=ref_images[:1] if ref_images else None)
            score = float(qc.get("overall_score") or 0)
            if preserve == "loose":
                ocr = await qwen_vision.check_text_errors(local_path)
                if ocr.get("errors"):
                    qc["text_errors"] = list(set((qc.get("text_errors") or []) + ocr["errors"]))
                    qc["pass"] = False
                qc["ocr"] = ocr
            try:
                review = await qwen_vision.review_generation(
                    local_path,
                    task_type=getattr(info.get("_task"), "type", "detail") if info.get("_task") else "detail",
                    floor_name=floor.name or "",
                    floor_prompt=prompt_cn,
                    product_info={k: v for k, v in info.items() if k != "_task"},
                    qc=qc,
                    reference_paths=ref_images[:1] if ref_images else None,
                )
                qc["review"] = review
            except Exception as re:
                print(f"[floor {floor_id}] review 失败: {re}")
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
                __import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id)
            ).all()
            for ev in existing:
                try:
                    old_meta = json.loads(ev.quality_json or "{}")
                    if old_meta.get("preview"):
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
            print(f"[floor {floor_id}] 第 {attempt+1}/{max_retries} 次失败, failure_class={failure_class}, prompt_mode=>{prompt_mode}")
            continue
        break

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

    with get_session() as s:
        latest = s.exec(
            __import__("sqlmodel").select(Variant).where(Variant.floor_id == floor_id).order_by(Variant.id.desc())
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
        info["_task"] = task
        snapshot = _model_snapshot(task)
        if snapshot:
            info["model_profile"] = snapshot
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
