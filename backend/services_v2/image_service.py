"""DMX 图像生成服务 (OpenAI 兼容)。

HTTP 客户端策略(2026-04-25 调整):
- DMX `.cn` 国内镜像:用标准 `requests`,无需 TLS 指纹(照官方文档)
- DMX `.com` 境外:走 Cloudflare,需要 curl_cffi chrome120 impersonate

实测 curl_cffi 0.15 在 Ubuntu 22.04 上打 `.cn` 会 hang (120s 0 bytes),
所以两种后端都保留,按 base url 自动切换。
"""
from __future__ import annotations

import asyncio
import base64
import json as _json
import os
import time
import uuid
from typing import Callable, Optional

import requests as py_requests
from curl_cffi import requests as cc_requests
from curl_cffi import CurlMime

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://www.dmxapi.com/v1").rstrip("/")
_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# `.cn` 国内镜像用 requests,`.com`/其他用 curl_cffi+chrome120
_USE_CURL_CFFI = ".cn/" not in f"{_BASE_URL}/"


def _post(url, **kwargs):
    """POST: .cn 用 requests, .com 用 curl_cffi+chrome120."""
    if _USE_CURL_CFFI:
        kwargs.setdefault("impersonate", "chrome120")
        return cc_requests.post(url, **kwargs)
    # requests 不认识 impersonate/multipart 参数,做一层转换
    kwargs.pop("impersonate", None)
    mp = kwargs.pop("multipart", None)
    if mp is not None:
        # curl_cffi.CurlMime → 转成 requests.files 格式
        # 但我们的代码里 multipart 只在 edit/stream 场景用, .cn 镜像也一样支持 multipart
        # 遇到 CurlMime 就降级,让上层自己构造 requests.files
        raise RuntimeError("requests backend 不支持 CurlMime,请用 _post_files 代替")
    stream = kwargs.pop("stream", False)
    return py_requests.post(url, stream=stream, **kwargs)


def _post_files(url, *, headers, data, files, timeout, stream=False):
    """POST multipart,自动根据后端选 requests 或 curl_cffi."""
    if _USE_CURL_CFFI:
        mp = CurlMime()
        # files: [(name, (filename, fh_or_bytes, content_type)), ...]
        for name, (fname, payload, ctype) in files:
            if hasattr(payload, 'read'):
                payload = payload.read()
            mp.addpart(name=name, content_type=ctype, filename=fname, data=payload)
        for k, v in (data or {}).items():
            mp.addpart(name=k, data=str(v).encode("utf-8"))
        return cc_requests.post(url, headers=headers, multipart=mp, timeout=timeout,
                                stream=stream, impersonate="chrome120"), mp
    # requests 原生 multipart
    return py_requests.post(url, headers=headers, data=data, files=files,
                            timeout=timeout, stream=stream), None


def _get(url, **kwargs):
    if _USE_CURL_CFFI:
        kwargs.setdefault("impersonate", "chrome120")
        return cc_requests.get(url, **kwargs)
    kwargs.pop("impersonate", None)
    stream = kwargs.pop("stream", False)
    return py_requests.get(url, stream=stream, **kwargs)



_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-2")
_FALLBACK = os.environ.get("OPENAI_IMAGE_FALLBACK", "dall-e-3")
_CONCURRENCY = int(os.environ.get("IMAGE_CONCURRENCY", "3"))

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
        r = _get(data["url"], timeout=60)
        r.raise_for_status()
        with open(fpath, "wb") as f:
            f.write(r.content)
    else:
        raise RuntimeError(f"未知返回: {list(data.keys())}")
    return f"/outputs/{fname}"


