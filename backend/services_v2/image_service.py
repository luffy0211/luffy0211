"""DMX 图像生成服务 (OpenAI 兼容, 用 curl_cffi 绕开 DMX 的 TLS 指纹问题)。"""
from __future__ import annotations

import asyncio
import base64
import json as _json
import os
import time
import uuid
from typing import Callable, Optional

from curl_cffi import requests as cc_requests
from curl_cffi import CurlMime

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://www.dmxapi.com/v1").rstrip("/")
_API_KEY = os.environ.get("OPENAI_API_KEY", "")
_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-2")
_FALLBACK = os.environ.get("OPENAI_IMAGE_FALLBACK", "dall-e-3")
_CONCURRENCY = int(os.environ.get("IMAGE_CONCURRENCY", "2"))

_sem: Optional[asyncio.Semaphore] = None


def _get_sem() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(_CONCURRENCY)
    return _sem


def _save_image(data: dict) -> str:
    """从返回结果提取图片 → 保存到 outputs/ → 返回相对 URL。"""
    fname = f"gen_{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
    fpath = os.path.join(OUTPUT_DIR, fname)
    if data.get("b64_json"):
        with open(fpath, "wb") as f:
            f.write(base64.b64decode(data["b64_json"]))
    elif data.get("url"):
        r = cc_requests.get(data["url"], timeout=60, impersonate="chrome120")
        r.raise_for_status()
        with open(fpath, "wb") as f:
            f.write(r.content)
    else:
        raise RuntimeError(f"未知返回: {list(data.keys())}")
    return f"/outputs/{fname}"


def _call_sync(model: str, prompt: str, size: str, n: int, timeout: int) -> list[str]:
    url = f"{_BASE_URL}/images/generations"
    headers = {
        "Authorization": f"Bearer {_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"model": model, "prompt": prompt, "size": size, "n": n}
    r = cc_requests.post(url, headers=headers, json=payload, timeout=timeout, impersonate="chrome120")
    if r.status_code >= 400:
        raise RuntimeError(f"DMX {r.status_code}: {r.text[:500]}")
    js = r.json()
    return [_save_image(d) for d in js.get("data", [])]


def _build_edit_mime(model: str, prompt: str, image_paths: list[str], size: str, n: int, extra: Optional[dict] = None) -> CurlMime:
    """Build multipart form for /images/edits. curl_cffi 要求用 CurlMime,不再支持 files=."""
    mp = CurlMime()
    field = "image[]" if len(image_paths) > 1 else "image"
    for p in image_paths[:4]:  # gpt-image-2 supports up to multiple refs
        mp.addpart(
            name=field,
            content_type="image/png",
            filename=os.path.basename(p),
            local_path=p,
        )
    form = {"model": model, "prompt": prompt, "size": size, "n": str(n)}
    if extra:
        form.update({k: str(v) for k, v in extra.items()})
    for k, v in form.items():
        mp.addpart(name=k, data=v.encode("utf-8"))
    return mp


def _call_edit_sync(model: str, prompt: str, image_paths: list[str], size: str, n: int, timeout: int) -> list[str]:
    """调用 images/edits — 以参考图为基底生成,保 SKU 样式。内置 1 次重试,DMX 偶发 timeout 常见。"""
    url = f"{_BASE_URL}/images/edits"
    headers = {"Authorization": f"Bearer {_API_KEY}"}
    last_err: Optional[Exception] = None
    for attempt in range(2):
        mp = _build_edit_mime(model, prompt, image_paths, size, n)
        try:
            r = cc_requests.post(url, headers=headers, multipart=mp, timeout=timeout, impersonate="chrome120")
        except Exception as e:
            last_err = e
            print(f"[image.edit] 尝试 {attempt+1}/2 异常: {type(e).__name__}: {str(e)[:150]}")
            try: mp.close()
            except Exception: pass
            continue
        finally:
            try: mp.close()
            except Exception: pass
        if r.status_code >= 500:
            last_err = RuntimeError(f"DMX edit {r.status_code}: {r.text[:200]}")
            print(f"[image.edit] 尝试 {attempt+1}/2 服务端 {r.status_code},重试")
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"DMX edit {r.status_code}: {r.text[:500]}")
        js = r.json()
        return [_save_image(d) for d in js.get("data", [])]
    # 两次都失败
    raise last_err or RuntimeError("DMX edit 两次尝试均失败")


