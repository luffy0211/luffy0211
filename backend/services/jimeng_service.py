import hashlib
import hmac
import json
import random
import asyncio
import time
import uuid
import os
from datetime import datetime, timezone

import httpx


VOLC_HOST = "visual.volcengineapi.com"
VOLC_REGION = "cn-north-1"
VOLC_SERVICE = "cv"
REQ_KEY = "jimeng_seedream46_cvtob"

# ── 动作库（50+ 个，按类别整理）──────────────────────────────────────────────

POSE_LIBRARY = [
    # ── 站姿（双手不遮挡身体）──
    "站立微笑，双手自然垂放在身体两侧，展示全身穿搭",
    "侧身站立，面朝镜头微笑，双手自然下垂",
    "微微侧身站立，一只手轻轻放在身侧，另一只手自然下垂",
    "正面站立，双手放在身体两侧，微微仰头",
    "站在花丛旁，双手自然下垂，看向镜头",
    "站在窗前，阳光洒在身上，双手自然垂放",
    "四分之三侧身站立，双手放在身后",
    "微微歪头站立，双手自然放在身体两侧",
    "叉腰站立但手放在胯骨位置不遮挡衣服，自信微笑",
    "单脚站立，另一只脚轻轻翘起，双手自然下垂",
    "站在树旁，一只手轻搭树干，身体正面朝向镜头",
    "背手站立，正面面对镜头",

    # ── 走路（自然摆臂，不遮挡）──
    "自然走路中，双手摆动在身体两侧，面带微笑",
    "走路中回头看镜头，双手自然摆动",
    "轻快地迈步向前走，衣服清晰可见",
    "沿着小路散步，双手自然摆动在身侧",
    "蹦蹦跳跳地走，双手自然张开在两侧",
    "在草地上慢步走，回头微笑",
    "踩着小碎步走，双手微张保持平衡",
    "走在林间小道上，正面面对镜头",

    # ── 坐姿（手放膝盖或身侧，不遮挡上身）──
    "坐在台阶上，双手放在膝盖上，上身衣服完全露出",
    "坐在长椅上，双手放在身体两侧，双脚轻轻晃动",
    "坐在矮墙上，双脚悬空，双手撑在身侧",
    "坐在草地上，双手撑在身后，上身衣服清晰可见",
    "坐在秋千上，双手握着绳子，身体正面朝前",
    "盘腿坐在草地上，双手放在膝盖上",
    "蹲下身，双手放在膝盖上，好奇地看着什么",
    "侧坐在地上，一只手撑地，上身正面展示",

    # ── 转身/回眸 ──
    "转身回眸，露出微笑，衣服随动作自然摆动",
    "半转身看镜头，双手自然垂放",
    "背对镜头微微回头，展示衣服背面",
    "慢慢转圈，裙摆飘起，双手自然张开在两侧",

    # ── 轻互动（不遮挡衣服的小道具）──
    "单手拎着小包放在身侧，另一手自然下垂",
    "手里拿着一个气球线，气球飘在头顶上方",
    "一只手轻轻拨弄头发，另一只手自然下垂",
    "面对镜头挥手打招呼，不遮挡身上衣服",
    "微微歪头，露出大大的笑容，双手在身侧",
    "闭着眼感受微风，双手自然放在两侧",
    "回头看镜头，露出甜甜微笑",
    "仰头看天空，双手自然垂放在身侧",
]


def pick_random_pose() -> str:
    return random.choice(POSE_LIBRARY)


