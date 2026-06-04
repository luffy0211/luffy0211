"""
Notify service — 双通道通知：前端 SSE + 飞书 Webhook

通道开关由环境变量控制：
  NOTIFY_FRONTEND=true   (默认开)
  NOTIFY_FEISHU=true     (默认开)
  FEISHU_WEBHOOK_URL=xxx

通知类型：
  hot_product   — 爆品命中阈值
  production    — 工厂排产请求
  inventory     — 库存预警
  error         — 系统异常
  delist        — 下架通知
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Optional

import httpx

logger = logging.getLogger("notify_service")

# ── SSE subscribers ──
_subscribers: dict[int, asyncio.Queue] = {}
_sub_id_counter = 0

# ── Env switches ──
NOTIFY_FRONTEND = os.getenv("NOTIFY_FRONTEND", "true").lower() == "true"
NOTIFY_FEISHU = os.getenv("NOTIFY_FEISHU", "true").lower() == "true"
FEISHU_WEBHOOK_URL = os.getenv("FEISHU_WEBHOOK_URL", "")
FEISHU_KEYWORD = os.getenv("FEISHU_KEYWORD", "Jvlang")
FEISHU_TITLE_PREFIX = os.getenv("FEISHU_TITLE_PREFIX", FEISHU_KEYWORD)

LEVEL_COLORS = {
    "info": "blue",
    "warning": "yellow",
    "error": "red",
    "success": "green",
}

LEVEL_LABELS = {
    "info": "信息",
    "warning": "警告",
    "error": "错误",
    "success": "成功",
}


def _build_feishu_payload(title: str, message: str, level: str = "info") -> dict:
    color = LEVEL_COLORS.get(level, "blue")
    level_label = LEVEL_LABELS.get(level, level)
    display_title = f"{FEISHU_TITLE_PREFIX} [{level_label}] {title}"
    display_message = (
        f"**{FEISHU_TITLE_PREFIX} 业务告警**\n\n"
        f"{message}\n\n"
        f"> 时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": display_title},
                "template": color,
            },
            "elements": [
                {
                    "tag": "markdown",
                    "content": display_message,
                }
            ],
        },
    }


def _feishu_response_ok(resp: httpx.Response) -> bool:
    if resp.status_code != 200:
        logger.error(f"Feishu notification failed [{resp.status_code}]: {resp.text}")
        return False

    try:
        data = resp.json()
    except ValueError:
        return True

    for code_key in ("code", "StatusCode"):
        if code_key not in data:
            continue
        raw_code = data.get(code_key)
        try:
            code = int(raw_code)
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            msg = data.get("msg") or data.get("StatusMessage") or data.get("message") or resp.text[:200]
            logger.error(f"Feishu notification failed: {code_key}={raw_code}, msg={msg}")
            return False
        return True

    return True


def _build_event(event_type: str, title: str, message: str, level: str = "info", data: Optional[dict] = None) -> dict:
    return {
        "type": event_type,
        "title": title,
        "message": message,
        "level": level,
        "data": data or {},
        "timestamp": datetime.now().isoformat(),
    }


def subscribe() -> tuple[int, asyncio.Queue]:
    global _sub_id_counter
    _sub_id_counter += 1
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers[_sub_id_counter] = q
    return _sub_id_counter, q


def unsubscribe(sub_id: int) -> None:
    _subscribers.pop(sub_id, None)


async def _notify_frontend(event: dict) -> None:
    if not _subscribers:
        return
    dead: list[int] = []
    for sub_id, q in _subscribers.items():
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            dead.append(sub_id)
        except Exception:
            dead.append(sub_id)
    for sid in dead:
        _subscribers.pop(sid, None)


async def _notify_feishu(title: str, message: str, level: str = "info") -> bool:
    if not FEISHU_WEBHOOK_URL:
        logger.warning("FEISHU_WEBHOOK_URL 未配置，跳过飞书通知")
        return False

    payload = _build_feishu_payload(title, message, level)

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(FEISHU_WEBHOOK_URL, json=payload)
            if _feishu_response_ok(resp):
                logger.info(f"飞书通知成功: {title}")
                return True
            return False
    except Exception as e:
        logger.error(f"飞书通知异常: {e}")
        return False


async def send(event_type: str, title: str, message: str, level: str = "info", data: Optional[dict] = None) -> dict:
    event = _build_event(event_type, title, message, level, data)
    results = {"frontend": False, "feishu": False}

    if NOTIFY_FRONTEND:
        try:
            await _notify_frontend(event)
            results["frontend"] = True
        except Exception as e:
            logger.error(f"前端通知失败: {e}")

    if NOTIFY_FEISHU:
        results["feishu"] = await _notify_feishu(title, message, level)

    return results


# ── 场景快捷方法 ──

async def notify_hot_product(product_id: int, title_str: str, total_sales: int, platforms: dict) -> dict:
    msg_parts = [
        f"商品: {title_str} (ID: {product_id})",
        f"7日累计下单: {total_sales} 单",
        "分平台: " + " / ".join(f"{p}: {c}单" for p, c in platforms.items()),
        "\n动作: 追加内容 + 延长预售 + 通知工厂排产",
    ]
    return await send(
        "hot_product",
        f"爆品命中: {title_str}",
        "\n".join(msg_parts),
        level="success",
        data={"product_id": product_id, "total_sales": total_sales, "platforms": platforms},
    )


async def notify_production(product_id: int, title_str: str, estimated_qty: int) -> dict:
    return await send(
        "production",
        f"排产请求: {title_str}",
        f"商品: {title_str} (ID: {product_id})\n预估首批生产: {estimated_qty} 件\n\n请工厂确认备料排产时间。",
        level="warning",
        data={"product_id": product_id, "estimated_qty": estimated_qty},
    )


async def notify_inventory_alert(product_id: int, title_str: str, stock_left: int, platform: str) -> dict:
    return await send(
        "inventory",
        f"库存预警 [{platform}]: {title_str}",
        f"商品: {title_str} (ID: {product_id})\n平台: {platform}\n剩余库存: {stock_left} 件\n\n请注意及时补货或走代发兜底。",
        level="warning",
        data={"product_id": product_id, "stock_left": stock_left, "platform": platform},
    )


async def notify_delist(product_id: int, title_str: str, total_7d: int, platforms: dict) -> dict:
    msg_parts = [
        f"商品: {title_str} (ID: {product_id})",
        f"7日累计: {total_7d} 单 (未达 100)",
        "分平台: " + " / ".join(f"{p}: {c}单" for p, c in platforms.items()),
    ]
    return await send(
        "delist",
        f"下架: {title_str}",
        "\n".join(msg_parts),
        level="info",
        data={"product_id": product_id, "total_7d": total_7d, "platforms": platforms},
    )


async def notify_error(module: str, error_msg: str, context: Optional[dict] = None, *, level: str = "error") -> dict:
    return await send(
        "error",
        f"异常: {module}",
        f"模块: {module}\n错误: {error_msg}",
        level=level,
        data={"module": module, "error": error_msg, "context": context or {}},
    )


async def notify_dispatch_fallback(order_id: str, product_title: str, reason: str) -> dict:
    return await send(
        "dispatch_fallback",
        f"代发兜底: {product_title}",
        f"订单: {order_id}\n商品: {product_title}\n原因: {reason}",
        level="warning",
        data={"order_id": order_id, "reason": reason},
    )
