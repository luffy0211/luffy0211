"""视频任务编排服务 — Seedance 单片段 + 分镜脚本 + AnimateAnyone 动作驱动三种模式。

Phase 1: 单片段 (video_mode='simple')
  每个 task 对应一个 Floor，跑一次 Seedance。

Phase 2: 分镜脚本 (video_mode='storyboard')
  LLM 生成多个分镜 → 每个分镜 TTS + Seedance 并发 → FFmpeg concat 成完整 mp4。

Phase 3: 动作驱动 (video_mode='animate')
  人物图片 + 舞蹈动作模板 → AnimateAnyone → 跳舞视频。
  适用于儿童服装电商展示，参考视频只提取骨架，不涉及人物内容审查。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

import httpx

from services_v2 import animate_anyone_service, seedance_service, script_generator, tts_service, video_compose
from services_v2.db import Floor, Task, Variant, get_session

# 生成音频的输出目录
_AUDIO_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs", "audio")
# 最终合成视频的输出目录
_VIDEO_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs", "videos")

logger = logging.getLogger(__name__)

# 单条视频生成的硬超时(Seedance 一般 1-3 分钟,720p 9:16 5s 在 60s 内)
SEEDANCE_HARD_TIMEOUT = 600.0  # 10 分钟兜底
POLL_INTERVAL = 5.0  # 秒


def _quality_to_resolution(quality: str) -> str:
    """前端 quality(basic/high)映射到 Seedance resolution。"""
    return "1080p" if quality == "high" else "720p"


async def create_video_task(
    *,
    owner_user_id: int,
    image_url: str,
    prompt: str,
    aspect_ratio: str = "9:16",
    duration: int = 5,
    quality: str = "basic",
    title: Optional[str] = None,
) -> Task:
    """新建视频任务并启动后台 Seedance 调用。

    立即返回 Task 对象(status='generating'),后台协程负责轮询和写库。
    前端通过 /api/video/status/{task_id} 查询进度。
    """
    resolution = _quality_to_resolution(quality)
    task_title = title or (prompt.strip()[:30] or "视频任务")
    settings = {
        "video_mode": "simple",
        "video_ratio": aspect_ratio,
        "video_duration": duration,
        "video_resolution": resolution,
        "video_prompt": prompt,
        "video_image_url": image_url,
    }

    with get_session() as s:
        task = Task(
            owner_user_id=owner_user_id,
            type="video",
            title=task_title,
            status="generating",
            settings=json.dumps(settings, ensure_ascii=False),
            upload_ids=json.dumps([image_url], ensure_ascii=False),
        )
        s.add(task)
        s.commit()
        s.refresh(task)

        floor = Floor(
            task_id=task.id,
            order=0,
            name="视频片段",
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            resolution=resolution,
            preserve="outfit",
            media_type="video",
            duration_sec=float(duration),
            scene_brief=prompt,
        )
        s.add(floor)
        s.commit()
        s.refresh(floor)
        floor_id = floor.id
        task_id = task.id

    # 后台启动 Seedance(不等待),进程崩溃由 main.py:63 的 lifespan 回滚
    asyncio.create_task(
        _run_seedance_and_persist(
            task_id=task_id,
            floor_id=floor_id,
            image_url=image_url,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            duration=duration,
            resolution=resolution,
        )
    )

    # 重新拉一次返回最新 task
    with get_session() as s:
        return s.get(Task, task_id)


async def _run_seedance_and_persist(
    *,
    task_id: int,
    floor_id: int,
    image_url: str,
    prompt: str,
    aspect_ratio: str,
    duration: int,
    resolution: str,
) -> None:
    """后台:提交 Seedance → 轮询 → 写 Variant + 改 Task.status。

    任何路径异常都会落到 _mark_failed,保证 Task 不会卡在 generating。
    """
    try:
        await asyncio.wait_for(
            _do_run(
                task_id=task_id,
                floor_id=floor_id,
                image_url=image_url,
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                duration=duration,
                resolution=resolution,
            ),
            timeout=SEEDANCE_HARD_TIMEOUT,
        )
    except asyncio.TimeoutError:
        _mark_failed(task_id, floor_id, f"视频生成超时(>{int(SEEDANCE_HARD_TIMEOUT)}s)")
    except Exception as e:
        msg = f"{type(e).__name__}: {str(e)[:200]}"
        logger.exception("[video_service] task=%s 失败: %s", task_id, msg)
        _mark_failed(task_id, floor_id, msg)


async def _do_run(
    *,
    task_id: int,
    floor_id: int,
    image_url: str,
    prompt: str,
    aspect_ratio: str,
    duration: int,
    resolution: str,
) -> None:
    submit = await seedance_service.submit_image_to_video(
        image_url=image_url,
        prompt=prompt,
        ratio=aspect_ratio,
        duration=duration,
        resolution=resolution,
    )
    seedance_task_id = submit.get("id", "")
    if not seedance_task_id:
        raise RuntimeError("Seedance 未返回 task_id")

    logger.info("[video_service] task=%s seedance=%s 已提交", task_id, seedance_task_id)

    # 轮询
    while True:
        await asyncio.sleep(POLL_INTERVAL)
        data = await seedance_service.get_status(seedance_task_id)
        status = data.get("status", "unknown")
        if status == "succeeded":
            content = data.get("content") or {}
            video_url = content.get("video_url")
            if not video_url:
                raise RuntimeError("Seedance succeeded 但缺少 video_url")
            _mark_done(task_id, floor_id, video_url, duration)
            return
        if status == "failed":
            err = data.get("error") or {}
            err_msg = err.get("message") if isinstance(err, dict) else str(err)
            raise RuntimeError(err_msg or "Seedance 返回 failed")
        # queued / running 继续等


def _mark_done(task_id: int, floor_id: int, video_url: str, duration_sec: float) -> None:
    with get_session() as s:
        # 清理可能存在的失败 marker variant
        for v in s.exec(_select_variants(floor_id)).all():
            if not v.image_url and not v.video_url:
                s.delete(v)

        variant = Variant(
            floor_id=floor_id,
            image_url="",  # 视频任务没有图片
            video_url=video_url,
            duration_sec=float(duration_sec),
            is_current=True,
            quality_json=json.dumps({"source": "seedance"}, ensure_ascii=False),
        )
        s.add(variant)

        task = s.get(Task, task_id)
        if task:
            task.status = "done"
            task.updated_at = datetime.utcnow()
            s.add(task)
        s.commit()
    logger.info("[video_service] task=%s 完成: %s", task_id, video_url)


def _mark_failed(task_id: int, floor_id: int, err_msg: str) -> None:
    try:
        with get_session() as s:
            # 清理上一轮 preview/marker
            for v in s.exec(_select_variants(floor_id)).all():
                if not v.image_url and not v.video_url:
                    s.delete(v)

            marker = Variant(
                floor_id=floor_id,
                image_url="",
                video_url=None,
                is_current=False,
                quality_json=json.dumps({"error": err_msg, "fatal": True}, ensure_ascii=False),
            )
            s.add(marker)

            task = s.get(Task, task_id)
            if task:
                task.status = "failed"
                task.updated_at = datetime.utcnow()
                s.add(task)
            s.commit()
    except Exception as e:
        logger.error("[video_service] _mark_failed 失败 task=%s: %s", task_id, e)


def _select_variants(floor_id: int):
    from sqlmodel import select
    return select(Variant).where(Variant.floor_id == floor_id)


# ── Phase 2: 分镜脚本模式 ────────────────────────────────────────────


async def create_storyboard_task(
    *,
    owner_user_id: int,
    image_url: str,
    product_info: str,
    selling_points: str,
    n_scenes: int = 3,
    total_duration: int = 15,
    title: Optional[str] = None,
) -> Task:
    """创建分镜视频任务（N 个 Floor），立即返回 Task，后台启动 pipeline。"""
    task_title = title or f"分镜视频({n_scenes}段{total_duration}s)"
    settings = {
        "video_mode": "storyboard",
        "video_image_url": image_url,
        "product_info": product_info,
        "selling_points": selling_points,
        "n_scenes": n_scenes,
        "total_duration": total_duration,
    }

    with get_session() as s:
        task = Task(
            owner_user_id=owner_user_id,
            type="video",
            title=task_title,
            status="generating",
            settings=json.dumps(settings, ensure_ascii=False),
            upload_ids=json.dumps([image_url], ensure_ascii=False),
        )
        s.add(task)
        s.commit()
        s.refresh(task)
        task_id = task.id

        # 预建 N 个空 Floor（名称占位，pipeline 会更新 scene_brief）
        floor_ids = []
        for i in range(n_scenes):
            floor = Floor(
                task_id=task_id,
                order=i,
                name=f"分镜 {i + 1}",
                prompt="",
                aspect_ratio="9:16",
                resolution="720p",
                preserve="outfit",
                media_type="video",
                duration_sec=float(total_duration // n_scenes),
            )
            s.add(floor)
            s.commit()
            s.refresh(floor)
            floor_ids.append(floor.id)

    asyncio.create_task(
        _run_storyboard_pipeline(
            task_id=task_id,
            floor_ids=floor_ids,
            image_url=image_url,
            product_info=product_info,
            selling_points=selling_points,
            n_scenes=n_scenes,
            total_duration=total_duration,
        )
    )

    with get_session() as s:
        return s.get(Task, task_id)


async def _run_storyboard_pipeline(
    *,
    task_id: int,
    floor_ids: list[int],
    image_url: str,
    product_info: str,
    selling_points: str,
    n_scenes: int,
    total_duration: int,
) -> None:
    """后台：LLM 分镜 → 并发 TTS + Seedance → FFmpeg compose。"""
    try:
        await asyncio.wait_for(
            _do_storyboard(
                task_id=task_id,
                floor_ids=floor_ids,
                image_url=image_url,
                product_info=product_info,
                selling_points=selling_points,
                n_scenes=n_scenes,
                total_duration=total_duration,
            ),
            timeout=1800.0,  # 30 分钟总超时
        )
    except asyncio.TimeoutError:
        _mark_storyboard_failed(task_id, "分镜视频生成超时(>30min)")
    except Exception as e:
        msg = f"{type(e).__name__}: {str(e)[:300]}"
        logger.exception("[storyboard] task=%s 失败: %s", task_id, msg)
        _mark_storyboard_failed(task_id, msg)


async def _do_storyboard(
    *,
    task_id: int,
    floor_ids: list[int],
    image_url: str,
    product_info: str,
    selling_points: str,
    n_scenes: int,
    total_duration: int,
) -> None:
    # 1. LLM 生成分镜脚本
    logger.info("[storyboard] task=%s 生成分镜脚本 (n=%d, total=%ds)", task_id, n_scenes, total_duration)
    scenes = await script_generator.generate_storyboard(
        product_info=product_info,
        selling_points=selling_points,
        n_scenes=n_scenes,
        total_duration=total_duration,
    )

    # 对齐数量：scenes 可能比 floor_ids 少（LLM 返回少于 n_scenes）
    pairs = list(zip(floor_ids, scenes))

    # 2. 更新各 Floor 元数据
    with get_session() as s:
        for floor_id, scene in pairs:
            floor = s.get(Floor, floor_id)
            if floor:
                floor.scene_brief = scene["scene_brief"]
                floor.duration_sec = scene["duration_sec"]
                floor.prompt = scene["scene_brief"]  # 也作为 Seedance prompt
                floor.name = f"分镜{scene['idx'] + 1}"
                s.add(floor)
        # 多余的空 Floor 标记为无效
        extra_ids = floor_ids[len(pairs):]
        for fid in extra_ids:
            floor = s.get(Floor, fid)
            if floor:
                floor.name = "[已跳过]"
                s.add(floor)
        s.commit()

    # 3. 并发：每个分镜 TTS + Seedance
    logger.info("[storyboard] task=%s 并发生成 %d 个分镜", task_id, len(pairs))
    results = await asyncio.gather(
        *[_run_scene(task_id=task_id, floor_id=fid, scene=sc, image_url=image_url)
          for fid, sc in pairs],
        return_exceptions=True,
    )

    # 检查是否有分镜失败（不中断，有多少用多少）
    scene_assets: list[dict] = []
    failed_count = 0
    for i, (result, (floor_id, scene)) in enumerate(zip(results, pairs)):
        if isinstance(result, Exception):
            logger.error("[storyboard] task=%s scene %d 失败: %s", task_id, i, result)
            failed_count += 1
        elif isinstance(result, dict):
            scene_assets.append(result)

    if not scene_assets:
        raise RuntimeError("所有分镜均生成失败")

    # 4. FFmpeg compose
    if not video_compose.is_ffmpeg_available():
        logger.warning("[storyboard] task=%s ffmpeg 不可用，跳过合成，仅保存分镜资产", task_id)
        _mark_storyboard_done_no_compose(task_id, failed_count=failed_count)
        return

    logger.info("[storyboard] task=%s FFmpeg 合成 %d 段", task_id, len(scene_assets))
    output_path = os.path.join(_VIDEO_DIR, str(task_id), "final.mp4")
    await video_compose.compose_storyboard(
        scenes=scene_assets,
        output_path=output_path,
        task_id=task_id,
    )

    # 相对路径（供前端 /outputs/... 访问）
    rel_url = f"/outputs/videos/{task_id}/final.mp4"
    _mark_storyboard_done(task_id, rel_url, failed_count=failed_count)


async def _run_scene(
    *,
    task_id: int,
    floor_id: int,
    scene: dict,
    image_url: str,
) -> dict:
    """单个分镜：TTS + Seedance（独立 try/except，任一失败不影响其他分镜）。"""
    idx = scene["idx"]
    voiceover = scene.get("voiceover_text", "")
    duration = int(scene.get("duration_sec") or 5)
    scene_brief = scene.get("scene_brief", "")

    audio_path: Optional[str] = None
    timestamps: list[dict] = []

    # TTS（失败时跳过配音，仍继续生成视频）
    if voiceover and tts_service.is_configured():
        audio_path = os.path.join(_AUDIO_DIR, str(task_id), f"scene_{idx}.mp3")
        try:
            timestamps = await tts_service.synthesize(voiceover, audio_path)
            logger.info("[tts] task=%s scene %d 合成完成", task_id, idx)
        except Exception as e:
            logger.error("[tts] task=%s scene %d 失败: %s，跳过配音", task_id, idx, e)
            audio_path = None

    # Seedance（失败时抛出，由 gather 捕获）
    prompt = f"{scene_brief}。画面流畅，光线柔和，高清。" if scene_brief else "流畅自然的商品展示视频"
    submit = await seedance_service.submit_image_to_video(
        image_url=image_url,
        prompt=prompt,
        ratio="9:16",
        duration=duration,
        resolution="720p",
    )
    seedance_task_id = submit.get("id", "")
    if not seedance_task_id:
        raise RuntimeError(f"Seedance scene {idx} 未返回 task_id")

    # 轮询 Seedance
    video_url: Optional[str] = None
    for _ in range(120):  # 最多 10 分钟
        await asyncio.sleep(POLL_INTERVAL)
        data = await seedance_service.get_status(seedance_task_id)
        status = data.get("status", "unknown")
        if status == "succeeded":
            content = data.get("content") or {}
            video_url = content.get("video_url")
            break
        if status == "failed":
            err = data.get("error") or {}
            raise RuntimeError(f"Seedance scene {idx} failed: {err}")

    if not video_url:
        raise RuntimeError(f"Seedance scene {idx} 超时或无 video_url")

    # 写 Variant
    quality_data = {"source": "seedance", "scene_idx": idx}
    if timestamps:
        quality_data["timestamps"] = timestamps
    if voiceover:
        quality_data["voiceover_text"] = voiceover

    with get_session() as s:
        variant = Variant(
            floor_id=floor_id,
            image_url="",
            video_url=video_url,
            audio_url=audio_path,
            duration_sec=float(duration),
            is_current=True,
            quality_json=json.dumps(quality_data, ensure_ascii=False),
        )
        s.add(variant)
        s.commit()
        s.refresh(variant)

    logger.info("[storyboard] task=%s scene %d 完成: video=%s", task_id, idx, video_url)
    return {
        "idx": idx,
        "video_url": video_url,
        "audio_path": audio_path,
    }


def _mark_storyboard_done(task_id: int, final_video_url: str, *, failed_count: int = 0) -> None:
    with get_session() as s:
        task = s.get(Task, task_id)
        if task:
            settings = json.loads(task.settings or "{}")
            settings["final_video_url"] = final_video_url
            if failed_count:
                settings["partial_failures"] = failed_count
            task.settings = json.dumps(settings, ensure_ascii=False)
            task.status = "done"
            task.updated_at = datetime.utcnow()
            s.add(task)
            s.commit()
    logger.info("[storyboard] task=%s 全部完成: %s (失败分镜: %d)", task_id, final_video_url, failed_count)


def _mark_storyboard_done_no_compose(task_id: int, *, failed_count: int = 0) -> None:
    """ffmpeg 不可用时，仍标记 done，前端通过各 Floor Variant 单独播放。"""
    with get_session() as s:
        task = s.get(Task, task_id)
        if task:
            settings = json.loads(task.settings or "{}")
            settings["compose_skipped"] = True
            if failed_count:
                settings["partial_failures"] = failed_count
            task.settings = json.dumps(settings, ensure_ascii=False)
            task.status = "done"
            task.updated_at = datetime.utcnow()
            s.add(task)
            s.commit()
    logger.info("[storyboard] task=%s 分镜已完成（跳过合成，失败分镜: %d）", task_id, failed_count)


def _mark_storyboard_failed(task_id: int, err_msg: str) -> None:
    try:
        with get_session() as s:
            task = s.get(Task, task_id)
            if task:
                settings = json.loads(task.settings or "{}")
                settings["error"] = err_msg
                task.settings = json.dumps(settings, ensure_ascii=False)
                task.status = "failed"
                task.updated_at = datetime.utcnow()
                s.add(task)
                s.commit()
    except Exception as e:
        logger.error("[storyboard] _mark_storyboard_failed 失败 task=%s: %s", task_id, e)


# ── Phase 3: 动作驱动模式（AnimateAnyone）─────────────────────────────


async def create_animate_task(
    *,
    owner_user_id: int,
    image_url: str,
    template_id: str,
    video_ratio: str = "9:16",
    title: Optional[str] = None,
) -> Task:
    """创建动作驱动视频任务（AnimateAnyone），立即返回 Task，后台执行生成。"""
    task_title = title or "动作驱动视频"
    settings = {
        "video_mode": "animate",
        "video_image_url": image_url,
        "template_id": template_id,
        "video_ratio": video_ratio,
    }

    with get_session() as s:
        task = Task(
            owner_user_id=owner_user_id,
            type="video",
            title=task_title,
            status="generating",
            settings=json.dumps(settings, ensure_ascii=False),
            upload_ids=json.dumps([image_url], ensure_ascii=False),
        )
        s.add(task)
        s.commit()
        s.refresh(task)

        floor = Floor(
            task_id=task.id,
            order=0,
            name="动作驱动视频",
            prompt=f"template_id={template_id}",
            aspect_ratio=video_ratio,
            resolution="720p",
            preserve="outfit",
            media_type="video",
        )
        s.add(floor)
        s.commit()
        s.refresh(floor)
        floor_id = floor.id
        task_id = task.id

    asyncio.create_task(
        _run_animate(
            task_id=task_id,
            floor_id=floor_id,
            image_url=image_url,
            template_id=template_id,
            video_ratio=video_ratio,
        )
    )

    with get_session() as s:
        return s.get(Task, task_id)


async def _run_animate(
    *,
    task_id: int,
    floor_id: int,
    image_url: str,
    template_id: str,
    video_ratio: str,
) -> None:
    """后台：AnimateAnyone 视频合成 → 下载视频到本地 → 写 Variant + 改 Task.status。"""
    try:
        await asyncio.wait_for(
            _do_animate(
                task_id=task_id,
                floor_id=floor_id,
                image_url=image_url,
                template_id=template_id,
                video_ratio=video_ratio,
            ),
            timeout=animate_anyone_service.VIDEO_TIMEOUT + 60,
        )
    except asyncio.TimeoutError:
        _mark_failed(task_id, floor_id, f"动作驱动视频超时(>{int(animate_anyone_service.VIDEO_TIMEOUT)}s)")
    except Exception as e:
        msg = f"{type(e).__name__}: {str(e)[:300]}"
        logger.exception("[animate] task=%s 失败: %s", task_id, msg)
        _mark_failed(task_id, floor_id, msg)


async def _do_animate(
    *,
    task_id: int,
    floor_id: int,
    image_url: str,
    template_id: str,
    video_ratio: str,
) -> None:
    # 提交视频合成
    dashscope_task_id = await animate_anyone_service.create_video(
        image_url=image_url,
        template_id=template_id,
        video_ratio=video_ratio,
    )

    # 轮询，返回临时 video_url（24h 有效）
    remote_url = await animate_anyone_service.poll_video(dashscope_task_id)

    # 下载到本地（避免 24h 后 URL 过期）
    local_url = await _download_video(remote_url, task_id)

    _mark_done(task_id, floor_id, local_url, duration_sec=0.0)


async def _download_video(remote_url: str, task_id: int) -> str:
    """把临时 remote_url 下载到 outputs/videos/{task_id}/final.mp4，返回本地相对路径。"""
    out_dir = os.path.join(_VIDEO_DIR, str(task_id))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "final.mp4")

    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as c:
        r = await c.get(remote_url)
        r.raise_for_status()
        with open(out_path, "wb") as f:
            f.write(r.content)

    rel_url = f"/outputs/videos/{task_id}/final.mp4"
    logger.info("[animate] task=%s 视频已下载: %s", task_id, rel_url)
    return rel_url
