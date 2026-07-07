"""用火山官方果茶示例的公开素材直接调 Seedance, 确认我们的请求格式正确."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent

# 复用 .env
for env_file in [HERE / ".env", HERE.parent.parent / ".env"]:
    if not env_file.exists():
        continue
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ[k.strip()] = v.strip().strip('"').strip("'")

ARK_API_KEY = os.environ["ARK_API_KEY"]
ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"

# 直接复制官方文档里的果茶示例
body = {
    "model": "doubao-seedance-2-0-fast-260128",
    "content": [
        {"type": "text", "text": "全程使用视频1的第一视角构图。第一人称视角果茶宣传广告，鲜切现摇苹果茶。"},
        {"type": "image_url",
         "image_url": {"url": "https://ark-project.tos-cn-beijing.volces.com/doc_image/r2v_tea_pic1.jpg"},
         "role": "reference_image"},
        {"type": "video_url",
         "video_url": {"url": "https://ark-project.tos-cn-beijing.volces.com/doc_video/r2v_tea_video1.mp4"},
         "role": "reference_video"},
    ],
    "ratio": "16:9",
    "resolution": "720p",
    "duration": 5,
    "watermark": False,
    "generate_audio": False,
}

print("[official sample] submitting ...", flush=True)
r = httpx.post(
    f"{ARK_BASE}/contents/generations/tasks",
    headers={"Authorization": f"Bearer {ARK_API_KEY}",
             "Content-Type": "application/json"},
    json=body, timeout=60,
)
print(f"submit status: {r.status_code}")
print(r.text)
if r.status_code >= 400:
    sys.exit(1)

tid = r.json()["id"]
print(f"task_id: {tid}")

deadline = time.time() + 600
while time.time() < deadline:
    g = httpx.get(
        f"{ARK_BASE}/contents/generations/tasks/{tid}",
        headers={"Authorization": f"Bearer {ARK_API_KEY}"},
        timeout=30,
    )
    data = g.json()
    status = data.get("status")
    print(f"  poll: {status}", flush=True)
    if status in ("succeeded", "failed"):
        print(data)
        break
    time.sleep(5)
