"""Seedance 2.0 多档并行对比测试.

用途: 同一组输入 (童模图 + 舞蹈视频 + prompt + 可选音频) 并行跑多档,
对比脸/手/动作/清晰度, 决定常驻方案用哪一档.
火山引擎为主, 比即梦零售便宜 15-20 倍.

依赖:
    pip install httpx tos

环境变量 (写在 .env):
    ARK_API_KEY     方舟 Seedance API Key (必填)
    TOS_BUCKET      TOS Bucket 名 (传视频用, 必填)
    TOS_AK / TOS_SK 火山 API 访问密钥
    TOS_REGION      默认 cn-beijing
    TOS_ENDPOINT    默认 tos-cn-beijing.volces.com

用法:
    1. 火山注册 + 实名 + 开通方舟 + 开通 Doubao Seedance 2.0 / Fast
    2. 创建 TOS Bucket (cn-beijing, 公共读) + 创建 AK/SK
    3. 复制 .env.example 为 .env, 填好 ARK_API_KEY 和 TOS_*
    4. 编辑 inputs/task.json, 把素材放到 inputs/ 下
    5. python run_compare.py            # Fast 720p + Pro 720p
       python run_compare.py all        # 三档全跑
       python run_compare.py pro_720p   # 只跑指定档

火山官方文档: https://www.volcengine.com/docs/82379/1393047
"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx

# Windows GBK 控制台修复: 强制 stdout/stderr UTF-8, 否则 ¥ 等字符会崩
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"

HERE = Path(__file__).parent
INPUT_DIR = HERE / "inputs"
OUTPUT_DIR = HERE / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)


def _load_dotenv() -> None:
    """读取 .env 文件, 解析 KEY=VALUE 写入 os.environ.
    优先级: 测试目录 .env < 项目根 .env (后者覆盖, 因为 OSS 凭证在根)
    简单实现, 不依赖 python-dotenv."""
    candidates = [
        HERE / ".env",
        HERE.parent.parent / ".env",  # 项目根 .env, 复用 OSS 凭证
    ]
    for env_file in candidates:
        if not env_file.exists():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                os.environ[k] = v


_load_dotenv()
ARK_API_KEY = os.environ.get("ARK_API_KEY", "").strip()
OSS_BUCKET = os.environ.get("OSS_BUCKET", "").strip()
OSS_ENDPOINT = os.environ.get("OSS_ENDPOINT", "https://oss-cn-hangzhou.aliyuncs.com").strip()
OSS_AK = os.environ.get("OSS_ACCESS_KEY_ID", "").strip()
OSS_SK = os.environ.get("OSS_ACCESS_KEY_SECRET", "").strip()

# Endpoint 覆盖: 如果 .env 里设了 SEEDANCE_FAST_ENDPOINT / SEEDANCE_PRO_ENDPOINT
# (形如 ep-20260526xxx-xxxxx), 则脚本调用时用 endpoint 替代 canonical model 名,
# 让资源包能正确抵扣调用费 (canonical 模型名走 PAYG 现金扣费, 不抵扣资源包).
SEEDANCE_FAST_ENDPOINT = os.environ.get("SEEDANCE_FAST_ENDPOINT", "").strip()
SEEDANCE_PRO_ENDPOINT = os.environ.get("SEEDANCE_PRO_ENDPOINT", "").strip()

MAX_FILE_SIZE_MB = 30  # 单图 30MB; 视频总和 50MB
MAX_VIDEO_TOTAL_MB = 50

# 重试配置: 火山审核器偶发抖动, 同一素材有时拒有时过, 重试通常能过
MAX_RETRIES = 4
RETRY_BACKOFF_SECONDS = 30  # 实际等待 = 30 * attempt, 即 30s / 60s / 90s

# 这些错误码 = 偶发性问题, 值得重试
RETRIABLE_ERROR_CODES = {
    "InputImageSensitiveContentDetected.PrivacyInformation",
    "InputImageSensitiveContentDetected",
    "InputVideoSensitiveContentDetected.PrivacyInformation",
    "InputVideoSensitiveContentDetected",
    "InternalServiceError",
    "ServerOverloaded",
    "Timeout",
}

# 这些错误码 = 配置/账户问题, 重试也没用, 直接抛
FATAL_ERROR_CODES = {
    "AccountOverdueError",
    "InvalidParameter",
    "AuthenticationError",
    "PermissionDenied",
    "Forbidden",
}


class RetriableError(Exception):
    """需要重试的临时错误."""


class FatalError(Exception):
    """不应重试的致命错误, 立即抛出."""


def _classify_error(error_payload: dict | str) -> Exception:
    """根据火山返回的错误信息判断是 retriable 还是 fatal."""
    if isinstance(error_payload, str):
        text = error_payload
        code = ""
    else:
        err = error_payload.get("error") or {}
        code = err.get("code", "") if isinstance(err, dict) else ""
        text = (err.get("message", "") if isinstance(err, dict) else "") or str(error_payload)

    for fatal in FATAL_ERROR_CODES:
        if fatal in code or fatal in text:
            return FatalError(f"[{code}] {text}")
    for retri in RETRIABLE_ERROR_CODES:
        if retri in code or retri in text:
            return RetriableError(f"[{code}] {text}")
    # 未知错误默认重试 (保守策略, 由 MAX_RETRIES 兜底)
    return RetriableError(f"[unknown {code}] {text}")


@dataclass
class Variant:
    name: str
    model: str
    resolution: str
    rmb_per_million_tokens: int  # 含视频输入档位

    def estimate_rmb(self, width: int, height: int, duration_sec: int) -> float:
        tokens = (width * height * 24 * duration_sec) / 1024
        return tokens * self.rmb_per_million_tokens / 1_000_000


VARIANTS = {
    "fast_480p": Variant("fast_480p",
                         SEEDANCE_FAST_ENDPOINT or "doubao-seedance-2-0-fast-260128",
                         "480p", 22),
    "fast_720p": Variant("fast_720p",
                         SEEDANCE_FAST_ENDPOINT or "doubao-seedance-2-0-fast-260128",
                         "720p", 22),
    "pro_720p":  Variant("pro_720p",
                         SEEDANCE_PRO_ENDPOINT or "doubao-seedance-2-0-260128",
                         "720p", 28),
}

DEFAULT_VARIANTS = ["pro_720p"]

RES_DIM_BY_RATIO = {
    "9:16": {"480p": (480, 854),  "720p": (720, 1280)},
    "16:9": {"480p": (854, 480),  "720p": (1280, 720)},
    "1:1":  {"480p": (640, 640),  "720p": (960, 960)},
    "3:4":  {"480p": (576, 768),  "720p": (864, 1152)},
    "4:3":  {"480p": (768, 576),  "720p": (1152, 864)},
    "21:9": {"480p": (1024, 432), "720p": (1680, 720)},
}


def encode_data_url(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".")
    mime_map = {
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
        "webp": "image/webp",
        "mp4": "video/mp4", "mov": "video/mp4",
        "mp3": "audio/mpeg", "wav": "audio/wav",
    }
    mime = mime_map.get(suffix, "application/octet-stream")
    b64 = base64.b64encode(path.read_bytes()).decode()
    return f"data:{mime};base64,{b64}"


_oss_bucket_obj = None


def get_oss_bucket():
    """惰性创建 OSS bucket. 复用项目根 .env 里的 OSS 凭证."""
    global _oss_bucket_obj
    if _oss_bucket_obj is not None:
        return _oss_bucket_obj
    if not (OSS_BUCKET and OSS_AK and OSS_SK):
        raise RuntimeError(
            "OSS 未配置. 检查项目根 .env 是否含 OSS_BUCKET / OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET"
        )
    try:
        import oss2  # type: ignore
    except ImportError as e:
        raise RuntimeError("未安装 oss2. 运行: pip install oss2") from e
    auth = oss2.Auth(OSS_AK, OSS_SK)
    _oss_bucket_obj = oss2.Bucket(auth, OSS_ENDPOINT, OSS_BUCKET)
    return _oss_bucket_obj


def _oss_public_url(key: str) -> str:
    """根据 endpoint 推导出文件公网 URL."""
    host = OSS_ENDPOINT.replace("https://", "").replace("http://", "").rstrip("/")
    return f"https://{OSS_BUCKET}.{host}/{key}"


def upload_to_oss(path: Path) -> tuple[str, str]:
    """上传文件到 OSS, 返回 (public_url, key). key 用于事后清理."""
    bucket = get_oss_bucket()
    key = f"seedance_test/{uuid.uuid4().hex}{path.suffix.lower()}"
    bucket.put_object_from_file(key, str(path))
    return _oss_public_url(key), key


def cleanup_oss(keys: list[str]) -> None:
    if not keys:
        return
    try:
        bucket = get_oss_bucket()
    except RuntimeError:
        return
    for k in keys:
        try:
            bucket.delete_object(k)
        except Exception as e:
            print(f"  warn: cleanup {k} failed: {e}", flush=True)


def build_content(task: dict, uploaded_keys: list[str]) -> list[dict]:
    """构造 Seedance content. 图片用 base64, 视频/音频走 OSS 公网 URL.
    image_role: reference_image (默认, 严过审) / first_frame (宽松)
    video_role: reference_video (默认) / none (跳过, 走 first_frame 模式时不能传 video)
    上传成功的 key 会附加到 uploaded_keys, 用于事后清理.
    """
    image_role = task.get("image_role", "reference_image")
    skip_video = task.get("skip_video", False)

    # first_frame + reference_video 互斥, API 会 400. 走 first_frame 模式时强制跳过 video
    if image_role == "first_frame":
        skip_video = True

    content: list[dict] = [{"type": "text", "text": task["prompt"]}]

    for fname in task.get("image_files", []):
        p = INPUT_DIR / fname
        if not p.exists():
            raise FileNotFoundError(f"image not found: {p}")
        if p.stat().st_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            raise ValueError(f"{p.name} > {MAX_FILE_SIZE_MB}MB")
        content.append({
            "type": "image_url",
            "image_url": {"url": encode_data_url(p)},
            "role": image_role,
        })

    if not skip_video:
        total_video = 0
        for fname in task.get("video_files", []):
            p = INPUT_DIR / fname
            if not p.exists():
                raise FileNotFoundError(f"video not found: {p}")
            total_video += p.stat().st_size
            print(f"  uploading {p.name} to OSS ...", flush=True)
            url, key = upload_to_oss(p)
            uploaded_keys.append(key)
            content.append({
                "type": "video_url",
                "video_url": {"url": url},
                "role": "reference_video",
            })
        if total_video > MAX_VIDEO_TOTAL_MB * 1024 * 1024:
            raise ValueError(f"video files total > {MAX_VIDEO_TOTAL_MB}MB")

        for fname in task.get("audio_files", []):
            p = INPUT_DIR / fname
            if not p.exists():
                raise FileNotFoundError(f"audio not found: {p}")
            print(f"  uploading {p.name} to OSS ...", flush=True)
            url, key = upload_to_oss(p)
            uploaded_keys.append(key)
            content.append({
                "type": "audio_url",
                "audio_url": {"url": url},
                "role": "reference_audio",
            })
    return content


def submit_task(variant: Variant, content: list[dict], task: dict) -> str:
    body = {
        "model": variant.model,
        "content": content,
        "ratio": task.get("ratio", "9:16"),
        "resolution": variant.resolution,
        "duration": task.get("duration", 10),
        "watermark": task.get("watermark", False),
        "generate_audio": task.get("generate_audio", False),
    }
    r = httpx.post(
        f"{ARK_BASE}/contents/generations/tasks",
        headers={"Authorization": f"Bearer {ARK_API_KEY}",
                 "Content-Type": "application/json"},
        json=body, timeout=120,
    )
    if r.status_code >= 400:
        # 把 HTTP 错误也分类
        try:
            payload = r.json()
        except Exception:
            payload = r.text
        raise _classify_error(payload)
    return r.json()["id"]


def poll_task(task_id: str, timeout: int = 1200) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = httpx.get(
            f"{ARK_BASE}/contents/generations/tasks/{task_id}",
            headers={"Authorization": f"Bearer {ARK_API_KEY}"},
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        status = data.get("status")
        if status == "succeeded":
            return data
        if status == "failed":
            # 火山把错误塞在 data["error"] 里
            raise _classify_error(data)
        time.sleep(5)
    raise RetriableError(f"task {task_id} timeout")


def run_one_attempt(variant: Variant, content: list[dict],
                    task: dict) -> tuple[str, float, str, float]:
    """单次尝试. 返回 (name, cost, path, elapsed). 失败抛 RetriableError 或 FatalError."""
    t0 = time.time()
    tid = submit_task(variant, content, task)
    print(f"[{variant.name}]   task_id={tid}, polling ...", flush=True)
    result = poll_task(tid)
    elapsed = time.time() - t0

    content_out = result.get("content") or {}
    video_url_out = content_out.get("video_url")
    if not video_url_out:
        raise RetriableError(f"no video_url in result: {result}")

    out_path = OUTPUT_DIR / f"{variant.name}.mp4"
    with httpx.stream("GET", video_url_out, timeout=180) as resp:
        resp.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)

    ratio = task.get("ratio", "9:16")
    w, h = RES_DIM_BY_RATIO.get(ratio, RES_DIM_BY_RATIO["9:16"])[variant.resolution]
    cost = variant.estimate_rmb(w, h, task.get("duration", 10))
    return variant.name, cost, str(out_path), elapsed


def run_one(variant: Variant, content: list[dict],
            task: dict) -> tuple[str, float, str]:
    """带重试的任务执行. RetriableError 重试 MAX_RETRIES 次, FatalError 立即抛."""
    last_err: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        print(f"[{variant.name}] submit (attempt {attempt}/{MAX_RETRIES}) ...",
              flush=True)
        try:
            name, cost, path, elapsed = run_one_attempt(variant, content, task)
            print(f"[{variant.name}] done in {elapsed:.0f}s "
                  f"(attempt {attempt}), ~RMB {cost:.2f}, saved to {path}",
                  flush=True)
            return name, cost, path
        except FatalError as e:
            print(f"[{variant.name}] FATAL on attempt {attempt}: {e}",
                  file=sys.stderr, flush=True)
            raise
        except RetriableError as e:
            last_err = e
            print(f"[{variant.name}] retriable error on attempt {attempt}: {e}",
                  file=sys.stderr, flush=True)
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_SECONDS * attempt
                print(f"[{variant.name}] retrying in {wait}s ...", flush=True)
                time.sleep(wait)
        except Exception as e:
            last_err = RetriableError(f"unexpected: {type(e).__name__}: {e}")
            print(f"[{variant.name}] unexpected error on attempt {attempt}: {e}",
                  file=sys.stderr, flush=True)
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_SECONDS * attempt
                print(f"[{variant.name}] retrying in {wait}s ...", flush=True)
                time.sleep(wait)

    raise RuntimeError(
        f"[{variant.name}] all {MAX_RETRIES} attempts failed. last: {last_err}")


def main() -> int:
    if not ARK_API_KEY:
        print("ERROR: 未设置环境变量 ARK_API_KEY", file=sys.stderr)
        print("       export ARK_API_KEY=你的key", file=sys.stderr)
        return 1

    task_file = INPUT_DIR / "task.json"
    if not task_file.exists():
        print(f"ERROR: 缺少 {task_file}", file=sys.stderr)
        print("       请按 README 创建 inputs/task.json", file=sys.stderr)
        return 1

    task = json.loads(task_file.read_text(encoding="utf-8"))

    arg = sys.argv[1] if len(sys.argv) > 1 else None
    if arg == "all":
        names = list(VARIANTS.keys())
    elif arg in VARIANTS:
        names = [arg]
    elif arg is None:
        names = DEFAULT_VARIANTS
    else:
        print(f"ERROR: unknown variant '{arg}'. "
              f"choices: {list(VARIANTS.keys())} | all", file=sys.stderr)
        return 1

    uploaded_keys: list[str] = []
    try:
        content = build_content(task, uploaded_keys)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        cleanup_oss(uploaded_keys)
        return 1

    img_n = sum(1 for c in content if c["type"] == "image_url")
    vid_n = sum(1 for c in content if c["type"] == "video_url")
    aud_n = sum(1 for c in content if c["type"] == "audio_url")
    print(f"prompt:    {task['prompt'][:80]}...", flush=True)
    print(f"refs:      {img_n} img, {vid_n} video, {aud_n} audio", flush=True)
    print(f"ratio:     {task.get('ratio', '9:16')}", flush=True)
    print(f"duration:  {task.get('duration', 10)}s", flush=True)
    print(f"variants:  {names}\n", flush=True)

    results: list[tuple[str, float, str]] = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(names)) as ex:
            futures = {ex.submit(run_one, VARIANTS[n], content, task): n
                       for n in names}
            for fut in concurrent.futures.as_completed(futures):
                n = futures[fut]
                try:
                    results.append(fut.result())
                except Exception as e:
                    print(f"[{n}] FAILED: {e}", file=sys.stderr, flush=True)
    finally:
        if uploaded_keys:
            print(f"\ncleaning up {len(uploaded_keys)} OSS file(s) ...", flush=True)
            cleanup_oss(uploaded_keys)

    total = sum(c for _, c, _ in results)
    summary = "\n".join(f"{n}: ~RMB {c:.2f} -> {p}" for n, c, p in results)
    summary += f"\n----\n total: ~RMB {total:.2f}"
    (OUTPUT_DIR / "cost.txt").write_text(summary, encoding="utf-8")
    print("\n" + summary, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