async def generate(
    prompt: str,
    size: str = "1024x1024",
    n: int = 1,
    model: Optional[str] = None,
    timeout: int = 600,
    reference_images: Optional[list[str]] = None,
    on_partial: Optional[Callable[[str, int], None]] = None,
) -> list[str]:
    """异步生成图片。
    - reference_images 非空 → 走 /images/edits(保留原 SKU 样式)
    - reference_images 为空 → 走 /images/generations(纯文本生图)
    - on_partial(url, index): 收到 partial image 时回调(gpt-image-2 流式,失败自动降级为非流式)
    """
    target_model = model or _MODEL
    sem = _get_sem()
    async with sem:
        # 流式路径(仅 gpt-image-2 支持,且必须没有参考图 —— curl_cffi 的
        # multipart+stream 组合在实测中会永久 hang,没 exception。所以只对
        # 纯文本生图启用流式。带参考图时直接走非流式 edit,保稳定性)。
        if on_partial and target_model.startswith("gpt-image") and not reference_images:
            try:
                # 额外包一层硬超时(流式首次 partial 通常 <30s,超过 60s 肯定卡了)
                return await asyncio.wait_for(
                    asyncio.to_thread(
                        _call_stream_sync, target_model, prompt,
                        None, size, n, timeout, on_partial,
                    ),
                    timeout=90,
                )
            except (asyncio.TimeoutError, Exception) as e:
                print(f"[image] 流式失败,降级为普通模式: {type(e).__name__}: {str(e)[:120]}")
        if reference_images:
            valid = [p for p in reference_images if os.path.isfile(p)]
            if valid:
                return await asyncio.to_thread(_call_edit_sync, target_model, prompt, valid, size, n, timeout)
        return await asyncio.to_thread(_call_sync, target_model, prompt, size, n, timeout)


def _call_stream_sync(
    model: str,
    prompt: str,
    image_paths: Optional[list[str]],
    size: str,
    n: int,
    timeout: int,
    on_partial: Callable[[str, int], None],
) -> list[str]:
    """SSE 流式调用,收到 partial_image_b64 就落盘 + 回调。"""
    if image_paths:
        url = f"{_BASE_URL}/images/edits"
        headers = {"Authorization": f"Bearer {_API_KEY}", "Accept": "text/event-stream"}
        mp = _build_edit_mime(
            model, prompt, image_paths, size, n,
            extra={"stream": "true", "partial_images": "2"},
        )
        try:
            r = cc_requests.post(url, headers=headers, multipart=mp, timeout=timeout, impersonate="chrome120", stream=True)
            urls = _consume_stream(r, on_partial)
        finally:
            try: mp.close()
            except Exception: pass
        return urls

    url = f"{_BASE_URL}/images/generations"
    headers = {"Authorization": f"Bearer {_API_KEY}", "Content-Type": "application/json", "Accept": "text/event-stream"}
    payload = {"model": model, "prompt": prompt, "size": size, "n": n, "stream": True, "partial_images": 2}
    r = cc_requests.post(url, headers=headers, json=payload, timeout=timeout, impersonate="chrome120", stream=True)
    return _consume_stream(r, on_partial)


def _consume_stream(r, on_partial: Callable[[str, int], None]) -> list[str]:
    if r.status_code >= 400:
        raise RuntimeError(f"stream {r.status_code}: {r.text[:300] if hasattr(r,'text') else ''}")
    final_urls: list[str] = []
    partial_idx = 0
    for raw in r.iter_lines():
        if not raw:
            continue
        line = raw.decode("utf-8", errors="ignore") if isinstance(raw, (bytes, bytearray)) else raw
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            break
        try:
            evt = _json.loads(payload)
        except Exception:
            continue
        etype = evt.get("type") or ""
        if "partial_image" in etype or evt.get("partial_image_b64"):
            b64 = evt.get("partial_image_b64") or evt.get("b64_json")
            if b64:
                saved = _save_image({"b64_json": b64})
                partial_idx += 1
                try: on_partial(saved, partial_idx)
                except Exception: pass
        elif "completed" in etype or evt.get("b64_json") or evt.get("url"):
            data = {"b64_json": evt.get("b64_json"), "url": evt.get("url")}
            if data["b64_json"] or data["url"]:
                final_urls.append(_save_image(data))
    if not final_urls:
        raise RuntimeError("流式未返回最终图片")
    return final_urls


def is_configured() -> bool:
    return bool(_API_KEY)