def build_prompt(clothing_desc: str, pose_desc: str) -> str:
    """SKU 模特上身图提示词：单人电商场景图，商业摄影级品质"""
    return (
        f"参考第二张图片的场景和背景环境，"
        f"将第一张图中的小女孩自然地融入第二张图的场景中，"
        f"严格保持第一张图中女孩的面容特征、发型和衣服款式花纹完全一致（{clothing_desc}），"
        f"女孩的动作姿态为：{pose_desc}，"
        f"关键要求：手臂和手必须自然垂放在身体两侧不遮挡衣服，完整展示从肩到脚的全身穿搭细节，"
        f"衣服的面料质感、褶皱纹理和颜色要真实还原，"
        f"人物融入场景要自然真实：光源方向与场景一致，皮肤有自然的环境光反射，"
        f"脚踩地面有清晰真实的投影阴影，人物边缘无生硬抠图痕迹，"
        f"8K超高清画质，专业商业童装摄影，佳能EOS R5拍摄质感，"
        f"85mm人像镜头浅景深效果，自然柔光，高级电商广告大片风格，全身照"
    )


def build_main_prompt(clothing_desc: str, num_people: int, arrangement: str) -> str:
    """主图提示词：多人合集电商主图，商业摄影级品质"""
    return (
        f"在第二张图片的场景背景中，"
        f"自然地放入{num_people}个可爱的小女孩，"
        f"每个女孩穿着参考第一张图中相同款式的{clothing_desc}但颜色各不相同（如粉色、蓝色、白色、黄色等），"
        f"女孩们{arrangement}，"
        f"关键要求：每个女孩的衣服都完整清晰可见无遮挡，手臂自然下垂不挡衣服，"
        f"每件衣服的款式细节、花纹和面料质感都清晰可辨，"
        f"人物与场景融合自然：光源方向统一，皮肤有环境光反射，"
        f"每个人物脚下有真实投影阴影，人物边缘自然无抠图痕迹，"
        f"人物之间有自然的互动感和空间层次，"
        f"8K超高清画质，专业童装电商广告主图，商业摄影级品质，"
        f"画面构图平衡美观，色彩和谐高级，画面干净整洁无杂物"
    )


# 主图排列方式库（参考电商主图设计规范）
MAIN_ARRANGEMENTS = [
    "沿着一条弧线从左到右自然站立，中间的女孩稍微靠前，两边的稍靠后，形成弧线排列",
    "呈V字形站立，中间一个站在前面，两边各站一个在后面，有前后层次感",
    "从左到右一字排开站立，身高从矮到高排列，间距均匀",
    "呈三角形站立，前面一个居中，后面两个分列左右",
    "沿对角线方向从左下到右上排列，前面的人大一些后面的人小一些，有纵深感",
    "分成两组站立，左边两个右边一个，有疏密对比",
    "居中一排站立，互相挽着胳膊或靠近站立，像闺蜜合影",
]


def pick_random_arrangement() -> str:
    return random.choice(MAIN_ARRANGEMENTS)


# ── 火山引擎 HMAC-SHA256 签名 ────────────────────────────────────────────────


