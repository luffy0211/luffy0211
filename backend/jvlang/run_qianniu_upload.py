"""快速启动千牛上架 — 使用 qianniu_czy_state.json"""
import asyncio
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

CZY_STATE = os.path.join(_HERE, "state", "qianniu_czy_state.json")

if not os.path.exists(CZY_STATE):
    print(f"state 文件不存在: {CZY_STATE}")
    sys.exit(1)

import jvlang.config as cfg
cfg.QIANNIU_STATE_FILE = CZY_STATE

from jvlang.uploader.qianniu_uploader import run_uploader

if __name__ == "__main__":
    asyncio.run(run_uploader())