def _call_sync(model: str, prompt: str, size: str, n: int, timeout: int, quality: Optional[str] = None) -> list[str]:
    url = f"{_BASE_URL}/images/generations"
    headers = {
        "Authorization": f"Bearer {_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {"model": model, "prompt": prompt, "size": size, "n": n, "moderation": "low"}
    if quality:
        payload["quality"] = quality
    r = _post(url, headers=headers, json=payload, timeout=timeout)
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


def _call_edit_sync(model: str, prompt: str, image_paths: list[str], size: str, n: int, timeout: int, quality: Optional[str] = None) -> list[str]:
    """调用 images/edits — 以参考图为基底生成,保 SKU 样式。内置重试,DMX 偶发 timeout/429 常见。"""
    import time as _time
    url = f"{_BASE_URL}/images/edits"
    headers = {"Authorization": f"Bearer {_API_KEY}"}
    last_err: Optional[Exception] = None
    max_attempts = 3
    for attempt in range(max_attempts):
        if attempt > 0:
            _time.sleep(min(10 * attempt, 30))  # 退避: 10s, 20s
        fhs = []
        try:
            files_list = []
            for p in image_paths[:4]:
                fh = open(p, "rb")
                fhs.append(fh)
                ext = p.lower().rsplit(".", 1)[-1]
                mime = {"png":"image/png","jpg":"image/jpeg","jpeg":"image/jpeg","webp":"image/webp"}.get(ext,"image/png")
                files_list.append(("image", (os.path.basename(p), fh, mime)))
            data = {"model": model, "prompt": prompt, "size": size, "n": str(n), "moderation": "low"}
            if quality:
                data["quality"] = quality
            try:
                r, mp = _post_files(url, headers=headers, data=data, files=files_list, timeout=timeout)
            except Exception as e:
                last_err = e
                print(f"[image.edit] 尝试 {attempt+1}/{max_attempts} 异常: {type(e).__name__}: {str(e)[:150]}")
                continue
            finally:
                try:
                    if 'mp' in dir() and mp is not None: mp.close()
                except Exception: pass
            # 408 timeout / 429 overload → 退避重试
            if r.status_code in (408, 429) or r.status_code >= 500:
                last_err = RuntimeError(f"DMX edit {r.status_code}: {r.text[:200]}")
                print(f"[image.edit] 尝试 {attempt+1}/{max_attempts} {r.status_code},退避重试")
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"DMX edit {r.status_code}: {r.text[:500]}")
            js = r.json()
            return [_save_image(d) for d in js.get("data", [])]
        finally:
            for fh in fhs:
                try: fh.close()
                except Exception: pass
    raise last_err or RuntimeError("DMX edit 多次重试均失败")


async def generate(
    prompt: str,
    size: str = "1024x1024",
    n: int = 1,
    model: Optional[str] = None,
    timeout: int = 600,
    reference_images: Optional[list[str]] = None,
    on_partial: Optional[Callable[[str, int], None]] = None,
    quality: Optional[str] = None,
) -> list[str]:
    """异步生成图片。
    - reference_images 非空 → 走 /images/edits(保留原 SKU 样式)
    - reference_images 为空 → 走 /images/generations(纯文本生图)
    - on_partial(url, index): 收到 partial image 时回调(gpt-image-2 流式,失败自动降级为非流式)
    """
    target_model = model or _MODEL
    sem = _get_sem()
    async with sem:
        # 流式路径仅在使用 curl_cffi 的 .com 镜像时启用;.cn 用 requests 不做流式(简化,也更稳)
        if on_partial and _USE_CURL_CFFI and target_model.startswith("gpt-image") and not reference_images:
            try:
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
                return await asyncio.to_thread(_call_edit_sync, target_model, prompt, valid, size, n, timeout, quality)
        return await asyncio.to_thread(_call_sync, target_model, prompt, size, n, timeout, quality)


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
            r = _post(url, headers=headers, multipart=mp, timeout=timeout, stream=True)
            urls = _consume_stream(r, on_partial)
        finally:
            try: mp.close()
            except Exception: pass
        return urls

    url = f"{_BASE_URL}/images/generations"
    headers = {"Authorization": f"Bearer {_API_KEY}", "Content-Type": "application/json", "Accept": "text/event-stream"}
    payload = {"model": model, "prompt": prompt, "size": size, "n": n, "stream": True, "partial_images": 2}
    r = _post(url, headers=headers, json=payload, timeout=timeout, stream=True)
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


def probe_models() -> bool:
    """轻量探活:打 /v1/models,秒级返回。成功则网络+密钥都 OK。"""
    url = f"{_BASE_URL}/models"
    headers = {"Authorization": f"Bearer {_API_KEY}"}
    r = _get(url, headers=headers, timeout=15)
    if r.status_code == 401:
        raise RuntimeError("API 密钥无效")
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}")
    return True
