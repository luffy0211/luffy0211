"""
飞书通知服务
统一的 webhook 通知分发，支持飞书自定义机器人
"""
import asyncio
import logging
import os
import time
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

FEISHU_WEBHOOK_URL = os.environ.get("FEISHU_WEBHOOK_URL", "")

# 失败率告警阈值
ALERT_FAILURE_RATE_THRESHOLD = float(os.environ.get("ALERT_FAILURE_RATE_THRESHOLD", "0.3"))
# 最少操作数才触发告警（避免前几次就告警）
ALERT_MIN_COUNT = int(os.environ.get("ALERT_MIN_COUNT", "5"))


async def _send_feishu(title: str, content: str, color: str = "blue"):
    """发送飞书卡片消息"""
    if not FEISHU_WEBHOOK_URL:
        return

    card = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": color,
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {"tag": "lark_md", "content": content},
                }
            ],
        },
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(FEISHU_WEBHOOK_URL, json=card)
            if resp.status_code != 200:
                logger.warning(f"[Feishu] 发送失败: {resp.status_code} {resp.text[:200]}")
    except Exception as e:
        logger.warning(f"[Feishu] 发送异常: {e}")


async def notify_task_complete(operation: str, detail: str, duration: float = 0):
    """任务完成通知"""
    dur_str = f"  耗时 {duration:.1f}s" if duration > 0 else ""
    await _send_feishu(
        f"✅ {operation} 完成",
        f"{detail}{dur_str}",
        color="green",
    )


async def notify_task_failed(operation: str, error: str, detail: str = ""):
    """任务失败通知"""
    content = f"**错误**: {error}"
    if detail:
        content += f"\n{detail}"
    await _send_feishu(f"❌ {operation} 失败", content, color="red")


async def notify_alert(operation: str, message: str):
    """告警通知（失败率过高等）"""
    await _send_feishu(f"⚠️ 告警: {operation}", message, color="orange")


async def notify_info(title: str, content: str):
    """普通信息通知"""
    await _send_feishu(title, content, color="blue")


def check_failure_rate(operation: str, count: int, failure_count: int):
    """检查失败率是否超过阈值，超过则发送告警（非阻塞）"""
    if count < ALERT_MIN_COUNT:
        return
    rate = failure_count / count
    if rate >= ALERT_FAILURE_RATE_THRESHOLD:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(notify_alert(
                    operation,
                    f"失败率 {rate:.0%} (共{count}次, 失败{failure_count}次)\n"
                    f"阈值: {ALERT_FAILURE_RATE_THRESHOLD:.0%}",
                ))
        except RuntimeError:
            pass
