"""3e3e 选品执行器 — 调用 txt33 爬虫 → 写入 Product 表 → 更新任务状态"""
import json
import os
import re
import shutil
import time
from datetime import datetime

from jvlang.database import async_session
from jvlang.models import SelectionTask, Product


async def run_selection(task_id: int):
    """后台执行 3e3e 选品任务"""
    from jvlang.txt33 import (
        load_cookies, get_session, fetch_all_links, fetch_detail,
        download_images, START_URL,
    )
    from jvlang.config import E3E3_STATE_FILE, IMAGE_ROOT

    async with async_session() as db:
        task = await db.get(SelectionTask, task_id)
        if not task:
            return
        task.status = "running"
        task.started_at = datetime.now()
        await db.commit()

    try:
        if not os.path.exists(E3E3_STATE_FILE):
            async with async_session() as db:
                task = await db.get(SelectionTask, task_id)
                task.status = "failed"
                task.error_msg = "3e3e 未登录，请先在平台管理中完成登录"
                task.finished_at = datetime.now()
                await db.commit()
            return

        cookies = load_cookies(E3E3_STATE_FILE)
        session = get_session(cookies)

        links = fetch_all_links(session, START_URL)
        if not links:
            async with async_session() as db:
                task = await db.get(SelectionTask, task_id)
                task.status = "failed"
                task.error_msg = "列表为空，未获取到商品"
                task.finished_at = datetime.now()
                await db.commit()
            return

        total = len(links)

        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.progress_pct = 10
            await db.commit()

        base_dir = os.path.join(IMAGE_ROOT, f"3e3e_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        os.makedirs(base_dir, exist_ok=True)

        product_ids = []
        for idx, item in enumerate(links, 1):
            url = item.get("url", "")
            if not url:
                continue

            detail = fetch_detail(session, url)
            if not detail:
                continue

            safe_title = re.sub(r'[\\/*?:"<>|]', "_", detail["title"])[:40]
            product_dir = os.path.join(base_dir, f"{idx:03d}_{safe_title}")
            img_paths = download_images(session, detail["image_urls"], product_dir)

            attrs = detail.get("attrs", {})
            gender = attrs.get("gender", "")
            height = attrs.get("height", "")
            skip = False
            if "男童" in str(gender) or "男" == str(gender).strip():
                skip = True
            nums = re.findall(r'\d+', str(height))
            if nums and any(int(n) > 90 for n in nums):
                skip = True
            if skip:
                for img_path in img_paths:
                    img_dir = os.path.dirname(img_path)
                    if os.path.isdir(img_dir):
                        shutil.rmtree(img_dir, ignore_errors=True)
                        break
                continue

            async with async_session() as db:
                product = Product(
                    user_id=task.user_id,
                    title=detail["title"],
                    price=detail["price"],
                    url=url,
                    style=attrs.get("style", "") or "",
                    color=attrs.get("color", "") or "",
                    season=attrs.get("season", "") or "",
                    material=attrs.get("material", "") or "",
                    fabric=attrs.get("fabric", "") or "",
                    safety_level=attrs.get("safety_level", "") or "",
                    height=attrs.get("height", "") or "",
                    gender=attrs.get("gender", "") or "",
                    main_images=";".join(img_paths),
                    source="3e3e",
                    status="crawled",
                    crawled_at=datetime.now(),
                )
                db.add(product)
                await db.commit()
                await db.refresh(product)
                product_ids.append(product.id)

            pct = 10 + int((idx / total) * 80)
            if pct > 90:
                pct = 90
            async with async_session() as db:
                task = await db.get(SelectionTask, task_id)
                task.progress_pct = pct
                await db.commit()

            time.sleep(0.3)

        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "done"
            task.progress_pct = 100
            task.result_json = json.dumps({
                "product_ids": product_ids,
                "total": len(product_ids),
                "image_dir": base_dir,
            }, ensure_ascii=False)
            task.finished_at = datetime.now()
            await db.commit()

    except Exception as e:
        async with async_session() as db:
            task = await db.get(SelectionTask, task_id)
            task.status = "failed"
            task.error_msg = str(e)[:500]
            task.finished_at = datetime.now()
            await db.commit()
