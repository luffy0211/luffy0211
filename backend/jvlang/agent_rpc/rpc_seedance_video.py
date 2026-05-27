"""Agent RPC: rpc_seedance_video — AI 商品视频生成（Seedance 2.0）"""
import asyncio
import logging
import os
import sys
import time
import uuid
from pathlib import Path

logger = logging.getLogger("agent.rpc_seedance_video")

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


async def rpc_seedance_video(params: dict) -> dict:
    """
    params:
        model_image_path: str  模特图路径
        dance_video_path: str  舞蹈视频路径
        prompt: str            Seedance prompt
        ratio: str             "9:16" / "16:9" / "1:1"
        resolution: str        "720p" / "480p"
        duration: int          视频时长 (5-10)
        output_dir: str        输出目录
        api_key: str           火山方舟 API Key
        oss_bucket: str        OSS bucket 名
        oss_endpoint: str      OSS endpoint
        oss_ak: str            OSS AccessKeyId
        oss_sk: str            OSS AccessKeySecret
    """
    model_image_path = params.get("model_image_path", "")
    dance_video_path = params.get("dance_video_path", "")
    prompt = params.get("prompt", "")
    ratio = params.get("ratio", "9:16")
    resolution = params.get("resolution", "720p")
    duration = int(params.get("duration", 5))
    output_dir = params.get("output_dir", os.path.join(BASE_DIR, "seedance_outputs"))
    api_key = params.get("api_key", "")
    oss_bucket = params.get("oss_bucket", "")
    oss_endpoint = params.get("oss_endpoint", "https://oss-cn-hangzhou.aliyuncs.com")
    oss_ak = params.get("oss_ak", "")
    oss_sk = params.get("oss_sk", "")

    if not api_key:
        return {"success": False, "error": "未配置 ARK_API_KEY"}
    if not model_image_path or not os.path.isfile(model_image_path):
        return {"success": False, "error": f"模特图不存在: {model_image_path}"}
    if not dance_video_path or not os.path.isfile(dance_video_path):
        return {"success": False, "error": f"舞蹈视频不存在: {dance_video_path}"}

    os.makedirs(output_dir, exist_ok=True)

    # 预处理文件路径
    model_path = Path(model_image_path)
    dance_path = Path(dance_video_path)
    model_grid_path = Path(output_dir) / f"seedance_model_grid_{uuid.uuid4().hex[:8]}.png"
    dance_masked_path = Path(output_dir) / f"seedance_dance_masked_{uuid.uuid4().hex[:8]}.mp4"
    output_video_path = Path(output_dir) / f"seedance_output_{uuid.uuid4().hex[:8]}.mp4"

    oss_key: str | None = None

    try:
        # Step 1: 预处理模特图
        from ai.video_preprocess import add_face_grid, mask_video_face
        logger.info("Step 1: preprocessing model image...")
        add_face_grid(model_path, model_grid_path)

        # Step 2: 预处理舞蹈视频
        logger.info("Step 2: preprocessing dance video...")
        mask_video_face(dance_path, dance_masked_path)

        # Step 3: 上传视频到 OSS
        logger.info("Step 3: uploading video to OSS...")
        import oss2
        auth = oss2.Auth(oss_ak, oss_sk)
        bucket = oss2.Bucket(auth, oss_endpoint, oss_bucket)
        oss_key = f"seedance/{uuid.uuid4().hex}.mp4"
        bucket.put_object_from_file(oss_key, str(dance_masked_path))
        host = oss_endpoint.replace("https://", "").replace("http://", "").rstrip("/")
        video_url = f"https://{oss_bucket}.{host}/{oss_key}"
        logger.info(f"  video uploaded: {video_url}")

        # Step 4: 调用 Seedance
        logger.info("Step 4: calling Seedance API...")
        from ai.seedance_video import run_seedance
        result_path, cost = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: run_seedance(
                api_key=api_key,
                prompt=prompt,
                image_path=str(model_grid_path),
                video_url=video_url,
                ratio=ratio,
                resolution=resolution,
                duration=duration,
                output_path=str(output_video_path),
            )
        )

        logger.info(f"Done! output={result_path}, cost=~RMB {cost:.2f}")
        return {
            "success": True,
            "output_path": result_path,
            "cost_rmb": round(cost, 2),
        }

    except ImportError as e:
        return {"success": False, "error": f"缺少依赖: {e}. 请安装 opencv-python 和 oss2"}
    except Exception as e:
        logger.exception("seedance_video failed")
        return {"success": False, "error": str(e)[:500]}

    finally:
        # 清理临时文件
        for tmp in [model_grid_path, dance_masked_path]:
            try:
                if tmp.exists():
                    tmp.unlink()
            except Exception:
                pass
        # 清理 OSS
        if oss_key:
            try:
                import oss2
                auth = oss2.Auth(oss_ak, oss_sk)
                bucket = oss2.Bucket(auth, oss_endpoint, oss_bucket)
                bucket.delete_object(oss_key)
            except Exception:
                pass