def _sha256_hex(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def _hmac_sha256(key: bytes, data: str) -> bytes:
    return hmac.new(key, data.encode(), hashlib.sha256).digest()


def _get_signing_key(secret_key: str, date_stamp: str) -> bytes:
    k_date = _hmac_sha256(secret_key.encode(), date_stamp)
    k_region = _hmac_sha256(k_date, VOLC_REGION)
    k_service = _hmac_sha256(k_region, VOLC_SERVICE)
    return _hmac_sha256(k_service, "request")


def _sign_request(
    access_key: str,
    secret_key: str,
    method: str,
    query_string: str,
    body: str,
) -> dict:
    now = datetime.now(timezone.utc)
    x_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = x_date[:8]

    content_sha256 = _sha256_hex(body)

    canonical_headers = (
        f"content-type:application/json\n"
        f"host:{VOLC_HOST}\n"
        f"x-content-sha256:{content_sha256}\n"
        f"x-date:{x_date}\n"
    )
    signed_headers = "content-type;host;x-content-sha256;x-date"

    canonical_request = "\n".join([
        method, "/", query_string, canonical_headers, signed_headers, content_sha256
    ])

    credential_scope = f"{date_stamp}/{VOLC_REGION}/{VOLC_SERVICE}/request"

    string_to_sign = "\n".join([
        "HMAC-SHA256", x_date, credential_scope, _sha256_hex(canonical_request)
    ])

    signing_key = _get_signing_key(secret_key, date_stamp)
    signature = hmac.new(signing_key, string_to_sign.encode(), hashlib.sha256).hexdigest()

    authorization = (
        f"HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )

    return {
        "url": f"https://{VOLC_HOST}/?{query_string}",
        "headers": {
            "Content-Type": "application/json",
            "Host": VOLC_HOST,
            "X-Date": x_date,
            "X-Content-Sha256": content_sha256,
            "Authorization": authorization,
        },
    }


# ── 即梦 API ─────────────────────────────────────────────────────────────────


class JimengService:
    def __init__(self, access_key: str, secret_key: str):
        self.access_key = access_key
        self.secret_key = secret_key
        self.client = httpx.AsyncClient(timeout=180.0)

    async def submit_task(
        self,
        prompt: str,
        images_b64: list[str],
        width: int = 2496,
        height: int = 3328,
        scale: int = 35,
    ) -> str:
        body = json.dumps({
            "req_key": REQ_KEY,
            "prompt": prompt,
            "binary_data_base64": images_b64,
            "image_urls": [],
            "width": width,
            "height": height,
            "scale": scale,
            "force_single": True,
        })

        query_string = "Action=CVSync2AsyncSubmitTask&Version=2022-08-31"
        signed = _sign_request(
            self.access_key, self.secret_key, "POST", query_string, body
        )

        resp = await self.client.post(
            signed["url"], headers=signed["headers"], content=body
        )

        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 10000:
            raise RuntimeError(
                f"即梦API提交失败: {data.get('message', resp.text)} (code={data.get('code')})"
            )

        return data["data"]["task_id"]

    async def query_task(self, task_id: str) -> dict:
        body = json.dumps({
            "req_key": REQ_KEY,
            "task_id": task_id,
            "req_json": json.dumps({"return_url": True}),
        })

        query_string = "Action=CVSync2AsyncGetResult&Version=2022-08-31"
        signed = _sign_request(
            self.access_key, self.secret_key, "POST", query_string, body
        )

        resp = await self.client.post(
            signed["url"], headers=signed["headers"], content=body
        )

        data = resp.json()
        if resp.status_code != 200 or data.get("code") != 10000:
            raise RuntimeError(
                f"即梦API查询失败: {data.get('message', resp.text)} (code={data.get('code')})"
            )

        return data["data"]

    async def wait_for_result(
        self, task_id: str, timeout_s: int = 180, interval_s: int = 5
    ) -> list[str]:
        deadline = time.time() + timeout_s

        while time.time() < deadline:
            result = await self.query_task(task_id)

            if result.get("status") == "done":
                if result.get("image_urls"):
                    return result["image_urls"]
                if result.get("binary_data_base64"):
                    return result["binary_data_base64"]
                raise RuntimeError("即梦任务完成但无图片结果")

            if result.get("status") in ("not_found", "expired", "failed"):
                raise RuntimeError(f"即梦任务状态异常: {result.get('status')} - {result.get('message', '')}")

            await asyncio.sleep(interval_s)

        raise TimeoutError(f"即梦生图超时（{timeout_s}s）")

    async def compose_scene(
        self,
        tryon_b64: str,
        ref_b64: str,
        prompt: str,
        width: int = 2496,
        height: int = 3328,
        scale: int = 35,
    ) -> str:
        """Submit scene composition and wait for result. Returns first result URL."""
        task_id = await self.submit_task(
            prompt=prompt,
            images_b64=[tryon_b64, ref_b64],
            width=width,
            height=height,
            scale=scale,
        )

        results = await self.wait_for_result(task_id)
        return results[0]

    async def close(self):
        await self.client.aclose()
