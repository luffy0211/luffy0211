"""快速启动视频号上架 — 使用 shipinhao_czy_state.json"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CZY_STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "shipinhao_czy_state.json")

if not os.path.exists(CZY_STATE):
    print(f"state 文件不存在: {CZY_STATE}")
    print("把 Desktop\\state\\shipinhao_czy_state.json 复制到 backend\\jvlang\\state\\")
    sys.exit(1)

# 临时替换 SHIPINHAO_STATE_FILE
import jvlang.config as cfg
cfg.SHIPINHAO_STATE_FILE = CZY_STATE

from jvlang.uploader.shipinhao_uploader import run_uploader

if __name__ == "__main__":
    asyncio.run(run_uploader())
