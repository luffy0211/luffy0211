"""3e3e 选品执行器 — 通过 Agent RPC 在本地执行爬取 → 写入 Product 表 → OSS 上传首图 → 更新任务状态"""
import base64
import json
import os
import tempfile
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import SelectionTask, Product
from jvlang.agent_registry import agent_registry, AgentNotConnected
from jvlang.utils.oss_upload import upload_first_image


async def run_selection(task_id: int):
    """后台执行 3e3e 选品：调 agent RPC 爬取 → 入库"""
    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        task.progress_pct = 5
        await db.commit()

    try:
        conn = agent_registry.get_any_for_user(task.user_id) if task.user_id else agent_registry.get_any()
    except AgentNotConnected:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = "本地代理未连接，请先下载并运行 jvlang-agent.exe"
            task.finished_at = datetime.now()
            await db.commit()
        return

    try:
        result = await agent_registry.call(
            conn.agent_id, "3e3e_selection", {"max_items": 10}, timeout=600.0,
        )
    except Exception as e:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = f"Agent 调用失败: {str(e)[:300]}"
            task.finished_at = datetime.now()
            await db.commit()
        return

    if not result.get("ok"):
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = result.get("error", "选品失败")[:300]
            task.finished_at = datetime.now()
            await db.commit()
        return

    products_data = result.get("products", [])
    if not products_data:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "done"
            task.progress_pct = 100
            task.result_json = json.dumps({"product_ids": [], "total": 0}, ensure_ascii=False)
            task.finished_at = datetime.now()
            await db.commit()
        return

    product_ids = []
    total = len(products_data)
    for idx, pdata in enumerate(products_data):
        async with async_session() as db:
            product = Product(
                user_id=task.user_id,
                title=pdata.get("title", ""),
                price=pdata.get("price", ""),
                url=pdata.get("url", ""),
                style=pdata.get("style", ""),
                color=pdata.get("color", ""),
                season=pdata.get("season", ""),
                material=pdata.get("material", ""),
                fabric=pdata.get("fabric", ""),
                safety_level=pdata.get("safety_level", ""),
                height=pdata.get("height", ""),
                gender=pdata.get("gender", ""),
                main_images=pdata.get("main_images", ""),
                source="3e3e",
                status="crawled",
                crawled_at=datetime.now(),
            )
            db.add(product)
            await db.commit()
            await db.refresh(product)

            # 首图上传 OSS（agent 传了 base64）
            oss_b64 = pdata.get("oss_image_b64", "")
            if oss_b64:
                try:
                    img_data = base64.b64decode(oss_b64)
                    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                        tmp.write(img_data)
                        tmp_path = tmp.name
                    oss_url = upload_first_image(tmp_path, product.id)
                    os.unlink(tmp_path)
                    if oss_url:
                        product.oss_image_urls = oss_url
                        await db.commit()
                except Exception:
                    pass

            product_ids.append(product.id)

            task = await db.get(SelectionTask, task_id)
            task.progress_pct = 5 + int((idx + 1) / total * 90)
            await db.commit()

    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        task.status = "done"
        task.progress_pct = 100
        task.result_json = json.dumps({
            "product_ids": product_ids,
            "total": len(product_ids),
            "image_dir": result.get("image_dir", ""),
        }, ensure_ascii=False)
        task.finished_at = datetime.now()
        await db.commit()
