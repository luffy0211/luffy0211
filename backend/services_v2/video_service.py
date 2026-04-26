"""视频任务编排服务 — 把 Seedance 单片段调用包装成 Task/Floor/Variant 状态机。

Phase 1 范围:每个 video task 只对应一个 Floor(media_type='video', order=0),
一个 Floor 只跑一次 Seedance 拿到 1 个 Variant(video_url)。
Phase 2/3 才会扩到多分镜并发,本文件后续会演进为更完整的 orchestrator。
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional

from services_v2 import seedance_service
from services_v2.db import Floor, Task, Variant, get_session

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
