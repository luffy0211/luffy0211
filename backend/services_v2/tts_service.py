"""CosyVoice v2 TTS 服务 — 合成语音 + 字级时间戳。

依赖：dashscope>=1.20.0（pip install dashscope）
环境变量：
  DASHSCOPE_API_KEY  — 阿里云 DashScope API Key（必须）
  COSYVOICE_VOICE    — 音色，默认 longxiaochun_v2
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

_VOICE = os.getenv("COSYVOICE_VOICE", "longxiaochun_v2")
_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")


def is_configured() -> bool:
    return bool(_API_KEY)


async def synthesize(text: str, output_path: str) -> list[dict]:
    """合成语音，保存 mp3，返回字级时间戳列表。

    返回格式：[{"text": "精选", "begin_ms": 0, "end_ms": 400}, ...]
    output_path 必须是绝对路径；父目录不存在时自动创建。
    """
    if not text.strip():
        logger.warning("[tts] 空文本，跳过合成")
        return []
    if not is_configured():
        raise RuntimeError("DASHSCOPE_API_KEY 未配置，TTS 不可用")
    return await asyncio.to_thread(_do_tts, text, output_path)


def _do_tts(text: str, output_path: str) -> list[dict]:
    """同步 TTS，在线程池里运行。"""
    try:
        import dashscope
        from dashscope.audio.tts_v2 import AudioFormat, ResultCallback, SpeechSynthesizer
    except ImportError as e:
        raise RuntimeError("dashscope 未安装，请运行 pip install dashscope>=1.20.0") from e

    dashscope.api_key = _API_KEY

    words: list[dict] = []
    buf = bytearray()
    error_msg: Optional[str] = None

    class _CB(ResultCallback):
        def on_open(self):
            pass

        def on_data(self, data: bytes) -> None:
            buf.extend(data)

        def on_complete(self):
            pass

        def on_close(self):
            pass

        def on_error(self, message: str):
            nonlocal error_msg
            error_msg = message
            logger.error("[tts] 合成错误: %s", message)

        def on_event(self, message) -> None:
            try:
                if not message or not hasattr(message, "output") or not message.output:
                    return
                sentence = message.output.get("sentence") or {}
                for w in sentence.get("words") or []:
                    words.append({
                        "text": w.get("text", ""),
                        "begin_ms": w.get("begin_time", 0),
                        "end_ms": w.get("end_time", 0),
                    })
            except Exception as e:
                logger.debug("[tts] on_event 解析失败: %s", e)

    # 通过 additional_params 传时间戳开关（dashscope >= 1.20 的正确方式）
    syn = SpeechSynthesizer(
        model="cosyvoice-v2",
        voice=_VOICE,
        format=AudioFormat.MP3_22050HZ_MONO_256KBPS,
        callback=_CB(),
        additional_params={"word_timestamp_enabled": True},
    )
    syn.streaming_call(text)
    syn.streaming_complete()

    if error_msg:
        raise RuntimeError(f"TTS 合成失败: {error_msg}")
    if not buf:
        raise RuntimeError("TTS 未返回音频数据")

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(bytes(buf))

    logger.info("[tts] 合成完成: %s (%d bytes, %d 词)", output_path, len(buf), len(words))
    return words
